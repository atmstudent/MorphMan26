# -*- coding: utf-8 -*-
"""Imports frequency.txt and priority.db in the Preferences window. These are files, not saved preferences, so the
buttons act at once."""
import csv
import io
import os

from aqt.qt import QFileDialog, QGridLayout, QLabel, QPushButton, QWidget
from aqt.utils import askUser, showWarning, tooltip

from ..frequency_list import COUNT_REPORT, WORD_LIST, detect_format
from ..morphemes import MorphDb
from ..preferences import get_preference as cfg
from ..util import mw

_STUDY_PLAN = '#study_plan_frequency'


def import_frequency_list(source, target):
    """Writes source as frequency.txt, the most common word first. Returns the number of words.
    A study plan is copied; of other lists only the words are kept, so that they match however they are read."""
    with io.open(source, encoding='utf-8-sig') as f:
        text = f.read()
    if text.startswith(_STUDY_PLAN):
        lines = text.splitlines()
        count = len(lines) - 1
    else:
        rows = [row for row in csv.reader(io.StringIO(text), delimiter='\t', quoting=csv.QUOTE_NONE)
                if row and row[0].strip() and not row[0].startswith('#')]
        list_format = detect_format(rows)
        if list_format != WORD_LIST:  # both start with a count; the word is next to it, or after the normal form
            column = 1 if list_format == COUNT_REPORT else 2
            rows = [row for row in rows if len(row) > column and row[0].isdigit()]
            rows.sort(key=lambda row: -int(row[0]))
            rows = [[row[column]] for row in rows]
        lines = list(dict.fromkeys(row[0].strip() for row in rows))
        count = len(lines)
    if not count:
        return 0
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with io.open(target, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    return count


def count_frequency_words(path):
    with io.open(path, encoding='utf-8-sig', errors='replace') as f:
        return sum(1 for line in f if line.strip() and not line.startswith('#'))


class ListsRow(QWidget):
    def __init__(self, get_morphemizer, parent=None):
        """get_morphemizer: how the words of a priority text are read"""
        super().__init__(parent)
        self.getMorphemizer = get_morphemizer
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 2, 0, 6)
        grid.setColumnStretch(1, 1)

        self.status, self.removeButtons = {}, {}
        for row, (kind, name, add) in enumerate((('frequency', 'Frequency list', self.addFrequencyList),
                                                 ('priority', 'Priority words', self.addPriorityWords))):
            grid.addWidget(QLabel(name), row, 0)
            self.status[kind] = QLabel()
            grid.addWidget(self.status[kind], row, 1)
            load = QPushButton('Import...')
            remove = self.removeButtons[kind] = QPushButton('Remove')
            for column, button in ((2, load), (3, remove)):
                button.setAutoDefault(False)
                grid.addWidget(button, row, column)
            load.clicked.connect(lambda _checked, add=add: self.chooseFile(add))
            remove.clicked.connect(lambda _checked, kind=kind: self.remove(kind))
        self.update_status()

    @staticmethod
    def path(kind):
        return cfg('path_frequency' if kind == 'frequency' else 'path_priority')

    def update_status(self):
        for kind, label in self.status.items():
            path = self.path(kind)
            exists = os.path.isfile(path)
            self.removeButtons[kind].setEnabled(exists)
            if not exists:
                label.setText('none')
                continue
            try:
                words = count_frequency_words(path) if kind == 'frequency' else len(MorphDb(path).db)
                label.setText('%s words' % format(words, ','))
            except Exception as error:  # a damaged pickle can raise almost anything
                label.setText('cannot be read: %s' % error)

    def chooseFile(self, add):
        path, _filter = QFileDialog.getOpenFileName(self, 'Import words', '', 'Text files (*.txt *.tsv *.csv)')
        if path:
            add(path)

    def _mayReplace(self, kind):
        path = self.path(kind)
        return not os.path.exists(path) or askUser('Replace the existing %s?' % os.path.basename(path),
                                                   parent=self.window())

    def addFrequencyList(self, source):
        if not self._mayReplace('frequency'):
            return
        try:
            count = import_frequency_list(source, self.path('frequency'))
        except (OSError, UnicodeError, csv.Error) as error:
            showWarning('The list could not be imported:\n%s' % error, parent=self.window())
            return
        self._done(count)

    def addPriorityWords(self, source):
        if not self._mayReplace('priority'):
            return
        mw.progress.start(label='Reading the words...', parent=self.window(), immediate=True)
        try:
            mw.app.processEvents()
            db = MorphDb()
            db.importFile(source, self.getMorphemizer(), maturity=0)
            if db.db:
                db.save(self.path('priority'))
        except (OSError, UnicodeError) as error:
            showWarning('The words could not be imported:\n%s' % error, parent=self.window())
            return
        finally:
            mw.progress.finish()
        self._done(len(db.db))

    def _done(self, count):
        if not count:
            showWarning('No words were found in this file.', parent=self.window())
            return
        self.update_status()
        tooltip('Imported %s words. Run Recalc to reorder your cards.' % format(count, ','), parent=self.window())

    def remove(self, kind):
        path = self.path(kind)
        if os.path.isfile(path) and askUser('Delete %s?' % path, parent=self.window()):
            os.remove(path)
            self.update_status()
