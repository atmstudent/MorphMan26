"""Builds morph/data/japanese_frequency.txt, the default Master Frequency List for Japanese.

The source is the base form list of TUBELEX (Japanese YouTube subtitles), https://github.com/naist-nlp/tubelex:
  frequencies/tubelex-ja-base-pos.tsv.xz

Every word is run through the MeCab which comes with MorphMan, so that it matches what MorphMan reads on cards.
TUBELEX was split with UniDic, so words which that splits and MorphMan does not (でも, すみません) are missing.
Needs Anki's Python packages. From the add-on folder:
  PYTHONPATH=. python scripts/build_frequency_list.py path/to/tubelex-ja-base-pos.tsv.xz
"""
import lzma
import re
import sys

from morph.mecab_wrapper import getMorphemesMecab, UNKNOWN_SUBPOS

OUTPUT = 'morph/data/japanese_frequency.txt'
SIZE = 30000
MIN_COUNT = 20  # rarer words cannot make it into the list
PER = 10000000  # counts are given per this many words
JAPANESE = re.compile('[ぁ-ゖァ-ヺー々㐀-䶵一-鿋]')


def main(source):
    with lzma.open(source, 'rt', encoding='utf-8') as f:
        header = f.readline().rstrip('\n').split('\t')
        rows = [line.rstrip('\n').split('\t') for line in f]
    word_col, count_col, pos_col = (header.index(name) for name in ('word', 'count', 'pos'))
    total = next(int(row[count_col]) for row in rows if row[word_col] == '[TOTAL]')

    counts = {}
    covered = 0
    for row in rows:
        word, count = row[word_col], int(row[count_col])
        if word == '[TOTAL]' or count < MIN_COUNT or not JAPANESE.search(word):
            continue
        morphs = getMorphemesMecab(word)
        if len(morphs) != 1 or word not in (morphs[0].base, morphs[0].inflected):
            continue  # MorphMan splits this word differently
        m = morphs[0]
        # out of context MeCab often misreads particles and auxiliary verbs, so trust the corpus for those
        pos = next((p for p in ('助詞', '助動詞') if row[pos_col].startswith(p) and m.subPos != UNKNOWN_SUBPOS), m.pos)
        key = (m.norm, m.base, m.read, pos, m.subPos)
        counts[key] = counts.get(key, 0) + count
        covered += count

    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:SIZE]
    with open(OUTPUT, 'w', encoding='utf-8', newline='\n') as out:
        out.write('# Japanese word frequencies per %d words: count, norm, base, reading, part of speech, subtype.\n' % PER)
        out.write('# Made from TUBELEX (https://github.com/naist-nlp/tubelex), see japanese_frequency_LICENSE.txt\n')
        for key, count in ranked:
            out.write('%d\t%s\n' % (max(1, round(count * PER / total)), '\t'.join(key)))

    kept = sum(count for _key, count in ranked)
    print('%d words, %d kept; they make up %.1f%% of the corpus' % (len(counts), len(ranked), 100 * kept / total))


if __name__ == '__main__':
    main(sys.argv[1])
