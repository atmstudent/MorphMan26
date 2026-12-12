# -*- coding: utf-8 -*-
"""Reads the Master Frequency List of the Readability Analyzer.

Three tab separated layouts are understood:
  - MorphMan's own: count, norm, base, reading, part of speech, subtype, ...
  - word count reports: count, word, rank, rank, percentage, total percentage, part of speech
  - word lists: one word per line, the most common first
The words of the last two are run through the chosen morphemizer, to match what MorphMan reads in texts.
"""
import csv
import io
import os

from .dictionaries import EXPRESSION_POS
from .mecab_wrapper import UNKNOWN_SUBPOS
from .morphemes import Morpheme

# Word lists have no counts, so they are estimated from the rank: the n-th most common word of a language
# appears about 1/n as often as the most common one, here taken to be 4% of 10 million words.
TOP_WORD_COUNT = 400000

MORPHMAN, COUNT_REPORT, WORD_LIST = 'morphman', 'count_report', 'word_list'

CONVERTED_SUFFIX = '_morphman.txt'
CONVERTED_MARKER = '# Master Frequency List converted by MorphMan'


def _is_number(text, kind=int):
    try:
        kind(text)
    except ValueError:
        return False
    return True


def detect_format(rows):
    row = rows[0] if rows else []
    if len(row) == 1:
        return WORD_LIST
    if len(row) == 7 and all(_is_number(row[i]) for i in (0, 2, 3)) and _is_number(row[4], float):
        return COUNT_REPORT
    return MORPHMAN


def _data_rows(f):
    # quotes are ordinary characters in word lists
    return (row for row in csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
            if row and not row[0].startswith('#'))


def list_needs_converting(path):
    """Whether the file is a list in one of the layouts which have to be converted. Only reads its start."""
    if not os.path.isfile(path):
        return False
    try:
        with io.open(path, encoding='utf-8-sig') as f:
            first = next(_data_rows(f), None)
    except (OSError, UnicodeError, csv.Error):
        return False
    return first is not None and detect_format([first]) != MORPHMAN


def converted_path(path):
    return os.path.splitext(path)[0] + CONVERTED_SUFFIX


def is_converted_list(path):
    with io.open(path, encoding='utf-8', errors='replace') as f:
        return f.readline().startswith(CONVERTED_MARKER)


def save_frequency_list(path, entries, list_format, source_name, morphemizer_name):
    """Writes entries in MorphMan's layout and returns the number of words written"""
    counts = {}
    for m, count in entries:
        key = (m.norm, m.base, m.read, m.pos, m.subPos)
        counts[key] = counts.get(key, 0) + count

    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('%s from %s with %s.\n' % (CONVERTED_MARKER, source_name, morphemizer_name))
        if list_format == WORD_LIST:
            f.write('# The source has no counts: these are estimated from the order of its words.\n')
        f.write('# count, norm, base, reading, part of speech, subtype\n')
        for key, count in sorted(counts.items(), key=lambda item: -item[1]):
            f.write('%d\t%s\n' % (count, '\t'.join(key)))
    return len(counts)


def read_frequency_list(path, morphemizer, progress=None):
    """Returns (entries, format, skipped): entries are (Morpheme, count) pairs, and skipped is the number
    of words which the morphemizer does not read as that one word.
    progress(done, total) is called now and then while working."""
    with io.open(path, encoding='utf-8-sig') as f:
        rows = list(_data_rows(f))

    list_format = detect_format(rows)
    entries = []
    skipped = 0
    for rank, row in enumerate(rows, 1):
        if progress and rank % 1000 == 0:
            progress(rank, len(rows))
        if list_format == MORPHMAN:
            try:
                entries.append((Morpheme(row[1], row[2], row[2], row[3], row[4], row[5]), int(row[0])))
            except (IndexError, ValueError):
                pass
            continue

        if list_format == WORD_LIST:
            word, count, listed_pos = row[0].strip(), max(1, TOP_WORD_COUNT // rank), None
        elif len(row) == 7 and _is_number(row[0]):
            word, count, listed_pos = row[1].strip(), int(row[0]), row[6].split(',')
        else:
            continue

        morphs = morphemizer.getMorphemesFromExpr(word)
        if len(morphs) != 1 or word.casefold() not in (morphs[0].base.casefold(), morphs[0].inflected.casefold()):
            skipped += 1
            continue
        m = morphs[0]
        pos, sub_pos = m.pos, m.subPos
        # a single word lacks context, so MeCab's own tags from the report are more reliable
        if listed_pos and len(listed_pos) > 1 and morphemizer.getName() == 'MecabMorphemizer' and m.subPos != UNKNOWN_SUBPOS \
                and m.pos != EXPRESSION_POS:
            pos, sub_pos = listed_pos[0], listed_pos[1]
        entries.append((Morpheme(m.norm, m.base, m.base, m.read, pos, sub_pos), count))

    return entries, list_format, skipped
