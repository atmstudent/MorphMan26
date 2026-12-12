# -*- coding: utf-8 -*-
import importlib
import importlib.util
import re
import subprocess
import sys
import threading

from .morphemes import Morpheme
from .util_external import memoize


####################################################################################################
# Mecab Morphemizer
####################################################################################################


MECAB_NODE_UNIDIC_BOS = 'BOS/EOS,*,*,*,*,*,*,*,*,*,*,*,*,*'
MECAB_NODE_UNIDIC_PARTS = ['%f[7]', '%f[12]', '%m', '%f[6]', '%f[0]', '%f[1]']
MECAB_NODE_LENGTH_UNIDIC = len(MECAB_NODE_UNIDIC_PARTS)
MECAB_NODE_UNIDIC_22_BOS = 'BOS/EOS,*,*,*,*,*,*,*,*,*,*,*,*,*,*,*,*'
MECAB_NODE_UNIDIC_22_PARTS = ['%f[7]', '%f[10]', '%m', '%f[6]', '%f[0]', '%f[1]']
MECAB_NODE_IPADIC_BOS = 'BOS/EOS,*,*,*,*,*,*,*,*'
MECAB_NODE_IPADIC_PARTS = ['%f[6]', '%m', '%f[7]', '%f[0]', '%f[1]']
MECAB_NODE_LENGTH_IPADIC = len(MECAB_NODE_IPADIC_PARTS)
MECAB_NODE_READING_INDEX = 2

MECAB_ENCODING = None
MECAB_POS_BLACKLIST = [
    '記号',  # "symbol", generally punctuation
    '補助記号',  # "symbol", generally punctuation
    '空白',  # Empty space
]
MECAB_SUBPOS_BLACKLIST = [
    '数詞',  # Numbers
]

is_unidic = True

kanji = r'[㐀-䶵一-鿋豈-頻]'
wide_alpha_num_rx = re.compile(r'[０-９Ａ-Ｚａ-ｚ]')
# kanji or full-size kana: not just small kana and long vowel marks, as left over from drawn out sounds
japanese_word_rx = re.compile(r'[あいうえおか-ぢつ-もやゆよら-ろわ-んアイウエオカ-ヂツ-モヤユヨラ-ロワ-ヴ々㐀-䶵一-鿋豈-頻]')
MECAB_UNKNOWN_MARKER = 'UNKNOWN_WORD'
UNKNOWN_SUBPOS = '未知語'  # "unknown word"

mecab_source = ""

# Recalc runs in the background while cards can be highlighted: only one thread may talk to mecab at a time
mecab_lock = threading.Lock()

def extract_unicode_block(unicode_block, string):
    """ extracts and returns all texts from a unicode block from string argument.
        Note that you must use the unicode blocks defined above, or patterns of similar form """
    return re.findall(unicode_block, string)


def getMecabIdentity():
    # Initialize mecab before we get the identity
    m = mecab()

    # identify the mecab being used
    return mecab_source

def getUnknownMorpheme(parts):
    """A word which is not in MeCab's dictionary, such as many names. Only Japanese words are kept, not
    words in other alphabets, symbols, drawn out sounds or lone kana."""
    _marker, word, pos, subPos = parts
    word = word.strip()
    if not japanese_word_rx.search(word) or (len(word) == 1 and not re.match(kanji, word)) or pos in MECAB_POS_BLACKLIST or subPos in MECAB_SUBPOS_BLACKLIST:
        return None
    # MeCab guesses the part of speech from the sentence: use fixed tags, so that a word is always the same one
    return Morpheme(word, word, word, word, '名詞', UNKNOWN_SUBPOS)


def getMorpheme(parts):
    if len(parts) == 4 and parts[0] == MECAB_UNKNOWN_MARKER:
        return getUnknownMorpheme(parts)

    if is_unidic:
        if len(parts) != MECAB_NODE_LENGTH_UNIDIC:
            return None

        pos = parts[4] if parts[4] != '' else '*'
        subPos = parts[5] if parts[5] != '' else '*'

        # Drop blacklisted parts of speech
        if (pos in MECAB_POS_BLACKLIST) or (subPos in MECAB_SUBPOS_BLACKLIST):
            return None

        # Drop wide alpha-numeric morphemes
        if wide_alpha_num_rx.search(parts[1]):
            return None

        norm = parts[0].strip()
        base = parts[1].strip()
        inflected = parts[2].strip()
        reading = parts[3].strip()

        return Morpheme(norm, base, inflected, reading, pos, subPos)
    else:
        if len(parts) != MECAB_NODE_LENGTH_IPADIC:
            return None

        pos = parts[3] if parts[3] != '' else '*'
        subPos = parts[4] if parts[4] != '' else '*'

        if (pos in MECAB_POS_BLACKLIST) or (subPos in MECAB_SUBPOS_BLACKLIST):
            return None

        norm = parts[0].strip()
        base = norm
        inflected = parts[1].strip()
        reading = parts[2].strip()

        m = fixReading(Morpheme(norm, base, inflected, reading, pos, subPos))
        return m


control_chars_re = re.compile('[\x00-\x1f\x7f-\x9f]')

def getMorphemesMecab(e):
    # Remove Unicode control codes before sending to MeCab.
    e = control_chars_re.sub('', e)
    ms = [getMorpheme(m.split('\t')) for m in interact(e).split('\r')]
    ms = [m for m in ms if m is not None]
    return ms


# [Str] -> subprocess.STARTUPINFO -> IO MecabProc
def spawnMecab(base_cmd, startupinfo):
    """Try to start a MeCab subprocess in the given way, or fail.

    Raises OSError if the given base_cmd and startupinfo don't work
    for starting up MeCab, or the MeCab they produce has a dictionary
    incompatible with our assumptions.
    """
    global MECAB_ENCODING
    global is_unidic

    # [Str] -> subprocess.STARTUPINFO -> IO subprocess.Popen
    def spawnCmd(cmd, startupinfo):
        return subprocess.Popen(cmd, startupinfo=startupinfo, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)

    config_dump = spawnCmd(base_cmd + ['-P'], startupinfo).stdout.read()
    bos_feature_match = re.search(
        '^bos-feature: (.*)$', str(config_dump, 'utf-8'), flags=re.M)

    if bos_feature_match is not None and bos_feature_match.group(1).strip() == MECAB_NODE_UNIDIC_BOS:
        node_parts = MECAB_NODE_UNIDIC_PARTS
        is_unidic = True
    elif bos_feature_match is not None and bos_feature_match.group(1).strip() == MECAB_NODE_UNIDIC_22_BOS:
        node_parts = MECAB_NODE_UNIDIC_22_PARTS
        is_unidic = True
    elif bos_feature_match is not None and bos_feature_match.group(1).strip() == MECAB_NODE_IPADIC_BOS:
        node_parts = MECAB_NODE_IPADIC_PARTS
        is_unidic = False
    else:
        raise OSError(
            "Unexpected MeCab dictionary format; unidic or ipadic required.\n"
            "Try installing the 'Mecab Unidic' or 'Japanese Support' addons,\n"
            "or if using your system's `mecab` try installing a package\n"
            "like `mecab-ipadic`\n")

    dicinfo_dump = spawnCmd(base_cmd + ['-D'], startupinfo).stdout.read()
    charset_match = re.search(
        '^charset:\t(.*)$', str(dicinfo_dump, 'utf-8'), flags=re.M)
    if charset_match is None:
        raise OSError('Can\'t find charset in MeCab dictionary info (`$MECAB -D`):\n\n'
                      + dicinfo_dump)
    MECAB_ENCODING = charset_match.group(1)

    args = ['--node-format=%s\r' % ('\t'.join(node_parts),),
            '--eos-format=\n',
            '--unk-format=%s\r' % ('\t'.join([MECAB_UNKNOWN_MARKER, '%m', '%f[0]', '%f[1]']),)]
    return spawnCmd(base_cmd + args, startupinfo)


@memoize
def mecab():  # IO MecabProc
    """Start a MeCab subprocess and return it.
    `mecab` reads expressions from stdin at runtime, so only one
    instance is needed.  That's why this function is memoized.
    """

    global mecab_source # make it global so we can query it later

    if sys.platform.startswith('win'):
        si = subprocess.STARTUPINFO()
        try:
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        except:
            # pylint: disable=no-member
            si.dwFlags |= subprocess._subprocess.STARTF_USESHOWWINDOW
    else:
        si = None

    # Search for mecab
    reading = None

    # 1st priority - MecabUnidic
    if importlib.util.find_spec('MecabUnidic'):
        try:
            reading = importlib.import_module('MecabUnidic.reading')
            mecab_source = 'MecabUnidic addon'
        except ModuleNotFoundError:
            pass
    
    if importlib.util.find_spec('13462835'):
        try:
            reading = importlib.import_module('13462835.reading')
            mecab_source = 'MecabUnidic addon'
        except ModuleNotFoundError:
            pass

    # 2nd priority - Japanese Support
    if (not reading) and importlib.util.find_spec('3918629684'):
        try:
            reading = importlib.import_module('3918629684.reading')
            mecab_source = 'Japanese Support addon'
        except ModuleNotFoundError:
            pass

    # 3nd priority - MIAJapaneseSupport
    if (not reading) and importlib.util.find_spec('MIAJapaneseSupport'):
        try:
            reading = importlib.import_module('MIAJapaneseSupport.reading')
            mecab_source = 'MIA Japanese Support addon'
        except ModuleNotFoundError:
            pass
    # 4nd priority - MigakuJapaneseSupport via Anki code (278530045)
    if (not reading) and importlib.util.find_spec('278530045'):
        try:
            reading = importlib.import_module('278530045.reading')
            mecab_source = 'Migaku Japanese Support addon'
        except ModuleNotFoundError:
            pass

    # 5th priority - From Morphman
    if not reading:
        try:
            from .deps.mecab import reading as bundled
            return startMecab(bundled, si, 'MorphMan')
        except Exception as e:  # the bundled binaries do not run on every platform
            print('MorphMan: the bundled mecab could not be started: %s' % e)

    # 6th priority - system mecab
    if not reading:
        try:
            return spawnMecab(['mecab'], si), 'System'
        except Exception as e:
            raise OSError('''
            Mecab Japanese analyzer could not be found.
            Please install one of the following Anki add-ons:
                 https://ankiweb.net/shared/info/3918629684
                 https://ankiweb.net/shared/info/13462835
                 https://ankiweb.net/shared/info/278530045''') from e

    return startMecab(reading, si, mecab_source)


def startMecab(reading, si, source):
    """Start the mecab which belongs to the `reading` module of an add-on"""
    global mecab_source

    m = reading.MecabController()
    m.setup()
    # m.mecabCmd[1:4] are assumed to be the format arguments.
    print('Using morphman: [%s] with command line [%s]' % (source, m.mecabCmd))

    process = spawnMecab(m.mecabCmd[:1] + m.mecabCmd[4:], si)
    mecab_source = source
    return process, source


def interact(expr):  # Str -> IO Str
    """ "interacts" with 'mecab' command: writes expression to stdin of 'mecab' process and gets all the morpheme
    info from its stdout. """
    with mecab_lock:
        p, _ = mecab()
        expr = expr.encode(MECAB_ENCODING, 'ignore')
        p.stdin.write(expr + b'\n')
        p.stdin.flush()

        return '\r'.join([str(p.stdout.readline().rstrip(b'\r\n'), MECAB_ENCODING) for l in expr.split(b'\n')])


def fixReading(m):  # Morpheme -> IO Morpheme
    """
    'mecab' prints the reading of the kanji in inflected forms (and strangely in katakana). So 歩い[て] will have アルイ as
    reading. This function sets the reading to the reading of the base form (in the example it will be 'アルク').
    """
    if m.pos in ['動詞', '助動詞', '形容詞']:  # verb, aux verb, i-adj
        n = interact(m.base).split('\t')
        if len(n) == MECAB_NODE_LENGTH_IPADIC:
            m.read = n[MECAB_NODE_READING_INDEX].strip()
    return m

