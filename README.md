# MorphMan26

MorphMan26 is a fork of [MorphMan](https://github.com/kaegi/MorphMan) by kaegi and contributors, updated for
**Anki 26.09**. It is an Anki add-on which tracks the words you know and reorders your new cards, so that you learn
sentences with exactly one unknown word ([i+1](https://massimmersionapproach.com/table-of-contents/anki/morphman/#glossary)).
Inside Anki the add-on is still called MorphMan.

## New and improved

- **Works with current Anki.** Recalc runs in the background and can be undone as one step.
- **Settings in one place.** Options which needed editing a file are in the Preferences window, each section with a
  "?" explaining it, and a button to restore the default.
- **Dictionaries (Japanese).** Import Yomitan `.zip` files such as JMdict and JMnedict, so that expressions and names
  count as one word.
- **Card readings (Japanese).** Use the reading from your cards (furigana, ruby or kana) instead of a guess.
- **Better matching (Japanese).** Words MeCab does not know are kept; optionally, words written the same count as one.
- **Readability Analyzer.** Clearer tables, progress display, and word lists or word count reports as frequency lists.
- **Frequency and priority words.** Import them from text files in the Preferences window.

## Installation

1. Disable or remove the original MorphMan add-on.
2. Put this folder into Anki's add-on folder as `addons21/MorphMan` (in Anki: _Tools > Add-ons > View Files_).
3. Restart Anki. MorphMan appears under _Tools_.

Coming from MorphMan: your settings, fields, tags and the databases in your profile's `dbs` folder (including
`priority.db`, `external.db` and `frequency.txt`) are used as before.

## Getting started

**Back up your collection first:** Recalc rewrites fields, tags and the order of new cards.

1. Add the field `MorphMan_FocusMorph` to your note types. The other fields under _Preferences > Extra Fields_ are
   optional.
2. In _Tools > MorphMan > Preferences > Note Filter_, choose your note type, the field with your text and a
   morphemizer, and tick **Read?** and **Modify?**.
3. Run _Tools > MorphMan > Recalc_.

## Languages

- **Japanese:** uses MeCab from the [Japanese Support](https://ankiweb.net/shared/info/3918629684) add-on if
  installed, otherwise the included copy or a system `mecab`.
- **Chinese:** included.
- **Languages with spaces** (English, Spanish, Korean and others). Word forms are counted separately.
- **CJK characters:** counts single characters.

File paths and database switches can only be changed in `morph/config.py`.

## Development

```
python3.13 -m venv pyenv
source pyenv/bin/activate
python -m pip install anki==26.9.5 aqt==26.9.5 PyQt6 PyQt6-WebEngine pylint
PYTHONPATH=./ python test.py
```

`python scripts/build_ui.py` rebuilds the Qt Designer files.

## License

See [LICENSE](LICENSE).
