import torch

from polyglot.decoding.sampling import sample_token
from polyglot.masks.language import apply_hard_mask, apply_soft_mask, build_language_masks
from tests.fakes import FakeTokenizer, fake_records


def test_hard_mask_blocks_forbidden():
    tok = FakeTokenizer()
    masks = build_language_masks(fake_records(tok), tok.vocab_size, torch.device("cpu"))
    logits = torch.arange(tok.vocab_size, dtype=torch.float32)
    allowed = masks.allowed("ZH", "strict")
    masked = apply_hard_mask(logits, allowed)
    chosen = int(torch.argmax(masked).item())
    assert masks.categories[chosen] in {"ZH", "SPECIAL"}
    assert torch.isneginf(masked[~allowed]).all()


def test_soft_mask_adds_bonus():
    logits = torch.tensor([1.0, 1.0, 1.0])
    bonus = torch.tensor([0.0, 1.0, 0.0])
    out = apply_soft_mask(logits, bonus, 2.0)
    assert float(out[1]) == 3.0
    assert float(out[0]) == 1.0


def test_constraints_before_top_k():
    tok = FakeTokenizer()
    masks = build_language_masks(fake_records(tok), tok.vocab_size, torch.device("cpu"))
    logits = torch.zeros(tok.vocab_size)
    logits[5] = 10.0  # EN the
    logits[8] = 3.0  # ZH 猫
    allowed = masks.allowed("ZH", "strict")
    masked = apply_hard_mask(logits, allowed)
    chosen = sample_token(masked, temperature=0.0, top_k=1)
    assert masks.categories[chosen] in {"ZH", "SPECIAL"}


def test_empty_allowed_set_raises():
    logits = torch.full((4,), float("-inf"))
    try:
        sample_token(logits, temperature=0.0)
        raised = False
    except RuntimeError as exc:
        raised = "empty_allowed_set" in str(exc)
    assert raised


def test_neutral_modes():
    tok = FakeTokenizer()
    masks = build_language_masks(fake_records(tok), tok.vocab_size, torch.device("cpu"))
    strict = masks.allowed("RU", "strict")
    free = masks.allowed("RU", "free")
    space_id = tok.convert_tokens_to_ids(" ")
    assert bool(strict[space_id]) is False
    assert bool(free[space_id]) is True
