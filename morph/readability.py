# -*- coding: utf-8 -*-
import array
import copy
import csv
import errno
import importlib
import io
import json
import gzip
import operator
import os
from pathlib import Path
import pickle as pickle
import re
import sqlite3
import time
from collections import namedtuple
from contextlib import contextmanager, redirect_stdout, redirect_stderr

from aqt.qt import *
from aqt import colors
from aqt.theme import theme_manager
from aqt.utils import askUser, disable_help_button, restoreGeom, saveGeom, showWarning

isSupportingWebSockets = False
try:
    from PyQt6 import QtWebSockets, QtNetwork
    isSupportingWebSockets = True
except:
    try:
        from PyQt5 import QtWebSockets, QtNetwork
        isSupportingWebSockets = True
    except:
        pass

from .morphemes import Morpheme, MorphDb, getMorphemes, altIncludesMorpheme
from .morphemizer import getAllMorphemizers
from .expressions import expression_parts
from .frequency_list import read_frequency_list, save_frequency_list, list_needs_converting, converted_path, \
    is_converted_list, WORD_LIST
from .preferences import get_preference as cfg, get_default_preference, update_preferences
from .util import mw
from anki.utils import strip_html

from . import customTableWidget
from . import readability_ui
from . import readability_settings_ui
from .UI.settingRows import Revert
from .UI.help import make_section

importlib.reload(customTableWidget)
importlib.reload(readability_ui)
importlib.reload(readability_settings_ui)

def kaner(to_translate, hiraganer = False):
    hiragana = "がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ" \
               "あいうえおかきくけこさしすせそたちつてと" \
               "なにぬねのはひふへほまみむめもやゆよらりるれろ" \
               "わをんぁぃぅぇぉゃゅょっゐゑ"
    katakana = "ガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポ" \
               "アイウエオカキクケコサシスセソタチツテト" \
               "ナニヌネノハヒフヘホマミムメモヤユヨラリルレロ" \
               "ワヲンァィゥェォャュョッヰヱ"
    if hiraganer:
        katakana = [ord(char) for char in katakana]
        translate_table = dict(zip(katakana, hiragana))
        return to_translate.translate(translate_table)
    else:
        hiragana = [ord(char) for char in hiragana]
        translate_table = dict(zip(hiragana, katakana))
        return to_translate.translate(translate_table)

def adjustReading(reading):
    return kaner(reading)

PROFILE_PARSING = False
if PROFILE_PARSING:
    import cProfile

def atoi(text):
    return int(text) if text.isdigit() else text


def natural_keys(text):
    """
    alist.sort(key=natural_keys) sorts in human order
    http://nedbatchelder.com/blog/200712/human_sorting.html
    (See Toothy's implementation in the comments)
    """
    return [atoi(c) for c in re.split(r'(\d+)', text.casefold())]

class NaturalKeysTableWidgetItem(QTableWidgetItem):
    def __lt__(self, other):
        lvalue = self.text()
        rvalue = other.text()
        return natural_keys(lvalue) < natural_keys(rvalue)

class Source:
    def __init__(self, name, morphs, line_morphs, unknown_db):
        self.name = name
        self.morphs = morphs
        self.line_morphs = line_morphs
        self.unknown_db = unknown_db

        # Get filled when generating a study plan
        self.missing_morphs = None 
        self.seen_i = 0
        self.known_i = 0



def getPath(le, caption, open_directory=False):  # LineEdit -> GUI ()
    start_path = os.path.dirname(le.text())
    if start_path == '':
        start_path = cfg('path_dbs')

    try:
        if open_directory:
            path = QFileDialog.getExistingDirectory(caption=caption, directory=start_path,
                                                    options=QFileDialog.Option.ShowDirsOnly)
        else:
            path = QFileDialog.getOpenFileName(caption=caption, directory=start_path)[0]
    except:
        return

    if path:
        le.setText(path)


# Todo: Use a normal DB with file locations.
class CountingMorphDB:
    def __init__(self):
        self.db = {}

    def addMorph(self, m, count):
        gk = m.getGroupKey()
        if gk not in self.db:
            self.db[gk] = {}
        ms = self.db[gk]
        if m not in ms:
            ms[m] = [0, False]
        ms[m][0] += count

    def getTotalNormMorphs(self):
        return len(self.db)

    def getTotalVariationMorphs(self):
        return sum([len(ms) for ms in self.db.values()])

    def getFuzzyCount(self, m, exclude_db):
        gk = m.getGroupKey()
        if gk not in self.db:
            return 0
        count = 0
        ms = self.db[gk]
        for alt, c in ms.items():
            if exclude_db != None and c[1]:  # Skip marked morphs
                continue
            if exclude_db != None and exclude_db.matches(alt): # Skip excluded morphs
                continue
            if altIncludesMorpheme(alt, m):  # pylint: disable=W1114 #ToDo: verify if pylint is right
                count += c[0]
        return count

class LocationCorpus:
    def __init__(self, db, save_lines=False):
        self.version = 1.0
        self.db = db
        self.has_line_data = save_lines
        if self.has_line_data:
            self.line_data = []
            self.morph_data = None
        else:
            self.line_data = None
            self.morph_data = {}

    def add_line_morphs(self, morphs):
        if self.has_line_data:
            morph_id_array = array.array('l', [self.db.get_morph_id(m) for m in morphs])
            self.line_data.append(morph_id_array)
        else:
            for m in morphs:
                self.add_morph(m, 1)

    def add_morph(self, m, count):
        if self.has_line_data:
            assert False, "Expecting line data instead of single morphs"
        else:
            mid = self.db.get_morph_id(m)
            self.morph_data[mid] = self.morph_data.get(mid, 0) + count

    # Generator that iterates through morphs in a single line.
    def line_morph_count_iter(self, line):
        for mid in line:
            yield (self.db.get_morph_from_id(mid), 1)

    # Generator that iterates through all morphs.
    def morph_count_iter(self):
        if self.has_line_data:
            assert False, "not expected call"
            for line in self.line_data:
                for m, count in self.line_morph_count_iter(line):
                    yield (m, count)
        else:
            for mid, count in self.morph_data.items():
                yield (self.db.get_morph_from_id(mid), count)

    # Generator that iterates through all lines, returning a morph iterator.
    def line_iter(self):
        if self.has_line_data:
            for line in self.line_data:
                yield self.line_morph_count_iter(line)
        else:
            yield self.morph_count_iter()

class CorpusDBUnpickler(pickle.Unpickler):

    def find_class(self, cmodule, cname):
        # Override default class lookup for this module to allow loading databases generated with older
        # versions of the MorphMan add-on.
        curr_module_name = __name__.split('.')[0] + '.'
        cmodule = cmodule.replace('MorphMan.', curr_module_name)
        cmodule = cmodule.replace('900801631.', curr_module_name)
        return pickle.Unpickler.find_class(self, cmodule, cname)

class LocationCorpusDB:
    def __init__(self):
        self.version = 1.0
        self.ordered_locs = []
        self.morph_to_id = {}
        self.id_to_morph = {}
        self.next_morph_id = 0

    def get_or_create_corpus(self, loc_name, save_lines):
        for loc, loc_corpus in self.ordered_locs:
            if loc == loc_name:
                return loc_corpus

        loc_corpus = LocationCorpus(self, save_lines)
        self.ordered_locs.append((loc_name, loc_corpus))
        return loc_corpus

    def get_morph_id(self, m):
        mid = self.morph_to_id.get(m, -1)
        if mid < 0:
            mid = self.next_morph_id
            self.next_morph_id += 1
            self.morph_to_id[m] = mid
            self.id_to_morph[mid] = m
        return mid

    def get_morph_from_id(self, mid):
        return self.id_to_morph[mid]

    def save(self, path):
        par = os.path.split(path)[0]
        if not os.path.exists(par):
            os.makedirs(par)
        f = gzip.open(path, 'wb')
        data = {'db': self,
                'meta': {}
                }
        pickle.dump(data, f, -1)
        f.close()

    def load(self, path, save_lines=False):
        with gzip.open(path) as f:
            data = CorpusDBUnpickler(f).load()
            other_db = data['db']

            for loc, loc_corpus in other_db.ordered_locs:
                new_loc = (loc[0], os.path.basename(path))
                new_corpus = self.get_or_create_corpus(new_loc, save_lines and loc_corpus.has_line_data)

                if loc_corpus.has_line_data:
                    for line in loc_corpus.line_data:
                        new_corpus.add_line_morphs([other_db.get_morph_from_id(mid) for mid in line])
                else:
                    for mid, count in loc_corpus.morph_data.items():
                        new_corpus.add_morph(other_db.get_morph_from_id(mid), count)

            del other_db

class TableInteger(QTableWidgetItem):
    def __init__(self, value):
        super(TableInteger, self).__init__(str(int(value)))
        self.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other):
        lvalue = self.text()
        rvalue = other.text()
        return natural_keys(lvalue) < natural_keys(rvalue)

class TableFloat(QTableWidgetItem):
    def __init__(self, value):
        super(TableFloat, self).__init__('%0.03f' % value)
        self.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other):
        lvalue = self.text()
        rvalue = other.text()
        return natural_keys(lvalue) < natural_keys(rvalue)

class TablePercent(QTableWidgetItem):
    def __init__(self, value):
        super(TablePercent, self).__init__('%0.02f' % value)
        self.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other):
        lvalue = self.text()
        rvalue = other.text()
        return natural_keys(lvalue) < natural_keys(rvalue)

def migakuDictDbPath():
    if importlib.util.find_spec('Migaku Dictionary'):
        try:
            migaku_dict = importlib.import_module('Migaku Dictionary')
            migaku_dict_path = os.path.dirname(migaku_dict.__file__)
            return os.path.join(migaku_dict_path, 'user_files', 'db', 'dictionaries.sqlite')
        except:
            return None
    return None

SourceStudyResult = namedtuple('SourceStudyResult', ['old_readability', 'new_readability', 'learned_m', 'total_freq', 'avg_freq', 'avg_rate'])
# master_count is that of the Master Frequency List; rank_count the one the word is ranked by, which may be estimated
SchedulingMorph = namedtuple('SchedulingMorph', ['score', 'master_count', 'rank_count', 'unknown_count', 'source_unknown_count', 'count', 'morph'])

# the explanations behind the "?" of each section, by the name of its group box
ANALYZER_HELP = {
    'inputGroupBox': [
        ('Input Directory', 'The folder with the texts or subtitles to analyze.'),
        ('Minimum Frequency', 'Words that appear at least this often in the Master Frequency List are added to the '
                              'study plan, until the Target is reached.'),
        ('Target', 'The readability the study plan aims for: the share of the words in a text that you know.'),
    ],
    'OutputsGroupBox': [
        ('Build Study Plan', 'Writes study_plan.txt: the words to learn to reach the Target in each input.'),
        ('Reset learned morphs after each input',
         "Normally the plan assumes you learn each input's words before the next one. Turn on to judge every input "
         'on its own: useful for analysis, not as a study plan.'),
        ('Set Frequency List', "Writes MorphMan's frequency.txt from the study plan and the Master Frequency List. It "
                               'takes effect at the next Recalc. You are asked before an existing one is replaced.'),
        ('Write Word Report', 'Writes instance_freq_report.txt and morph_freq_report.txt: how often each word '
                              'appears.'),
        ('Group By Directory', 'Group the Readability Report and Study Plan by folder instead of by file.'),
        ('Line Stats (slower)', 'Also calculate readability line by line.'),
    ],
    'generalSettingsGroupBox': [
        ('Morphemizer', 'How text is split into words. Choose the one for your language.'),
        ('Master Frequency List', 'Optional. A list of how common each word is: an instance_freq_report.txt file, a '
                                  'word count report or one word per line, most common first.'),
        ('Convert and load', 'A word count report or a list of words is converted each time you press Analyze. This '
                             'button converts it once, saves the result next to it as ..._morphman.txt and uses that '
                             'instead. It only appears for such lists.'),
        ('Known Morphs DB', "The .db file with the words you already know, normally MorphMan's known.db."),
        ('Output Directory', 'The folder where the results are written.'),
    ],
}
ADVANCED_HELP = {
    'studyPlanGroup': [
        ('Always add Minimum Frequency morphs',
         'Put every word with at least the Minimum Frequency into the study plan, even after the Target % is reached. '
         'Only applies when the Minimum Frequency is above 0.'),
        ('Always meet Target %',
         'If the words above the Minimum Frequency are not enough to reach the Target %, add rarer words too. Only '
         'applies when the Minimum Frequency is above 0.'),
        ('Optimal order to Master Readability',
         'Order the inputs so that readability of the Master Frequency List rises fastest, until it reaches this '
         'value. 0% keeps the normal order.'),
    ],
    'frequencyListGroup': [
        ('Add all missing morphemes',
         'After the words of the study plan, also add the other unknown words of your inputs to frequency.txt, most '
         'useful first, so you can study ahead. The Minimum Frequency still applies. Needs Build Study Plan and Set '
         'Frequency List.'),
    ],
    'wordReportGroup': [
        ('Save Missing Words Report', 'Writes missing_master_word_report.txt: words in the Master Frequency List that '
                                      'you do not know yet.'),
        ('Save a Word Report for each input', "Writes a word report for every input into a 'word_reports' folder."),
        ('Save Readability Corpus DB', 'Writes word_corpus.corpusdb, which can be analysed again later without the '
                                       'original files.'),
    ],
    'extrasGroup': [
        ('Migaku Dictionary Tags', 'Add MorphMan frequency tags to Migaku Dictionary entries. Needs the Migaku '
                                   'Dictionary add-on.'),
        ('Enable Web Service (beta)', 'Lets other programs on this computer ask MorphMan about words. Reopen the '
                                      'Readability Analyzer for a change to apply.'),
    ],
}

def makeSections(dialog, sections):
    for name, entries in sections.items():
        make_section(dialog.findChild(QGroupBox, name), entries)

def stylePrimaryButton(button):
    """The main action of a window: large and filled with Anki's primary button colour"""
    button.setStyleSheet(
        'QPushButton {{ background: {0}; color: white; border: 1px solid {0}; border-radius: 5px; font-weight: bold; '
        'padding: 9px; }} QPushButton:pressed {{ background: {1}; }}'.format(
            theme_manager.var(colors.BUTTON_PRIMARY_GRADIENT_START),
            theme_manager.var(colors.BUTTON_PRIMARY_GRADIENT_END)))
    font = button.font()
    font.setPointSizeF(font.pointSizeF() * 1.2)
    button.setFont(font)

# column titles, kept on short lines so that the columns stay narrow, and what they mean
READABILITY_COLUMNS = [
    ('Input', 'The file, or the folder with "Group By Directory".'),
    ('Total\nMorphs', 'How many different words the input has.'),
    ('Known\nMorphs', 'How many of those different words you know.'),
    ('Known\nMorphs\n%', 'The share of the different words that you know.'),
    ('Total\nInst.', 'Total instances: all the words of the input, counting every repetition.'),
    ('Known\nInst.', 'Known instances: how many of all the words, counting every repetition, you know.'),
    ('Young\n%', 'The share of all words which you know but which are not mature yet.'),
    ('Mature\n%', 'The share of all words which are mature.'),
    ('Known\n%', 'Readability: the share of all words that you know (young and mature).'),
    ('Proper\nNoun\n%', 'The share of all words which are names of people, places and so on.'),
    ('Line\nRead.\n%', 'Line readability: the share of lines in which you know every word.'),
    ('i+1\nLines\n%', 'The share of lines with exactly one unknown word.'),
]
STUDY_PLAN_COLUMNS = [
    ('Input', 'The file, or the folder with "Group By Directory".'),
    ('To\nStudy', 'How many words to learn for this input.'),
    ('Total\nto\nStudy', 'Words to learn for this input and all the rows above it.'),
    ('Old\nRead.\n%', 'The share of all words of the input that you know before studying its words.'),
    ('New\nRead.\n%', 'The share of all words of the input that you know after studying its words.'),
    ('Old\nLine\n%', 'The share of lines in which you know every word, before studying.'),
    ('New\nLine\n%', 'The share of lines in which you know every word, after studying.'),
    ('Avg\nStudy\nFreq', 'How often the words to study appear in the Master Frequency List, on average. '
                         'Higher means more useful words. 0 without a list.'),
    ('Study\nper\nWord\n%', 'Words to study as a share of all words of the input. Higher means more new words for '
                            'the same amount of text.'),
    ('New\nMaster\n%', 'Readability of the Master Frequency List after studying this input and the ones before '
                       'it. 0 without a list.'),
]

def setColumns(table, columns):
    table.setColumnCount(len(columns))
    table.setHorizontalHeaderLabels([title for title, _explanation in columns])
    for i, (_title, explanation) in enumerate(columns):
        table.horizontalHeaderItem(i).setToolTip(explanation)
        # centres every line of a heading which has several
        table.horizontalHeaderItem(i).setTextAlignment(Qt.AlignmentFlag.AlignCenter)

def fitColumns(table):
    # Qt's own sizing adds wide margins to the headers, so size the columns from their text
    header = table.horizontalHeader()
    header.setMinimumSectionSize(36)
    metrics = header.fontMetrics()
    for column in range(1, table.columnCount()):
        title = table.horizontalHeaderItem(column).text()
        title_width = max(metrics.horizontalAdvance(line) for line in title.split('\n'))
        table.setColumnWidth(column, max(title_width + 22, table.sizeHintForColumn(column) + 8))
    table.resizeColumnToContents(0)
    # the first column stays in view, so it must leave room for the others. Long names are shown on hover.
    limit = min(220, max(110, table.viewport().width() // 2))
    table.setColumnWidth(0, min(table.columnWidth(0), limit))

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super(SettingsDialog, self).__init__(parent)

        self.mw = parent
        self.ui = readability_settings_ui.Ui_ReadabilitySettingsDialog()
        self.ui.setupUi(self)
        makeSections(self, ADVANCED_HELP)
        disable_help_button(self)

        # Study Plan Settings
        self.ui.alwaysAddMinimumFreqCheckBox.setChecked(cfg('Option_AlwaysAddMinFreqMorphs'))
        self.ui.alwaysMeetReadTargettCheckBox.setChecked(cfg('Option_AlwaysMeetReadabilityTarget'))
        self.ui.optimalMasterTargetSpinBox.setProperty("value", cfg('Option_OptimalMasterTarget'))

        # Frequency List Settings
        self.ui.fillAllMorphsCheckBox.setChecked(cfg('Option_FillAllMorphsInStudyPlan'))

        # Word Report Settings
        self.ui.saveMissingWordsCheckBox.setChecked(cfg('Option_SaveMissingWordReport'))
        self.ui.saveSeparateWordReportsCheckBox.setChecked(cfg('Option_SaveSeparateWordReports'))
        self.ui.saveReadabilityDBCheckBox.setChecked(cfg('Option_SaveReadabilityDB'))

        # Extras
        self.migaku_dict_db_path = migakuDictDbPath()

        if self.migaku_dict_db_path:
            self.ui.migakuDictionaryTagsCheckBox.setChecked(cfg('Option_MigakuDictionaryFreq'))
            self.ui.migakuDictionaryTagsCheckBox.setEnabled(True)
        else:
            self.ui.migakuDictionaryTagsCheckBox.setChecked(False)
            self.ui.migakuDictionaryTagsCheckBox.setEnabled(False)

        if isSupportingWebSockets:
            self.ui.webServiceCheckBox.setChecked(cfg('Option_EnableWebService'))
        else:
            self.ui.webServiceCheckBox.setChecked(False)
            self.ui.webServiceCheckBox.setEnabled(False)

        self.ui.buttonBox.accepted.connect(self.onAccept)
        self.ui.buttonBox.rejected.connect(self.onReject)
        default = get_default_preference
        self.reverts = [Revert(control, default(key)) for control, key in (
            (self.ui.alwaysAddMinimumFreqCheckBox, 'Option_AlwaysAddMinFreqMorphs'),
            (self.ui.alwaysMeetReadTargettCheckBox, 'Option_AlwaysMeetReadabilityTarget'),
            (self.ui.optimalMasterTargetSpinBox, 'Option_OptimalMasterTarget'),
            (self.ui.fillAllMorphsCheckBox, 'Option_FillAllMorphsInStudyPlan'),
            (self.ui.saveMissingWordsCheckBox, 'Option_SaveMissingWordReport'),
            (self.ui.saveSeparateWordReportsCheckBox, 'Option_SaveSeparateWordReports'),
            (self.ui.saveReadabilityDBCheckBox, 'Option_SaveReadabilityDB'),
            (self.ui.migakuDictionaryTagsCheckBox, 'Option_MigakuDictionaryFreq'),
            (self.ui.webServiceCheckBox, 'Option_EnableWebService'))]

        restore = self.ui.buttonBox.addButton(QDialogButtonBox.StandardButton.RestoreDefaults)
        restore.clicked.connect(lambda _checked: self.restoreDefaults())

    def restoreDefaults(self):
        """Show the default values; they are only saved with OK"""
        for revert in self.reverts:
            revert.restore()

    def onAccept(self):
        pref = {}

        # Study Plan Settings
        pref['Option_AlwaysAddMinFreqMorphs'] = self.ui.alwaysAddMinimumFreqCheckBox.isChecked()
        pref['Option_AlwaysMeetReadabilityTarget'] = self.ui.alwaysMeetReadTargettCheckBox.isChecked()
        pref['Option_OptimalMasterTarget'] = float(self.ui.optimalMasterTargetSpinBox.value())

        # Frequency List Settings
        pref['Option_FillAllMorphsInStudyPlan'] = self.ui.fillAllMorphsCheckBox.isChecked()

        # Word Report Settings
        pref['Option_SaveMissingWordReport'] = self.ui.saveMissingWordsCheckBox.isChecked()
        pref['Option_SaveSeparateWordReports'] = self.ui.saveSeparateWordReportsCheckBox.isChecked()
        pref['Option_SaveReadabilityDB'] = self.ui.saveReadabilityDBCheckBox.isChecked()

        # Extras
        if self.migaku_dict_db_path:
            pref['Option_MigakuDictionaryFreq'] = self.ui.migakuDictionaryTagsCheckBox.isChecked()
        pref['Option_EnableWebService'] = self.ui.webServiceCheckBox.isChecked()

        update_preferences(pref)

    def onReject(self):
        pass

class AnalyzerDialog(QDialog):
    def __init__(self, parent=None):
        super(AnalyzerDialog, self).__init__(parent)

        self.mw = parent
        self.ui = readability_ui.Ui_ReadabilityDialog()
        self.ui.setupUi(self)
        makeSections(self, ANALYZER_HELP)
        disable_help_button(self)
        restoreGeom(self, 'morphmanReadability')
        self.ui.splitter.setSizes([460, 640])
        stylePrimaryButton(self.ui.analyzeButton)
        self.ui.restoreDefaultsButton.clicked.connect(lambda _checked: self.restoreDefaults())

        # Init morphemizer
        self.ui.morphemizerComboBox.setMorphemizers(getAllMorphemizers())
        self.ui.morphemizerComboBox.setCurrentByName(cfg('DefaultMorphemizer'))
        self.ui.convertListButton.clicked.connect(lambda _checked: self.convertList())
        self.ui.masterFreqEdit.textChanged.connect(lambda _text: self.showConvertButton())

        # Default settings
        self.ui.inputPathEdit.setText(cfg('Option_AnalysisInputPath'))
        self.ui.inputPathButton.clicked.connect(
            lambda le: getPath(self.ui.inputPathEdit, "Select Input Directory", True))
        self.ui.masterFreqEdit.setText(cfg('Option_MasterFrequencyListPath'))
        self.ui.masterFreqButton.clicked.connect(
            lambda le: getPath(self.ui.masterFreqEdit, "Select Master Frequency List"))
        self.ui.knownMorphsEdit.setText(cfg('Option_AnalysisKnownPath') or cfg('path_known'))
        self.ui.knownMorphsButton.clicked.connect(lambda le: getPath(self.ui.knownMorphsEdit, "Select Known Morphs DB"))
        self.ui.outputFrequencyEdit.setText(cfg('Option_AnalysisOutputPath') or cfg('path_dbs'))
        self.ui.outputFrequencyButton.clicked.connect(
            lambda le: getPath(self.ui.outputFrequencyEdit, "Select Output Directory", True))
        self.ui.minFrequencySpinBox.setProperty("value", cfg('Option_DefaultMinimumMasterFrequency'))
        self.ui.targetSpinBox.setProperty("value", cfg('Option_DefaultStudyTarget'))
        self.ui.studyPlanCheckBox.setChecked(cfg('Option_SaveStudyPlan'))
        self.ui.frequencyListCheckBox.setChecked(cfg('Option_SaveFrequencyList'))
        self.ui.advancedSettingsButton.clicked.connect(lambda le: SettingsDialog(self).show())
              
        self.ui.wordReportCheckBox.setChecked(cfg('Option_SaveWordReport'))
        self.ui.groupByDirCheckBox.setChecked(cfg('Option_GroupByDir'))
        self.ui.processLinesCheckBox.setChecked(cfg('Option_ProcessLines'))
        self.ui.resetLearnedAfterEachInputCheckBox.setChecked(cfg('Option_ResetLearnedAfterEachInput'))
        # only affects the study plan
        self.ui.studyPlanCheckBox.toggled.connect(self.ui.resetLearnedAfterEachInputCheckBox.setEnabled)
        self.ui.resetLearnedAfterEachInputCheckBox.setEnabled(self.ui.studyPlanCheckBox.isChecked())

        # Connect buttons
        default = get_default_preference
        names = [morphemizer.getName() for morphemizer in getAllMorphemizers()]
        self.reverts = [Revert(self.ui.morphemizerComboBox, names.index(default('DefaultMorphemizer')))]
        self.reverts += [Revert(control, default(key)) for control, key in (
            (self.ui.inputPathEdit, 'Option_AnalysisInputPath'),
            (self.ui.masterFreqEdit, 'Option_MasterFrequencyListPath'),
            (self.ui.knownMorphsEdit, 'path_known'),
            (self.ui.outputFrequencyEdit, 'path_dbs'),
            (self.ui.minFrequencySpinBox, 'Option_DefaultMinimumMasterFrequency'),
            (self.ui.targetSpinBox, 'Option_DefaultStudyTarget'),
            (self.ui.studyPlanCheckBox, 'Option_SaveStudyPlan'),
            (self.ui.resetLearnedAfterEachInputCheckBox, 'Option_ResetLearnedAfterEachInput'),
            (self.ui.frequencyListCheckBox, 'Option_SaveFrequencyList'),
            (self.ui.wordReportCheckBox, 'Option_SaveWordReport'),
            (self.ui.groupByDirCheckBox, 'Option_GroupByDir'),
            (self.ui.processLinesCheckBox, 'Option_ProcessLines'))]

        self.showConvertButton()

        self.ui.analyzeButton.clicked.connect(lambda le: self.onAnalyze())
        self.cancelled = False
        self.ui.cancelButton.clicked.connect(lambda le: self.onCancel())

        self.ui.studyPlanTable.horizontalHeader().sortIndicatorChanged.connect(self.onStudyPlanSortIndicatorChanged)

        # Output text font
        doc = self.ui.outputText.document()
        font = doc.defaultFont()
        font.setFamily("Courier New")
        doc.setDefaultFont(font)

        self.migaku_dict_db_path = migakuDictDbPath()

        # Analysis server stuff (todo - move to a different dialog maybe?)
        self.last_repaint = 0
        self.freq_set = None
        self.freq_db = None
        self.orig_known_db = None

        self.server = None
        self.clients = set()

        if cfg('Option_EnableWebService') and isSupportingWebSockets:
            self.server = QtWebSockets.QWebSocketServer('MorphMan Service', QtWebSockets.QWebSocketServer.SslMode.NonSecureMode)
            if self.server.listen(QtNetwork.QHostAddress.LocalHost, 9779):
                self.write('Web Service Created: '+self.server.serverName()+' : '+self.server.serverAddress().toString()+':'+str(self.server.serverPort()) + '\n')
            else:
                self.write("Could't create Web Service\n")
            
            self.server.newConnection.connect(self.onNewConnection)
            self.write('Web Service Listening: ' + str(self.server.isListening()) + '\n')

    def restoreDefaults(self):
        """Show the default values; like any other change here Cancel discards them"""
        for revert in self.reverts:
            revert.restore()

    def onNewConnection(self):
        print(self.sender())
        
        client = self.server.nextPendingConnection()
        self.write('Client %s Connected\n' % str(client))
        self.clients.add(client)
        client.textMessageReceived.connect(self.processTextMessage)
        client.disconnected.connect(self.clientDisconnected)

    def processTextMessage(self,  message):
        client = self.sender()

        #self.write('websocket message: %s\n' % message)

        if self.orig_known_db is None:
            self.write("Analysis isn't ready\n")
            return

        ###########
        msg = json.loads(message)
        result = {'idx': msg['idx']}
        
        try:
            if msg['type'] == "get-word-tags":
                parts = msg['word'].split('◴')
                term, pronunciation = tuple(parts)

                #self.write(" input %s %s\n" % (term, pronunciation))

                pron = adjustReading(pronunciation)
                is_freq = False
                unknowns = 0

                morphemizer = self.morphemizer()
                morphs = getMorphemes(morphemizer, term)

                #if len(morphs) == 1 and morphs[0].read != pron:
                #    m = morphs[0]
                #    morphs = [Morpheme(m.norm, m.base, m.inflected, pron, m.pos, m.subPos)]

                if (term, pron) in self.freq_set:
                    # Direct match.
                    is_freq = True
                else:
                    # Look for compound matches
                    for m in morphs:
                        if self.freq_db.getFuzzyCount(m.deinflected(), None):
                            is_freq = True
                            break

                # Check if term is known
                for m in morphs:
                    if not self.orig_known_db.matches(m):
                        unknowns += 1

                master_freq = self.master_db.getFuzzyCount(morphs[0], None)
                tags = '<span class="mmm-tag">master freq:' + str(master_freq) + '</span>'
                tags += ' <span class="mmm-tag">i+' + str(unknowns) + '</span>'
                if is_freq:
                    tags += ' <span class="mmm-tag">study list</span>'
                if len(morphs) > 1:
                    tags += ' <span class="mmm-tag">compound</span>'

                ###########
                result['tags'] = tags
                result['result'] = 'success'
            elif msg['type'] == "is-target-sentence":
                morphemizer = self.morphemizer()
                morphs = getMorphemes(morphemizer, strip_html(msg['sentence']))
                is_target = False

                for m in morphs:
                    if self.freq_db.getFuzzyCount(m.deinflected(), None):
                        is_target = True

                result['is_target'] = is_target
                result['result'] = 'success'
            else:
                self.write('unhandled message: %s\n' % str(msg))
                result['result'] = 'failed'
        except Exception as e:
            self.write('exception: %s\n' % str(e))
            result['result'] = 'failed'
        
        client.sendTextMessage(json.dumps(result))
    
    def clientDisconnected(self):
        client = self.sender()
        self.write('Client %s Disconnected\n' % str(client))
        #self.clients.remove(client)

    def done(self, result):  # Cancel, Escape and closing the window all end here
        if not self.cancelled:
            self.saveSettings()
        saveGeom(self, 'morphmanReadability')
        print('closing analyzer')
        if self.server:
            self.clients.clear()
            self.server.close()
            self.server = None
        super().done(result)

    def buildTotalStudyCount(self):
        # Recompute total count based on new sort order
        self.ui.studyPlanTable.setSortingEnabled(False)
        rows = self.ui.studyPlanTable.rowCount()
        total_count = 0
        for row in range(0, rows):
            count = int(self.ui.studyPlanTable.item(row, 1).text())
            total_count += count
            self.ui.studyPlanTable.setItem(row, 2, TableInteger(total_count))
        self.ui.studyPlanTable.setSortingEnabled(True)

    def onStudyPlanSortIndicatorChanged(self, index, order):
        # Apply the sort
        self.ui.studyPlanTable.sortItems(index, order)       
        self.buildTotalStudyCount()
        

    def showConvertButton(self):
        self.ui.convertListButton.setVisible(list_needs_converting(self.ui.masterFreqEdit.text()))

    def showStep(self, message):
        """Update the progress window while the analysis keeps Anki busy"""
        mw.progress.update(label=message)
        self.keepResponsive(force=True)

    def keepResponsive(self, force=False):
        """Let Qt repaint and show the progress window during long loops"""
        if force or time.monotonic() - self.last_repaint > 0.1:
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
            self.last_repaint = time.monotonic()

    def readFrequencyList(self, path, morphemizer):
        return read_frequency_list(path, morphemizer, lambda done, total: self.showStep(
            'Reading the frequency list (%d%%)' % (100 * done // total)))

    @contextmanager
    def busy(self, button, busy_text, message):
        """Show a progress window and a changed button while working"""
        text = button.text()
        button.setText(busy_text)
        button.setEnabled(False)
        mw.progress.start(label=message, parent=self, immediate=True)
        try:
            self.showStep(message)
            yield
        finally:
            mw.progress.finish()
            button.setText(text)
            button.setEnabled(True)

    def convertList(self):
        source = self.ui.masterFreqEdit.text()
        target = converted_path(source)
        if os.path.exists(target) and not is_converted_list(target) \
                and not askUser('%s already exists. Replace it?' % target, parent=self):
            return

        morphemizer = self.morphemizer()
        self.clearOutput()
        self.ui.tabWidget.setCurrentIndex(0)
        try:
            with self.busy(self.ui.convertListButton, 'Converting...', 'Converting the frequency list...'):
                entries, list_format, skipped = self.readFrequencyList(source, morphemizer)
                if entries:
                    words = save_frequency_list(target, entries, list_format, os.path.basename(source),
                                                morphemizer.getDescription())
        except (OSError, UnicodeError) as error:
            showWarning('The list could not be converted:\n%s' % error, parent=self)
            return
        if not entries:
            showWarning('No words in this list could be read with the chosen morphemizer.', parent=self)
            return

        self.writeOutput("Saved %d words to '%s', and selected it.\n" % (words, target))
        if skipped:
            self.writeOutput("Left out %d words which the morphemizer does not read as single words.\n" % skipped)
        self.ui.masterFreqEdit.setText(target)

    def morphemizer(self):
        return self.ui.morphemizerComboBox.getCurrent()

    def onCancel(self):
        self.cancelled = True
        self.reject()

    def saveSettings(self):
        """Keep the settings for the next time"""
        def chosen(edit, default_key):  # empty while it is the default, so that it follows config.py
            return '' if edit.text() == cfg(default_key) else edit.text()

        update_preferences({
            'DefaultMorphemizer': self.morphemizer().getName(),
            'Option_AnalysisInputPath': self.ui.inputPathEdit.text(),
            'Option_MasterFrequencyListPath': self.ui.masterFreqEdit.text(),
            'Option_AnalysisKnownPath': chosen(self.ui.knownMorphsEdit, 'path_known'),
            'Option_AnalysisOutputPath': chosen(self.ui.outputFrequencyEdit, 'path_dbs'),
            'Option_DefaultMinimumMasterFrequency': int(self.ui.minFrequencySpinBox.value()),
            'Option_DefaultStudyTarget': float(self.ui.targetSpinBox.value()),
            'Option_SaveWordReport': self.ui.wordReportCheckBox.isChecked(),
            'Option_SaveStudyPlan': self.ui.studyPlanCheckBox.isChecked(),
            'Option_SaveFrequencyList': self.ui.frequencyListCheckBox.isChecked(),
            'Option_GroupByDir': self.ui.groupByDirCheckBox.isChecked(),
            'Option_ProcessLines': self.ui.processLinesCheckBox.isChecked(),
            'Option_ResetLearnedAfterEachInput': self.ui.resetLearnedAfterEachInputCheckBox.isChecked()})

    def clearOutput(self):
        self.ui.outputText.clear()

    def writeOutput(self, m):
        self.ui.outputText.moveCursor(QTextCursor.MoveOperation.End)
        self.ui.outputText.insertPlainText(m)

    def write(self, txt):
        self.ui.outputText.moveCursor(QTextCursor.MoveOperation.End)
        self.ui.outputText.insertPlainText(txt)

    def flush(self):
        pass

    def isatty(self):
        return False

    def saveWordReport(self, known_db, morphs, path):
        all_db = CountingMorphDB()
        for m,c in morphs.items():
            all_db.addMorph(Morpheme(m.norm, m.base, m.base, m.read, m.pos, m.subPos), c)

        master_morphs = {}
        for ms in all_db.db.values():
            for m, c in ms.items():
                master_morphs[m] = c[0]

        with open(path, 'wt', encoding='utf-8') as f:
            last_count = 0
            morph_idx = 0
            group_idx = 0
            morph_total = 0.0
            master_morphs_count = sum(n for n in master_morphs.values())

            for m in sorted(master_morphs.items(), key=operator.itemgetter(1), reverse=True):
                if m[1] != last_count:
                    last_count = m[1]
                    group_idx += 1
                morph_idx += 1
                morph_delta = 100.0 * m[1] / master_morphs_count
                morph_total += morph_delta
                print('%d\t%s\t%s\t%s\t%s\t%s\t%d\t%d\t%0.8f\t%0.8f matches %d' % (
                    m[1], m[0].norm, m[0].base, m[0].read, m[0].pos, m[0].subPos, group_idx, morph_idx, morph_delta,
                    morph_total, known_db.matches(m[0])), file=f)

    def get_line_readability(self, show, known_db):
        known_lines = 0
        for line_morphs in show.line_morphs:
            has_unknowns = False
            for m in line_morphs:
                if known_db.matches(m) or (self.proper_nouns_known and m.isProperNoun()):
                    continue
                has_unknowns = True
            if not has_unknowns:
                known_lines += 1
        line_readability = 0.0 if known_lines == 0 else 100.0 * known_lines / len(show.line_morphs)
        return line_readability

    def get_master_freq(self):
        if self.master_total_instances > 0:
            return self.master_score * 100.0 / self.master_total_instances
        return 0

    def sourceStudyPlan(self, f, source, known_db, unknown_db):
        missing_morphs = []

        if source.missing_morphs is None:
            # First time to process this source
            source.seen_i = 0
            source.known_i = 0

            for m in source.morphs.items():
                source.seen_i += m[1]
                morph = m[0]
                if known_db.matches(morph) or (self.proper_nouns_known and morph.isProperNoun()):
                    source.known_i += m[1]
                else:
                    missing_morphs.append(m)
        else:
            # Only re-process missing morphs
            for m in source.missing_morphs:
                morph = m[0]
                if known_db.matches(morph) or (self.proper_nouns_known and morph.isProperNoun()):
                    source.known_i += m[1]
                else:
                    missing_morphs.append(m)

        source.missing_morphs = missing_morphs
        to_learn_morphs = []

        for morph, count in source.missing_morphs:
            source_unknown_count = source.unknown_db.getFuzzyCount(morph, known_db)
            unknown_count = unknown_db.getFuzzyCount(morph, known_db)
            master_count = self.master_db.getFuzzyCount(morph, known_db)
            source_count = source_unknown_count + unknown_count

            rank_count = self.rankCount(morph, master_count)
            score = pow(source_count, self.source_score_power) * self.source_score_multiplier + rank_count
            to_learn_morphs.append(SchedulingMorph(morph=morph, count=count, source_unknown_count=source_unknown_count, unknown_count=unknown_count, master_count=master_count, rank_count=rank_count, score=score))

            if self.debug_output: f.write('  missing: ' + m[0].show() + '\t[score %d ep_freq %d all_freq %d master_freq %d]\n' % (score, source_unknown_count, unknown_count, master_count))


        known_i = source.known_i
        learned_this_source = []
        learned_morphs = []
        total_freq = 0
        readability = 100.0 if source.seen_i == 0 else known_i * 100.0 / source.seen_i
        old_readability = readability

        if self.always_meet_readability_target:
            iterations = 2
        else:
            iterations = 1

        for iteration in range(0, iterations):
            for m in sorted(to_learn_morphs, key=lambda x: x.score, reverse=True):
                if readability >= self.readability_target and not (iteration == 0 and self.take_all_minimum_frequency_morphs):
                    if self.debug_output: f.write('  readability target reached\n')
                    break

                if known_db.matches(m.morph):
                    if self.debug_output: f.write('  known: %s\n' % m.morph.show())
                    continue

                if (iteration == 0) and (m.rank_count < self.minimum_master_frequency):
                    if self.debug_output: f.write('  low score: %s [score %d ep_freq %d all_freq %d master_freq %d]\n' % (m.morph.show(), m.score, m.source_unknown_count, m.unknown_count, m.master_count))
                    continue

                learned_morphs.append(m)
                learned_this_source.append(m)
                known_i += source.unknown_db.getFuzzyCount(m.morph, known_db)
                total_freq += self.master_db.getFuzzyCount(m.morph, known_db)
                readability = 100.0 if source.seen_i == 0 else known_i * 100.0 / source.seen_i
                known_db.addMLs1(m.morph, set())

        learned_m = len(learned_morphs)
        avg_freq = float(total_freq) / learned_m if learned_m > 0 else 0
        avg_rate = float(learned_m) / source.i_count if source.i_count > 0 else 0

        return learned_this_source, SourceStudyResult(old_readability=old_readability, new_readability=readability, learned_m=learned_m, total_freq=total_freq, avg_freq=avg_freq, avg_rate=avg_rate)


    def rankCount(self, morph, master_count):
        """How common a word is for ranking it: an expression without a count gets that of its rarest word"""
        if master_count or not self.estimate_expressions:
            return master_count
        counts = [self.master_db.getFuzzyCount(part, None) for part in expression_parts(morph)]
        return min(counts) if counts else 0

    def unplannedMorphs(self, sources, known_db, unknown_db):
        """The unknown words of the inputs which are not in the study plan, the most useful ones first"""
        found = {}
        for source in sources:
            for morph in source.morphs:
                if morph in found or known_db.matches(morph) or (self.proper_nouns_known and morph.isProperNoun()):
                    continue
                master_count = self.master_db.getFuzzyCount(morph, self.orig_known_db)
                rank_count = self.rankCount(morph, master_count)
                if rank_count < self.minimum_master_frequency:
                    continue
                count = unknown_db.getFuzzyCount(morph, None)
                score = pow(count, self.source_score_power) * self.source_score_multiplier + rank_count
                found[morph] = SchedulingMorph(morph=morph, count=count, source_unknown_count=count, score=score,
                                               unknown_count=count, master_count=master_count, rank_count=rank_count)
        return sorted(found.values(), key=lambda x: x.score, reverse=True)

    def mayWriteFrequencyList(self):
        """False if there is a frequency.txt which the user wants to keep"""
        path = os.path.normpath(self.ui.outputFrequencyEdit.text() + '/frequency.txt')
        return not os.path.isfile(path) or askUser(
            '%s already exists and will be overwritten. Replace it?\n\nIf you answer no, the analysis runs without '
            'writing it.' % path, parent=self, title='Set Frequency List')

    def onAnalyze(self):
        self.write_frequency_list = self.ui.frequencyListCheckBox.isChecked() and self.mayWriteFrequencyList()
        with self.busy(self.ui.analyzeButton, 'Analyzing...', 'Loading word lists...'):
            self.analyze()

    def analyze(self):
        self.clearOutput()

        morphemizer = self.morphemizer()
        self.writeOutput('Using morphemizer: %s \n' % morphemizer.getDescription())
        self.debug_output = False

        input_path = self.ui.inputPathEdit.text()
        self.minimum_master_frequency = int(self.ui.minFrequencySpinBox.value())
        self.readability_target = float(self.ui.targetSpinBox.value())
        master_freq_path = self.ui.masterFreqEdit.text()
        known_words_path = self.ui.knownMorphsEdit.text()
        mature_words_path = os.path.normpath(os.path.dirname(known_words_path) + '/mature.db')
        output_path = self.ui.outputFrequencyEdit.text()
        save_word_report = self.ui.wordReportCheckBox.isChecked()
        save_study_plan = self.ui.studyPlanCheckBox.isChecked()
        write_frequency_list = self.write_frequency_list
        group_by_dir = self.ui.groupByDirCheckBox.isChecked()
        process_lines = self.ui.processLinesCheckBox.isChecked()
        reset_learned = self.ui.resetLearnedAfterEachInputCheckBox.isChecked()
        
        self.source_score_power = cfg('Option_SourceScorePower')
        self.source_score_multiplier = cfg('Option_SourceScoreMultiplier')
        self.proper_nouns_known = cfg('Option_ProperNounsAlreadyKnown')
        self.estimate_expressions = cfg('Option_EstimateExpressionFrequency')

        # Study plan settings
        self.take_all_minimum_frequency_morphs = (self.minimum_master_frequency > 0) and cfg('Option_AlwaysAddMinFreqMorphs')
        self.always_meet_readability_target = (self.minimum_master_frequency > 0) and cfg('Option_AlwaysMeetReadabilityTarget')
        self.reset_known_for_each_show = reset_learned
        self.optimal_master_target = cfg('Option_OptimalMasterTarget')

        # Frequency list settings
        self.fill_all_morphs_in_plan = cfg('Option_FillAllMorphsInStudyPlan')

        # Word report settings
        self.save_missing_word_report = cfg('Option_SaveMissingWordReport')
        self.save_readability_db = cfg('Option_SaveReadabilityDB')
        self.save_separate_word_reports = cfg('Option_SaveSeparateWordReports')

        if not os.path.exists(output_path):
            try:
                os.makedirs(output_path)
            except OSError as e:
                if e.errno != errno.EEXIST:
                    raise

        self.frequency_list_path = os.path.normpath(output_path + '/frequency.txt')
        self.instance_freq_report_path = os.path.normpath(output_path + '/instance_freq_report.txt')
        self.morph_freq_report_path = os.path.normpath(output_path + '/morph_freq_report.txt')
        self.study_plan_path = os.path.normpath(output_path + '/study_plan.txt')
        self.readability_log_path = os.path.normpath(output_path + '/readability_log.txt')
        self.missing_master_path = os.path.normpath(output_path + '/missing_master_word_report.txt')
        self.word_reports_path = os.path.normpath(output_path + '/word_reports')
        self.corpus_db_path = os.path.normpath(output_path + '/word_corpus.corpusdb')
        self.future_known_db_path = os.path.normpath(output_path + '/future_known.db')

        log_fp = open(self.readability_log_path, 'wt', encoding='utf-8')

        if self.save_separate_word_reports:
            try:
                os.mkdir(self.word_reports_path)
            except:
                pass

        self.master_db = CountingMorphDB()
        unknown_db = CountingMorphDB()
        corpus_db = LocationCorpusDB()

        # Map from Morpheme -> morph state bitfield
        morph_state_cache = {}

        self.master_total_instances = 0
        self.master_score = 0

        # Map from Morpheme -> count of times Morpheme was parsed
        all_morph_instances = {}

        # Map from Morpheme -> count of locations the morpheme was found in
        all_morphs = {}

        # Map from Morpheme -> example sentence
        all_morph_sample = {}


        if os.path.isfile(master_freq_path):
            entries, list_format, skipped = self.readFrequencyList(master_freq_path, morphemizer)
            for m, instances in entries:
                self.master_db.addMorph(m, instances)
                self.master_total_instances += instances
            if list_format == WORD_LIST:
                self.writeOutput("This list has no counts: they are estimated from the order of the words.\n")
            if skipped:
                self.writeOutput("Left out %d words which the morphemizer does not read as single words.\n" % skipped)
            self.writeOutput("Master morphs loaded: K %d V %d\n" % (
                self.master_db.getTotalNormMorphs(), self.master_db.getTotalVariationMorphs()))
        else:
            self.writeOutput("Master frequency file '%s' not found.\n" % master_freq_path)
            self.minimum_master_frequency = 0

        if os.path.isfile(known_words_path):
            known_db = MorphDb(known_words_path, ignoreErrors=True)

            total_k = len(known_db.groups)
            total_v = len(known_db.db)
            self.writeOutput("Known morphs loaded: K %d V %d\n" % (total_k, total_v))
        else:
            self.writeOutput("Known words DB '%s' not found\n" % known_words_path)
            known_db = MorphDb()

        self.orig_known_db = copy.deepcopy(known_db)

        if os.path.isfile(mature_words_path):
            mature_db = MorphDb(mature_words_path, ignoreErrors=True)

            m_total_k = len(mature_db.groups)
            m_total_v = len(mature_db.db)
            self.writeOutput("Mature morphs loaded: K %d V %d\n" % (m_total_k, m_total_v))
        else:
            self.writeOutput("Mature words DB '%s' not found\n" % mature_words_path)
            mature_db = MorphDb()

        if self.master_total_instances > 0:
            self.master_score = 0
            for ms in self.master_db.db.values():
                for m, c in ms.items():
                    if known_db.matches(m) or (self.proper_nouns_known and m.isProperNoun()):
                        self.master_score += c[0]
                        c[1] = True  # mark matched
            self.writeOutput("\n[Current master frequency readability] %0.02f\n" % (
                    self.master_score * 100.0 / self.master_total_instances))

        master_current_score = self.master_score

        self.ui.tabWidget.setCurrentIndex(1)
        sources = []

        def proc_file_result(full_name, corpuses):
            i_count = 0
            known_count = 0
            mature_count = 0
            proper_noun_count = 0
            line_count = 0
            known_line_count = 0
            iplus1_line_count = 0
            seen_morphs = {}
            known_morphs = set()
            source_unknown_db = CountingMorphDB()
            line_morphs = []

            for loc_corpus in corpuses:
                for line_iter in loc_corpus.line_iter():
                    line_unknown_morphs = 0
                    line_morphs_set = set()
                    for m, count in line_iter:
                        i_count += count
                        collapse_morphs = True
                        if m not in seen_morphs:
                            all_morphs[m] = all_morphs.get(m, 0) + 1
                        all_morph_instances[m] = all_morph_instances.get(m, 0) + count
                        seen_morphs[m] = seen_morphs.get(m, 0) + count

                        if process_lines:
                            line_morphs_set.add(m)

                        morph_state = morph_state_cache.get(m, None)
                        if morph_state is None:
                            morph_state = 0
                            if m.isProperNoun():
                                morph_state |= 1 # Proper noun bit
                                is_proper_noun = True
                            else:
                                is_proper_noun = False

                            if known_db.matches(m) or (self.proper_nouns_known and is_proper_noun):
                                morph_state |= 2
                            if mature_db.matches(m) or (self.proper_nouns_known and is_proper_noun):
                                morph_state |= 4

                            morph_state_cache[m] = morph_state

                        if morph_state & 1:
                            proper_noun_count += count

                        if morph_state & 2:
                            known_count += count
                            known_morphs.add(m)
                        else:
                            unknown_db.addMorph(m, count)
                            line_unknown_morphs += 1
                            if save_study_plan:
                                source_unknown_db.addMorph(m, count)

                        if morph_state & 4:
                            mature_count += count
                    
                    if process_lines:
                        line_morphs.append(line_morphs_set)
                        line_count += 1
                        if line_unknown_morphs == 0:
                            known_line_count += 1
                        elif line_unknown_morphs == 1:
                            iplus1_line_count += 1

            known_percent = 0.0 if len(seen_morphs.keys()) == 0 else 100.0 * len(known_morphs) / len(seen_morphs.keys())
            readability = 0.0 if i_count == 0 else 100.0 * known_count / i_count
            mature_percent = 0.0 if i_count == 0 else 100.0 * mature_count / i_count
            learning_percent = readability - mature_percent
            proper_noun_percent = 0.0 if i_count == 0 else 100.0 * proper_noun_count / i_count
            line_percent = 0.0 if line_count == 0 else 100.0 * known_line_count / line_count
            iplus1_percent = 0.0 if line_count == 0 else 100.0 * iplus1_line_count / line_count

            log_text = '%s\t%d\t%d\t%0.2f\t%d\t%d\t%0.2f\t%0.2f\t%0.2f\t%0.2f' % (
                        full_name, len(seen_morphs), len(known_morphs), known_percent, i_count, known_count,
                        learning_percent, mature_percent, readability, proper_noun_percent)
            if process_lines:
                log_text += '\t%0.2f\t%0.2f' % (line_percent, iplus1_percent)
            log_text += '\n'
            log_fp.write(log_text)
            self.writeOutput(log_text)
            row = self.ui.readabilityTable.rowCount()
            self.ui.readabilityTable.insertRow(row)
            self.ui.readabilityTable.setItem(row, 0, NaturalKeysTableWidgetItem(full_name))
            self.ui.readabilityTable.setItem(row, 1, TableInteger(len(seen_morphs)))
            self.ui.readabilityTable.setItem(row, 2, TableInteger(len(known_morphs)))
            self.ui.readabilityTable.setItem(row, 3, TablePercent(known_percent))
            self.ui.readabilityTable.setItem(row, 4, TableInteger(i_count))
            self.ui.readabilityTable.setItem(row, 5, TableInteger(known_count))
            self.ui.readabilityTable.setItem(row, 6, TablePercent(learning_percent))
            self.ui.readabilityTable.setItem(row, 7, TablePercent(mature_percent))
            self.ui.readabilityTable.setItem(row, 8, TablePercent(readability))
            self.ui.readabilityTable.setItem(row, 9, TablePercent(proper_noun_percent))
            self.ui.readabilityTable.setItem(row, 10, TablePercent(line_percent))
            self.ui.readabilityTable.setItem(row, 11, TablePercent(iplus1_percent))
            self.ui.readabilityTable.item(row, 0).setToolTip(full_name)

            # save a local word report
            if self.save_separate_word_reports:
                tmp_name = os.path.normpath(self.word_reports_path + '/' + re.sub(r'[\\/:]', '-', full_name) + '.words')
                self.writeOutput("save report to '%s'\n" % tmp_name)
                self.saveWordReport(known_db, seen_morphs, tmp_name)

            if save_study_plan:
                source = Source(full_name, seen_morphs, line_morphs, source_unknown_db)
                source.i_count = i_count # TODO: Move to class
                sources.append(source)

        def measure_readability(file_path, corp_name):
            def proc_lines(loc_corpus, text, is_ass, is_srt):
                text_index = -1
                num_fields = 1
                srt_count = 0

                def parse_text(loc_corpus, text):
                    self.keepResponsive()
                    text = strip_html(text)
                    parsed_morphs = getMorphemes(morphemizer, text)
                    if len(parsed_morphs) == 0:
                        return

                    deinflected_morphs = [m.deinflected() for m in parsed_morphs]
                    loc_corpus.add_line_morphs(deinflected_morphs)

                    for m in deinflected_morphs:
                        text.replace('\n', ' ')
                        prev_sample = all_morph_sample.get(m, None)
                        if prev_sample is None or len(prev_sample) > len(text):
                            all_morph_sample[m] = text

                filtered_text = ''
                for id, t in enumerate(text.splitlines()):
                    should_flush = True
                    if is_ass:
                        if 'Format:' in t:
                            formats = [x.strip() for x in t[8:].split(',')]
                            if 'Text' in formats:
                                text_index = formats.index('Text')
                                num_fields = len(formats)
                            else:
                                text_index = -1
                            continue
                        elif ('Dialogue:' not in t) or (text_index < 0):
                            continue
                        t = t[9:].split(',', num_fields - 1)
                        t = t[text_index]
                    elif is_srt:
                        srt_count += 1
                        if srt_count <= 2:
                            continue
                        elif t == '':
                            srt_count = 0
                        else:
                            should_flush = False
                    
                    if t != '':
                        filtered_text += t + '\n'
                    
                    # Todo: This will flush every line so we can compute per-line readability, which is slower than batching lines.
                    #       Figure out how to get per-line analysis with batched lines.
                    if should_flush or len(filtered_text) >= 2048:
                    #if len(filtered_text) >= 2048:
                        parse_text(loc_corpus, filtered_text)
                        filtered_text = ''

                if len(filtered_text) > 0:
                    parse_text(loc_corpus, filtered_text)

            try:
                file_path = file_path.strip()
                file_basename = os.path.basename(file_path)

                locs_before_load = len(corpus_db.ordered_locs)

                is_corpusdb = os.path.splitext(file_basename)[1].lower() == '.corpusdb'

                if is_corpusdb:
                    corpus_db.load(file_path, process_lines)
                else:
                    is_ass = os.path.splitext(file_basename)[1].lower() == '.ass'
                    is_srt = os.path.splitext(file_basename)[1].lower() == '.srt'

                    loc_name = (corp_name, 'text')
                    loc_corpus = corpus_db.get_or_create_corpus(loc_name, process_lines)

                    with open(file_path, 'rt', encoding='utf-8') as f:
                        input = f.read()
                        input = input.replace('\ufeff', '')
                        proc_lines(loc_corpus, input, is_ass, is_srt)

            except:
                self.writeOutput("Failed to process '%s'\n" % file_path)

        def accepted_filetype(filename):
            return filename.lower().endswith(('.srt', '.ass', '.txt', '.corpusdb'))

        list_of_files = list()
        for (dirpath, _, filenames) in os.walk(input_path):
            list_of_files += [os.path.join(dirpath, filename) for filename in filenames if accepted_filetype(filename)]

        self.ui.readabilityTable.clear()
        self.ui.readabilityTable.setRowCount(0)
        self.ui.readabilityTable.setSortingEnabled(False)
        setColumns(self.ui.readabilityTable, READABILITY_COLUMNS)
        for column in (10, 11):
            self.ui.readabilityTable.setColumnHidden(column, not process_lines)

        if len(list_of_files) > 0:
            if PROFILE_PARSING:
                pr = cProfile.Profile()
                pr.enable()
            
            headers = ["Input", "Total Morphs", "Known Morphs", "% Known Morphs", "Total Instances",
                       "Known Instances", "% Young", "% Mature", "% Known", "% Proper Nouns"]
            if process_lines:
                headers += ["% Known Lines", "% i+1 Lines"]
            self.writeOutput('\t'.join(headers) + '\n')

            for n, file_path in enumerate(sorted(list_of_files, key=natural_keys)):
                self.showStep('Parsing (%d/%d) %s' % (n + 1, len(list_of_files), os.path.basename(file_path)))
                if os.path.isfile(file_path):
                    corp_name = os.path.relpath(file_path, Path(input_path).parent)
                    measure_readability(file_path, corp_name)

            def get_loc_str(loc):
                name = os.path.dirname(loc[0]) if group_by_dir else loc[0]
                # words loaded from a .corpusdb also need to name that file
                return name if loc[1] == 'text' else loc[1] + ' : ' + name

            total_locs = len(corpus_db.ordered_locs)
            i = 0
            while i < total_locs:
                i_loc_str = get_loc_str(corpus_db.ordered_locs[i][0])
                j = i + 1

                self.showStep('Updating (%d/%d) %s' % (i + 1, total_locs, i_loc_str))
                
                while j < total_locs:
                    j_loc = corpus_db.ordered_locs[j]
                    if i_loc_str != get_loc_str(corpus_db.ordered_locs[j][0]):
                        break
                    j = j + 1

                proc_file_result(i_loc_str, [x[1] for x in corpus_db.ordered_locs[i:j]])
                i = j
            
            #total_locs = len(corpus_db.ordered_locs)
            #for i, (loc, loc_corpus) in enumerate(corpus_db.ordered_locs):
            #    mw.progress.update(value=n, label='Updating (%d/%d) %s' % (
            #        i + 1, total_locs, str(loc[0])))
            #    proc_file_result(loc, loc_corpus)

            self.writeOutput('\nUsed morphemizer: %s\n' % morphemizer.getDescription())

            if PROFILE_PARSING:
                pr.disable()
                pr.dump_stats('c:/dev/exec.cprofile')
        else:
            self.writeOutput('\nNo files found to process.\n')
            return

        self.ui.readabilityTable.setSortingEnabled(True)
        fitColumns(self.ui.readabilityTable)

        if save_word_report:
            self.writeOutput("\n[Saving word instance report to '%s'...]\n" % self.instance_freq_report_path)
            self.saveWordReport(known_db, all_morph_instances, self.instance_freq_report_path)

            self.writeOutput("\n[Saving unique morph word report to '%s'...]\n" % self.morph_freq_report_path)
            self.saveWordReport(known_db, all_morphs, self.morph_freq_report_path)

        if self.save_missing_word_report:
            self.writeOutput("\n[Saving missing word report to '%s'...]\n" % self.missing_master_path)
        
            master_morphs = {}
            for ms in self.master_db.db.values():
                for m, c in ms.items():
                    if known_db.matches(m) or (self.proper_nouns_known and m.isProperNoun()):
                        continue
                    master_morphs[m] = c[0]

            with open(self.missing_master_path, 'wt', encoding='utf-8') as f:
                last_count = 0
                morph_idx = 0
                group_idx = 0
                morph_total = 0.0
                master_morphs_count = sum(n for n in master_morphs.values())

                for m in sorted(master_morphs.items(), key=operator.itemgetter(1), reverse=True):
                    if m[1] != last_count:
                        last_count = m[1]
                        group_idx += 1
                    morph_idx += 1
                    morph_delta = 100.0 * m[1] / master_morphs_count
                    morph_total += morph_delta
                    morph_sample = all_morph_sample.get(m[0], '-').replace('\n', ' ')
                    print('%d\t%s\t%s\t%s\t%s\t%s\t%d\t%d\t%0.8f\t%0.8f\t%s' % (
                        m[1], m[0].norm, m[0].base, m[0].read, m[0].pos, m[0].subPos, group_idx, morph_idx, morph_delta,
                        morph_total, morph_sample), file=f)

        if self.save_readability_db:
            self.writeOutput("\n[Saving corpus database to '%s'...]\n" % self.corpus_db_path)
            corpus_db.save(self.corpus_db_path)

        learned_tot = 0
        learned_morphs = []

        def get_line_readability(show, known_db):
            known_lines = 0
            for line_morphs in show.line_morphs:
                has_unknowns = False
                for m in line_morphs:
                    if known_db.matches(m) or (self.proper_nouns_known and m.isProperNoun()):
                        continue
                    has_unknowns = True
                if not has_unknowns:
                    known_lines += 1
            line_readability = 0.0 if known_lines == 0 else 100.0 * known_lines / len(show.line_morphs)
            return line_readability

        self.freq_set = set()
        self.freq_db = CountingMorphDB()

        if save_study_plan:
            self.ui.tabWidget.setCurrentIndex(2)
            self.writeOutput("\n[Saving Study Plan to '%s'...]\n" % self.study_plan_path)
            with open(self.study_plan_path, 'wt', encoding='utf-8') as f:
                self.ui.studyPlanTable.clear()
                self.ui.studyPlanTable.setRowCount(0)
                self.ui.studyPlanTable.setSortingEnabled(False)
                setColumns(self.ui.studyPlanTable, STUDY_PLAN_COLUMNS)
                for column in (5, 6):
                    self.ui.studyPlanTable.setColumnHidden(column, not process_lines)

                mw.progress.start( label='Building study plan', max=len(sources), immediate=True )

                def output_study_result(source, study_result, old_line_readability, new_line_readability, new_master_freq):
                    nonlocal learned_tot

                    learned_tot += study_result.learned_m
                    source_str = "'%s' study goal: (%3d/%4d) morph readability: %0.2f -> %0.2f" % (
                        source.name, study_result.learned_m, learned_tot, study_result.old_readability, study_result.new_readability)
                    if process_lines:
                        source_str += " line readability: %0.2f -> %0.2f" % (old_line_readability, new_line_readability)
                    source_str += "\n"
                    self.writeOutput(source_str)
                    f.write(source_str)

                    row = self.ui.studyPlanTable.rowCount()
                    self.ui.studyPlanTable.insertRow(row)
                    self.ui.studyPlanTable.setItem(row, 0, NaturalKeysTableWidgetItem(source.name))
                    self.ui.studyPlanTable.setItem(row, 1, TableInteger(study_result.learned_m))
                    self.ui.studyPlanTable.setItem(row, 2, TableInteger(learned_tot))
                    self.ui.studyPlanTable.setItem(row, 3, TablePercent(study_result.old_readability))
                    self.ui.studyPlanTable.setItem(row, 4, TablePercent(study_result.new_readability))
                    self.ui.studyPlanTable.setItem(row, 5, TablePercent(old_line_readability))
                    self.ui.studyPlanTable.setItem(row, 6, TablePercent(new_line_readability))
                    self.ui.studyPlanTable.setItem(row, 7, TableFloat(study_result.avg_freq))
                    self.ui.studyPlanTable.setItem(row, 8, TablePercent(100 * study_result.avg_rate))
                    self.ui.studyPlanTable.setItem(row, 9, TablePercent(new_master_freq))
                    self.ui.studyPlanTable.item(row, 0).setToolTip(source.name)

                    for m in learned_this_source:
                        f.write('\t' + m.morph.show() + '\t[score %d ep_freq %d all_freq %d master_freq %d]\n' % (m.score, m.source_unknown_count, m.unknown_count, m.master_count))

                matched_sources = set()

                optmize_master_freq = (self.optimal_master_target > 0 and self.master_total_instances > 0)
                cumulative_master_freq = self.get_master_freq()

                while len(matched_sources) < len(sources):
                    find_optimal_source = (optmize_master_freq and cumulative_master_freq < self.optimal_master_target)
                    self.writeOutput("{} {} {} {}\n".format(find_optimal_source, optmize_master_freq, cumulative_master_freq, self.optimal_master_target))
                    source_results = []

                    if optmize_master_freq and not find_optimal_source:
                        break # Stop searching here

                    for n, source in enumerate(sources):
                        mw.progress.update( value=n, label='Processing (%d/%d) %s' % (n+1, len(sources), source.name) )

                        if source in matched_sources:
                            continue

                        old_line_readability = self.get_line_readability(source, known_db)
                        learned_this_source, study_result = self.sourceStudyPlan(f, source, known_db, unknown_db)

                        if find_optimal_source:
                            # Save results and undo the learned morphs
                            source_results.append((source, learned_this_source, study_result))
                            known_db.removeMorphs([m.morph for m in learned_this_source])
                            continue
                        else:
                            matched_sources.add(source)
                            
                            new_line_readability = self.get_line_readability(source, known_db)
                            self.master_score += study_result.total_freq
                            cumulative_master_freq = self.get_master_freq()

                            output_study_result(source, study_result, old_line_readability, new_line_readability, cumulative_master_freq)

                            if self.reset_known_for_each_show:
                                known_db.removeMorphs([m.morph for m in learned_this_source])
                                self.master_score -= study_result.total_freq
                            else:
                                learned_morphs.extend(learned_this_source)

                    if find_optimal_source:
                        # Pick the best result as a match and output it
                        source, learned_this_source, study_result = sorted(source_results, key=lambda x: x[2].avg_freq, reverse=True)[0]
                        self.write('Picked source %s avg_freq %0.2f\n' % (source.name, study_result.avg_freq))
                        matched_sources.add(source)
                        old_line_readability = self.get_line_readability(source, known_db)
                        for m in learned_this_source:
                            known_db.addMLs1(m.morph, set())
                        new_line_readability = self.get_line_readability(source, known_db)
                        self.master_score += study_result.total_freq
                        cumulative_master_freq = self.get_master_freq()
                        output_study_result(source, study_result, old_line_readability, new_line_readability, cumulative_master_freq)

                        if self.reset_known_for_each_show:
                            known_db.removeMorphs([m.morph for m in learned_this_source])
                            self.master_score -= study_result.total_freq
                        else:
                            learned_morphs.extend(learned_this_source)

                self.ui.studyPlanTable.setSortingEnabled(True)
                fitColumns(self.ui.studyPlanTable)
                self.buildTotalStudyCount()
                known_db.save(self.future_known_db_path)
                mw.progress.finish()

        if write_frequency_list:
            self.writeOutput("\n[Saving frequency list to '%s'...]\n" % self.frequency_list_path)
            with open(self.frequency_list_path, 'wt', encoding='utf-8') as f:
                f.write("#study_plan_frequency\t1.0\n")
                unique_set = set()

                if save_study_plan:
                    # First output morphs according to the plan.
                    for m in learned_morphs:
                        if m.morph in unique_set:
                            continue
                        unique_set.add(m.morph)
                        self.freq_set.add((m.morph.base, m.morph.read))
                        self.freq_db.addMorph(m.morph, 1)
                        print(m.morph.show() + '\t[score %d ep_freq %d all_freq %d master_freq %d]' % (m.score, m.source_unknown_count, m.unknown_count, m.master_count), file=f)
                    
                    # Followed by all remaining morphs sorted by score.
                    if self.fill_all_morphs_in_plan:
                        for m in self.unplannedMorphs(sources, known_db, unknown_db):
                            if m.morph in unique_set:
                                continue
                            unique_set.add(m.morph)
                            self.freq_set.add((m.morph.base, m.morph.read))
                            self.freq_db.addMorph(m.morph, 1)
                            print(m.morph.show() + '\t[score %d ep_freq %d all_freq %d master_freq %d]' % (m.score, m.source_unknown_count, m.unknown_count, m.master_count), file=f)
                elif self.master_total_instances > 0:
                    master_morphs = []
                    for ms in self.master_db.db.values():
                        for m, c in ms.items():
                            if known_db.matches(m) or (self.proper_nouns_known and m.isProperNoun()):
                                continue
                            master_freq = self.master_db.getFuzzyCount(m.deinflected(), known_db)
                            if master_freq < self.minimum_master_frequency:
                                continue
                            master_morphs.append((m, c[0], master_freq))

                    for m in sorted(master_morphs, key=operator.itemgetter(2), reverse=True):
                        print(m[0].show() + '\t[morph_freq %d, master_freq %d]' % (m[1], m[2]), file=f)
                        self.freq_set.add((m[0].base, m[0].read))
                        self.freq_db.addMorph(m[0], 1)
                        known_db.addMLs1(m[0], set())
                
        if self.master_total_instances > 0:
            master_score = 0
            for ms in self.master_db.db.values():
                for m, c in ms.items():
                    if known_db.matches(m) or (self.proper_nouns_known and m.isProperNoun()):
                        master_score += c[0]
                        c[1] = True  # mark matched
            self.writeOutput("\n[New master frequency readability] %0.02f -> %0.02f\n" % (
                master_current_score * 100.0 / self.master_total_instances,
                master_score * 100.0 / self.master_total_instances))

        #open(self.frequency_list_path+'.migaku.txt', 'wt', encoding='utf-8') as migaku_f
        if cfg('Option_MigakuDictionaryFreq') and self.migaku_dict_db_path:
            with redirect_stdout(self), redirect_stderr(self):
                print("Updating Migaku DB Frequency!")

                

                conn = sqlite3.connect(self.migaku_dict_db_path)
                with conn:
                    cur = conn.cursor()
                    cur.execute("SELECT dictname, lid FROM dictnames;")
                    dicts = cur.fetchall()
                    for dictname, lid in dicts:
                        dict_table = 'l' + str(lid) + 'name' + dictname
                        #print(' migaku db table', dict_table)
                        cur.execute("SELECT term, altterm, pronunciation, pos, definition, examples, audio, frequency, starCount FROM {0};".format(dict_table))
                        items = cur.fetchall()
                        #print("  db has %d items" % len(items))

                        mw.progress.start( label='Updating DB ' + dictname, max=len(items), immediate=True )

                        ds = []
                        for i, (term, altterm, pronunciation, pos, definition, examples, audio, frequency, starCount) in enumerate(items):
                            if i % 1000 == 0:
                                mw.progress.update( value=n, label='(%d/%d) Migaku Dict %s' % (i, len(items), dictname) )

                            pron = adjustReading(pronunciation)

                            is_freq = False
                            unknowns = 0

                            morphs = getMorphemes(morphemizer, term)

                            if len(morphs) == 1 and morphs[0].read != pron:
                                m = morphs[0]
                                morphs = [Morpheme(m.norm, m.base, m.inflected, pron, m.pos, m.subPos)]

                            if (term, pron) in self.freq_set:
                                # Direct match.
                                is_freq = True
                            else:
                                # Look for compound matches
                                for m in morphs:
                                    if self.freq_db.getFuzzyCount(m.deinflected(), None):
                                        is_freq = True
                                        break

                            # Check if term is known
                            for m in morphs:
                                if not self.orig_known_db.matches(m):
                                    unknowns += 1

                            newStarCount = starCount.split(' ')[0]
                            if unknowns > 0:
                                newStarCount += ' i+' + str(unknowns)
                            if is_freq:
                                newStarCount += ' freq'
                            if len(morphs) > 1:
                                newStarCount += ' compound'

                            if newStarCount != starCount:
                                #print('updating', term, 'stars to', newStarCount, file=migaku_f)
                                ds.append((newStarCount, term, altterm, pronunciation, pos, definition, examples, audio))
                        
                        if len(ds) > 0:
                            cur.executemany('update {0} set starCount=? where term=? AND altterm=? AND pronunciation=? AND pos=? AND definition=? AND examples=? AND audio=?'.format(dict_table), ds)

                        mw.progress.finish()

def main():
    mw.mm = AnalyzerDialog(mw)
    mw.mm.show()

