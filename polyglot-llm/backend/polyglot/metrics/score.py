from __future__ import annotations

import re
from typing import Any


NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")


def extract_answer(text: str, answer_type: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    tail = lines[-1] if lines else cleaned
    if answer_type == "number":
        nums = NUM_RE.findall(cleaned.replace(",", "."))
        return nums[-1].replace(",", ".") if nums else tail
    if answer_type == "choice":
        return tail.lower()
    return tail.lower()


def normalize_gold(answer: Any, answer_type: str) -> str:
    if answer_type == "number":
        return str(answer).replace(",", ".")
    return str(answer).strip().lower()


def score_item(item: dict[str, Any], text: str) -> dict[str, Any]:
    answer_type = item.get("answer_type", "text")
    gold = normalize_gold(item.get("answer", ""), answer_type)
    pred = extract_answer(text, answer_type)
    correct = False
    if answer_type == "number":
        try:
            correct = abs(float(pred) - float(gold)) < 1e-6
        except ValueError:
            correct = False
    elif answer_type == "contains":
        aliases = [gold, *[str(a).lower() for a in item.get("aliases", [])]]
        blob = (text or "").lower()
        correct = any(alias and alias in blob for alias in aliases)
    elif answer_type == "open":
        correct = None
    else:
        aliases = [gold, *[str(a).lower() for a in item.get("aliases", [])]]
        correct = pred in aliases or any(alias and alias in (text or "").lower() for alias in aliases)
    return {"prediction": pred, "gold": gold, "correct": correct}
