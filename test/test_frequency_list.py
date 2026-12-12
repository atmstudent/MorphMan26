# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

from morph.frequency_list import read_frequency_list, COUNT_REPORT, MORPHMAN, WORD_LIST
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


if __name__ == '__main__':
    unittest.main()
