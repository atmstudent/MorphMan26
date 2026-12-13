# -*- coding: utf-8 -*-
"""Takes the readings of Japanese words from a note's reading field, instead of MeCab's guess.

Understood are furigana in brackets (漢字[かんじ]を 読[よ]む), HTML ruby (<ruby>漢字<rt>かんじ</rt></ruby>) and plain
kana (かんじをよむ), which is matched against the text the words come from."""
import html
import re

from .dictionaries import EXPRESSION_POS
from .mecab_wrapper import UNKNOWN_SUBPOS
from .morphemes import Morpheme

_KANJI = '々㐀-䶵一-鿋豈-頻'
_KANA = 'ぁ-ゖァ-ヺー'
_WORD_CHARS = re.compile('[^%s%s0-9A-Za-z０-９Ａ-Ｚａ-ｚ]+' % (_KANJI, _KANA))
_SOUND = re.compile(r'\[sound:[^\]]*\]')
_BREAKS = re.compile(r'<(?:br|/?div|/?p|/?li)\b[^>]*>', re.IGNORECASE)
_RUBY = re.compile(r'<ruby\b[^>]*>(.*?)</ruby>', re.IGNORECASE | re.DOTALL)
_RP = re.compile(r'<rp\b[^>]*>.*?</rp>', re.IGNORECASE | re.DOTALL)
_RT = re.compile(r'<rt\b[^>]*>(.*?)</rt>', re.IGNORECASE | re.DOTALL)
_FURIGANA = re.compile(r'([^\s\[\]]+)\[([^\[\]]*)\]')
_TAG = re.compile(r'<[^>]*>')


def _strip_html(text):
    # anki's own function needs a running Anki
    return html.unescape(_TAG.sub('', text))


def katakana(text):
    return ''.join(chr(ord(c) + 0x60) if 'ぁ' <= c <= 'ゖ' else c for c in text)


def _normalise(text):
    return _WORD_CHARS.sub('', text)


def _ruby_to_brackets(match):
    parts = _RT.split(_RP.sub('', match.group(1)))
    out = ''
    for i in range(0, len(parts) - 1, 2):
        out += ' %s[%s]' % (_strip_html(parts[i]).strip(), _strip_html(parts[i + 1]).strip())
    return out + ' ' + _strip_html(parts[-1]) + ' '


def _plain(field):
    """The field without HTML, with ruby written as furigana in brackets"""
    field = _RUBY.sub(_ruby_to_brackets, _SOUND.sub('', field))
    return _strip_html(_BREAKS.sub(' ', field)).replace('\xa0', ' ')


def _furigana_segments(text):
    """[(written text, its reading or None)], or None if there is no furigana"""
    segments, end, found = [], 0, False
    for match in _FURIGANA.finditer(text):
        base, reading = match.group(1), re.split('[;,]', match.group(2))[0]
        reading = _normalise(reading)
        segments.append((text[end:match.start()], None))
        end = match.end()
        if not re.fullmatch('[%s]+' % _KANA, reading):  # not furigana, for example a note in brackets
            segments.append((base, None))
            continue
        # without a space before it, the reading only belongs to the last part: を読[よ]
        kanji_at = re.search('[%s]' % _KANJI, base)
        if kanji_at and kanji_at.start() and not katakana(reading).startswith(katakana(base[:kanji_at.start()])):
            lead = re.match('.*[^%s0-9０-９]' % _KANJI, base)
            if lead:
                segments.append((lead.group(0), None))
                base = base[lead.end():]
        segments.append((base, reading))
        found = True
    segments.append((text[end:], None))
    return segments if found else None


def _align(text, kana):
    """The segments of a text whose reading is given as plain kana: what stands for each run of kanji"""
    runs = re.findall('[%s]+|[^%s]' % (_KANJI, _KANJI), text)
    is_kanji = [re.match('[%s]' % _KANJI, run) is not None for run in runs]
    pattern = ''.join('(.+?)' if kanji else re.escape(katakana(run)) for run, kanji in zip(runs, is_kanji))
    match = re.fullmatch(pattern, katakana(kana))
    if not match or not any(is_kanji):
        return None
    readings = iter(match.groups())
    return [(run, next(readings) if kanji else None) for run, kanji in zip(runs, is_kanji)]


def card_segments(expression, reading_field):
    """What the reading field says about the expression, or None"""
    reading = _plain(reading_field)
    segments = _furigana_segments(reading)
    if segments is None:
        kana = _normalise(reading)
        if not re.fullmatch('[%s]+' % _KANA, kana):
            return None
        text = _furigana_segments(_plain(expression))
        text = ''.join(t for t, _r in text) if text else _plain(expression)
        segments = _align(_normalise(text), kana)
        if segments is None:
            return None
    return [(_normalise(text), r) for text, r in segments if _normalise(text)]


def _span_reading(segments, start, end):
    """The reading of the written characters start..end, or None if a furigana only partly lies in them"""
    out, at, annotated = '', 0, False
    for text, reading in segments:
        stop = at + len(text)
        if at < end and stop > start:
            if reading is None:
                out += text[max(start - at, 0):end - at]
            elif start <= at and stop <= end:
                out += reading
                annotated = True
            else:
                return None
        at = stop
    return out if annotated else None


def apply_card_reading(morphs, expression, reading_field):
    """The morphemes of the expression, with the reading the card gives where it gives one"""
    segments = card_segments(expression, reading_field)
    if not segments:
        return morphs
    written = ''.join(text for text, _reading in segments)
    out, at = [], 0
    for m in morphs:
        surface = _normalise(m.inflected)
        start = written.find(surface, at) if surface else -1
        if start < 0:
            out.append(m)
            continue
        at = start + len(surface)
        out.append(_with_card_reading(m, segments, surface, start))
    return out


def _with_card_reading(m, segments, surface, start):
    # names not in MeCab's dictionary and joined expressions have their written form as reading; 来る is irregular
    if (not re.search('[%s]' % _KANJI, m.base) or re.search('[%s]' % _KANJI, m.read)
            or m.subPos == UNKNOWN_SUBPOS or m.pos == EXPRESSION_POS or m.base == '来る'):
        return m
    common = len(surface)
    ending = ''
    if surface != m.base:  # inflected: the card reads the stem, the ending is that of the base form
        common = 0
        while common < min(len(surface), len(m.base)) and surface[common] == m.base[common]:
            common += 1
        ending = m.base[common:]
        if re.search('[%s]' % _KANJI, ending):
            return m
    reading = _span_reading(segments, start, start + common)
    if reading is None:
        return m
    return Morpheme(m.norm, m.base, m.inflected, katakana(reading + ending), m.pos, m.subPos)
