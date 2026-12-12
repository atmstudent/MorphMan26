# -*- coding: utf-8 -*-
import codecs
import re

import aqt.main
from anki import hooks
from anki.consts import CARD_TYPE_NEW
from anki.errors import NotFoundError
from anki.hooks import wrap
from aqt import gui_hooks, reviewer, dialogs
from aqt.utils import tooltip

from . import main
from .util import mw, allDb
from .preferences import get_preference as cfg

assert isinstance(mw, aqt.main.AnkiQt)


# 1 after answering -> skip all cards with same focus as one just answered
# 2 hotkey -> set card as already known, skip it, and all others with same focus
# 3 hotkey -> search for all cards with same focus (in browser)
# 4 in browser -> immediately learn selected cards
# 5 on show -> highlight morphemes within expression according to how well known

# config aliases
def CN(note, key): return cfg(key, note.mid)


def focusName(): return cfg('Field_FocusMorph')


def focus(n):
    focusValue = n[focusName()].strip()
    if focusValue == '':
        return []
    return [f.strip() for f in focusValue.split(',')]


def focusQuery(fieldName, focusMorphs):
    q = ' or '.join([r'"%s:re:(^|,|\s)%s($|,|\s)"' % (fieldName, re.escape(f)) for f in focusMorphs])
    if len(focusMorphs) > 0:
        q = '(%s)' % q
    return q


########## handle skipping for 1-2
# focus morph -> ids of the cards through which it was seen
seenMorphs = {}


def isSeen(focusMorph):
    """A morph only counts as seen while one of those cards is still answered or marked as known, so that
    undoing the answer or the mark also forgets the morph"""
    for card_id in seenMorphs.get(focusMorph, ()):
        try:
            card = mw.col.get_card(card_id)
        except NotFoundError:
            continue
        if card.type != CARD_TYPE_NEW or card.note().has_tag(cfg('Tag_AlreadyKnown')):
            return True
    return False


# notices about the card just handled, repeated with the "skipped" notice so that it does not hide them
pendingNotices = []


def markFocusSeen(self, card):
    """Mark a focusMorph as already seen so future new cards with the same focus
    will be skipped. Also prints number of cards to be skipped if enabled"""
    try:
        focusMorphs = focus(card.note())
    except KeyError:
        return

    if len(focusMorphs) == 0:
        return

    for f in focusMorphs:
        seenMorphs.setdefault(f, set()).add(card.id)
    q = focusQuery(focusName(), focusMorphs)
    num_skipped = len(self.mw.col.find_notes(q)) - 1
    skipping = cfg('next new card feature', None, mw.col.decks.get_current_id())
    if num_skipped and skipping and cfg('print number of alternatives skipped'):
        notice = '%d alternatives will be skipped' % num_skipped
        pendingNotices.append(notice)
        tooltip(notice)


def shouldSkip(card):
    """Whether this new card should be buried instead of being shown"""
    def C(key): return cfg(key, None, mw.col.decks.get_current_id())

    if card.type != CARD_TYPE_NEW or not C('next new card feature'):
        return False

    note = card.note()

    # find the right morphemizer for this note, so we can apply model-dependent options (modify off == disable
    # skip feature)
    from .util import getFilter
    note_filter = getFilter(note)

    # this note is not configured in any filter -> proceed like normal without MorphMan-plugin
    # the deck should not be modified -> the user probably doesn't want the 'skip mature' feature
    if note_filter is None or not note_filter['Modify']:
        return False

    # get the focus morph
    try:
        focus_morphs = focus(note)  # field contains either the focusMorph or is empty
    except KeyError:
        tooltip('Encountered card without the \'focus morph\' field configured in the preferences. Please check '
                'your MorphMan settings and note models.')
        return False  # card has no focusMorph field -> undefined behavior -> just proceed like normal

    # evaluate all conditions, on which this card might be skipped/buried
    is_comprehension_card = note.has_tag(cfg('Tag_Comprehension'))
    is_fresh_vocab = note.has_tag(cfg('Tag_Fresh'))
    is_already_known = note.has_tag(cfg('Tag_AlreadyKnown'))

    skip_comprehension = cfg('Option_SkipComprehensionCards')
    skip_fresh = cfg('Option_SkipFreshVocabCards')
    skip_focus_morph_seen_today = cfg('Option_SkipFocusMorphSeenToday')

    return any([
        is_comprehension_card and skip_comprehension,
        is_fresh_vocab and skip_fresh,
        is_already_known,  # the user requested that the vocabulary does not have to be shown
        skip_focus_morph_seen_today and any([isSeen(f) for f in focus_morphs]),  # we already learned that/saw that today
    ])


def buryWithoutUndoStep(card):
    """Bury a skipped card, folding the bury into the previous undo step. Otherwise undo would only unbury the
    card, which would immediately be skipped and buried again."""
    last_step = mw.col.undo_status().last_step
    mw.col.sched.bury_cards([card.id])
    if last_step:
        try:
            mw.col.merge_undo_entries(last_step)
        except Exception:  # the previous step is no longer available, keep the bury as its own step
            pass


def my_getNextCard(self, _old):
    """Keep fetching the next card, burying new cards which MorphMan wants skipped"""
    skipped = 0
    while True:
        _old(self)
        if not self.card or not shouldSkip(self.card):
            break
        buryWithoutUndoStep(self.card)
        self.card = None
        skipped += 1

    if skipped and cfg('print number of skipped cards'):
        notice = 'Skipped %d new card%s' % (skipped, '' if skipped == 1 else 's')
        tooltip('<br>'.join(pendingNotices + [notice]))
    pendingNotices.clear()


reviewer.Reviewer._get_next_v3_card = wrap(reviewer.Reviewer._get_next_v3_card, my_getNextCard, 'around')


########## 1 - after learning a new focus morph, don't learn new cards with the same focus
def my_reviewer_didAnswerCard(rev, card, ease):  # 1
    # type: (reviewer.Reviewer, Card, int) -> None
    if CN(card.note(), 'auto skip alternatives'):
        markFocusSeen(rev, card)


gui_hooks.reviewer_did_answer_card.append(my_reviewer_didAnswerCard)


########## 2 - set current card's focus morph as already known and skip alternatives
def setKnownAndSkip(self):  # 2
    # type: (reviewer.Reviewer) -> None
    """Set card as alreadyKnown and skip along with all other cards with same focusMorph.
    Useful if you see a focusMorph you already know from external knowledge
    """

    undo_entry = self.mw.col.add_custom_undo_entry("Set already known focus morph")
    n = self.card.note()
    n.add_tag(cfg('Tag_AlreadyKnown'))
    self.mw.col.update_note(n)
    self.mw.col.merge_undo_entries(undo_entry)
    markFocusSeen(self, self.card)

    # skip card
    self.nextCard()


########## 3 - search in browser for cards with same focus
def browseSameFocus(self):  # 3
    """Opens browser and displays all notes with the same focus morph.
    Useful to quickly find alternative notes to learn focus from"""
    try:
        n = self.card.note()
        focusMorphs = focus(n)
        if len(focusMorphs) == 0:
            return

        q = focusQuery(focusName(), focusMorphs)
        b = dialogs.open('Browser', self.mw)
        b.search_for(q)
    except KeyError:
        pass


########## set keybindings for 2-3
def my_reviewer_shortcutKeys(self):
    key_browse, key_skip = cfg('browse same focus key'), cfg('set known and skip key')
    keys = original_shortcutKeys(self)
    for key, action in ((key_browse, browseSameFocus), (key_skip, setKnownAndSkip)):
        if key:  # an empty key means the shortcut was removed in the preferences
            keys.append((key, lambda action=action: action(self)))
    return keys


original_shortcutKeys = reviewer.Reviewer._shortcutKeys
reviewer.Reviewer._shortcutKeys = my_reviewer_shortcutKeys


########## 4 - highlight morphemes using morphHighlight

def highlight(txt: str, field, filter: str, ctx) -> str:
    """When a field is marked with the 'focusMorph' command, we format it by
    wrapping all the morphemes in <span>s with attributes set to its maturity"""

    print("morphHighlight filter %s" % filter)
    if filter != "morphHighlight":
        return txt

    from .util import getFilter
    from .morphemizer import getMorphemizerByName
    from .morphemes import getMorphemes

    # must avoid formatting a smaller morph that is contained in a bigger morph
    # => do largest subs first and don't sub anything already in <span>
    def nonSpanSub(sub, repl, string):
        return ''.join(re.sub(sub, repl, s, flags=re.IGNORECASE) if not s.startswith('<span') else s for s in
                       re.split('(<span.*?</span>)', string))

    frequency_list_path = cfg('path_frequency')
    try:
        with codecs.open(frequency_list_path, encoding='utf-8') as f:
            frequency_list = [line.strip().split('\t')[0] for line in f.readlines()]
    except:
        frequency_list = []

    priority_db = main.MorphDb(cfg('path_priority'), ignoreErrors=True).db

    note = ctx.note()
    tags = note.tags
    filter = getFilter(note)
    if filter is None:
        return txt
    morphemizer = getMorphemizerByName(filter['Morphemizer'])
    if morphemizer is None:
        return txt

    ms = getMorphemes(morphemizer, txt, tags)

    proper_nouns_known = cfg('Option_ProperNounsAlreadyKnown')

    for m in sorted(ms, key=lambda x: len(x.inflected), reverse=True):  # largest subs first
        locs = allDb().getMatchingLocs(m)
        mat = max(loc.maturity for loc in locs) if locs else 0

        if proper_nouns_known and m.isProperNoun():
            mtype = 'mature'
        elif mat >= cfg('threshold_mature'):
            mtype = 'mature'
        elif mat >= cfg('threshold_known'):
            mtype = 'known'
        elif mat >= cfg('threshold_seen'):
            mtype = 'seen'
        else:
            mtype = 'unknown'

        priority = 'true' if m in priority_db else 'false'

        focus_morph_string = m.show().split()[0]
        frequency = 'true' if focus_morph_string in frequency_list else 'false'

        repl = '<span class="morphHighlight" mtype="{mtype}" priority="{priority}" frequency="{frequency}" mat="{mat}">\\1</span>'.format(
            mtype=mtype,
            priority=priority,
            frequency=frequency,
            mat=mat
        )
        txt = nonSpanSub('(%s)' % m.inflected, repl, txt)
    return txt

hooks.field_filter.append(highlight)
