# MorphMan

MorphMan is an Anki addon that tracks what words you know, and utilizes that information to optimally reorder language cards. This
**greatly** optimizes your learning queue, as you will only see sentences with exactly one unknown word (see
[i+1 principle](https://massimmersionapproach.com/table-of-contents/anki/morphman/#glossary) for a more detailed explanation).

# Installation

This version is for **Anki 26.09**. It is not the version published on AnkiWeb, which does not work with current Anki.

Put this folder into Anki's add-on folder (in Anki: _Tools -> Add-ons -> View Files_) as `addons21/MorphMan`, then
restart Anki. MorphMan appears as a submenu under _Tools_.

Back up your collection before the first Recalc: it rewrites fields, tags and the order of new cards.

# Usage

1. Add the field `MorphMan_FocusMorph` to your note types. The other fields listed under _Preferences -> Extra Fields_
   are optional.
2. Choose note types, fields and a morphemizer under _Tools -> MorphMan -> Preferences -> Note Filter_.
3. Run _Tools -> MorphMan -> Recalc_. It runs in the background and can be undone as one step.

Every option is explained in the Preferences window. File paths and database switches can only be changed in
`morph/config.py`, which also allows overrides per profile, note type and deck. A value saved in the Preferences window
takes priority over the default in that file, but not over an override.

The Readability Analyzer's Master Frequency List can be MorphMan's `instance_freq_report.txt`, a word count report
(count, word, rank, rank, %, total %, part of speech; tab separated) or one word per line, most common first.
The last two are converted on every analysis; **Convert and load** saves the result next to the list as `..._morphman.txt`.

For Japanese, you can import dictionaries under **Preferences > Parsing**: Yomitan `.zip` files (such as JMdict and
JMnedict) or a text file with one word per line. Where the pieces MeCab splits a text into together are an entry, they
count as one word. A setting chooses how strictly this is done. Run Recalc after changing either.

Under **Preferences > Parsing > Card readings**, name the fields which give the reading of your words (furigana like
`漢字[かんじ]`, HTML ruby or plain kana). MorphMan then uses it instead of MeCab's guess.

**Preferences > Card Order > Frequency and priority words** imports `frequency.txt` (words in the order to learn them)
and `priority.db` (words which get a bonus) from text files.

MorphMan supports the following languages:

- languages with spaces: **English**, **Russian**, **Spanish**, **Korean**, **Hindi**, **etc.**
- **Japanese**: uses MeCab from the _[Japanese Support](https://ankiweb.net/shared/info/3918629684)_ add-on if it is
  installed, otherwise the copy included with MorphMan, otherwise a `mecab` installed on your system.
- **Chinese**: included.
- **CJK Characters**: splits sentences into characters and keeps the Chinese-Japanese-Korean ideographs.

See Matt VS Japan's [video tutorial](https://www.youtube.com/watch?v=dVReg8_XnyA)
and accompanying [blog post](https://web.archive.org/web/20201220134610/https://massimmersionapproach.com/table-of-contents/anki/morphman/).
See the [MorphMan wiki](https://github.com/kaegi/MorphMan/wiki) for more information.

# Development
- Set up a virtual environment with the Anki packages:
    ```
    python3.13 -m venv pyenv
    source pyenv/bin/activate
    python -m pip install anki==26.9.5 aqt==26.9.5 PyQt6 PyQt6-WebEngine pylint
    export PYTHONPATH=./
    ```
- Run tests: `python test.py`
- Rebuild the Qt Designer files with `python scripts/build_ui.py`
- Install the git commit hook which runs the tests and pylint with `scripts/setup_dev.sh`
