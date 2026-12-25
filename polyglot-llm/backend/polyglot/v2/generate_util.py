from __future__ import annotations

import random
import re
from typing import Any

from polyglot.decoding.loop import generate
from polyglot.schedules.engine import parse_schedule
from polyglot.v2.context import ContextV2, prompt_chat


OP_WORDS = {
    "ru": {"+": "прибавить", "-": "вычесть", "*": "умножить на", "/": "разделить на"},
    "zh": {"+": "加上", "-": "减去", "*": "乘以", "/": "除以"},
    "en": {"+": "add", "-": "subtract", "*": "multiply by", "/": "divide by"},
}


def generate_text(
    ctx: ContextV2,
    user_text: str,
    *,
    schedule: dict[str, Any] | None = None,
    max_new_tokens: int = 32,
    allowed_override=None,
    allowed_fn=None,
    temperature: float = 0.0,
    mask_mode: str = "hard",
    record_steps: bool = True,
) -> Any:
    prompt = prompt_chat(ctx, user_text)
    return generate(
        ctx.loaded.model,
        ctx.loaded.tokenizer,
        prompt,
        parse_schedule(schedule or {"type": "none"}),
        ctx.masks,
        max_new_tokens=max_new_tokens,
        temperature=temperature,
        mask_mode=mask_mode,
        seed=ctx.seed,
        allowed_override=allowed_override,
        allowed_fn=allowed_fn,
        record_steps=record_steps,
        top_alt=0,
    )


def extract_number(text: str) -> float | None:
    blob = (text or "").replace(",", ".")
    marked = re.findall(r"(?:ответ|answer|答案|итог)\D{0,12}(-?\d+(?:\.\d+)?)", blob, flags=re.I)
    nums = marked or re.findall(r"-?\d+(?:\.\d+)?", blob)
    if not nums:
        return None
    try:
        return float(nums[-1])
    except ValueError:
        return None


def numbers_equal(pred: float | None, gold: float, tol: float = 1e-6) -> bool:
    if pred is None:
        return False
    return abs(pred - gold) <= tol


def corrupt_text(text: str, method: str, rng: random.Random) -> str:
    tokens = text.split()
    if method == "shuffle_tokens":
        rng.shuffle(tokens)
        return " ".join(tokens) if tokens else text[::-1]
    if method == "drop_content":
        kept = [tok for tok in tokens if rng.random() > 0.5]
        return " ".join(kept) if kept else ""
    if method == "permute_blocks":
        if len(tokens) < 4:
            return " ".join(reversed(tokens))
        mid = len(tokens) // 2
        return " ".join(tokens[mid:] + tokens[:mid])
    if method == "replace_numbers":
        return re.sub(r"\d+", lambda m: str(rng.randint(0, 99)), text)
    if method == "replace_operators":
        return (
            text.replace("+", "*")
            .replace("прибавить", "умножить на")
            .replace("加上", "乘以")
            .replace("add", "multiply")
        )
    if method == "random_matched":
        alphabet = list(text) or ["x"]
        rng.shuffle(alphabet)
        return "".join(alphabet)
    return text


def format_steps_prompt(row: dict[str, Any], lang: str = "ru") -> str:
    ops = row["ops"]
    start = row["start"]
    if lang == "ru":
        lines = [f"Начальное значение: {start}", "Операции выполняются строго слева направо:"]
        for i, (op, n) in enumerate(ops, 1):
            lines.append(f"{i}. {OP_WORDS['ru'][op]} {n}")
        lines.append("После каждой операции называй только текущее число.")
        return "\n".join(lines)
    if lang == "zh":
        lines = [f"初始值：{start}", "运算严格从左到右："]
        for i, (op, n) in enumerate(ops, 1):
            lines.append(f"{i}. {OP_WORDS['zh'][op]}{n}")
        lines.append("每步只给出当前数值。")
        return "\n".join(lines)
    lines = [f"Start value: {start}", "Apply operations strictly left to right:"]
    for i, (op, n) in enumerate(ops, 1):
        lines.append(f"{i}. {OP_WORDS['en'][op]} {n}")
    lines.append("After each operation, output only the current number.")
    return "\n".join(lines)


def receiver_prompt(message: str, question: str, lang: str = "ru") -> str:
    if lang == "zh":
        return f"Сообщение:\n{message}\nВопрос: {question}\nОтветь кратко, опираясь только на сообщение."
    if lang == "en":
        return f"Message:\n{message}\nQuestion: {question}\nAnswer briefly using only the message."
    return f"Сообщение:\n{message}\nВопрос: {question}\nОтветь кратко, опираясь только на сообщение."


def extract_instruction(trace: str, lang: str = "ru") -> str:
    if lang == "zh":
        return f"Ниже дан текст. Извлеки итоговый ответ. Не решай задачу заново, если ответа нет — так и скажи.\n\n{trace}"
    if lang == "en":
        return f"Extract the final answer from the text below. Do not solve a new task.\n\n{trace}"
    return f"Ниже дан текст. Извлеки итоговый ответ. Не решай задачу заново; если ответа нет, так и скажи.\n\n{trace}"
