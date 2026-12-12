from morph.morphemizer import getMorphemizerByName
import unittest


class TestMecabMorphemizer(unittest.TestCase):
    def setUp(self):
        self.morphemizer = getMorphemizerByName("MecabMorphemizer")

    def test_morpheme_generation(self):
        sentence_1 = "こんにちは。私の名前はシャンです。"
        case_1 = ["こんにちは", "私", "の", "名前", "は", "シャン", "です"]
        for idx, m in enumerate(self.morphemizer.getMorphemesFromExpr(sentence_1)):
            self.assertEqual(m.base, case_1[idx])

    def test_unknown_words_are_kept(self):
        morphs = self.morphemizer.getMorphemesFromExpr("俺はルフィ！ OK, fine… ム")
        self.assertEqual([m.base for m in morphs], ["俺", "は", "ルフィ"])
        self.assertEqual((morphs[2].pos, morphs[2].subPos), ("名詞", "未知語"))


if __name__ == '__main__':
    unittest.main()
