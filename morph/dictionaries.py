# -*- coding: utf-8 -*-
"""Join the words MeCab splits apart, when together they are an entry of a dictionary the user imported.

Dictionaries are Yomitan .zip files or plain word lists with one entry per line. Only their headwords are kept,
in a small text file per dictionary next to MorphMan's databases.
"""
import io
import json
import os
import re
import threading
import time
import zipfile

from .morphemes import Morpheme

WORDS, NAMES, OWN = 'words', 'names', 'own'  # what a dictionary holds; OWN is the user's word list

# how much is joined, from the strictest
LEVELS = [
    ('words', 'Only expressions made of two or more words'),
    ('grammar', 'Also grammar forms, such as のだ and される'),
    ('all', 'Every entry, also ones like には and だった'),
]
DEFAULT_LEVEL = 'grammar'

# the parts of speech of joined words: fixed, so that a word is always the same one
EXPRESSION_POS, EXPRESSION_SUBPOS = '表現', '辞書'  # "expression", "dictionary"
NAME_POS, NAME_SUBPOS = '名詞', '固有名詞'  # MeCab's own tags for names

_NAME_TAGS = {'surname', 'place', 'unclass', 'person', 'given', 'fem', 'masc', 'station', 'organization', 'company',
              'work', 'product', 'char', 'serv', 'fict', 'ev', 'dei', 'group', 'myth', 'obj', 'creat', 'doc',
              'ship', 'leg', 'relig'}
_FUNCTION_POS = ('助詞', '助動詞')  # particles and auxiliary verbs
_UNKNOWN_SUBPOS = '未知語'
_JAPANESE = re.compile('[ぁ-ゖァ-ヺー々㐀-䶵一-鿋]')
_IGNORED = re.compile('[ \x00-\x1f\x7f-\x9f]')  # what MecabMorphemizer removes before splitting
_TERM_BANK = re.compile(r'term_bank_\d+\.json$')


class DictionaryError(Exception):
    pass


def _read_word_list(path):
    with io.open(path, encoding='utf-8-sig') as f:
        lines = (line.split('\t')[0].strip() for line in f)
        return {line: False for line in lines if line and not line.startswith('#')}


def _read_yomitan(path):
    """Returns title, kind and {headword: whether it is marked as an expression}"""
    words, entries, names = {}, 0, 0
    with zipfile.ZipFile(path) as archive:
        banks = [name for name in archive.namelist() if _TERM_BANK.search(name)]
        if not banks:
            raise DictionaryError('This is not a Yomitan dictionary of words: it has no term banks.')
        title = json.loads(archive.read('index.json')).get('title') if 'index.json' in archive.namelist() else None
        for bank in banks:
            for entry in json.loads(archive.read(bank)):
                tags = set(((entry[2] or '') + ' ' + (entry[7] or '')).split())
                entries += 1
                names += bool(tags & _NAME_TAGS)
                words[entry[0]] = words.get(entry[0], False) or 'exp' in tags
    return title, NAMES if names * 2 > entries else WORDS, words


def import_dictionary(path, folder):
    """Copy the headwords of a dictionary into folder. Returns what to store in the preferences."""
    title, kind = os.path.splitext(os.path.basename(path))[0], OWN
    try:
        if path.lower().endswith('.zip'):
            zip_title, kind, words = _read_yomitan(path)
            title = zip_title or title
        else:
            words = _read_word_list(path)
    except (OSError, UnicodeError, ValueError, KeyError, IndexError, TypeError, zipfile.BadZipFile) as error:
        raise DictionaryError('The file could not be read: %s' % error)

    # a single character can't be made of several words
    words = {word: expression for word, expression in words.items()
             if len(word) > 1 and _JAPANESE.search(word) and '\t' not in word and '\n' not in word}
    if not words:
        raise DictionaryError('No Japanese words were found in this file.')

    os.makedirs(folder, exist_ok=True)
    name = '%s-%d.txt' % (re.sub(r'[^\w.-]+', '_', title)[:40], int(time.time() * 1000))
    with io.open(os.path.join(folder, name), 'w', encoding='utf-8', newline='\n') as f:
        for word, expression in words.items():
            f.write(word + ('\te\n' if expression else '\n'))
    return {'title': title, 'kind': kind, 'file': name, 'entries': len(words)}


def _is_content(m):
    return m.pos not in _FUNCTION_POS and m.subPos not in ('非自立', '接尾')


def _is_name(span):
    """Whether MeCab itself saw a name, or a word it does not know, in these nouns"""
    return all(m.pos == '名詞' for m in span) and any(m.subPos in (NAME_SUBPOS, _UNKNOWN_SUBPOS) for m in span)


class Joiner:
    def __init__(self, level=DEFAULT_LEVEL):
        self.level = level
        self.words = {}  # headword -> marked as an expression
        self.names = set()
        self.own = set()
        self.longest = 0

    def add(self, kind, words):
        """words: {headword: marked as an expression}"""
        if kind == WORDS:
            for word, expression in words.items():
                self.words[word] = self.words.get(word, False) or expression
        else:
            (self.names if kind == NAMES else self.own).update(words)
        self.longest = max([self.longest] + [len(word) for word in words])

    def load(self, kind, path):
        with io.open(path, encoding='utf-8') as f:
            self.add(kind, {parts[0]: len(parts) > 1 for parts in (line.rstrip('\n').split('\t') for line in f)})

    def _accepts_word(self, span, form):
        """Whether an ordinary dictionary entry is worth learning as one word, at the chosen level"""
        if form not in self.words:
            return False
        if self.level == 'all':
            return True
        if span[0].pos in _FUNCTION_POS or span[-1].pos == '助詞' or all(m.pos in _FUNCTION_POS for m in span):
            return False
        if self.level == 'grammar':
            # not just a tense or politeness ending, as in 来た, unless the dictionary calls it an expression
            conjugation = span[0].pos in ('動詞', '形容詞') and \
                all(m.pos == '助動詞' or m.subPos == '接続助詞' for m in span[1:])
            return self.words[form] or not conjugation
        # two real words: not only endings or suffixes added to one, and not the する of a verb like 説明する
        return sum(_is_content(m) for m in span) >= 2 and not (len(span) == 2 and span[1].base == 'する')

    def _match(self, span):
        """The joined word which these morphemes are, or None"""
        surface = ''.join(m.inflected for m in span)
        forms = [surface]
        if span[-1].pos in ('動詞', '形容詞', '助動詞'):  # the last word may be inflected
            forms.append(''.join(m.inflected for m in span[:-1]) + span[-1].base)

        name = _is_name(span)
        for form in forms:
            if form in self.own or self._accepts_word(span, form):
                pos, sub_pos = (NAME_POS, NAME_SUBPOS) if name else (EXPRESSION_POS, EXPRESSION_SUBPOS)
                return Morpheme(form, form, surface, form, pos, sub_pos)
        if name and surface in self.names:
            return Morpheme(surface, surface, surface, surface, NAME_POS, NAME_SUBPOS)
        return None

    def join(self, expression, morphs):
        """Returns morphs with the neighbouring ones which form an entry replaced by it, longest first"""
        text = _IGNORED.sub('', expression)
        starts, position = [], 0
        for m in morphs:
            start = text.find(m.inflected, position)
            starts.append(start)
            if start >= 0:
                position = start + len(m.inflected)

        result = []
        i = 0
        while i < len(morphs):
            # as far as the words follow each other in the text with nothing in between
            end, length = i + 1, len(morphs[i].inflected)
            while end < len(morphs) and starts[i] >= 0 and length < self.longest \
                    and starts[end] == starts[end - 1] + len(morphs[end - 1].inflected):
                length += len(morphs[end].inflected)
                end += 1

            for j in range(end, i + 1, -1):
                joined = self._match(morphs[i:j])
                if joined:
                    result.append(joined)
                    i = j
                    break
            else:
                result.append(morphs[i])
                i += 1
        return result


_lock = threading.Lock()
_cache = (None, None)  # settings -> Joiner


def active_joiner():
    """The Joiner for the dictionaries chosen in the preferences, or None"""
    global _cache
    try:
        from .preferences import get_preference
        chosen = get_preference('Option_Dictionaries')
        if not chosen:
            return None
        level = get_preference('Option_DictionaryStrictness')
        folder = dictionary_folder()
    except Exception:  # outside of Anki, or before a profile is loaded
        return None

    settings = (folder, level, tuple((d['kind'], d['file']) for d in chosen))
    with _lock:
        if _cache[0] != settings:
            joiner = Joiner(level)
            for dictionary in chosen:
                path = os.path.join(folder, os.path.basename(dictionary['file']))
                if os.path.isfile(path):
                    joiner.load(dictionary['kind'], path)
                else:
                    print('MorphMan: the dictionary %s is missing, add it again in Preferences' % dictionary['title'])
            _cache = (settings, joiner)
        return _cache[1]


def dictionary_folder():
    from .preferences import get_preference
    return os.path.join(get_preference('path_dbs'), 'dictionaries')
