"""The 100 Most Common Words in Manga.

Ranks come from Jiten's manga frequency list (jiten.moe, CC BY-SA 4.0), downloaded
12 Dec 2026 from https://api.jiten.moe/api/frequency-list/download?downloadType=csv&mediaType=9
("all media" is the same URL without mediaType). Ranks are for dictionary forms.
"""

from math import log10


def w(word, romaji, meaning, rank, kana=""):
    """`kana` is the reading, given only when the word has kanji in it."""
    return {"word": word, "kana": kana, "romaji": romaji, "meaning": meaning, "rank": rank}


def group(title, jp, items, note=""):
    return {"title": title, "jp": jp, "items": items, "note": note}


GLUE = [
    w("の", "no", "'s / of (私の本 my book)", 1), w("は", "wa", "topic: “as for…”", 2),
    w("に", "ni", "to, at, in", 3), w("が", "ga", "marks who does it", 4),
    w("を", "o", "marks what's done", 5), w("と", "to", "and; with", 6),
    w("で", "de", "at (a place); by means of", 7), w("だ", "da", "is (casual)", 8),
    w("よ", "yo", "“I'm telling you!”", 9), w("も", "mo", "also, too", 10),
    w("か", "ka", "question marker", 11), w("な", "na", "casual ending; “don't!”", 12),
    w("から", "kara", "from; because", 13), w("です", "desu", "is (polite)", 15),
    w("ね", "ne", "“right?”, “isn't it?”", 16), w("んだ", "n da", "explaining: “it's that…”", 17),
    w("って", "tte", "casual quote: “they said…”", 19), w("ん", "n", "short の; “it's that…”", 24),
    w("でも", "demo", "but", 29), w("けど", "kedo", "but, although", 30),
]

PEOPLE = group("People", "人", [
    w("さん", "san", "Mr./Ms.", 21), w("私", "watashi", "I (polite)", 25, "わたし"),
    w("人", "hito", "person", 60, "ひと"), w("ちゃん", "chan", "cute name ending", 64),
    w("俺", "ore", "I (rough)", 85, "おれ"), w("自分", "jibun", "oneself", 89, "じぶん"),
    w("お前", "omae", "you (rough)", 112, "おまえ"), w("あなた", "anata", "you", 122),
    w("みんな", "minna", "everyone", 129), w("くん", "kun", "name ending (boys)", 158),
    w("誰", "dare", "who", 172, "だれ"), w("人間", "ningen", "human being", 194, "にんげん"),
    w("あいつ", "aitsu", "that guy", 219), w("先生", "sensei", "teacher, doctor", 227, "せんせい"),
    w("彼女", "kanojo", "she; girlfriend", 228, "かのじょ"), w("僕", "boku", "I (gentle)", 239, "ぼく"),
    w("様", "sama", "very polite ending", 243, "さま"), w("君", "kimi", "you (to juniors)", 274, "きみ"),
])

POINTING = group("This, that & questions", "こそあど", [
    w("この", "kono", "this (+ noun)", 20), w("それ", "sore", "that", 27),
    w("これ", "kore", "this", 28), w("その", "sono", "that (+ noun)", 36),
    w("ここ", "koko", "here", 46), w("あの", "ano", "that over there; “um…”", 50),
    w("何", "nani / nan", "what", 56, "なに"), w("どう", "dō", "how", 57),
    w("あれ", "are", "that over there; “huh?”", 102), w("なんで", "nande", "why (casual)", 108),
    w("そこ", "soko", "there", 113), w("どこ", "doko", "where", 114),
    w("こっち", "kocchi", "this way", 160), w("どうして", "dōshite", "why", 262),
])

VERBS = group("Verbs", "動詞", [
    w("する", "suru", "do", 14), w("なる", "naru", "become", 22),
    w("ある", "aru", "there is (things)", 23), w("言う", "iu", "say", 31, "いう"),
    w("思う", "omou", "think", 34, "おもう"), w("いる", "iru", "there is (people); be", 35),
    w("やる", "yaru", "do (casual)", 42), w("見る", "miru", "see, look", 52, "みる"),
    w("行く", "iku", "go", 53, "いく"), w("わかる", "wakaru", "understand", 54),
    w("来る", "kuru", "come", 65, "くる"), w("できる", "dekiru", "can do", 66),
    w("知る", "shiru", "know", 78, "しる"), w("聞く", "kiku", "hear, ask", 96, "きく"),
    w("待つ", "matsu", "wait", 100, "まつ"), w("帰る", "kaeru", "go home", 116, "かえる"),
    w("考える", "kangaeru", "think about", 118, "かんがえる"), w("持つ", "motsu", "hold, have", 124, "もつ"),
    w("違う", "chigau", "be different; “no!”", 133, "ちがう"), w("やめる", "yameru", "stop, quit", 165),
    w("会う", "au", "meet", 168, "あう"), w("死ぬ", "shinu", "die", 176, "しぬ"),
    w("話す", "hanasu", "speak", 203, "はなす"), w("逃げる", "nigeru", "run away", 286, "にげる"),
    w("助ける", "tasukeru", "save, help", 364, "たすける"), w("守る", "mamoru", "protect", 403, "まもる"),
], note="Yes, “die”, “run away”, “save” and “protect” all made the list. It's manga.")

DESCRIBING = group("Describing words", "形容詞", [
    w("いい", "ii", "good, OK", 26), w("大丈夫", "daijōbu", "OK, no worries", 97, "だいじょうぶ"),
    w("好き", "suki", "like, love", 115, "すき"), w("すごい", "sugoi", "amazing", 127),
    w("悪い", "warui", "bad; “my bad”", 132, "わるい"), w("本当", "hontō", "true, real", 205, "ほんとう"),
    w("ダメ", "dame", "no good, not allowed", 215), w("強い", "tsuyoi", "strong", 234, "つよい"),
    w("楽しい", "tanoshii", "fun", 250, "たのしい"), w("無理", "muri", "impossible", 295, "むり"),
    w("怖い", "kowai", "scary, scared", 326, "こわい"), w("かわいい", "kawaii", "cute", 387),
])

TIME = group("Time", "時間", [
    w("もう", "mō", "already; anymore", 45), w("今", "ima", "now", 58, "いま"),
    w("また", "mata", "again", 80), w("今日", "kyō", "today", 91, "きょう"),
    w("まだ", "mada", "still, not yet", 93), w("いつも", "itsumo", "always", 148),
    w("ずっと", "zutto", "the whole time", 174), w("さっき", "sakki", "a moment ago", 209),
    w("最後", "saigo", "the last, the end", 264, "さいご"), w("明日", "ashita", "tomorrow", 270, "あした"),
])

REACTIONS = group("Reactions", "リアクション", [
    w("いや", "iya", "no; nah", 70), w("ちょっと", "chotto", "a little; “hey, wait”", 71),
    w("はい", "hai", "yes", 76), w("うん", "un", "yeah", 101),
    w("やっぱり", "yappari", "as I thought", 134), w("ごめん", "gomen", "sorry (casual)", 184),
    w("一緒に", "issho ni", "together", 185, "いっしょに"), w("まさか", "masaka", "no way!", 188),
    w("おい", "oi", "hey! (rough)", 189), w("ありがとう", "arigatō", "thanks", 196),
    w("別に", "betsu ni", "not really; “whatever”", 268, "べつに"), w("絶対", "zettai", "absolutely", 284, "ぜったい"),
])

IDEAS = group("Big ideas", "大事な言葉", [
    w("話", "hanashi", "talk, story", 95, "はなし"), w("家", "ie / uchi", "house, home", 147, "いえ"),
    w("顔", "kao", "face", 155, "かお"), w("世界", "sekai", "world", 238, "せかい"),
    w("気持ち", "kimochi", "feelings", 248, "きもち"), w("力", "chikara", "power, strength", 289, "ちから"),
    w("名前", "namae", "name", 297, "なまえ"), w("夢", "yume", "dream", 312, "ゆめ"),
])

def log_position(rank: int, top: int = 1000) -> float:
    """Where a rank sits on a log scale from #1 (0%) to #top (100%)."""
    return round(log10(rank) / log10(top) * 100, 1)


def line(jp, en):
    return {"jp": jp, "en": en}


def page(groups, lines=()):
    """One printed page of the 100: its groups, plus optional practice lines."""
    return {"groups": groups, "lines": list(lines)}


def flavour(word, manga, all_media):
    return {"word": word, "manga": manga, "all": all_media,
            "manga_pos": log_position(manga), "all_pos": log_position(all_media)}


READ_THESE = [
    line("ちょっと待って！", "Wait a sec!"),
    line("大丈夫？ うん、大丈夫。", "You OK? Yeah, I'm OK."),
    line("俺が守る！", "I'll protect you!"),
    line("まさか…あいつが？", "No way… him?!"),
    line("今日も一緒に帰ろう。", "Let's go home together today too."),
    line("なんで？ 別に…", "Why? No reason…"),
]

MANGA_FLAVOUR = [
    flavour("くん", 158, 699), flavour("ちゃん", 64, 157), flavour("かわいい", 387, 627),
    flavour("なんで", 108, 206), flavour("ダメ", 215, 384), flavour("先生", 227, 343), flavour("バカ", 350, 501),
]

GROUPS = [PEOPLE, POINTING, VERBS, DESCRIBING, TIME, REACTIONS, IDEAS]

CTA = {
    "title": "You know the words. Now put them into sentences.",
    "bubble": "大丈夫！ You've got this.",
    "items": [
        "Check which of these 100 words you've got down",
        "Read a real manga-style line together, word by word",
        "Make a plan to get you reading manga in Japanese",
    ],
    "deck": "Practise all 100 words with the free flashcard deck at",
    "deck_icon": "100",
    "credit": "Word ranks from the Jiten manga frequency list (jiten.moe), licensed CC BY-SA 4.0.",
}

CONTENT = {
    "cta": CTA,
    "glue": GLUE,
    "pages": [
        page([PEOPLE, POINTING]),
        page([VERBS], [line("待って！どこに行くの？", "Wait! Where are you going?"),
                       line("わかった。俺がやる。", "Got it. I'll do it."),
                       line("逃げるな！", "Don't run away!")]),
        page([DESCRIBING, TIME], [line("本当に大丈夫？", "Are you really OK?"),
                                  line("無理！怖い！", "No way! I'm scared!"),
                                  line("また明日。", "See you tomorrow.")]),
        page([REACTIONS, IDEAS], [line("おい、名前は？", "Hey, what's your name?"),
                                  line("まさか…夢？", "No way… a dream?"),
                                  line("ちょっと、話がある。", "Hey, we need to talk.")]),
    ],
    "manga_flavour": MANGA_FLAVOUR,
    "read_these": READ_THESE,
    "days": [("Day 1", "People 1–10"), ("Day 2", "People 11–18 + glue"), ("Day 3", "This, that & questions"),
             ("Day 4", "Verbs 1–13"), ("Day 5", "Verbs 14–26"), ("Day 6", "Describing words"),
             ("Day 7", "Time"), ("Day 8", "Reactions"), ("Day 9", "Big ideas"), ("Day 10", "Review all 100")],
    "cloud": ["する", "言う", "見る", "行く", "大丈夫", "好き", "すごい", "俺", "世界", "夢", "力", "守る",
              "先生", "ちょっと", "まさか", "絶対", "気持ち", "顔", "ありがとう", "かわいい", "名前", "死ぬ"],
}
