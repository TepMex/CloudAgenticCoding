import torch

from polyglot.decoding.loop import generate
from polyglot.masks.language import build_language_masks
from polyglot.schedules.engine import parse_schedule
from tests.fakes import FakeModel, FakeTokenizer, fake_records


def _setup():
    tok = FakeTokenizer()
    model = FakeModel(tok.vocab_size)
    masks = build_language_masks(fake_records(tok), tok.vocab_size, torch.device("cpu"))
    return tok, model, masks


def test_unconstrained_picks_preferred_english():
    tok, model, masks = _setup()
    sched = parse_schedule({"type": "none", "pattern": []})
    result = generate(model, tok, "hello", sched, masks, max_new_tokens=3, temperature=0.0, record_steps=True)
    assert result.token_ids[0] == tok.convert_tokens_to_ids("the")
    assert result.steps[0]["selected_language"] == "EN"


def test_hard_zh_mask_changes_token():
    tok, model, masks = _setup()
    sched = parse_schedule(
        {"type": "monolingual", "pattern": [{"language": "ZH", "tokens": 1}], "neutral_tokens": "strict"}
    )
    result = generate(model, tok, "hello", sched, masks, max_new_tokens=4, temperature=0.0)
    langs = [step["selected_language"] for step in result.steps if step["category"] != "SPECIAL"]
    assert langs
    assert all(lang == "ZH" for lang in langs)


def test_eos_stops_generation():
    tok, model, masks = _setup()
    model.prefer_id = tok.eos_token_id
    sched = parse_schedule({"type": "none"})
    result = generate(model, tok, "hello", sched, masks, max_new_tokens=8, temperature=0.0)
    assert result.stopped_reason == "eos"
    assert result.token_ids[-1] == tok.eos_token_id


def test_empty_mask_stops():
    tok, model, masks = _setup()
    sched = parse_schedule({"type": "none"})
    allowed = torch.zeros(tok.vocab_size, dtype=torch.bool)
    result = generate(
        model,
        tok,
        "hello",
        sched,
        masks,
        max_new_tokens=4,
        allowed_override=allowed,
    )
    assert result.stopped_reason == "empty_allowed_set"
    assert result.token_ids == []


def test_kv_cache_is_passed():
    tok, model, masks = _setup()
    sched = parse_schedule({"type": "none"})
    generate(model, tok, "hello", sched, masks, max_new_tokens=3, temperature=0.0)
    assert model.calls == 3
