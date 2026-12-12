# -*- coding: utf-8 -*-
import os
import shutil
import tempfile
import unittest

from morph.frequency_list import read_frequency_list, save_frequency_list, list_needs_converting, \
    converted_path, is_converted_list, COUNT_REPORT, MORPHMAN, WORD_LIST
from morph.morphemizer import getMorphemizerByName


class TestFrequencyList(unittest.TestCase):
    def read(self, text):
        handle, path = tempfile.mkstemp()
        self.addCleanup(os.remove, path)
        with os.fdopen(handle, 'w', encoding='utf-8-sig') as f:
            f.write(text)
        entries, list_format, skipped = read_frequency_list(path, getMorphemizerByName('SpaceMorphemizer'))
        return [(m.base, count) for m, count in entries], list_format, skipped

    def test_morphman_format(self):
        text = '# a comment\n12\tthe\tthe\tthe\tUNKNOWN\tUNKNOWN\t1\t1\n\nnot a row\tx\n'
        self.assertEqual(self.read(text), ([('the', 12)], MORPHMAN, 0))

    def test_count_report(self):
        text = '50\tthe\t1\t1\t4.5\t4.5\tUNKNOWN\n20\tnew york\t2\t2\t1.5\t6.0\tUNKNOWN\n'
        self.assertEqual(self.read(text), ([('the', 50)], COUNT_REPORT, 1))

    def test_word_list(self):
        text = 'The\n"of\nnew york\nand\n'
        entries, list_format, skipped = self.read(text)
        # the quoted word and the two-word line are left out, but keep their rank
        self.assertEqual((list_format, skipped), (WORD_LIST, 2))
        self.assertEqual(entries, [('the', 400000), ('and', 100000)])


    def test_saving_a_converted_list(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        source = os.path.join(folder, 'words.txt')
        with open(source, 'w', encoding='utf-8') as f:
            f.write('the\nof\nThe\n')
        self.assertTrue(list_needs_converting(source))

        morphemizer = getMorphemizerByName('SpaceMorphemizer')
        entries, list_format, _skipped = read_frequency_list(source, morphemizer)
        target = converted_path(source)
        self.assertEqual(save_frequency_list(target, entries, list_format, 'words.txt', 'spaces'), 2)

        self.assertTrue(is_converted_list(target))
        self.assertFalse(list_needs_converting(target))
        saved, saved_format, _skipped = read_frequency_list(target, morphemizer)
        self.assertEqual(saved_format, MORPHMAN)
        self.assertEqual([(m.base, count) for m, count in saved], [('the', 533333), ('of', 200000)])
        self.assertFalse(list_needs_converting(folder))
        self.assertFalse(list_needs_converting(''))

if __name__ == '__main__':
    unittest.main()
