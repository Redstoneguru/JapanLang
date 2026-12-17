"""Real words a free-trial visitor can read with the kana they just learned.

After each set of trial cards, the sign-up pop-up shows one word made only from kana
learned so far, using at least one from the newest set (static/js/first_word.js picks it).
Manga sound effects come first: reading one is the moment this site is about.
The cards run in gojūon order (あいうえお, かきくけこ, …), so every word here uses kana from
the first four sets only (あ to と, no dakuten or long marks).
"""

from flashcards.management.commands.seed_decks import to_katakana

# (hiragana, romaji, meaning): manga sound effects, shown in hiragana and katakana.
SOUNDS = [
    ("おいおい", "oi oi", "“Hey, hey!” (calling out)"),
    ("うきうき", "uki uki", "bubbling with excitement"),
    ("くすくす", "kusu kusu", "giggling"),
    ("こそこそ", "koso koso", "sneaking around"),
    ("さくさく", "saku saku", "crunching"),
    ("ちくちく", "chiku chiku", "prickling, stinging"),
    ("てくてく", "teku teku", "trudging along on foot"),
]

WORDS = [
    ("あい", "ai", "love"), ("うえ", "ue", "up, above"), ("いえ", "ie", "house"), ("あお", "ao", "blue"),
    ("かお", "kao", "face"), ("あか", "aka", "red"), ("いけ", "ike", "pond"), ("ここ", "koko", "here"),
    ("すし", "sushi", "sushi"), ("かさ", "kasa", "umbrella"), ("あさ", "asa", "morning"), ("せかい", "sekai", "world"),
    ("たこ", "tako", "octopus"), ("くつ", "kutsu", "shoes"), ("ちかてつ", "chikatetsu", "subway"),
    ("とけい", "tokei", "clock"),
]

KATAKANA_WORDS = [
    ("ココア", "kokoa", "cocoa"), ("アイス", "aisu", "ice cream"), ("キス", "kisu", "kiss"), ("テスト", "tesuto", "test"),
]


def _entry(text: str, romaji: str, meaning: str, sound: bool) -> dict:
    return {"text": text, "romaji": romaji, "meaning": meaning, "sound": sound}


def first_words() -> list[dict]:
    """Every word, best first: sound effects (hiragana, then katakana), then plain words."""
    sounds = [_entry(t, r, m, True) for t, r, m in SOUNDS]
    sounds += [_entry(to_katakana(t), r, m, True) for t, r, m in SOUNDS]
    words = [_entry(t, r, m, False) for t, r, m in WORDS + KATAKANA_WORDS]
    return sounds + words
