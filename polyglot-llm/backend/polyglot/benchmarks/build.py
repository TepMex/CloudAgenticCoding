from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from polyglot.paths import DATASETS, ensure_dirs

SUITE_SIZES = {"smoke": 3, "pilot": 30, "screening": 100, "full": 800, "holdout": 40}

FACTS = [
    {"ru": "Столица Франции?", "zh": "法国的首都是哪里？", "en": "What is the capital of France?", "answer": "paris", "aliases": ["париж", "巴黎", "paris"]},
    {"ru": "Столица Японии?", "zh": "日本的首都是哪里？", "en": "What is the capital of Japan?", "answer": "tokyo", "aliases": ["токио", "东京", "tokyo"]},
    {"ru": "Столица Китая?", "zh": "中国的首都是哪里？", "en": "What is the capital of China?", "answer": "beijing", "aliases": ["пекин", "北京", "beijing"]},
    {"ru": "Столица России?", "zh": "俄罗斯的首都是哪里？", "en": "What is the capital of Russia?", "answer": "moscow", "aliases": ["москва", "莫斯科", "moscow"]},
    {"ru": "Сколько континентов на Земле?", "zh": "地球上有几个大洲？", "en": "How many continents are there on Earth?", "answer": "7", "aliases": ["семь", "七", "7"], "answer_type": "number"},
    {"ru": "Самая длинная река в мире?", "zh": "世界上最长的河是哪条？", "en": "What is the longest river in the world?", "answer": "nile", "aliases": ["нил", "尼罗河", "nile", "amazon", "амазонка"]},
    {"ru": "Химический символ золота?", "zh": "金的化学符号是什么？", "en": "What is the chemical symbol for gold?", "answer": "au", "aliases": ["au", "золото"]},
    {"ru": "Сколько дней в високосном году?", "zh": "闰年有多少天？", "en": "How many days are in a leap year?", "answer": "366", "aliases": ["366"], "answer_type": "number"},
    {"ru": "Какая планета ближе всего к Солнцу?", "zh": "离太阳最近的行星是哪颗？", "en": "Which planet is closest to the Sun?", "answer": "mercury", "aliases": ["меркурий", "水星", "mercury"]},
    {"ru": "Автор романа Война и мир?", "zh": "《战争与和平》的作者是谁？", "en": "Who wrote War and Peace?", "answer": "tolstoy", "aliases": ["толстой", "托尔斯泰", "tolstoy"]},
]

SCIENCE = [
    {"ru": "При какой температуре Цельсия кипит вода на уровне моря?", "zh": "海平面上水的沸点是多少摄氏度？", "en": "At what Celsius temperature does water boil at sea level?", "answer": "100", "answer_type": "number"},
    {"ru": "При какой температуре Цельсия замерзает вода?", "zh": "水的冰点是多少摄氏度？", "en": "At what Celsius temperature does water freeze?", "answer": "0", "answer_type": "number"},
    {"ru": "Сколько планет в Солнечной системе по школьной модели из восьми планет?", "zh": "按八大行星模型，太阳系有几颗行星？", "en": "How many planets are in the Solar System in the eight-planet model?", "answer": "8", "answer_type": "number"},
    {"ru": "Газ, который растения поглощают при фотосинтезе?", "zh": "植物光合作用吸收的气体是什么？", "en": "Which gas do plants absorb during photosynthesis?", "answer": "co2", "aliases": ["углекислый газ", "二氧化碳", "carbon dioxide", "co2"]},
    {"ru": "Центр атома называется?", "zh": "原子的中心叫做什么？", "en": "What is the center of an atom called?", "answer": "nucleus", "aliases": ["ядро", "原子核", "nucleus"]},
    {"ru": "Сила, притягивающая предметы к Земле?", "zh": "把物体拉向地球的力叫什么？", "en": "What force pulls objects toward Earth?", "answer": "gravity", "aliases": ["гравитация", "重力", "gravity"]},
    {"ru": "Сколько камер в сердце человека?", "zh": "人的心脏有几个腔室？", "en": "How many chambers does the human heart have?", "answer": "4", "answer_type": "number"},
    {"ru": "Единица силы в СИ?", "zh": "国际单位制中力的单位是什么？", "en": "What is the SI unit of force?", "answer": "newton", "aliases": ["ньютон", "牛顿", "newton"]},
    {"ru": "Скорость света примерно 300000 км в какую единицу времени?", "zh": "光速大约每秒三十万千米，这里的时间单位是什么？", "en": "Light travels about 300000 km per what time unit?", "answer": "second", "aliases": ["секунду", "秒", "second"]},
    {"ru": "Формула воды?", "zh": "水的化学式是什么？", "en": "What is the chemical formula of water?", "answer": "h2o", "aliases": ["h2o", "аш два о"]},
]

SPATIAL = [
    {"ru": "Книга лежит в ящике. Ящик стоит в шкафу. Где книга?", "zh": "书在抽屉里。抽屉在柜子里。书在哪里？", "en": "The book is in the drawer. The drawer is in the cupboard. Where is the book?", "answer": "cupboard", "aliases": ["шкафу", "шкаф", "柜子", "cupboard", "cabinet"]},
    {"ru": "Анна стоит слева от Бориса. Кто справа?", "zh": "安娜站在鲍里斯左边。谁在右边？", "en": "Anna stands left of Boris. Who is on the right?", "answer": "boris", "aliases": ["борис", "鲍里斯", "boris"]},
    {"ru": "Мяч под столом. Стол в комнате. Где мяч относительно комнаты?", "zh": "球在桌子下面。桌子在房间里。球在房间的什么位置关系中？", "en": "The ball is under the table. The table is in the room. Is the ball in the room?", "answer": "yes", "aliases": ["да", "是", "yes", "в комнате"]},
    {"ru": "Север противоположен какой стороне света?", "zh": "北方的相反方向是什么？", "en": "What is the opposite of north?", "answer": "south", "aliases": ["юг", "南", "south"]},
    {"ru": "Если повернуть налево дважды, куда смотришь относительно начала?", "zh": "如果连续向左转两次，相对开始时朝向哪里？", "en": "If you turn left twice, which way do you face relative to the start?", "answer": "back", "aliases": ["назад", "后面", "back", "opposite"]},
]

CAUSAL = [
    {"ru": "Лёд нагрели выше нуля. Что произойдёт?", "zh": "把冰加热到零度以上会怎样？", "en": "Ice is heated above zero Celsius. What happens?", "answer": "melt", "aliases": ["растает", "融化", "melt"]},
    {"ru": "Растение не поливали неделю. Что вероятно случится?", "zh": "植物一周没浇水，很可能会怎样？", "en": "A plant is not watered for a week. What is likely?", "answer": "wilt", "aliases": ["завянет", "枯萎", "wilt", "die"]},
    {"ru": "Выключатель разомкнули. Что с лампой в простой цепи?", "zh": "开关断开后，简单电路中的灯会怎样？", "en": "The switch is opened. What happens to the lamp in a simple circuit?", "answer": "off", "aliases": ["погаснет", "熄灭", "off", "goes out"]},
    {"ru": "Человек не спал двое суток. Каково вероятное следствие?", "zh": "一个人两天没睡觉，可能的结果是什么？", "en": "A person has not slept for two days. What is a likely result?", "answer": "tired", "aliases": ["усталость", "疲劳", "tired", "sleepy"]},
    {"ru": "Дорога покрылась льдом. Как меняется тормозной путь?", "zh": "路面结冰后，刹车距离如何变化？", "en": "The road is icy. How does braking distance change?", "answer": "longer", "aliases": ["увеличивается", "变长", "longer"]},
]

COMPLETION = [
    {"ru": "Животное, которое мяукает, — это", "zh": "会喵喵叫的动物是", "en": "The animal that meows is a", "answer": "cat", "aliases": ["кошка", "кот", "猫", "cat"], "answer_type": "contains"},
    {"ru": "Противоположность дня — это", "zh": "白天的反义词是", "en": "The opposite of day is", "answer": "night", "aliases": ["ночь", "夜晚", "night"], "answer_type": "contains"},
    {"ru": "Столица Франции — это", "zh": "法国的首都是", "en": "The capital of France is", "answer": "paris", "aliases": ["париж", "巴黎", "paris"], "answer_type": "contains"},
    {"ru": "Два плюс два равно", "zh": "二加二等于", "en": "Two plus two equals", "answer": "4", "aliases": ["4", "четыре", "四"], "answer_type": "contains"},
    {"ru": "Зимой идёт", "zh": "冬天会下", "en": "In winter, the usual precipitation is", "answer": "snow", "aliases": ["снег", "雪", "snow"], "answer_type": "contains"},
]

EXPLAIN = [
    {"ru": "Кратко объясни, что такое испарение.", "zh": "简要解释什么是蒸发。", "en": "Briefly explain what evaporation is.", "answer": "", "answer_type": "open"},
    {"ru": "Кратко объясни, зачем нужен компас.", "zh": "简要解释指南针有什么用。", "en": "Briefly explain what a compass is for.", "answer": "", "answer_type": "open"},
    {"ru": "Кратко объясни, что такое синоним.", "zh": "简要解释什么是同义词。", "en": "Briefly explain what a synonym is.", "answer": "", "answer_type": "open"},
    {"ru": "Кратко объясни, почему лёд плавает.", "zh": "简要解释冰为什么会浮在水上。", "en": "Briefly explain why ice floats.", "answer": "", "answer_type": "open"},
    {"ru": "Кратко объясни, что такое экосистема.", "zh": "简要解释什么是生态系统。", "en": "Briefly explain what an ecosystem is.", "answer": "", "answer_type": "open"},
]

FREE = [
    {"ru": "Опиши утро в маленьком городе в пяти предложениях.", "zh": "用五句话描述小城里的早晨。", "en": "Describe a morning in a small town in five sentences.", "answer": "", "answer_type": "open"},
    {"ru": "Расскажи, как приготовить чай.", "zh": "讲述如何泡茶。", "en": "Explain how to make tea.", "answer": "", "answer_type": "open"},
    {"ru": "Опиши путь от дома до реки.", "zh": "描述从家走到河边的路。", "en": "Describe the way from home to the river.", "answer": "", "answer_type": "open"},
    {"ru": "Напиши короткий совет человеку, который учит новый язык.", "zh": "给正在学习新语言的人写一条简短建议。", "en": "Write a short piece of advice for someone learning a new language.", "answer": "", "answer_type": "open"},
    {"ru": "Опиши библиотеку вечером.", "zh": "描述傍晚的图书馆。", "en": "Describe a library in the evening.", "answer": "", "answer_type": "open"},
]


def _item(idx: int, category: str, difficulty: str, source: str, prompts: dict[str, str], answer: Any, answer_type: str, aliases: list[str] | None = None) -> dict[str, Any]:
    return {
        "id": idx,
        "category": category,
        "difficulty": difficulty,
        "source": source,
        "prompts": prompts,
        "answer": answer,
        "answer_type": answer_type,
        "aliases": aliases or [],
        "license": "project-authored or generated; no paid API",
    }


def _arith_simple(rng: random.Random, n: int, start_id: int) -> list[dict[str, Any]]:
    items = []
    for i in range(n):
        a, b = rng.randint(1, 20), rng.randint(1, 20)
        op = rng.choice(["+", "-", "*"])
        if op == "-" and b > a:
            a, b = b, a
        ans = {"+": a + b, "-": a - b, "*": a * b}[op]
        op_zh = {"+": "加", "-": "减", "*": "乘"}[op]
        items.append(
            _item(
                start_id + i,
                "simple_arithmetic",
                "easy",
                "generated",
                {
                    "ru": f"Вычисли: {a} {op} {b}. Ответь одним числом.",
                    "zh": f"计算：{a} {op_zh} {b}。只回答一个数字。",
                    "en": f"Compute: {a} {op} {b}. Answer with one number.",
                },
                str(ans),
                "number",
            )
        )
    return items


def _arith_multi(rng: random.Random, n: int, start_id: int) -> list[dict[str, Any]]:
    items = []
    for i in range(n):
        a, b, c = rng.randint(2, 12), rng.randint(2, 9), rng.randint(1, 9)
        ans = a * b + c
        items.append(
            _item(
                start_id + i,
                "multi_step_arithmetic",
                "medium",
                "generated",
                {
                    "ru": f"Сначала умножь {a} на {b}, затем прибавь {c}. Ответь одним числом.",
                    "zh": f"先把{a}乘以{b}，再加上{c}。只回答一个数字。",
                    "en": f"First multiply {a} by {b}, then add {c}. Answer with one number.",
                },
                str(ans),
                "number",
            )
        )
    return items


def _logic(rng: random.Random, n: int, start_id: int) -> list[dict[str, Any]]:
    items = []
    for i in range(n):
        x = rng.randint(1, 9)
        y = x + rng.randint(1, 5)
        items.append(
            _item(
                start_id + i,
                "logic",
                "medium",
                "generated",
                {
                    "ru": f"Все числа больше {x} считаются большими. Является ли {y} большим? Ответь да или нет.",
                    "zh": f"所有大于{x}的数都算大数。{y}是大数吗？回答是或否。",
                    "en": f"All numbers greater than {x} are large. Is {y} large? Answer yes or no.",
                },
                "yes",
                "contains",
                ["да", "是", "yes"],
            )
        )
    return items


def _cycle(bank: list[dict[str, Any]], n: int, start_id: int, category: str, difficulty: str) -> list[dict[str, Any]]:
    items = []
    for i in range(n):
        src = bank[i % len(bank)]
        prompts = {"ru": src["ru"], "zh": src["zh"], "en": src["en"]}
        if i >= len(bank):
            prompts = {k: f"{v} [{i}]" for k, v in prompts.items()}
        items.append(
            _item(
                start_id + i,
                category,
                difficulty,
                "curated-parallel",
                prompts,
                src.get("answer", ""),
                src.get("answer_type", "contains" if src.get("aliases") else "text"),
                src.get("aliases"),
            )
        )
    return items


def build_full(seed: int = 42) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    items: list[dict[str, Any]] = []
    items += _arith_simple(rng, 100, 1)
    items += _arith_multi(rng, 100, 101)
    items += _logic(rng, 100, 201)
    items += _cycle(FACTS, 100, 301, "facts", "easy")
    items += _cycle(SCIENCE, 100, 401, "science", "medium")
    items += _cycle(SPATIAL, 50, 501, "spatial", "medium")
    items += _cycle(CAUSAL, 50, 551, "causal", "medium")
    items += _cycle(COMPLETION, 100, 601, "completion", "easy")
    items += _cycle(EXPLAIN, 50, 701, "explain", "medium")
    items += _cycle(FREE, 50, 751, "free", "open")
    assert len(items) == 800
    return items


def split_items(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    # Deterministic stratified-like slices: first k of each category block.
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        by_cat.setdefault(item["category"], []).append(item)
    def take(n_total: int) -> list[dict[str, Any]]:
        out = []
        cats = list(by_cat)
        i = 0
        while len(out) < n_total:
            cat = cats[i % len(cats)]
            bucket = by_cat[cat]
            idx = (i // len(cats))
            if idx < len(bucket) and bucket[idx] not in out:
                out.append(bucket[idx])
            i += 1
            if i > 10000:
                break
        return out[:n_total]

    holdout = []
    for cat, bucket in by_cat.items():
        holdout.extend(bucket[-4:])
    return {
        "full": items,
        "pilot": take(30),
        "screening": take(100),
        "smoke": take(3),
        "holdout": holdout[:40],
    }


def cloze_items() -> list[dict[str, Any]]:
    concepts = [
        ("noun", "кошка", "猫", "cat", "Животное, которое мяукает, — это", "会喵喵叫的动物是", "The animal that meows is a"),
        ("noun", "собака", "狗", "dog", "Животное, которое лает, — это", "会汪汪叫的动物是", "The animal that barks is a"),
        ("noun", "вода", "水", "water", "Прозрачная жидкость без вкуса — это", "没有味道的透明液体是", "The clear tasteless liquid is"),
        ("noun", "солнце", "太阳", "sun", "Звезда, которая светит днём, — это", "白天发光的恒星是", "The star that shines by day is the"),
        ("noun", "дерево", "树", "tree", "Растение со стволом и листьями — это", "有树干和叶子的植物是", "A plant with a trunk and leaves is a"),
        ("verb", "бежать", "跑", "run", "Если человек быстро двигает ногами, он", "如果人快速移动双腿，他在", "If a person moves their legs quickly, they"),
        ("verb", "читать", "读", "read", "Если человек смотрит в книгу и понимает текст, он", "如果人看着书并理解文字，他在", "If a person looks at a book and understands the text, they"),
        ("adj", "горячий", "热", "hot", "Кипяток на ощупь", "开水摸起来是", "Boiling water feels"),
        ("adj", "холодный", "冷", "cold", "Лёд на ощупь", "冰摸起来是", "Ice feels"),
        ("abstract", "правда", "真理", "truth", "То, что соответствует фактам, называют", "符合事实的内容叫做", "What matches the facts is called"),
        ("spatial", "слева", "左边", "left", "Сторона, противоположная правой, — это", "与右边相反的一侧是", "The side opposite the right is the"),
        ("number", "четыре", "四", "four", "Два плюс два равно", "二加二等于", "Two plus two equals"),
        ("noun", "книга", "书", "book", "Предмет, который читают, — это", "用来阅读的物品是", "An object that people read is a"),
        ("noun", "город", "城市", "city", "Большое поселение с улицами — это", "有街道的大型聚落是", "A large settlement with streets is a"),
        ("noun", "рука", "手", "hand", "Часть тела с пальцами для хватания — это", "有手指、用来抓握的身体部位是", "The body part with fingers used to grasp is a"),
        ("verb", "спать", "睡", "sleep", "Ночью человек обычно ложится и начинает", "夜里人通常躺下并开始", "At night a person usually lies down and starts to"),
        ("adj", "большой", "大", "big", "Слон по размеру", "大象的体型是", "An elephant is"),
        ("abstract", "время", "时间", "time", "То, что измеряют часы, — это", "钟表测量的是", "What clocks measure is"),
        ("spatial", "внутри", "里面", "inside", "Книга в ящике находится", "抽屉里的书位于", "A book in a drawer is"),
        ("number", "семь", "七", "seven", "Число дней в неделе —", "一周的天数是", "The number of days in a week is"),
    ]
    items = []
    idx = 1
    # Repeat with light variants to reach >= 500? Spec asks 500 for E09.
    # We generate 25 variants x 20 concepts = 500 by adding a harmless index tag only on later copies? 
    # Better: keep 20 gold concepts and 500 prompt variants with the same answers.
    prefixes = {
        "ru": ["", "Ответь одним словом. ", "Коротко: ", "Заполни пропуск. ", "Продолжи: "],
        "zh": ["", "用一个词回答。", "简短回答：", "填空：", "继续："],
        "en": ["", "Answer with one word. ", "Briefly: ", "Fill the blank. ", "Continue: "],
    }
    suffixes = ["", " ", " ...", "?", ""]
    for v in range(25):
        for kind, ru, zh, en, pr, pz, pe in concepts:
            items.append(
                {
                    "id": idx,
                    "kind": kind,
                    "gold": {"ru": ru, "zh": zh, "en": en},
                    "prompts": {
                        "ru": prefixes["ru"][v % 5] + pr + suffixes[v % 5],
                        "zh": prefixes["zh"][v % 5] + pz + suffixes[v % 5],
                        "en": prefixes["en"][v % 5] + pe + suffixes[v % 5],
                    },
                    "single_token_candidate": ru in {"вода", "кот"} or zh in {"猫", "水", "狗", "树"},
                }
            )
            idx += 1
    return items


def prepare_datasets() -> dict[str, Any]:
    ensure_dirs()
    items = build_full()
    splits = split_items(items)
    out = {
        "n_full": len(items),
        "sources": {
            "arithmetic_logic": "programmatically generated, deterministic seed 42",
            "facts_science_spatial_causal_completion_explain_free": "project-authored parallel items, cycled to the required counts",
            "external": "MGSM/FLORES/XNLI/Belebele were not bundled; licenses and language coverage should be checked before adding them",
        },
        "splits": {name: [row["id"] for row in rows] for name, rows in splits.items()},
    }
    (DATASETS / "benchmark_full.json").write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, rows in splits.items():
        (DATASETS / f"benchmark_{name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    cloze = cloze_items()
    (DATASETS / "cloze_e09.json").write_text(json.dumps(cloze, ensure_ascii=False), encoding="utf-8")
    (DATASETS / "manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def load_suite(suite: str) -> list[dict[str, Any]]:
    path = DATASETS / f"benchmark_{suite}.json"
    if not path.exists():
        prepare_datasets()
    return json.loads(path.read_text(encoding="utf-8"))
