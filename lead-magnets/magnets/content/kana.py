"""Learn Hiragana in 7 Days: every basic hiragana with a memory trick, a day-by-day plan,
the lookalikes, the two marks that make 25 more sounds, combinations, and a reading test.

Each memory trick links the shape to the sound. Read it, look at the shape, say the sound.
"""


def kana(char, romaji, trick):
    return {"char": char, "romaji": romaji, "trick": trick}


def row(name, items):
    return {"name": name, "items": items}


VOWELS = row("Vowels", [
    kana("あ", "a", "A cross with a big loop: an apple on a stick. “Ah, an apple!”"),
    kana("い", "i", "Two eels swimming side by side: “ee-ls”."),
    kana("う", "u", "A mouth under a little hat, saying “oo”."),
    kana("え", "e", "A ninja dashing past. “Eh? Where did he go?”"),
    kana("お", "o", "Like あ, but the ball has bounced off to the side. “Oh!”"),
])
K_ROW = row("K", [
    kana("か", "ka", "A karate chop, with a spark flying off: “Ka!”"),
    kana("き", "ki", "It looks like an old key."),
    kana("く", "ku", "A cuckoo's open beak: “ku-ku”."),
    kana("け", "ke", "A keg with a tap on its side."),
    kana("こ", "ko", "Two koi carp swimming past each other."),
])
S_ROW = row("S", [
    kana("さ", "sa", "A key missing its top tooth. What a sad key."),
    kana("し", "shi", "A fishing hook. She caught a fish!"),
    kana("す", "su", "A swing with a loop in the rope: “suuu!”"),
    kana("せ", "se", "A mouth with one big tooth showing: “say cheese!”"),
    kana("そ", "so", "Thread zigzagging through cloth as you sew."),
])
T_ROW = row("T", [
    kana("た", "ta", "Squint and you can see the letters t and a."),
    kana("ち", "chi", "A cheerleader kicking one leg out."),
    kana("つ", "tsu", "One big tsunami wave."),
    kana("て", "te", "A capital T bent over by the wind."),
    kana("と", "to", "A toe with a splinter stuck in it."),
])
N_ROW = row("N", [
    kana("な", "na", "A cross with a knot tied next to it: “knot”."),
    kana("に", "ni", "A knee (the stick) next to two lines."),
    kana("ぬ", "nu", "Noodles on chopsticks, with a loop at the end."),
    kana("ね", "ne", "A cat (neko) curling its tail into a loop."),
    kana("の", "no", "One big swirl, like a “no entry” sign."),
])
H_ROW = row("H", [
    kana("は", "ha", "A stick next to a laughing face: “Ha!”"),
    kana("ひ", "hi", "A big grin: “hee hee”."),
    kana("ふ", "fu", "Mount Fuji with clouds puffing around it."),
    kana("へ", "he", "A little hill. “Hey, let's climb it!”"),
    kana("ほ", "ho", "Like は with an extra line: a bigger laugh, “ho ho!”"),
])
M_ROW = row("M", [
    kana("ま", "ma", "Mama with an apron, tied in a bow at the bottom."),
    kana("み", "mi", "It looks like the number 21. Me, at 21."),
    kana("む", "mu", "A cow with a horn and a swishing tail: “moo”."),
    kana("め", "me", "An eye (め means “eye”). Like ぬ, but no loop."),
    kana("も", "mo", "A fishing hook with two worms on it: “more worms!”"),
])
Y_ROW = row("Y", [
    kana("や", "ya", "A yak's head, with its big horn."),
    kana("ゆ", "yu", "A fish caught on a hook. You caught it!"),
    kana("よ", "yo", "A yo-yo hanging from a string."),
])
R_ROW = row("R", [
    kana("ら", "ra", "A rabbit sitting, one ear up."),
    kana("り", "ri", "Two reeds growing by a river."),
    kana("る", "ru", "A road with a roundabout (the loop) at the end."),
    kana("れ", "re", "A stick with a leg kicking out: “ready, kick!”"),
    kana("ろ", "ro", "Like る, but the road has no roundabout."),
])
W_ROW = row("W & N", [
    kana("わ", "wa", "Like ね, but the cat has lost its tail. “Wah!”"),
    kana("を", "o", "Someone tripping: \u201cwhoa!\u201d Mostly a particle, said \u201co\u201d."),
    kana("ん", "n", "Like a handwritten n. The only sound with no vowel."),
])

CHART = [VOWELS, K_ROW, S_ROW, T_ROW, N_ROW, H_ROW, M_ROW, Y_ROW, R_ROW, W_ROW]
COLUMNS = ("a", "i", "u", "e", "o")
GAPS = {"Y": (0, 2, 4), "W & N": (0, 4)}  # the columns these short rows fill (ん gets a row of its own)


def _grid_row(r) -> dict:
    """A chart row as 5 cells under a, i, u, e, o, with None where Japanese has no kana."""
    columns = GAPS.get(r["name"], range(5))
    cells = dict(zip(columns, r["items"]))
    return {"name": r["name"].split(" ")[0], "cells": [cells.get(i) for i in range(5)]}


CHART_GRID = [_grid_row(r) for r in CHART] + [{"name": "N", "cells": [W_ROW["items"][2], None, None, None, None]}]


def day(number, title, rows, goal):
    return {"number": number, "title": title, "rows": rows, "goal": goal,
            "count": sum(len(r["items"]) for r in rows)}


DAYS = [
    day(1, "Vowels and K", [VOWELS, K_ROW], "あいうえお and かきくけこ"),
    day(2, "S and T", [S_ROW, T_ROW], "Watch for shi, chi and tsu"),
    day(3, "N and H", [N_ROW, H_ROW], "ふ is said “fu”, softly"),
    day(4, "M, Y and R", [M_ROW, Y_ROW, R_ROW], "Japanese r is a quick tap"),
]
LATER_DAYS = [
    {"number": 5, "title": "W, N and the lookalikes", "goal": "わ, を, ん, then the pairs everyone mixes up"},
    {"number": 6, "title": "Two little marks", "goal": "Two dashes or a circle: か becomes が, は becomes ぱ"},
    {"number": 7, "title": "Combinations and real words", "goal": "きゃ, small っ, long vowels, then read"},
]

LOOKALIKES = [
    {"pair": "さ ち", "tell": "Mirror images. ち looks like the number 5. さ curves the other way."},
    {"pair": "き さ", "tell": "き has two lines across, さ only one."},
    {"pair": "る ろ", "tell": "る ends in a loop. ろ doesn't."},
    {"pair": "ぬ め", "tell": "ぬ ends in a loop. め doesn't."},
    {"pair": "ね れ わ", "tell": "All start with a stick. ね ends in a loop, れ kicks out, わ curls back."},
    {"pair": "は ほ", "tell": "ほ has an extra line across the top."},
    {"pair": "い り", "tell": "In り the right-hand line is much longer."},
]


def voiced(base, mark, sounds):
    return {"base": base, "mark": mark, "sounds": [{"char": c, "romaji": r} for c, r in sounds]}


DAKUTEN = [
    voiced("k → g", "゛", [("が", "ga"), ("ぎ", "gi"), ("ぐ", "gu"), ("げ", "ge"), ("ご", "go")]),
    voiced("s → z", "゛", [("ざ", "za"), ("じ", "ji"), ("ず", "zu"), ("ぜ", "ze"), ("ぞ", "zo")]),
    voiced("t → d", "゛", [("だ", "da"), ("ぢ", "ji"), ("づ", "zu"), ("で", "de"), ("ど", "do")]),
    voiced("h → b", "゛", [("ば", "ba"), ("び", "bi"), ("ぶ", "bu"), ("べ", "be"), ("ぼ", "bo")]),
    voiced("h → p", "゜", [("ぱ", "pa"), ("ぴ", "pi"), ("ぷ", "pu"), ("ぺ", "pe"), ("ぽ", "po")]),
]

COMBO_BASES = [("き", "k"), ("し", "sh"), ("ち", "ch"), ("に", "n"), ("ひ", "h"), ("み", "m"), ("り", "r"),
               ("ぎ", "g"), ("じ", "j"), ("び", "b"), ("ぴ", "p")]
SMALL = [("ゃ", "a"), ("ゅ", "u"), ("ょ", "o")]


def _combo_romaji(start: str, vowel: str) -> str:
    """しゃ is “sha”, not “shya”; きゃ is “kya”."""
    return start + vowel if start in ("sh", "ch", "j") else f"{start}y{vowel}"


COMBOS = [{"base": base, "cells": [{"char": base + small, "romaji": _combo_romaji(start, vowel)} for small, vowel in SMALL]}
          for base, start in COMBO_BASES]

EXTRAS = [
    {"title": "Small っ: a tiny pause", "text": "A small っ doubles the next sound. Pause for a beat before it.",
     "examples": [("きって", "kitte", "stamp"), ("ざっし", "zasshi", "magazine")]},
    {"title": "Long vowels: hold it", "text": "An extra vowel makes the sound longer. えい and おう are said “ee” and “oo”.",
     "examples": [("おかあさん", "okaasan", "mother"), ("せんせい", "sensei", "teacher")]},
    {"title": "Three sneaky particles", "text": "As little grammar words, は is said “wa”, へ is said “e” and を is said “o”.",
     "examples": [("わたしは", "watashi wa", "as for me"), ("にほんへ", "nihon e", "to Japan")]},
]

READING = [
    ("あい", "ai", "love"), ("ねこ", "neko", "cat"), ("すし", "sushi", "sushi"), ("さくら", "sakura", "cherry blossom"),
    ("ともだち", "tomodachi", "friend"), ("ひらがな", "hiragana", "hiragana"), ("にほん", "nihon", "Japan"),
    ("ごはん", "gohan", "rice, a meal"), ("でんわ", "denwa", "phone"), ("きって", "kitte", "stamp"),
    ("しゃしん", "shashin", "photo"), ("りょこう", "ryokou", "trip"), ("がっこう", "gakkou", "school"),
    ("おはよう", "ohayou", "good morning"), ("ありがとう", "arigatou", "thank you"),
]

def practice(title, words):
    """A short "try reading these" block: (kana, romaji, meaning), answers upside down."""
    return {"title": title, "words": [{"jp": jp, "en": en} for jp, _, en in words],
            "answers": " · ".join(f"{i}. {romaji}" for i, (_, romaji, _) in enumerate(words, 1))}


LOOKALIKE_CHECK = practice("Quick check: name these lookalikes", [
    ("さ", "sa", ""), ("ち", "chi", ""), ("き", "ki", ""), ("る", "ru", ""),
    ("ろ", "ro", ""), ("ぬ", "nu", ""), ("め", "me", ""), ("ね", "ne", ""), ("れ", "re", ""),
])
TRY_MARKS = practice("Try reading these", [
    ("ぱん", "pan", "bread"), ("かぜ", "kaze", "wind"), ("ぶた", "buta", "pig"),
    ("ひげ", "hige", "beard"), ("でんき", "denki", "light, electricity"), ("ざぶとん", "zabuton", "floor cushion"),
])
TRY_COMBOS = practice("Try reading these", [
    ("きょう", "kyou", "today"), ("おちゃ", "ocha", "green tea"), ("ちょっと", "chotto", "a little"),
    ("しゅくだい", "shukudai", "homework"), ("とうきょう", "toukyou", "Tokyo"), ("ぎゅうにゅう", "gyuunyuu", "milk"),
])

QUIZ = {
    "words": [{"jp": jp, "en": en} for jp, _, en in READING],
    "answers": " · ".join(f"{i}. {romaji}" for i, (_, romaji, _) in enumerate(READING, 1)),
}

CTA = {
    "title": "You can read hiragana. Ready to say it out loud?",
    "bubble": "ひらがな、よめる！ I can read hiragana!",
    "items": [
        "Check your reading and fix any tricky kana",
        "Say your first Japanese sentences out loud",
        "Make a plan for katakana and your first 100 words",
    ],
    "deck": "Keep every hiragana fresh with the free flashcards at",
    "deck_icon": "あ",
    "credit": "",
}

CONTENT = {
    "cta": CTA,
    "chart": CHART_GRID,
    "columns": COLUMNS,
    "days": DAYS,
    "day_pages": [DAYS[:2], DAYS[2:]],
    "later_days": LATER_DAYS,
    "last_row": W_ROW,
    "lookalikes": LOOKALIKES,
    "dakuten": DAKUTEN,
    "combos": COMBOS,
    "small": [s for s, _ in SMALL],
    "extras": EXTRAS,
    "quiz": QUIZ,
    "lookalike_check": LOOKALIKE_CHECK,
    "try_marks": TRY_MARKS,
    "try_combos": TRY_COMBOS,
}
