# -*- coding: utf-8 -*-
"""Widgets for the options in settings_spec: a control with its explanation always visible below it."""
from aqt.qt import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QKeySequence, QKeySequenceEdit, QLabel,
                    QLineEdit, QPalette, QSizePolicy, QSpinBox, Qt, QVBoxLayout, QWidget)

_UNITS = [('seconds', 1), ('minutes', 60), ('hours', 3600), ('days', 86400)]
_BIG = 100000000


def description_label(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
    return label


class SettingRow(QWidget):
    """One option. value() returns the loaded value unchanged unless the user edited the control."""

    def __init__(self, setting, parent=None):
        super().__init__(parent)
        self.setting = setting
        self._loaded = None
        self._loaded_state = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 6)
        layout.setSpacing(1)
        description = description_label(setting.description)

        if setting.kind == 'bool':
            self.control = QCheckBox(setting.label)
            layout.addWidget(self.control)
            description.setIndent(24)
        else:
            row = QHBoxLayout()
            row.addWidget(QLabel(setting.label))
            row.addStretch()
            self._add_controls(row)
            layout.addLayout(row)
        layout.addWidget(description)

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
        else:
            self.control.setText(value or '')

    def load(self, value):
        self._show(value)
        self._loaded = value
        self._loaded_state = self._state()

    def restore(self, default):
        """Show the default; nothing is saved until the dialog is applied"""
        self._show(default)
        if self._state() != self._loaded_state:
            self._loaded = None
            self._loaded_state = None
        if self._loaded_state is None:
            self._loaded = default
            self._loaded_state = self._state()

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
