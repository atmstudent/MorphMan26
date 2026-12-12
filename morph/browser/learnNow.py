# -*- coding: utf-8 -*-
from anki.consts import CARD_TYPE_NEW
from anki.hooks import addHook
from aqt.utils import tooltip

from ..util import addBrowserCardSelectionCmd, mw, runOnce


def pre(b): return {'cards': [], 'browser': b}


def per(st, c):
    st['cards'].append(c)
    return st


def post(st):
    new_cards = [c.id for c in st['cards'] if c.type == CARD_TYPE_NEW]
    if not new_cards:
        tooltip('Learn Now only works on new cards')
        return st

    # The scheduler no longer allows pushing cards into the review queue, so move them to the front of the new queue
    mw.col.sched.reposition_new_cards(new_cards, starting_from=0, step_size=1, randomize=False, shift_existing=True)
    st['browser'].close()
    tooltip('Moved {} cards to the front of the new queue'.format(len(new_cards)))
    return st


@runOnce
def runLearnNow():
    label = 'MorphMan: Learn Now'
    tooltip_msg = 'Move the selected new cards to the front of the new queue'
    addBrowserCardSelectionCmd(label, pre, per, post, tooltip=tooltip_msg, shortcut_key='set learn now key')


addHook('profileLoaded', runLearnNow)
