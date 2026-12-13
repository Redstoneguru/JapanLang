"""Manga Sound Effects Decoded: 50 SFX in six groups, the reading patterns, and a quiz.

`real` says whether Japanese people use the word in everyday speech:
"everyday", "sometimes" or "manga" (manga only).
"""


def sfx(word, romaji, meaning, scene, real, jp="", en="", note=""):
    return {"word": word, "romaji": romaji, "meaning": meaning, "scene": scene,
            "real": real, "jp": jp, "en": en, "note": note}


def group(title, jp, items, tip=None):
    """`tip` is (heading, text) for a small extra panel, or None."""
    return {"title": title, "jp": jp, "items": items, "rows": (len(items) + 1) // 2,
            "tip": {"heading": tip[0], "text": tip[1]} if tip else None}


FEELINGS = group("Heart & feelings", "気持ち", [
    sfx("ドキドキ", "doki doki", "Heart pounding", "A crush walks past, or nerves before a big fight", "everyday",
        "明日の試験、ドキドキする。", "I'm nervous about tomorrow's exam."),
    sfx("ワクワク", "waku waku", "Excited anticipation", "The night before an adventure begins", "everyday",
        "旅行が楽しみでワクワクする！", "I'm so excited about the trip!"),
    sfx("イライラ", "ira ira", "Irritated, on edge", "A throbbing vein pops up on someone's forehead", "everyday",
        "電車が遅れてイライラした。", "The train was late and I got annoyed."),
    sfx("モヤモヤ", "moya moya", "Something's bugging you", "A character can't put a finger on what's wrong", "everyday",
        "なんかモヤモヤする。", "Something's bothering me."),
    sfx("ハラハラ", "hara hara", "On the edge of your seat", "Friends watching the hero in danger", "everyday",
        "最後までハラハラした。", "I was on the edge of my seat until the end."),
    sfx("ソワソワ", "sowa sowa", "Restless, fidgety", "Waiting for a reply… or for a date", "everyday",
        "結果が気になってソワソワする。", "I'm restless waiting for the results."),
    sfx("キュン", "kyun", "Heart squeeze (cute or romantic)", "Romance manga's favourite sound", "everyday",
        "今のセリフ、キュンとした！", "That line made my heart skip!"),
    sfx("ゾクゾク", "zoku zoku", "Chills: fear, thrill or cold", "The villain smiles", "everyday",
        "寒くてゾクゾクする。", "I'm shivering, it's so cold."),
    sfx("ムカッ", "muka'", "A flash of anger", "Someone says something rude", "everyday",
        "今の一言、ムカッとした。", "What they just said really ticked me off."),
], tip=("ドキドキ or ワクワク?", "Both are excitement. ドキドキ is your heart: nerves or love. ワクワク is looking forward to "
        "something fun. A first date is ドキドキ. Next week's trip is ワクワク."))

REACTIONS = group("Sudden reactions", "リアクション", [
    sfx("ハッ", "ha'", "Sudden realisation, a gasp", "A character finally figures it out", "everyday",
        "名前を呼ばれてハッとした。", "I snapped to attention when my name was called."),
    sfx("ビクッ", "biku'", "Flinching, jumping in fright", "A tap on the shoulder from behind", "everyday",
        "急に呼ばれてビクッとした。", "I jumped when someone suddenly called me."),
    sfx("ギクッ", "giku'", "The guilty “busted!” flinch", "Caught eating the last piece of cake", "everyday",
        "図星を指されてギクッとした。", "They were spot on, and I flinched."),
    sfx("ガーン", "gaan", "Shocked, crushed", "A terrible test score; giant letters over a pale face", "sometimes",
        "ガーン、売り切れ…", "Noooo, sold out…", "Said as a joke"),
    sfx("ホッ", "ho'", "Relief", "Shoulders drop once the danger passes", "everyday",
        "間に合ってホッとした。", "I was relieved I made it in time."),
    sfx("ドヤ", "doya", "Smug “how about THAT?”", "Hands on hips after winning", "sometimes",
        "ドヤ顔で写真を撮った。", "I posed for the photo with a smug face.", "Slang"),
], tip=("Turn them into verbs with とする", "ハッとする, ビクッとする, ギクッとする, ホッとする. "
        "You'll hear ホッとした (\u201cwhat a relief\u201d) all the time in Japan."))

FACES = group("Faces & eyes", "顔と目", [
    sfx("ニコニコ", "niko niko", "Beaming, smiling happily", "The cheerful friend of the group", "everyday",
        "いつもニコニコしているね。", "You're always smiling."),
    sfx("ニヤニヤ", "niya niya", "Grinning: smug, teasing or creepy", "Teasing a friend about their crush", "everyday",
        "何ニヤニヤしてるの？", "What are you grinning about?"),
    sfx("ニヤリ", "niyari", "One slow, sly smirk", "The villain's plan works perfectly", "manga",
        note="Mostly in manga and novels"),
    sfx("クスクス", "kusu kusu", "Stifled giggling", "Classmates whispering and laughing", "everyday",
        "後ろでクスクス笑う声がした。", "I heard giggling behind me."),
    sfx("ゲラゲラ", "gera gera", "Belly laughing", "Rolling around on the floor", "everyday",
        "漫画を読んでゲラゲラ笑った。", "I laughed my head off reading manga."),
    sfx("シクシク", "shiku shiku", "Quiet sobbing", "Crying alone in the rain", "everyday",
        "子どもがシクシク泣いている。", "A child is quietly crying."),
    sfx("ポカン", "pokan", "Dumbfounded, mouth open", "Blank white eyes, jaw on the floor", "everyday",
        "みんなポカンとしていた。", "Everyone was dumbfounded."),
    sfx("ジー", "jii", "Staring intently", "Little lines from the eyes to the target", "everyday",
        "猫がジーっと見ている。", "The cat is staring at me."),
    sfx("ジロジロ", "jiro jiro", "Staring rudely, looking someone up and down", "The new kid walks into class", "everyday",
        "ジロジロ見ないで。", "Don't stare at me."),
    sfx("キョロキョロ", "kyoro kyoro", "Looking around nervously", "Lost in a new city", "everyday",
        "駅でキョロキョロした。", "I looked all around the station."),
])

MOOD = group("Mood & atmosphere", "空気", [
    sfx("シーン", "shiin", "Dead silence", "A joke falls completely flat", "everyday",
        "教室がシーンとした。", "The classroom went silent."),
    sfx("ゴゴゴ", "go go go", "Menacing aura, rumbling power", "A very strong (or very angry) character", "manga",
        note="Manga only, but every Japanese person knows it"),
    sfx("ザワザワ", "zawa zawa", "Uneasy murmuring, a stir", "Rumours ripple through a crowd", "everyday",
        "会場がザワザワしている。", "The hall is buzzing with murmurs."),
    sfx("ヒソヒソ", "hiso hiso", "Whispering", "Gossip behind someone's back", "everyday",
        "ヒソヒソ話はやめて。", "Stop whispering."),
    sfx("ガヤガヤ", "gaya gaya", "Noisy crowd chatter", "A busy festival or classroom", "everyday",
        "店の中はガヤガヤしていた。", "It was noisy inside the shop."),
    sfx("ピリピリ", "piri piri", "Tense atmosphere; also spicy or tingly", "The locker room before a big match", "everyday",
        "空気がピリピリしている。", "The atmosphere is tense."),
    sfx("キラキラ", "kira kira", "Sparkling, shining", "Sparkles around a beautiful character", "everyday",
        "星がキラキラ光っている。", "The stars are twinkling."),
    sfx("ゴロゴロ", "goro goro", "Thunder rumbling; lazing around", "Storm clouds, or a lazy Sunday", "everyday",
        "休みの日は家でゴロゴロする。", "On my days off I laze around at home."),
], tip=("Who invented the sound of silence?", "Manga legend Osamu Tezuka is often credited with first writing シーン "
        "for a silent scene. Now it's so normal that people say シーンとした in everyday conversation."))

ACTION = group("Action & impact", "アクション", [
    sfx("ドーン", "doon", "Big boom; a dramatic reveal", "A character appears behind giant letters", "sometimes",
        note="Said out loud to announce something big"),
    sfx("バーン", "baan", "Bang; a door flung open", "A dramatic entrance", "sometimes",
        note="Used playfully for dramatic moments"),
    sfx("ドカーン", "dokaan", "Explosion", "Every chapter of a battle manga", "manga",
        note="Rare outside manga and kids' talk"),
    sfx("バタン", "batan", "Door slamming; falling flat", "Someone storms out of the room", "everyday",
        "ドアをバタンと閉めた。", "They slammed the door."),
    sfx("ガチャ", "gacha", "Click of a handle or lock", "Someone walks in", "everyday",
        "ガチャッと鍵が開いた。", "The lock clicked open.", "Gacha games are named after this sound"),
    sfx("ドスン", "dosun", "Heavy thud", "Something huge hits the ground", "everyday",
        "荷物をドスンと置いた。", "They dropped the bag with a thud."),
    sfx("ゴツン", "gotsun", "A bonk on the head", "A friend's “punishment”", "everyday",
        "頭をゴツンとぶつけた。", "I bonked my head."),
    sfx("シュッ", "shu'", "Swish, a fast blur", "A ninja vanishes", "sometimes",
        note="Used for quick, sharp movements"),
    sfx("ギュッ", "gyu'", "A tight squeeze or hug", "A hug; a clenched fist", "everyday",
        "手をギュッと握った。", "I squeezed their hand tight."),
], tip=("The longer the line, the bigger the boom", "Long vowels (ー) and a final ン stretch a sound out: "
        "ドン is a thud, ドーン is a boom, and ドカーン is an explosion."))

DAILY = group("Everyday life", "日常", [
    sfx("コンコン", "kon kon", "Knock knock; a small cough", "Someone at the door", "everyday",
        "ドアをコンコンとノックした。", "I knocked on the door."),
    sfx("ピンポーン", "pinpoon", "Doorbell; the “correct!” chime", "A visitor arrives", "everyday",
        "ピンポーン！正解です！", "Ding! That's correct!"),
    sfx("ペコペコ", "peko peko", "Starving; bowing again and again", "A growling stomach; an apology", "everyday",
        "お腹ペコペコ！", "I'm starving!"),
    sfx("モグモグ", "mogu mogu", "Munching, cheeks full", "Every eating scene", "everyday",
        "子どもがモグモグ食べている。", "The child is munching away."),
    sfx("ゴクゴク", "goku goku", "Gulping a drink", "Drinking after training", "everyday",
        "水をゴクゴク飲んだ。", "I gulped down the water."),
    sfx("ウトウト", "uto uto", "Dozing off", "Nodding off in class", "everyday",
        "授業中にウトウトしてしまった。", "I dozed off in class."),
    sfx("ペラペラ", "pera pera", "Fluent; flipping pages; chattering", "Someone shows off a language", "everyday",
        "日本語ペラペラですね！", "Your Japanese is so fluent!"),
    sfx("ヘトヘト", "heto heto", "Completely exhausted", "After a brutal practice", "everyday",
        "練習でもうヘトヘト。", "Practice has wiped me out."),
], tip=("The one every learner wants to hear", "日本語ペラペラですね！ means \u201cYour Japanese is so fluent!\u201d "
        "Fair warning: people say it even after a single こんにちは. Take the compliment, then keep studying."))

PATTERNS = [
    {"shape": "ABAB", "means": "Ongoing or repeated", "example": "ドキドキ", "gloss": "heart pounding on and on"},
    {"shape": "～ッ", "means": "Sudden, one-off, sharp", "example": "ハッ", "gloss": "a sudden gasp"},
    {"shape": "～ン", "means": "A hit that rings out", "example": "ドーン", "gloss": "a boom that echoes"},
    {"shape": "～リ", "means": "Slow, deliberate, once", "example": "ニヤリ", "gloss": "one slow smirk"},
]

QUIZ = {
    "words": ["ドキドキ", "シーン", "ゴゴゴ", "ホッ", "ペラペラ", "ニヤリ"],
    "scenes": [
        "The room goes completely quiet after a joke",
        "A villain's plan works perfectly",
        "Your crush sits down next to you",
        "You find the phone you thought you'd lost",
        "A powerful character slowly stands up",
        "Someone speaks Japanese fluently",
    ],
    "answers": "1-C · 2-A · 3-E · 4-D · 5-F · 6-B",
}

CTA = {
    "title": "You can read the sound effects. Ready for the speech bubbles?",
    "bubble": "ドキドキ… my first real manga page!",
    "items": [
        "Find out where you are now",
        "Read a real line of manga-style dialogue together",
        "Make a plan to get you reading manga in Japanese",
    ],
    "deck": "Practise all 50 sound effects with the free flashcard deck at",
    "deck_icon": "SFX",
    "credit": "",
}

CONTENT = {
    "cta": CTA,
    "groups": [FEELINGS, REACTIONS, FACES, MOOD, ACTION, DAILY],
    "patterns": PATTERNS,
    "quiz": QUIZ,
}
