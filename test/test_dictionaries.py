# -*- coding: utf-8 -*-
import json
import os
import shutil
import tempfile
import unittest
import zipfile

from morph.dictionaries import Joiner, import_dictionary, DictionaryError, NAMES, OWN, WORDS
from morph.morphemizer import getMorphemizerByName


class TestDictionaries(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def join(self, sentence, level='grammar', words=(), names=(), own=()):
        joiner = Joiner(level)
        for kind, entries in ((WORDS, words), (NAMES, names), (OWN, own)):
            joiner.add(kind, {entry: False for entry in entries})
        morphs = getMorphemizerByName('MecabMorphemizer').getMorphemesFromExpr(sentence)
        return [m.base for m in joiner.join(sentence, morphs)]

    def test_expressions(self):
        words = ['手に入れる', 'される', 'には']
        self.assertEqual(self.join('手に入れた', words=words), ['手に入れる', 'た'])
        self.assertEqual(self.join('手、に入れた', words=words), ['手', 'に', '入れる', 'た'])
        self.assertEqual(self.join('見られるには', 'words', words=words), ['見る', 'られる', 'に', 'は'])
        self.assertEqual(self.join('勉強された', 'words', words=words), ['勉強', 'する', 'れる', 'た'])
        self.assertEqual(self.join('勉強された', 'grammar', words=words), ['勉強', 'される', 'た'])
        self.assertEqual(self.join('私には', 'grammar', words=words), ['私', 'に', 'は'])
        self.assertEqual(self.join('私には', 'all', words=words), ['私', 'には'])

    def test_names(self):
        # ordinary grammar which also is a name is left alone
        self.assertEqual(self.join('ことは', names=['ことは']), ['こと', 'は'])
        self.assertEqual(self.join('炭治郎', names=['炭治郎']), ['炭治郎'])

    def test_own_words_are_always_joined(self):
        self.assertEqual(self.join('さるぐつわをかます', 'words', own=['さるぐつわをかます']), ['さるぐつわをかます'])

    def test_import(self):
        path = os.path.join(self.folder, 'names.zip')
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('index.json', json.dumps({'title': 'Some/Names'}))
            archive.writestr('term_bank_1.json', json.dumps([['炭治郎', 'たんじろう', 'masc', '', 0, [], 1, '']]))
        dictionary = import_dictionary(path, self.folder)
        self.assertEqual((dictionary['title'], dictionary['kind'], dictionary['entries']), ('Some/Names', NAMES, 1))
        joiner = Joiner()
        joiner.load(dictionary['kind'], os.path.join(self.folder, dictionary['file']))
        self.assertEqual(joiner.names, {'炭治郎'})

        empty = os.path.join(self.folder, 'empty.txt')
        open(empty, 'w').close()
        self.assertRaises(DictionaryError, import_dictionary, empty, self.folder)


if __name__ == '__main__':
    unittest.main()
