from .morph.util import *
import anki.stats
from anki.hooks import addHook, wrap

import importlib


_recalcRunning = False


def recalcRunning():
    return _recalcRunning


def _onRecalcDone():
    global _recalcRunning
    _recalcRunning = False


def onMorphManRecalc():
    global _recalcRunning
    if _recalcRunning:  # reloading the module now would disturb the running Recalc
        return

    from .morph import main
    importlib.reload(main)
    _recalcRunning = True
    main.main(on_done=_onRecalcDone)


def onMorphManManager():
    mw.toolbar.draw()
    from .morph import manager
    importlib.reload(manager)
    manager.main()


def onMorphManReadability():
    mw.toolbar.draw()
    from .morph import readability
    importlib.reload(readability)
    readability.main()


def onMorphManPreferences():
    from .morph import preferencesDialog
    importlib.reload(preferencesDialog)
    preferencesDialog.main()

def morphGraphsWrapper(*args, **kwargs):
    from .morph import graphs
    importlib.reload(graphs)
    return graphs.morphGraphs(args, kwargs)


def main():
    # Add MorphMan submenu
    morphmanSubMenu = QMenu("MorphMan", mw)
    mw.form.menuTools.addMenu(morphmanSubMenu)

    # Add recalculate menu button
    a = QAction('&Recalc', mw)
    a.setStatusTip("Recalculate all.db, note fields, and new card ordering")
    menuActions['set recalc key'] = a
    a.triggered.connect(onMorphManRecalc)
    morphmanSubMenu.addAction(a)

    # Add gui preferences menu button
    a = QAction('&Preferences', mw)
    a.setStatusTip("Change inspected cards, fields and tags")
    menuActions['set preferences key'] = a
    a.triggered.connect(onMorphManPreferences)
    morphmanSubMenu.addAction(a)

    # Add gui manager menu button
    a = QAction('&Database Manager', mw)
    a.setStatusTip(
        "Open gui manager to inspect, compare, and analyze MorphMan DBs")
    menuActions['set database manager key'] = a
    a.triggered.connect(onMorphManManager)
    morphmanSubMenu.addAction(a)

    # Add readability tool menu button
    a = QAction('Readability &Analyzer', mw)
    a.setStatusTip("Check readability and build frequency lists")
    menuActions['set readability key'] = a
    a.triggered.connect(onMorphManReadability)
    morphmanSubMenu.addAction(a)

    # ToDo: remove this pylint disable. These imports are here because they have Anki
    #   addHooks to initialize the UI. It would be better to initialize all Anki UI
    #   in one single place with explicit call to reveal true intention.
    # pylint: disable=W0611
    from .morph.browser import viewMorphemes
    from .morph.browser import extractMorphemes
    from .morph.browser import batchPlay
    from .morph.browser import massTagger
    from .morph.browser import learnNow
    from .morph.browser import boldUnknowns
    from .morph.browser import browseMorph
    from .morph.browser import alreadyKnownTagger
    from .morph import newMorphHelper
    from .morph import stats

    # the shortcuts are preferences, which are only available once a profile is loaded
    addHook('profileLoaded', applyMenuShortcuts)


    anki.stats.CollectionStats.easeGraph = \
        wrap(anki.stats.CollectionStats.easeGraph, morphGraphsWrapper, pos="")


main()
