from __future__ import annotations

from typing import Any


LANG_NAME = {"ru": "Russian", "zh": "Chinese", "en": "English", "RU": "Russian", "ZH": "Chinese", "EN": "English"}


def chat_prompt(tokenizer, user_text: str, enable_thinking: bool = False) -> str:
    messages = [{"role": "user", "content": user_text}]
    kwargs: dict[str, Any] = {"tokenize": False, "add_generation_prompt": True}
    try:
        return tokenizer.apply_chat_template(messages, enable_thinking=enable_thinking, **kwargs)
    except TypeError:
        return tokenizer.apply_chat_template(messages, **kwargs)


def task_prompt(item: dict[str, Any], lang: str, force_answer_lang: str | None = None, extra: str = "") -> str:
    text = item["prompts"][lang]
    instruction = {
        "ru": "Реши задачу. Сначала кратко рассуждай, затем дай ответ.",
        "zh": "解答这个问题。先简要推理，再给出答案。",
        "en": "Solve the task. Reason briefly, then give the answer.",
    }[lang]
    if item.get("answer_type") == "open":
        instruction = {
            "ru": "Напиши связный ответ.",
            "zh": "写出连贯的回答。",
            "en": "Write a coherent answer.",
        }[lang]
    parts = [instruction, text]
    if force_answer_lang:
        parts.append(
            {
                "ru": f"Отвечай на языке: {LANG_NAME[force_answer_lang]}.",
                "zh": f"请用这种语言回答：{LANG_NAME[force_answer_lang]}。",
                "en": f"Answer in {LANG_NAME[force_answer_lang]}.",
            }[lang]
        )
    if extra:
        parts.append(extra)
    return "\n".join(parts)


def final_answer_prompt(item: dict[str, Any], lang: str, reasoning: str) -> str:
    question = item["prompts"][lang]
    return {
        "ru": f"Задача: {question}\nРассуждение:\n{reasoning}\nДай только краткий финальный ответ без нового длинного рассуждения.",
        "zh": f"题目：{question}\n推理：\n{reasoning}\n只给出简短的最终答案，不要重新写长篇推理。",
        "en": f"Task: {question}\nReasoning:\n{reasoning}\nGive only a short final answer. Do not write a new long reasoning.",
    }[lang]
