import unittest

from morph.card_reading import apply_card_reading
from morph.morphemes import Morpheme


def morph(base, inflected, read, pos='名詞'):
    return Morpheme(base, base, inflected, read, pos, '一般')


def readings(morphs, expression, field):
    return [m.read for m in apply_card_reading(morphs, expression, field)]


class TestCardReading(unittest.TestCase):
    def test_furigana_ruby_and_kana(self):
        morphs = [morph('等', '等', 'ヒトシ'), morph('読む', '読ん', 'ヨム', '動詞')]
        for field in ('等[など]を 読[よ]んで[sound:a.mp3]', '等[など;h]を<br>読[よ]んで', 'などをよんで',
                      '<ruby>等<rp>(</rp><rt>など</rt><rp>)</rp></ruby>を<ruby>読<rt>よ</rt></ruby>んで'):
            self.assertEqual(['ナド', 'ヨム'], readings(morphs, '等を読んで', field), field)

    def test_no_space_before_furigana(self):
        self.assertEqual(['ホウ'], readings([morph('方', '方', 'カタ')], 'この方', 'この方[ほう]'))

    def test_keeps_guess_when_the_card_does_not_say(self):
        morphs = [morph('図書', '図書', 'トショ'), morph('館', '館', 'カン')]
        for field in ('図書館[としょかん]', 'ぜんぜんちがう', 'library', ''):
            self.assertEqual(['トショ', 'カン'], readings(morphs, '図書館', field), field)

    def test_irregular_verb(self):
        self.assertEqual(['クル'], readings([morph('来る', '来', 'クル', '動詞')], '来た', '来[き]た'))


if __name__ == '__main__':
    unittest.main()
