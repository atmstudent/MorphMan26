# -*- coding: utf-8 -*-
"""The list of imported dictionaries in the Preferences window. Behaves like a settingRows.SettingRow."""
import os

from aqt.qt import (QAbstractItemView, QFileDialog, QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout,
                    QWidget)
from aqt.utils import showWarning

from .settingRows import description_label
from ..dictionaries import import_dictionary, dictionary_folder, DictionaryError, NAMES, OWN, WORDS
from ..util import mw

_KINDS = {WORDS: 'words and expressions', NAMES: 'names', OWN: 'your word list'}


class DictionaryRow(QWidget):
    def __init__(self, setting, default, parent=None):
        super().__init__(parent)
        self.setting = setting
        self._dictionaries = []
        self._added, self._removed = set(), set()  # files to delete, depending on whether the dialog is saved

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 6)
        layout.addWidget(QLabel(setting.label))
        layout.addWidget(description_label(setting.description))

        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(110)
        layout.addWidget(self.list)

        buttons = QHBoxLayout()
        self.addButton = QPushButton('Add dictionary...')
        self.removeButton = QPushButton('Remove')
        for button in (self.addButton, self.removeButton):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)

        self.addButton.clicked.connect(lambda _checked: self.chooseFile())
        self.removeButton.clicked.connect(lambda _checked: self.removeSelected())
        self.list.itemSelectionChanged.connect(self._updateButtons)

    def load(self, value):
        self._dictionaries = [dict(d) for d in value or []]
        self._show()

    def value(self):
        return [dict(d) for d in self._dictionaries]

    def restore(self):
        """"Restore defaults" leaves the dictionaries: they are the user's files, not an option"""

    def _show(self):
        self.list.clear()
        folder = dictionary_folder()
        for d in self._dictionaries:
            text = '%s  (%s, %s entries)' % (d['title'], _KINDS.get(d['kind'], d['kind']), format(d['entries'], ','))
            if not os.path.isfile(os.path.join(folder, d['file'])):
                text += '  -  file missing, add it again'
            self.list.addItem(text)
        self._updateButtons()

    def _updateButtons(self):
        self.removeButton.setEnabled(bool(self.list.selectedItems()))

    def chooseFile(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, 'Add dictionary', '', 'Yomitan dictionary or word list (*.zip *.txt)')
        if path:
            self.addFile(path)

    def addFile(self, path):
        mw.progress.start(label='Reading the dictionary...', parent=self.window(), immediate=True)
        try:
            mw.app.processEvents()
            dictionary = import_dictionary(path, dictionary_folder())
        except (DictionaryError, OSError) as error:
            showWarning(str(error), parent=self.window())
            return
        finally:
            mw.progress.finish()
        # adding a dictionary again replaces it
        for old in [d for d in self._dictionaries if d['title'] == dictionary['title']]:
            self._drop(old)
        self._dictionaries.append(dictionary)
        self._added.add(dictionary['file'])
        self._show()

    def _drop(self, dictionary):
        self._dictionaries.remove(dictionary)
        self._removed.add(dictionary['file'])

    def removeSelected(self):
        row = self.list.currentRow()
        if 0 <= row < len(self._dictionaries):
            self._drop(self._dictionaries[row])
            self._show()

    def discardUnused(self, saved):
        """Delete the copies which are no longer needed when the dialog closes"""
        kept = {d['file'] for d in self._dictionaries}
        unused = (self._added | self._removed) - kept if saved else self._added
        for name in unused:
            path = os.path.join(dictionary_folder(), name)
            if os.path.isfile(path):
                os.remove(path)
        self._added, self._removed = set(), set()
