from aqt.qt import *

from aqt.operations import CollectionOp
from aqt.utils import askUser, disable_help_button, restoreGeom, saveGeom, tooltip

from .util import mw, mkBtn, applyMenuShortcuts
from .preferences import get_preference, get_default_preference, save_preferences
from .morphemizer import getAllMorphemizers
from .UI import MorphemizerComboBox
from .UI.settingRows import SettingRow, revert_button
from .UI.help import make_section
from .UI.dictionaryRow import DictionaryRow
from .UI.listsRow import ListsRow
from . import settings_spec

# only for jedi-auto-completion
import aqt.main

assert isinstance(mw, aqt.main.AnkiQt)


class PreferencesDialog(QDialog):
    def __init__(self, parent=None):
        super(PreferencesDialog, self).__init__(parent)
        
        self.setModal(True)
        self.rowGui = []
        self.resize(950, 700)
        restoreGeom(self, 'morphmanPreferences')
        disable_help_button(self)

        self.setWindowTitle('MorphMan Preferences')
        self.vbox = QVBoxLayout(self)
        self.tabWidget = QTabWidget()
        self.vbox.addWidget(self.tabWidget)

        self.settingRows = {}
        self.createNoteFilterTab()
        for tab in settings_spec.TABS:
            self.createSettingsTab(tab)
        self.setupDependencies()
        for control in self.tagControls():
            control.textChanged.connect(lambda _text: self.updateHierarchyCheckBox())
        self.updateHierarchyCheckBox()
        self.createButtons()

        self.setLayout(self.vbox)

    def createNoteFilterTab(self):
        content = QWidget()
        page = QVBoxLayout(content)
        group = QGroupBox('Filters')
        vbox = QVBoxLayout(group)
        page.addWidget(group)

        self.tableModel = QStandardItemModel(0, 6)
        self.tableView = QTableView()
        self.tableView.setModel(self.tableModel)
        self.tableView.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        # the names in the two drop-downs are long
        for column in (0, 3):
            self.tableView.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.tableView.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tableView.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tableModel.setHeaderData(0, Qt.Orientation.Horizontal, "Note type")
        self.tableModel.setHeaderData(1, Qt.Orientation.Horizontal, "Tags")
        self.tableModel.setHeaderData(2, Qt.Orientation.Horizontal, "Fields")
        self.tableModel.setHeaderData(3, Qt.Orientation.Horizontal, "Morphemizer")
        self.tableModel.setHeaderData(4, Qt.Orientation.Horizontal, "Read?")
        self.tableModel.setHeaderData(5, Qt.Orientation.Horizontal, "Modify?")

        rowData = get_preference('Filter')
        self.tableModel.setRowCount(len(rowData))
        self.rowGui = []
        for i, row in enumerate(rowData):
            self.setTableRow(i, row)

        vbox.addWidget(self.tableView)
        make_section(group, settings_spec.FILTER_HELP)

        hbox = QHBoxLayout()
        vbox.addLayout(hbox)

        self.clone = mkBtn("Clone", self.onClone, hbox)
        self.delete = mkBtn("Delete", self.onDelete, hbox)
        self.up = mkBtn("Up", self.onUp, hbox)
        self.down = mkBtn("Down", self.onDown, hbox)
        self.addScrollingTab(content, 'Note Filter')

    def addScrollingTab(self, content, title):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        self.tabWidget.addTab(scroll, title)

    def createSettingsTab(self, tab):
        content = QWidget()
        vbox = QVBoxLayout(content)

        rows = []
        groups = {}
        for setting in settings_spec.SETTINGS:
            if setting.tab != tab:
                continue
            if setting.group not in groups:
                group = QGroupBox(setting.group)
                groups[setting.group] = QVBoxLayout(group)
                vbox.addWidget(group)
            row_class = DictionaryRow if setting.kind == 'dictionaries' else SettingRow
            row = row_class(setting, get_default_preference(setting.key))
            row.load(get_preference(setting.key))
            groups[setting.group].addWidget(row)
            rows.append(row)
            self.settingRows[setting.key] = row

        intro = (None, settings_spec.TAB_INTROS[tab])
        extra = {}
        if tab == settings_spec.TAGS:  # below the names which it rewrites
            groups['Tags'].addWidget(self.createHierarchyOption())
            extra['Tags'] = [(self.hierarchyCheckBox.text(),
                              'Writes the names above as mm::comprehension instead of mm_comprehension. When you save '
                              'a new name, you are asked whether to rename the tags already on your notes.')]
        if tab == settings_spec.ORDER:
            name = 'Frequency and priority words'
            self.listsRow = ListsRow(lambda: self.rowGui[0]['morphemizerComboBox'].getCurrent())
            groups[name].insertWidget(0, self.listsRow)
            extra[name] = [
                ('Frequency list', 'Words in the order you want to learn them, saved as frequency.txt. Import a text '
                                   'with one word per line, most common first, a word count report or a study plan. '
                                   'The Readability Analyzer can also write it, with "Set Frequency List".'),
                ('Priority words', 'Words which get the Priority word bonus, saved as priority.db. Import any text: '
                                   'every word in it counts.'),
                ('Import and Remove', 'These act at once, also if you press Cancel. Run Recalc afterwards.')]
        for name, group_layout in groups.items():
            make_section(group_layout.parentWidget(),
                         [intro] + [(s.label, s.description) for s in settings_spec.SETTINGS
                                    if s.tab == tab and s.group == name] + extra.get(name, []))

        restore = QPushButton("Restore defaults on this tab")
        restore.setAutoDefault(False)
        restore.clicked.connect(lambda _checked: self.restoreDefaults(rows))
        vbox.addWidget(restore, 0, Qt.AlignmentFlag.AlignLeft)
        vbox.addStretch()

        self.addScrollingTab(content, tab)

    def createHierarchyOption(self):
        """A shortcut which edits the tag names between mm_name and mm::name"""
        widget = QWidget()
        vbox = QVBoxLayout(widget)
        vbox.setContentsMargins(0, 2, 0, 2)
        self.hierarchyCheckBox = QCheckBox('Group the tags under "mm" in the card browser')
        self.hierarchyRevert = revert_button(lambda: self.setTagHierarchy(False))
        row = QHBoxLayout()
        row.addWidget(self.hierarchyCheckBox)
        row.addStretch()
        row.addWidget(self.hierarchyRevert)
        vbox.addLayout(row)
        self.hierarchyCheckBox.clicked.connect(self.setTagHierarchy)
        return widget

    def tagControls(self):
        return [self.settingRows[key].control for key in settings_spec.TAG_KEYS]

    def updateHierarchyCheckBox(self):
        names = [control.text() for control in self.tagControls()]
        grouped = any(n.startswith('mm::') for n in names) and not any(n.startswith('mm_') for n in names)
        self.hierarchyCheckBox.setChecked(grouped)
        self.hierarchyRevert.setVisible(grouped)
        for key in settings_spec.TAG_KEYS:
            default = get_default_preference(key)
            if grouped and default.startswith('mm_'):
                default = 'mm::' + default[len('mm_'):]
            self.settingRows[key].set_default(default)

    def setTagHierarchy(self, enabled):
        old, new = ('mm_', 'mm::') if enabled else ('mm::', 'mm_')
        for control in self.tagControls():
            if control.text().startswith(old):
                control.setText(new + control.text()[len(old):])
        self.updateHierarchyCheckBox()

    def setupDependencies(self):
        """Grey out the options which have no effect while another option is off"""
        for key, dependents in settings_spec.DEPENDENTS.items():
            master = self.settingRows[key].control

            def update(enabled, dependents=dependents):
                for dependent in dependents:
                    self.settingRows[dependent].setEnabled(enabled)

            master.toggled.connect(update)
            update(master.isChecked())

    def restoreDefaults(self, rows):
        if any(row.setting.key in settings_spec.TAG_KEYS for row in rows):
            self.setTagHierarchy(False)
        for row in rows:
            row.restore()

    def createButtons(self):
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.onOkay)
        buttons.rejected.connect(self.onCancel)
        self.vbox.addWidget(buttons)

    def done(self, result):
        for row in self.settingRows.values():
            if isinstance(row, DictionaryRow):
                row.discardUnused(saved=result == QDialog.DialogCode.Accepted)
        saveGeom(self, 'morphmanPreferences')
        super().done(result)

    # see preferences.jcfg_default()['Filter'] for type of data
    def setTableRow(self, rowIndex, data):
        assert rowIndex >= 0, "Negative row numbers? Really?"
        assert len(
            self.rowGui) >= rowIndex, "Row can't be appended because it would leave an empty row"

        rowGui = {}

        modelComboBox = QComboBox()
        active = 0
        modelComboBox.addItem("All note types")
        for i, model in enumerate(m.name for m in mw.col.models.all_names_and_ids()):
            if model == data['Type']:
                active = i + 1
            modelComboBox.addItem(model)
        modelComboBox.setCurrentIndex(active)

        morphemizerComboBox = MorphemizerComboBox()
        morphemizerComboBox.setMorphemizers(getAllMorphemizers())
        morphemizerComboBox.setCurrentByName(data['Morphemizer'])

        readItem = QStandardItem()
        readItem.setCheckable(True)
        readItem.setCheckState(Qt.CheckState.Checked if data.get('Read', True) else Qt.CheckState.Unchecked)

        modifyItem = QStandardItem()
        modifyItem.setCheckable(True)
        modifyItem.setCheckState(Qt.CheckState.Checked if data.get('Modify', True) else Qt.CheckState.Unchecked)

        rowGui['modelComboBox'] = modelComboBox
        rowGui['tagsEntry'] = QLineEdit(', '.join(data['Tags']))
        rowGui['fieldsEntry'] = QLineEdit(', '.join(data['Fields']))
        rowGui['morphemizerComboBox'] = morphemizerComboBox
        rowGui['readCheckBox'] = readItem
        rowGui['modifyCheckBox'] = modifyItem

        def setColumn(col, widget):
            self.tableView.setIndexWidget(self.tableModel.index(rowIndex, col), widget)

        setColumn(0, rowGui['modelComboBox'])
        setColumn(1, rowGui['tagsEntry'])
        setColumn(2, rowGui['fieldsEntry'])
        setColumn(3, rowGui['morphemizerComboBox'])
        self.tableModel.setItem(rowIndex, 4, readItem)
        self.tableModel.setItem(rowIndex, 5, modifyItem)

        if len(self.rowGui) == rowIndex:
            self.rowGui.append(rowGui)
        else:
            self.rowGui[rowIndex] = rowGui

    def rowIndexToFilter(self, rowIdx):
        return self.rowGuiToFilter(self.rowGui[rowIdx])

    @staticmethod
    def rowGuiToFilter(row_gui):
        filter = {}

        if row_gui['modelComboBox'].currentIndex() == 0:
            filter['Type'] = None  # no filter "All note types"
        else:
            filter['Type'] = row_gui['modelComboBox'].currentText()

        filter['Tags'] = [x.strip() for x in row_gui['tagsEntry'].text().split(',') if x.strip()]
        filter['Fields'] = [x.strip() for x in row_gui['fieldsEntry'].text().split(',') if x.strip()]

        filter['Morphemizer'] = row_gui['morphemizerComboBox'].getCurrent().getName()
        filter['Read'] = row_gui['readCheckBox'].checkState() != Qt.CheckState.Unchecked
        filter['Modify'] = row_gui['modifyCheckBox'].checkState() != Qt.CheckState.Unchecked

        return filter

    def readConfigFromGui(self):
        cfg = {key: row.value() for key, row in self.settingRows.items()}
        cfg['Filter'] = [self.rowGuiToFilter(rowGui) for rowGui in self.rowGui]
        return cfg

    def onCancel(self):
        self.reject()

    def onOkay(self):
        values = self.readConfigFromGui()
        renames = self.tagRenames(values)
        save_preferences(values)
        applyMenuShortcuts()
        self.accept()
        tooltip('Please recalculate your database to avoid unexpected behaviour.')
        if renames and askUser(
                'You changed tag names. Also rename the tags on your notes?\n\n%s\n\nIf you answer no, the old tags '
                'stay on your notes and MorphMan ignores them, including "already known".'
                % '\n'.join('%s  \u2192  %s' % rename for rename in renames), parent=mw):
            renameTags(renames)

    @staticmethod
    def tagRenames(values):
        """(old, new) for the changed tag names whose old tag exists in the collection"""
        existing = {tag.lower() for tag in mw.col.tags.all()}
        renames = {}
        for key in settings_spec.TAG_KEYS:
            old, new = get_preference(key), values[key].strip()
            prefix = old.lower() + '::'
            if new and old != new and any(t == old.lower() or t.startswith(prefix) for t in existing):
                renames[old] = new
        return list(renames.items())

    def getCurrentRow(self):
        indexes = self.tableView.selectedIndexes()
        return 0 if len(indexes) == 0 else indexes[0].row()

    def appendRowData(self, data):
        self.tableModel.setRowCount(len(self.rowGui) + 1)
        self.setTableRow(len(self.rowGui), data)

    def onClone(self):
        row = self.getCurrentRow()
        data = self.rowIndexToFilter(row)
        self.appendRowData(data)

    def onDelete(self):
        # do not allow to delete the last row
        if len(self.rowGui) == 1:
            return
        row_to_delete = self.getCurrentRow()
        self.tableModel.removeRow(row_to_delete)
        self.rowGui.pop(row_to_delete)

    def moveRowUp(self, row):
        # type: (int) -> None
        if not 0 < row < len(self.rowGui):  #
            return

        data1 = self.rowIndexToFilter(row - 1)
        data2 = self.rowIndexToFilter(row - 0)
        self.setTableRow(row - 1, data2)
        self.setTableRow(row - 0, data1)

    def onUp(self):
        row = self.getCurrentRow()
        self.moveRowUp(row)
        self.tableView.selectRow(row - 1)

    def onDown(self):
        # moving a row down means moving the next row up
        row = self.getCurrentRow()
        self.moveRowUp(row + 1)
        self.tableView.selectRow(row + 1)


def renameTags(renames):
    """Rename tags on all notes, as one undo step"""
    def op(col):
        undo_entry = col.add_custom_undo_entry('Rename MorphMan tags')
        for old, new in renames:
            col.tags.rename(old, new)
        return col.merge_undo_entries(undo_entry)

    CollectionOp(parent=mw, op=op).success(lambda _changes: tooltip('Tags renamed.')).run_in_background()


def main():
    mw.mm = PreferencesDialog(mw)
    mw.mm.show()
