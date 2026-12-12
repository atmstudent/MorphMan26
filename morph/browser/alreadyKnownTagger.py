# -*- coding: utf-8 -*-
from aqt.utils import tooltip
from anki.hooks import addHook
from ..util import addBrowserNoteSelectionCmd, mw, getFilter, runOnce
from ..preferences import get_preference


def pre(b):  # :: Browser -> State
    noteTotal = len(b.selected_notes())
    return {'tag': get_preference('Tag_AlreadyKnown'), 'noteTotal': noteTotal}


def per(st, n):  # :: State -> Note -> State
    if getFilter(n) is None:
        return st

    n.add_tag(st['tag'])
    mw.col.update_note(n)
    return st


def post(st):  # :: State -> State
    tooltip('{} notes given the {} tag'.format(st['noteTotal'], st['tag']))
    return st


@runOnce
def runAlreadyKnownTagger():
    label = 'MorphMan: Already Known Tagger'
    tooltipMsg = 'Tag all selected cards as already known'
    shortcut = get_preference('set known and skip key')  # type: str
    addBrowserNoteSelectionCmd(label, pre, per, post, tooltip=tooltipMsg, shortcut=(shortcut,))


addHook('profileLoaded', runAlreadyKnownTagger)
