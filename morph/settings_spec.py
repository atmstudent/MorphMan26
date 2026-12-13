# -*- coding: utf-8 -*-
"""Every option shown in the Preferences window (except the note filter table).

The dialog builds, loads, saves and restores its widgets from this table. Defaults live in config.py, or in
preferences.jcfg_default() for the older options."""
from collections import namedtuple

from .dictionaries import LEVELS

# kind: 'bool', 'text', 'list' (comma separated), 'int', 'float', 'duration' (stored in days), 'key' (shortcut),
# 'choice' (of the (value, text) pairs in choices), 'dictionaries' (the imported ones)
Setting = namedtuple('Setting', ['key', 'tab', 'group', 'label', 'kind', 'description', 'choices'], defaults=[None])

FIELDS = 'Extra Fields'
TAGS = 'Tags'
REVIEWING = 'Reviewing'
PARSING = 'Parsing'
ORDER = 'Card Order'
SHORTCUTS = 'Shortcuts'
TABS = [FIELDS, PARSING, ORDER, REVIEWING, TAGS, SHORTCUTS]

TAB_INTROS = {
    FIELDS: 'MorphMan calls the words it finds "morphs". On each Recalc, it writes into these fields of your notes. Enter the field names used by your note '
            'types. The focus morph field is required in every note type; the others are optional and are skipped if a '
            'note type does not have them.',
    TAGS: 'MorphMan adds and removes these tags on your notes. Use names that you do not use for anything else.',
    REVIEWING: 'What happens while you study. Skipped cards are buried until the next day, not deleted.',
    PARSING: 'How text is read and which words count. Changes apply at the next Recalc.',
    ORDER: 'MorphMan gives every note an index from its unknown words, sentence length and word usefulness, and '
           'studies new cards from the lowest index up. Changes apply at the next Recalc.',
    SHORTCUTS: 'Click a box and press the new key combination. Clear a box to remove the shortcut.',
}


# the "?" of the note filter table, which is not built from SETTINGS
FILTER_HELP = [
    (None, 'Start here: choose which notes MorphMan reads and in which fields it looks for words, then run '
           'Recalc. A note matching several filters uses the first one in the list.'),
    ('Note type', 'The filter applies to notes of this note type.'),
    ('Tags', 'The filter only applies to notes which have all of these tags. Leave empty for no restriction. '
             'Separate several tags with commas.'),
    ('Fields', 'The fields which are read. Separate several fields with commas.'),
    ('Morphemizer', 'How text is split into words. Choose the one for your language.'),
    ('Read?', 'Count the words of these notes.'),
    ('Modify?', 'Also write tags, fields and new card order to these notes.'),
]

TAG_KEYS = [
    'Tag_Vocab', 'Tag_Comprehension', 'Tag_Fresh', 'Tag_NotReady', 'Tag_AlreadyKnown', 'Tag_Priority',
    'Tag_Frequency', 'Tag_TooShort', 'Tag_TooLong']

# options which do nothing while the given option is off
DEPENDENTS = {
    'Option_SetNotRequiredTags': ['Tag_Priority', 'Tag_Frequency', 'Tag_TooShort', 'Tag_TooLong'],
    'next new card feature': [
        'Option_SkipComprehensionCards', 'Option_SkipFreshVocabCards', 'Option_SkipFocusMorphSeenToday',
        'auto skip alternatives', 'print number of alternatives skipped', 'print number of skipped cards'],
}


def _s(tab, group, key, label, kind, description, choices=None):
    return Setting(key, tab, group, label, kind, description, choices)


SETTINGS = [
    _s(FIELDS, 'Fields', 'Field_FocusMorph', 'Focus morph (required)', 'text',
       'The unknown word of a new card with exactly one (several are listed if there are more).'),
    _s(FIELDS, 'Fields', 'Field_FocusMorphPos', 'Focus morph part of speech', 'text',
       'Part of speech of the focus morph, for example noun or verb.'),
    _s(FIELDS, 'Fields', 'Field_MorphManIndex', 'MorphMan index', 'text',
       'How hard the card is; lower comes first. Also used as the due position of new cards.'),
    _s(FIELDS, 'Fields', 'Field_Unknowns', 'Unknown words', 'text', 'List of the words you do not know yet.'),
    _s(FIELDS, 'Fields', 'Field_UnknownMorphCount', 'Unknown count', 'text', 'Number of unknown words on the note.'),
    _s(FIELDS, 'Fields', 'Field_Unmatures', 'Unmature words', 'text', 'List of the words that are not mature yet.'),
    _s(FIELDS, 'Fields', 'Field_UnmatureMorphCount', 'Unmature count', 'text', 'Number of unmature words on the note.'),
    _s(FIELDS, 'Fields', 'Field_UnknownFreq', 'Unknown frequency', 'text',
       'How often, on average, the unknown words appear in your collection.'),

    _s(TAGS, 'Tags', 'Tag_Vocab', 'Vocabulary card', 'text', 'Exactly one unknown word: the best kind to learn next.'),
    _s(TAGS, 'Tags', 'Tag_Comprehension', 'Comprehension card', 'text', 'Only mature words: good for sentence practice.'),
    _s(TAGS, 'Tags', 'Tag_Fresh', 'Fresh vocabulary card', 'text',
       'No unknown words, but at least one that is not mature yet.'),
    _s(TAGS, 'Tags', 'Tag_NotReady', 'Not ready', 'text', 'Two or more unknown words.'),
    _s(TAGS, 'Tags', 'Tag_AlreadyKnown', 'Already known', 'text',
       'Add this tag (or press the "set known and skip" key) to treat all words on the note as mature at the next Recalc.'),
    _s(TAGS, 'Tags', 'Option_SetNotRequiredTags', 'Add the informational tags', 'bool',
       'Turn off to leave out the Priority, Frequency, Too short and Too long tags.\n'
       'Notes which have them lose them at the next Recalc.'),
    _s(TAGS, 'Tags', 'Tag_Priority', 'Priority', 'text', 'An unknown word is in priority.db.'),
    _s(TAGS, 'Tags', 'Tag_Frequency', 'Frequency', 'text', 'An unknown word is in frequency.txt.'),
    _s(TAGS, 'Tags', 'Tag_TooShort', 'Too short', 'text', 'Fewer words than the minimum good sentence length.'),
    _s(TAGS, 'Tags', 'Tag_TooLong', 'Too long', 'text', 'More words than the maximum good sentence length.'),

    _s(REVIEWING, 'Skipping new cards', 'next new card feature', 'Skip new cards you do not need', 'bool',
       'Master switch. When off, new cards are never skipped and the options that depend on this are greyed out.'),
    _s(REVIEWING, 'Skipping new cards', 'Option_SkipComprehensionCards', 'Skip comprehension cards', 'bool',
       'Skip cards whose words are all mature. They practise reading but teach no new word.'),
    _s(REVIEWING, 'Skipping new cards', 'Option_SkipFreshVocabCards', 'Skip cards with only fresh vocabulary', 'bool',
       'Skip cards with no unknown word, so you get on to the next card with a new word.'),
    _s(REVIEWING, 'Skipping new cards', 'Option_SkipFocusMorphSeenToday', 'Skip focus morphs already seen', 'bool',
       'Skip a new card if you already studied its focus morph since Anki was started.'),
    _s(REVIEWING, 'Skipping new cards', 'auto skip alternatives', 'Remember focus morphs you answer', 'bool',
       'After you answer a card, count its focus morph as seen. Needed for the option above to apply to answered cards.'),
    _s(REVIEWING, 'Notices', 'print number of alternatives skipped', 'Say how many alternatives will be skipped', 'bool',
       'Show a short notice when other cards share the focus morph you just learned.'),
    _s(REVIEWING, 'Notices', 'print number of skipped cards', 'Say how many cards were skipped', 'bool',
       'Show a short notice when MorphMan buries new cards to get to the next one.'),
    _s(REVIEWING, 'Browser "Batch Play"', 'batch media fields', 'Media fields', 'list',
       'Field names to look in for audio or video, separated by commas. The first one found on a note is played.'),

    _s(PARSING, 'Words', 'Option_ProperNounsAlreadyKnown', 'Treat proper nouns as known', 'bool',
       'Names of people and places do not count as unknown words. Currently works for Japanese only.'),
    _s(PARSING, 'Words', 'Option_IgnoreGrammarPosition', 'Ignore part of speech', 'bool',
       'Mainly for Japanese; it does nothing for languages with spaces. You do not need this for verb forms: '
       '行かない is read as 行く + ない, and you learn the ending ない once for all verbs.\n'
       'This option only merges words which are written and read the same but have different parts of speech. For '
       'example, the ending ない in 行かない and the adjective ない in お金がない ("I have no money").\n'
       'Off: they are two words, each learned separately.\n'
       'On: learning either makes both known. A few more cards become ready, but a use you have not really learned '
       'can be counted as known.'),
    _s(PARSING, 'Words', 'Option_IgnoreReading', 'Same spelling is the same word', 'bool',
       'MeCab, which splits Japanese text, can read a word differently inside a compound: 箱 is ばこ in 弁当箱, and '
       '袋 is ぶくろ in ゴミ袋. A card with 箱 or 袋 alone then does not make these known.\n'
       'Off: a different reading or part of speech makes a different word.\n'
       'On: only the spelling counts, so this also ignores the part of speech. Words which really differ, such as '
       '方 read かた or ほう, then become known together.'),
    _s(PARSING, 'Words', 'Option_IgnoreSuspendedLeeches', 'Ignore suspended leeches', 'bool',
       'A leech is a card you keep forgetting, which Anki tags "leech" and can suspend. On: words on suspended '
       'leeches no longer count as learned, so other cards with those words are offered again. Off: they count '
       'according to their interval. Cards you suspended for other reasons count either way.'),
    _s(PARSING, 'Card readings (Japanese)', 'Option_ReadingFields', 'Reading fields', 'list',
       'Fields of your notes which give the reading, such as Reading or Kana. Separate several with commas. MorphMan '
       'then uses the reading on the card instead of guessing it, so a card with 辛[から]い makes からい known, not '
       'つらい. Texts you analyze have no readings, so there it is still guessed.\n'
       'Understood are furigana like 漢字[かんじ], HTML ruby, and plain kana.\n'
       'Leave empty to keep the guesses. Applies at the next Recalc.'),
    _s(PARSING, 'Dictionaries (Japanese)', 'Option_Dictionaries', 'Read dictionary entries as one word',
       'dictionaries',
       'MeCab splits many expressions and names into pieces, such as 手に入れる into three words. Where the pieces '
       'together are an entry of one of these dictionaries, they count as one word, which is new until you learn it. '
       'Add Yomitan .zip files (for example JMdict for expressions and JMnedict for names) or a text file with one '
       'word per line, which is always joined.'),
    _s(PARSING, 'Dictionaries (Japanese)', 'Option_DictionaryStrictness', 'Which entries to join', 'choice',
       'From the strictest: the first leaves endings like される apart; the last also joins particles and verb '
       'endings, which gives many more words to learn. Names are only joined where MeCab sees a name or a word it '
       'does not know.', LEVELS),

    _s(PARSING, 'Text in brackets', 'Option_IgnoreBracketContents', 'Ignore text in [ ]', 'bool',
       'For example furigana readings, pitch accent and [sound:...] tags. "Reading fields" still reads the '
       'furigana of the fields named there.'),
    _s(PARSING, 'Text in brackets', 'Option_IgnoreSlimRoundBracketContents', 'Ignore text in ( )', 'bool',
       'For example character names or readings in scripts.'),
    _s(PARSING, 'Text in brackets', 'Option_IgnoreRoundBracketContents', 'Ignore text in Japanese wide （ ）', 'bool',
       'The same, for the wide brackets used in Japanese text.'),
    _s(PARSING, 'Importing text files', 'text file import maturity', 'Interval for imported words (days)', 'int',
       'Used by "Extract morphemes from file" in the Database Manager. Words from a text file have no cards, so they '
       'are saved as if you had a card for each with this interval, which decides how well you know them. Above the '
       '"mature" interval (21 days unless you changed it) they count as mature; a lower number makes them only known; '
       '0 leaves them unknown. This affects files you extract from now on.'),

    _s(ORDER, 'When is a word known?', 'threshold_known', 'Known after an interval of', 'duration',
       'A word is known once a card containing it has a longer interval than this. Keep it at a few seconds to count '
       'cards still in learning.'),
    _s(ORDER, 'When is a word known?', 'threshold_mature', 'Mature after an interval of', 'duration',
       'Longer than this and the word is mature. Anki itself uses 21 days.'),
    _s(ORDER, 'When is a word known?', 'threshold_seen', 'Seen after an interval of', 'duration',
       'Only used for seen.db and for highlighting words on cards.'),
    _s(ORDER, 'When is a word known?', 'ignore maturity', 'Ignore card intervals', 'bool',
       'Treat your cards as never reviewed, so only the "already known" tag and external.db make words known.'),
    _s(ORDER, 'New card order', 'set due based on mmi', 'Reorder new cards', 'bool',
       'Set the due position of new cards to the MorphMan index. Turn off to keep your own order.'),
    _s(ORDER, 'New card order', 'Option_AlwaysPrioritizeFrequencyMorphs', 'Always put listed words first', 'bool',
       'Show cards with words from frequency.txt or priority.db first, even if they have more than one unknown word.'),
    _s(ORDER, 'New card order', 'only update k+2 and below', 'Leave hard notes untouched', 'bool',
       'Do not update notes with three or more unknown words. Fewer notes change, so syncing is lighter.'),
    _s(ORDER, 'Frequency and priority words', 'Option_EstimateExpressionFrequency',
       'Estimate the frequency of expressions', 'bool',
       'Expressions from your dictionaries are rarely in frequency lists, and then rank as if nobody used them.\n'
       'On: such an expression ranks like the rarest word it is made of, both here and in the Readability '
       'Analyzer. An expression is never more common than that, but may be much rarer.'),
    _s(ORDER, 'Sentence length', 'min good sentence length', 'Minimum good length (words)', 'int',
       'Shorter sentences are ranked later. Every different word counts once; in Japanese, particles and verb '
       'endings are words too.'),
    _s(ORDER, 'Sentence length', 'max good sentence length', 'Maximum good length (words)', 'int',
       'Longer sentences are ranked later (1000 index points per extra word, up to 9000). Counted the same way: a '
       '17-character Japanese sentence is about 11 words.'),
    _s(ORDER, 'Bonuses (higher means studied sooner)', 'frequency.txt bonus', 'Frequency list bonus', 'int',
       'Given in full for the first word in frequency.txt, shrinking to almost nothing for the last.'),
    _s(ORDER, 'Bonuses (higher means studied sooner)', 'priority.db weight', 'Priority word bonus', 'int',
       'Added for each unknown word found in priority.db.'),
    _s(ORDER, 'Bonuses (higher means studied sooner)', 'reinforce new vocab weight', 'Reinforcement bonus', 'float',
       'Added for each word on the card that you know but that is not mature yet.'),
    _s(ORDER, 'Bonuses (higher means studied sooner)', 'verb bonus', 'Verb bonus', 'int',
       'Added if an unknown word is a verb. Japanese only.'),
    _s(ORDER, 'Bonuses (higher means studied sooner)', 'no priority penalty', 'Unlisted word penalty', 'int',
       'Pushes back cards with no unknown word in either list. Only applies with "Always put listed words first".'),

    _s(SHORTCUTS, 'While reviewing and in the browser', 'browse same focus key', 'Browse same focus morph', 'key',
       'Open the browser with all notes that share the focus morph.'),
    _s(SHORTCUTS, 'While reviewing and in the browser', 'set known and skip key', 'Set known and skip', 'key',
       'Tag the note as already known and move on.'),
    _s(SHORTCUTS, 'In the browser', 'set view morphemes key', 'View morphemes', 'key', 'List the words of the selected notes.'),
    _s(SHORTCUTS, 'In the browser', 'set extract morphemes key', 'Extract morphemes', 'key',
       'Save the words of the selected notes to a .db file.'),
    _s(SHORTCUTS, 'In the browser', 'set learn now key', 'Learn now', 'key',
       'Move the selected new cards to the front of the new queue.'),
    _s(SHORTCUTS, 'In the browser', 'set mass tagger key', 'Mass tagger', 'key',
       'Tag selected notes that contain words from a .db file.'),
    _s(SHORTCUTS, 'In the browser', 'set bold unknowns key', 'Bold unknown words', 'key',
       'Make the unknown words on the selected notes bold.'),
    _s(SHORTCUTS, 'In the browser', 'set batch play key', 'Batch play', 'key', 'Play the media of the selected notes.'),
    _s(SHORTCUTS, 'MorphMan menu', 'set recalc key', 'Recalc', 'key', 'Recalculate databases, fields and card order.'),
    _s(SHORTCUTS, 'MorphMan menu', 'set preferences key', 'Preferences', 'key', 'Open this window.'),
    _s(SHORTCUTS, 'MorphMan menu', 'set database manager key', 'Database Manager', 'key', 'Compare and build .db files.'),
    _s(SHORTCUTS, 'MorphMan menu', 'set readability key', 'Readability Analyzer', 'key', 'Analyse texts and subtitles.'),
]
