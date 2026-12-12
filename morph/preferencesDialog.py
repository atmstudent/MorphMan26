from aqt.qt import *

from aqt.utils import tooltip

from .util import mw, mkBtn, applyMenuShortcuts
from .preferences import get_preference, get_default_preference, save_preferences
from .morphemizer import getAllMorphemizers
from .UI import MorphemizerComboBox
from .UI.settingRows import SettingRow, description_label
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

        self.setWindowTitle('MorphMan Preferences')
        self.vbox = QVBoxLayout(self)
        self.tabWidget = QTabWidget()
        self.vbox.addWidget(self.tabWidget)

        self.settingRows = {}
        self.createNoteFilterTab()
        for tab in settings_spec.TABS:
            self.createSettingsTab(tab)
        self.createButtons()

        self.setLayout(self.vbox)

    def createNoteFilterTab(self):
        self.frame1 = QWidget()
        self.tabWidget.addTab(self.frame1, "Note Filter")
        vbox = QVBoxLayout()
        self.frame1.setLayout(vbox)
        vbox.setContentsMargins(0, 20, 0, 0)

        self.tableModel = QStandardItemModel(0, 6)
        self.tableView = QTableView()
        self.tableView.setModel(self.tableModel)
        self.tableView.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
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

        label = QLabel(
            "Any card that has the given `Note type` and all of the given `Tags` will have its `Fields` analyzed with the specified `Morphemizer`. " +
            "A morphemizer specifies how words are extraced from a sentence. `Fields` and `Tags` are both comma-separated lists (e.x: \"tag1, tag2, tag3\"). " +
            "If `Tags` is empty, there are no tag restrictions. " +
            "If `Modify` is deactivated, the note will only be analyzed.\n\nIf a note is matched multple times, only the first filter in this list will be used.")
        label.setWordWrap(True)
        vbox.addWidget(label)
        vbox.addSpacing(20)
        vbox.addWidget(self.tableView)

        hbox = QHBoxLayout()
        vbox.addLayout(hbox)

        self.clone = mkBtn("Clone", self.onClone, hbox)
        self.delete = mkBtn("Delete", self.onDelete, hbox)
        self.up = mkBtn("Up", self.onUp, hbox)
        self.down = mkBtn("Down", self.onDown, hbox)

    def createSettingsTab(self, tab):
        content = QWidget()
        vbox = QVBoxLayout(content)
        vbox.addWidget(description_label(settings_spec.TAB_INTROS[tab]))

        rows = []
        groups = {}
        for setting in settings_spec.SETTINGS:
            if setting.tab != tab:
                continue
            if setting.group not in groups:
                group = QGroupBox(setting.group)
                groups[setting.group] = QVBoxLayout(group)
                vbox.addWidget(group)
            row = SettingRow(setting)
            row.load(get_preference(setting.key))
            groups[setting.group].addWidget(row)
            rows.append(row)
            self.settingRows[setting.key] = row

        restore = QPushButton("Restore defaults on this tab")
        restore.setAutoDefault(False)
        restore.clicked.connect(lambda _checked: self.restoreDefaults(rows))
        vbox.addWidget(restore, 0, Qt.AlignmentFlag.AlignLeft)
        vbox.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        self.tabWidget.addTab(scroll, tab)

    def restoreDefaults(self, rows):
        for row in rows:
            row.restore(get_default_preference(row.setting.key))

    def createButtons(self):
        hbox = QHBoxLayout()
        self.vbox.addLayout(hbox)
        buttonCancel = QPushButton("&Cancel")
        hbox.addWidget(buttonCancel, 1, Qt.AlignmentFlag.AlignRight)
        buttonCancel.setMaximumWidth(150)
        buttonCancel.clicked.connect(self.onCancel)

        buttonOkay = QPushButton("&Apply")
        hbox.addWidget(buttonOkay)
        buttonOkay.setMaximumWidth(150)
        buttonOkay.clicked.connect(self.onOkay)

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
        self.close()

    def onOkay(self):
        save_preferences(self.readConfigFromGui())
        applyMenuShortcuts()
        self.close()
        tooltip('Please recalculate your database to avoid unexpected behaviour.')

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


def main():
    mw.mm = PreferencesDialog(mw)
    mw.mm.show()
