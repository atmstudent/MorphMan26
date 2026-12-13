# -*- coding: utf-8 -*-
"""Sections which look like those of Anki's deck options: a card with a large heading and a "?" button inside,
which opens the explanations of its options."""
from aqt import colors
from aqt.qt import (QDialog, QDialogButtonBox, QEvent, QFrame, QHBoxLayout, QLabel, QScrollArea, Qt, QTimer,
                    QToolButton, QVBoxLayout, QWidget)
from aqt.theme import theme_manager
from aqt.utils import disable_help_button


def _label(text, scale=1.0, bold=False):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * scale)
    font.setBold(bold)
    label.setFont(font)
    return label


def _line():
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet('background: %s;' % theme_manager.var(colors.BORDER))
    return line


class HelpDialog(QDialog):
    """All explanations of a section on one page. entries: [(name or None for an introduction, explanation)]"""

    def __init__(self, title, entries, parent=None):
        super().__init__(parent)
        self.entries = entries
        self.setWindowTitle(title)
        self.setModal(True)
        disable_help_button(self)

        layout = QVBoxLayout(self)
        content = QWidget()
        page = QVBoxLayout(content)
        page.setContentsMargins(8, 4, 8, 4)
        page.setSpacing(4)
        page.addWidget(_label(title, 1.6))
        page.addWidget(_line())
        self.labels = []
        for name, text in entries:
            page.addSpacing(10)
            if name:
                page.addWidget(_label(name, bold=True))
            self.labels.append(_label(text))
            self.labels[-1].setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            page.addWidget(self.labels[-1])
        page.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        layout.addWidget(scroll)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # tall enough to show everything without scrolling, if the screen allows it
        self._scroll, self._page = scroll, page
        self.resize(680, 400)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()
        QTimer.singleShot(0, self._fit)  # again, when the window has its final size and fonts

    def _fit(self):
        needed = self._page.heightForWidth(self._scroll.viewport().width())
        height = self.height() + needed - self._scroll.viewport().height()
        limit = int(self.screen().availableGeometry().height() * 0.9)
        self.resize(self.width(), max(260, min(height + 8, limit)))


class HelpButton(QToolButton):
    def __init__(self, title, entries):
        super().__init__()
        self.title = title
        self.entries = entries
        self.setText('?')
        self.setToolTip('What these options do')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(26, 26)
        self.setStyleSheet(
            'QToolButton {{ background: {0}; color: {2}; border: none; border-radius: 13px; font-weight: bold; '
            'font-size: 18px; padding: 0; margin: 0; }} QToolButton:hover {{ background: {1}; }}'.format(
                theme_manager.var(colors.FG_SUBTLE), theme_manager.var(colors.FG),
                theme_manager.var(colors.CANVAS_ELEVATED)))
        self.clicked.connect(lambda _checked: self.dialog().exec())

    def dialog(self):
        return HelpDialog(self.title, self.entries, self.window())


class _Card(QFrame):
    """The background of a section. Painted behind the group box, so that the style of its children is unchanged."""

    def __init__(self, group):
        super().__init__(group)
        self.setObjectName('mmCard')
        self.setStyleSheet('QFrame#mmCard {{ background: {0}; border: 1px solid {1}; border-radius: 10px; }}'.format(
            theme_manager.var(colors.CANVAS_ELEVATED), theme_manager.var(colors.BORDER)))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        group.installEventFilter(self)
        self.lower()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.setGeometry(obj.rect())
        return False


def make_section(group, entries):
    """Turn a group box with a vertical layout into a card with its title and "?" button inside"""
    title = group.title()
    group.setTitle('')
    group.setAccessibleName(title)
    group.setObjectName(group.objectName() or 'mmSection')
    # only the group box itself, not its children
    group.setStyleSheet('QGroupBox#%s { border: none; background: transparent; margin: 0; padding: 0; }'
                        % group.objectName())
    _Card(group)

    layout = group.layout()
    layout.setContentsMargins(18, 12, 18, 16)
    heading = QHBoxLayout()
    heading.addWidget(_label(title, 1.6), 1)
    heading.addWidget(HelpButton(title, entries), 0, Qt.AlignmentFlag.AlignTop)
    layout.insertLayout(0, heading)
    layout.insertWidget(1, _line())
    layout.insertSpacing(2, 4)
