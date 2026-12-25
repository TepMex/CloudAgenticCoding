import torch

from src.strategies.base import DecodeState, DecodeStrategy
from src.strategies.registry import EXPERIMENT_IDS, config_for
from src.tokenizer.catalog import TokenCatalog
from src.tokenizer.utf8_guard import Utf8Guard
from src.vocabulary.profile import Profile


def test_all_experiments_registered():
    assert EXPERIMENT_IDS[0] == "E00"
    assert EXPERIMENT_IDS[-1] == "E22"
    assert config_for("E02").mode == "hard"
    assert config_for("E05").penalty == 2.0
    assert config_for("E11").mode == "dynamic"
    assert config_for("E12").mode == "continuous"


def test_hard_mask_does_not_reuse_empty_cache_after_protected_prefix():
    tokens = ["过", "忘", "川", "河", "掉"]
    token_bytes = [t.encode("utf-8") for t in tokens]
    profile = Profile(
        profile_id="toy",
        known_characters={"过", "河", "掉"},
        known_words={"过河"},
        protected_terms={"忘川"},
    )
    guard = Utf8Guard(token_bytes, known_characters=profile.known_characters, protected_terms=profile.protected_terms)
    catalog = TokenCatalog(
        vocab_size=len(tokens),
        token_bytes=token_bytes,
        complete_text=tokens,
        unknown_counts=[0, 1, 1, 0, 0],
        han_counts=[1, 1, 1, 1, 1],
        incomplete=[False] * len(tokens),
        eos=set(),
        banned=set(),
        special=set(),
    )
    strategy = DecodeStrategy(config_for("E02"), profile, guard, catalog)
    closed = strategy.allowed_mask(DecodeState(history="过"), torch.device("cpu"))
    assert bool(closed[0]) and bool(closed[1]) and bool(closed[3])
    opened = strategy.allowed_mask(DecodeState(history="过忘"), torch.device("cpu"))
    assert bool(opened[2])  # 川 completes 忘川
    assert not bool(opened[3])  # 河 would leave unknown 忘
    assert not bool(opened[4])  # 掉 would leave unknown 忘
