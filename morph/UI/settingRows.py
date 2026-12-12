# -*- coding: utf-8 -*-
"""Widgets for the options in settings_spec: a control with its explanation always visible below it."""
import math

from aqt.qt import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QKeySequence, QKeySequenceEdit, QLabel,
                    QLineEdit, QPalette, QSizePolicy, QSpinBox, Qt, QToolButton, QVBoxLayout, QWidget)

_UNITS = [('seconds', 1), ('minutes', 60), ('hours', 3600), ('days', 86400)]
_BIG = 100000000


def intro_label(text):
    """The introduction at the top of a tab: normal text colour, slightly larger than the options"""
    label = QLabel(text)
    label.setWordWrap(True)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * 1.15)
    label.setFont(font)
    label.setContentsMargins(0, 12, 0, 12)
    return label


def revert_button(on_click):
    """Shown, like in Anki's deck options, while a value differs from its default"""
    button = QToolButton()
    button.setText('\u21ba')
    button.setToolTip('Restore the default')
    button.setAutoRaise(True)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    policy = button.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    button.setSizePolicy(policy)
    button.clicked.connect(lambda _checked: on_click())
    return button


def _find_in_layout(layout, widget):
    for i in range(layout.count()):
        item = layout.itemAt(i)
        if item.widget() is widget:
            return layout, i
        found = item.layout() and _find_in_layout(item.layout(), widget)
        if found:
            return found
    return None


class Revert:
    """Adds a revert button next to a control of an existing (Qt Designer) layout"""

    def __init__(self, control, default):
        self.default = default
        if isinstance(control, QCheckBox):
            self._get, self._set, signal = control.isChecked, control.setChecked, control.toggled
        elif isinstance(control, QComboBox):
            self._get, self._set, signal = control.currentIndex, control.setCurrentIndex, control.currentIndexChanged
        elif isinstance(control, QLineEdit):
            self._get, self._set, signal = control.text, control.setText, control.textChanged
        else:
            self._get, self._set, signal = control.value, control.setValue, control.valueChanged

        self.button = revert_button(self.restore)
        layout, index = _find_in_layout(control.parentWidget().layout(), control)
        if isinstance(layout, QHBoxLayout):
            layout.insertWidget(index + 1, self.button)
        else:
            layout.removeWidget(control)
            row = QHBoxLayout()
            row.addWidget(control)
            row.addStretch()
            row.addWidget(self.button)
            layout.insertLayout(index, row)

        signal.connect(lambda *_args: self.update())
        self.update()

    def restore(self):
        self._set(self.default)

    def update(self):
        self.button.setVisible(self._get() != self.default)


def description_label(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
    return label


class SettingRow(QWidget):
    """One option. value() returns the loaded value unchanged unless the user edited the control."""

    def __init__(self, setting, default, parent=None):
        super().__init__(parent)
        self.setting = setting
        self.default = default
        self._loaded = None
        self._loaded_state = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 6)
        layout.setSpacing(1)
        description = description_label(setting.description)

        self.revert = revert_button(self.restore)

        row = QHBoxLayout()
        if setting.kind == 'bool':
            self.control = QCheckBox(setting.label)
            row.addWidget(self.control)
            row.addStretch()
            description.setIndent(24)
        else:
            row.addWidget(QLabel(setting.label))
            row.addStretch()
            self._add_controls(row)
        row.addWidget(self.revert)
        layout.addLayout(row)
        layout.addWidget(description)
        self._connect_changes()

    def _connect_changes(self):
        kind = self.setting.kind
        if kind == 'bool':
            signals = [self.control.toggled]
        elif kind == 'key':
            signals = [self.control.keySequenceChanged]
        elif kind == 'choice':
            signals = [self.control.currentIndexChanged]
        elif kind in ('int', 'float'):
            signals = [self.control.valueChanged]
        elif kind == 'duration':
            signals = [self.control.valueChanged, self.unit.currentIndexChanged]
        else:
            signals = [self.control.textChanged]
        for signal in signals:
            signal.connect(lambda *_args: self._update_revert())

    def set_default(self, default):
        self.default = default
        self._update_revert()

    def is_default(self):
        value = self.value()
        if self.setting.kind in ('float', 'duration'):
            return math.isclose(value, self.default, rel_tol=1e-9)
        return value == self.default

    def _update_revert(self):
        self.revert.setVisible(not self.is_default())

    def _add_controls(self, row):
        kind = self.setting.kind
        if kind == 'int':
            self.control = QSpinBox()
            self.control.setRange(0, _BIG)
        elif kind == 'float':
            self.control = QDoubleSpinBox()
            self.control.setRange(0, _BIG)
        elif kind == 'duration':
            self.control = QDoubleSpinBox()
            self.control.setRange(0, _BIG)
            self.control.setDecimals(2)
            self.unit = QComboBox()
            for name, seconds in _UNITS:
                self.unit.addItem(name, seconds)
        elif kind == 'key':
            self.control = QKeySequenceEdit()
            self.control.setMaximumSequenceLength(1)
            self.control.setClearButtonEnabled(True)
        elif kind == 'choice':
            self.control = QComboBox()
            for value, text in self.setting.choices:
                self.control.addItem(text, value)
        else:
            self.control = QLineEdit()

        width = 160 if kind in ('int', 'float', 'duration') else 280
        self.control.setMinimumWidth(width)
        self.control.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        row.addWidget(self.control)
        if kind == 'duration':
            row.addWidget(self.unit)

    def _state(self):
        kind = self.setting.kind
        if kind == 'bool':
            return self.control.isChecked()
        if kind == 'duration':
            return self.control.value(), self.unit.currentData()
        if kind == 'key':
            return self.control.keySequence().toString()
        if kind in ('int', 'float'):
            return self.control.value()
        if kind == 'choice':
            return self.control.currentData()
        return self.control.text()

    def _show(self, value):
        kind = self.setting.kind
        if kind == 'bool':
            self.control.setChecked(bool(value))
        elif kind == 'int':
            self.control.setValue(int(value or 0))
        elif kind == 'float':
            self.control.setValue(float(value or 0))
        elif kind == 'duration':
            seconds = float(value or 0) * 86400
            # show in the largest unit which gives a whole number
            index = 0
            for i, (_name, size) in enumerate(_UNITS):
                if seconds >= size and abs(seconds / size - round(seconds / size)) < 1e-6:
                    index = i
            self.unit.setCurrentIndex(index)
            self.control.setValue(seconds / _UNITS[index][1])
        elif kind == 'key':
            self.control.setKeySequence(QKeySequence(value or ''))
        elif kind == 'list':
            self.control.setText(', '.join(value or []))
        elif kind == 'choice':
            self.control.setCurrentIndex(max(0, self.control.findData(value)))
        else:
            self.control.setText(value or '')

    def load(self, value):
        self._show(value)
        self._loaded = value
        self._loaded_state = self._state()
        self._update_revert()

    def restore(self):
        """Show the default; nothing is saved until the dialog is applied"""
        self.load(self.default)

    def value(self):
        state = self._state()
        if state == self._loaded_state:
            return self._loaded
        kind = self.setting.kind
        if kind == 'duration':
            return state[0] * state[1] / 86400
        if kind == 'list':
            return [x.strip() for x in state.split(',') if x.strip()]
        return state
