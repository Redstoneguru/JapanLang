"""Manga Japanese vs. Real Japanese: role language (役割語) and what real people say instead.

Each row's `verdict` is "safe", "careful" or "avoid", shown as ○ △ ✕, the marks
Japanese people use for right, so-so and wrong.
"""


def row(word, romaji, manga, real, verdict):
    return {"word": word, "romaji": romaji, "manga": manga, "real": real, "verdict": verdict}


I_WORDS = [
    row("私", "watashi", "Polite characters, adults, most girls", "Safe for everyone. The polite default, for men too.", "safe"),
    row("わたくし", "watakushi", "Rich young ladies, butlers", "Real, but very formal: business and speeches.", "safe"),
    row("僕", "boku", "Gentle boys, polite young men", "Normal for boys and men in friendly settings.", "safe"),
    row("俺", "ore", "Shonen heroes, tough guys", "Real men use it with friends. Too rough for work.", "careful"),
    row("あたし", "atashi", "Casual, feminine girls", "Real in casual speech, not in formal speech.", "careful"),
    row("うち", "uchi", "Kansai girls, cute characters", "Real for young women, especially in western Japan.", "careful"),
    row("わし", "washi", "Old men, wise masters", "Some older men in western Japan. Odd from a learner.", "careful"),
    row("俺様", "ore-sama", "Arrogant characters (“the great me”)", "Only as a joke.", "avoid"),
    row("拙者", "sessha", "Samurai, ninja", "Never. Nobody has said this for 150 years.", "avoid"),
    row("我 / 余", "ware / yo", "Demon lords, kings", "Never.", "avoid"),
]

YOU_WORDS = [
    row("あなた", "anata", "Polite “you”; wives to husbands", "Textbook word, but it can sound distant or cold.", "careful"),
    row("君", "kimi", "Teachers to students; love songs", "From a senior to a junior. Odd the other way.", "careful"),
    row("あんた", "anta", "Blunt or annoyed characters", "Casual and often rude.", "careful"),
    row("お前", "omae", "Rough guys, rivals, close friends", "Rude to anyone but a very close friend.", "avoid"),
    row("てめえ", "temee", "Angry fighters", "Fighting words.", "avoid"),
    row("貴様", "kisama", "Villains, enemies", "Hostile. Once respectful, now an insult.", "avoid"),
]

NAME_ENDINGS = [
    row("～さん", "san", "Default respect", "Use it for everyone until told otherwise.", "safe"),
    row("～くん", "kun", "Boys, juniors", "Real. Also for juniors at work, any gender.", "safe"),
    row("～ちゃん", "chan", "Girls, kids, cute nicknames", "Real between close friends and for children.", "safe"),
    row("～先輩", "senpai", "Upperclassman", "Real at school and work.", "safe"),
    row("～先生", "sensei", "Teachers, doctors, manga artists", "Real.", "safe"),
    row("～様", "sama", "Royalty, customers, rich ladies", "Real for customers. Odd for friends.", "careful"),
    row("no ending", "yobisute", "Close friends, or rudeness", "Only when they invite you to.", "careful"),
    row("～殿", "dono", "Samurai addressing their lord", "Old-fashioned.", "avoid"),
]


def ending(form, example, gloss, who, real, verdict):
    return {"form": form, "example": example, "gloss": gloss, "who": who, "real": real, "verdict": verdict}


ENDINGS = [
    ending("～っす", "そうっす！", "Yep!", "Eager junior, sporty guy", "Real! Young people use it with seniors.", "safe"),
    ending("～ぞ", "行くぞ！", "Let's go!", "Leader, older male character", "Real, but strong and masculine.", "careful"),
    ending("～わよ", "いいわよ。", "Fine by me.", "Feminine, mature woman", "Old-fashioned feminine. Some real use.", "careful"),
    ending("～じゃ", "そうじゃ。", "That is so.", "Old sage, ancient princess", "Real in some western dialects. Otherwise it sounds ancient.", "careful"),
    ending("～ぜ", "行くぜ！", "Let's go!", "Cool, cocky hero", "Sounds like you're acting tough.", "avoid"),
    ending("～ですわ", "素敵ですわ。", "How lovely.", "Rich young lady (お嬢様)", "A stereotype. Kansai's わ is a different thing.", "avoid"),
    ending("～でござる", "侍でござる。", "I am a samurai.", "Samurai, ninja", "Never.", "avoid"),
    ending("～にゃ", "そうだにゃ。", "Yes, meow.", "Cat girls", "Only to be cute online.", "avoid"),
]

TRANSLATE = [
    {"manga": "腹が減ったぜ。", "manga_en": "I'm starving, man.", "real": "お腹がすきました。", "real_en": "I'm hungry."},
    {"manga": "貴様、何者だ！", "manga_en": "Who are you, scum?!", "real": "すみません、どちら様ですか？", "real_en": "Excuse me, who's calling?"},
    {"manga": "お前、名前は？", "manga_en": "Oi, your name?", "real": "お名前は何ですか？", "real_en": "What's your name?"},
    {"manga": "うるさい！黙れ！", "manga_en": "Shut up! Silence!", "real": "少し静かにしてもらえますか？", "real_en": "Could you be a little quieter?"},
    {"manga": "拙者に任せるでござる。", "manga_en": "Leave it to me, I shall.", "real": "任せてください。", "real_en": "Leave it to me."},
    {"manga": "わたくしにふさわしいですわ。", "manga_en": "It is worthy of me.", "real": "私にぴったりです。", "real_en": "It suits me perfectly."},
    {"manga": "行くぞ！", "manga_en": "Move out!", "real": "行きましょう。", "real_en": "Let's go."},
]

RISKY = [
    {"word": "殺す", "romaji": "korosu", "meaning": "to kill",
     "why": "Thrown around in anger in manga. Never say it in real life, even as a joke."},
    {"word": "うるさい", "romaji": "urusai", "meaning": "noisy; shut up",
     "why": "Rude when aimed at a person."},
    {"word": "バカ", "romaji": "baka", "meaning": "idiot",
     "why": "Playful between close friends in manga, hurtful to anyone else. Ranks #350 in manga vs #501 overall."},
    {"word": "来い・待て", "romaji": "koi · mate", "meaning": "come! · wait!",
     "why": "Bare commands are very rough. Use 来て (kite) and 待って (matte) with friends."},
]

SAFE_WORDS = [
    {"word": "いい", "meaning": "good, OK", "rank": 26},
    {"word": "ちょっと", "meaning": "a little; “um, actually…”", "rank": 71},
    {"word": "大丈夫", "meaning": "OK, fine, no worries", "rank": 97},
    {"word": "すごい", "meaning": "amazing", "rank": 127},
    {"word": "やっぱり", "meaning": "as I thought; after all", "rank": 134},
    {"word": "ごめん", "meaning": "sorry (casual)", "rank": 184},
    {"word": "ありがとう", "meaning": "thanks", "rank": 196},
    {"word": "～よ・～ね", "meaning": "“you know” · “right?”", "rank": 9},
]

QUIZ = {
    "lines": ["拙者、腹が減ったでござる。", "あら、素敵ですわね。", "先輩、それマジっすか！", "わしの若い頃はのう…"],
    "speakers": ["An excited junior", "A samurai", "An old master", "A rich young lady"],
    "answers": "1-B · 2-D · 3-A · 4-C",
}

CTA = {
    "title": "Manga teaches you to understand Japanese. A tutor teaches you to speak it.",
    "bubble": "拙者… I mean, 私は学生です！",
    "items": [
        "Find out where you are now",
        "Practise saying things the way real people do, politely and naturally",
        "Make a plan that uses the manga you love to get you there faster",
    ],
    "deck": "",
    "deck_icon": "",
    "credit": "Word ranks: Jiten manga and all-media frequency lists (jiten.moe), CC BY-SA 4.0.",
}

CONTENT = {
    "cta": CTA,
    "i_words": I_WORDS, "you_words": YOU_WORDS, "name_endings": NAME_ENDINGS, "endings": ENDINGS,
    "translate": TRANSLATE, "risky": RISKY, "safe_words": SAFE_WORDS, "quiz": QUIZ,
}
