from aqt.qt import QApplication, QTableWidget, QKeySequence

class CustomTableWidget(QTableWidget):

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
