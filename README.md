# MorphMan26

MorphMan26 is a fork of [MorphMan](https://github.com/kaegi/MorphMan) by kaegi and contributors, updated for
**Anki 26**. It is an Anki add-on which tracks the words you know and reorders your new cards, so that you learn
sentences with exactly one unknown word ([i+1](https://massimmersionapproach.com/table-of-contents/anki/morphman/#glossary)).
Inside Anki the add-on is still called MorphMan.

## New and improved

- **Works with current Anki.** Recalc runs in the background and can be undone as one step.
- **Improved Settings** New options, better explanations, buttons to restore default values.
- **Dictionaries (Japanese).** Import Yomitan `.zip` files such as JMdict and JMnedict for better recognition of long expressions and names.
- **Card readings (Japanese).** Use the reading from your cards (furigana, ruby or kana) so words with multiple readings are accurately recognized.
- **Better matching (Japanese).** Words MeCab does not know are kept; optionally, words written the same count as one.
- **Readability Analyzer.** Clearer tables, progress display, and automatic conversion of frequency lists imports.
- **Frequency and priority words.** Import them from text files in the Preferences window.

## Installation

1. Disable or remove the original MorphMan add-on.
2. Put this folder into Anki's add-on folder as `addons21/MorphMan`, or choose the .zip in _Tools > Add-ons > Install from file_.
3. Restart Anki. MorphMan appears under _Tools_.

Coming from MorphMan: your settings, fields, tags and the databases in your profile's `dbs` folder (including
`priority.db`, `external.db` and `frequency.txt`) are used as before.

## Getting started (First time users)

**Back up your collection first:** Recalc rewrites fields, tags and the order of new cards.

1. Add the field `MorphMan_FocusMorph` to your note types. The other fields under _Preferences > Extra Fields_ are
   optional.
2. In _Tools > MorphMan > Preferences > Note Filter_, choose your note type, the field with your text and a
   morphemizer, and tick **Read?** and **Modify?**.
3. Run _Tools > MorphMan > Recalc_.
