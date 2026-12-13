from aqt import colors
from aqt.qt import QAbstractItemView, QApplication, QFrame, QHeaderView, QKeySequence, Qt, QTableView, QTableWidget
from aqt.theme import theme_manager

class CustomTableWidget(QTableWidget):
    """A table whose first column stays in place while scrolling sideways. As in Qt's "frozen column" example, a
    second view of the same data, showing only that column, lies on top of the table."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.verticalHeader().hide()
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        # long file names mostly differ at the end (episode numbers), so shorten them in the middle
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setWordWrap(False)
        # Anki keeps room for the sort arrow on the right of a heading only, which pushes its text off centre
        self.setStyleSheet('QHeaderView::section { padding-left: 10px; padding-right: 10px; } '
                           'QHeaderView::up-arrow, QHeaderView::down-arrow { width: 10px; height: 10px; '
                           'margin-left: -10px; }')

        frozen = self.frozen = QTableView(self)
        frozen.setModel(self.model())
        frozen.setSelectionModel(self.selectionModel())
        frozen.setFocusProxy(self)
        frozen.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        frozen.setWordWrap(False)
        frozen.setFrameShape(QFrame.Shape.NoFrame)
        frozen.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        frozen.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        frozen.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        frozen.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        frozen.verticalHeader().hide()
        frozen.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        frozen.horizontalHeader().setSectionsClickable(True)
        frozen.horizontalHeader().sectionClicked.connect(self._sortByFirstColumn)

        # a line which sets the column in place apart from the ones scrolling under it
        self.frozenBorder = QFrame(self)
        self.frozenBorder.setStyleSheet('background: %s;' % theme_manager.var(colors.BORDER_STRONG))
        self.frozenBorder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.verticalScrollBar().valueChanged.connect(frozen.verticalScrollBar().setValue)
        frozen.verticalScrollBar().valueChanged.connect(self.verticalScrollBar().setValue)
        self.horizontalHeader().sectionResized.connect(lambda *_args: self._updateFrozen())
        self.horizontalHeader().geometriesChanged.connect(self._updateFrozen)
        self.horizontalHeader().sortIndicatorChanged.connect(self._showSortIndicator)
        self.verticalHeader().sectionResized.connect(
            lambda row, _old, new: frozen.setRowHeight(row, new))
        for signal in (self.model().columnsInserted, self.model().modelReset):
            signal.connect(lambda *_args: self._updateFrozen())
        self.model().rowsInserted.connect(lambda *_args: self._updateFrozen())
        self._updateFrozen()

    def _sortByFirstColumn(self, _column):
        header = self.horizontalHeader()
        ascending = (header.sortIndicatorSection() == 0
                     and header.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder)
        header.setSortIndicator(0, Qt.SortOrder.DescendingOrder if ascending else Qt.SortOrder.AscendingOrder)

    def _showSortIndicator(self, column, order):
        header = self.frozen.horizontalHeader()
        header.setSortIndicatorShown(column == 0)
        header.setSortIndicator(column, order)

    def _updateFrozen(self):
        columns = self.model().columnCount()
        self.frozen.setVisible(columns > 0)
        self.frozenBorder.setVisible(columns > 0)
        if not columns:
            return
        for column in range(1, columns):
            self.frozen.setColumnHidden(column, True)
        self.frozen.setColumnWidth(0, self.columnWidth(0))
        for row in range(self.model().rowCount()):
            self.frozen.setRowHeight(row, self.rowHeight(row))
        self.frozen.horizontalHeader().setFixedHeight(self.horizontalHeader().height())
        height = self.viewport().height() + self.horizontalHeader().height()
        self.frozen.setGeometry(self.frameWidth(), self.frameWidth(), self.columnWidth(0), height)
        self.frozenBorder.setGeometry(self.frameWidth() + self.columnWidth(0) - 1, self.frameWidth(), 2, height)
        self.frozenBorder.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._updateFrozen()

    def updateGeometries(self):
        super().updateGeometries()
        if hasattr(self, 'frozen'):
            self._updateFrozen()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            text = ''
            sel_range = self.selectionModel().selection().first()

            columns = [x for x in range(sel_range.left(), sel_range.right()+1) if not self.isColumnHidden(x)]
            for y in range(sel_range.top(), sel_range.bottom()+1):
                text += '\t'.join(str(self.item(y,x).text()) for x in columns) + '\n'

            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            event.accept()
            return
        super(CustomTableWidget, self).keyPressEvent(event)
