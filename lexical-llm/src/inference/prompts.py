from __future__ import annotations

BASE_PROMPT = """你是一位专业的中文分级阅读编辑。

请把下面的中文改写成更容易理解的中文。

要求：
1. 尽量使用简单、常用的词语。
2. 使用简短、自然的句子。
3. 保留原文的所有重要信息。
4. 保留人物、地点、数字和事件之间的关系。
5. 不要增加原文中没有的信息。
6. 不要改变原文的意思。
7. 如果一个词太难，可以用几个简单的词来解释。
8. 只输出改写后的中文，不要解释你的修改。

原文：
{source_text}
"""

ITERATIVE_PROMPT = """你是一位专业的中文分级阅读编辑。

请把下面的中文改写成更容易理解的中文。必须保留原文意思。

原文：
{source_text}

上一稿：
{draft}

请替换这些较难的词，尽量改成更简单的说法：
{unknown_words}

只输出改写后的中文，不要解释。
"""

EXPLAIN_PROMPT = """你是一位专业的中文分级阅读编辑。

请把下面的中文改写成更容易理解的中文。
如果某个难词换成简单说法会明显损失意思，可以保留原词，并在括号里用简单中文解释，格式：难词（=简单解释）。
解释里尽量使用简单词语。
只输出改写后的中文。

原文：
{source_text}
"""

VOCAB_PROMPT = """你是一位专业的中文分级阅读编辑。

请把下面的中文改写成更容易理解的中文。尽量只使用下面列出的熟悉材料。
保留原文的所有重要信息，不要增加新信息。只输出改写后的中文。

熟悉材料：
{vocab_block}

原文：
{source_text}
"""


def render_prompt(source_text: str, kind: str = "baseline", **kwargs) -> str:
    if kind == "iterative":
        return ITERATIVE_PROMPT.format(source_text=source_text, draft=kwargs.get("draft", ""), unknown_words=kwargs.get("unknown_words", ""))
    if kind == "explain":
        return EXPLAIN_PROMPT.format(source_text=source_text)
    if kind == "vocab":
        return VOCAB_PROMPT.format(source_text=source_text, vocab_block=kwargs.get("vocab_block", ""))
    return BASE_PROMPT.format(source_text=source_text)


def chat_prompt(tokenizer, user_text: str, enable_thinking: bool = False) -> str:
    messages = [{"role": "user", "content": user_text}]
    kwargs = {"tokenize": False, "add_generation_prompt": True}
    try:
        return tokenizer.apply_chat_template(messages, enable_thinking=enable_thinking, **kwargs)
    except TypeError:
        return tokenizer.apply_chat_template(messages, **kwargs)
