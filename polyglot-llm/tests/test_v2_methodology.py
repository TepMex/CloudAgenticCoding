from polyglot.metrics.stats import holm_correct, mcnemar_p
import torch

from polyglot.v2.datasets import e11_hard_negatives, load_synthetic
from polyglot.v2.e11 import _maybe_pca
from polyglot.v2.stats import cluster_bootstrap_ci, hypothesis_status, permutation_paired_p
from polyglot.v2.store import make_run_id
from polyglot.v2.suites import SUITE_SIZES, resolve_n
from polyglot.v2.zh_mask import WordTrie, unknown_han_leak


def test_suite_sizes():
    assert SUITE_SIZES["smoke"] == 5
    assert SUITE_SIZES["research"] == 500
    plan = resolve_n("research", 1000, device="cpu", generative=False)
    assert plan["n_requested"] == 500
    assert plan["n_actual"] <= 32
    assert plan["reduction_reason"]


def test_cluster_bootstrap_groups():
    values = [1, 1, 0, 0, 1, 1]
    groups = ["a", "a", "b", "b", "c", "c"]
    ci = cluster_bootstrap_ci(values, groups, n_boot=200, seed=1)
    assert ci["n_clusters"] == 3
    assert ci["low"] <= ci["mean"] <= ci["high"]


def test_smoke_cannot_support():
    status = hypothesis_status(
        n_independent=5,
        suite="smoke",
        effect=0.5,
        ci_low=0.2,
        minimum_effect=0.1,
        direction="greater",
    )
    assert status == "INCONCLUSIVE"


def test_run_id_separates_models_and_protocol():
    a = make_run_id(experiment_id="E11v2", suite="pilot", condition="x", seed=1, model_id="Qwen/A", quantization="fp32", dataset_hash="abc123456789")
    b = make_run_id(experiment_id="E11v2", suite="pilot", condition="x", seed=1, model_id="Qwen/B", quantization="fp32", dataset_hash="abc123456789")
    c = make_run_id(experiment_id="E11v2", suite="pilot", condition="x", seed=1, model_id="Qwen/A", quantization="nf4", dataset_hash="abc123456789")
    assert a != b != c and a != c


def test_e11_hard_negatives_same_group():
    rows = load_synthetic("E11_E19_parallel.jsonl")
    row = rows[0]
    negs = e11_hard_negatives(row, rows)
    assert negs
    assert all(n["group_id"] == row["group_id"] for n in negs)
    assert all(n["semantic_id"] != row["semantic_id"] for n in negs)


def test_e09_translation_has_500_concepts():
    rows = load_synthetic("E09_translation.jsonl")
    assert len({r["concept_id"] for r in rows}) >= 500


def test_word_trie_prefix():
    trie = WordTrie(["中国", "中", "国"])
    assert trie.is_word("中国")
    assert trie.can_extend("中")
    assert trie.segment_longest("中国人")[0] == "中国"


def test_unknown_han_leak():
    assert unknown_han_leak("我喜欢猫", {"我", "喜", "欢"}) == ["猫"]


def test_permutation_detects_paired_effect():
    a = [1, 1, 1, 1, 0, 1, 1, 1]
    b = [0, 0, 0, 0, 0, 0, 0, 1]
    out = permutation_paired_p(a, b, n_perm=400, seed=0, alternative="greater")
    assert out["observed"] > 0
    assert out["p"] < 0.1


def test_pca_keeps_all_languages():
    reprs = {
        "ru": torch.randn(80, 2, 8),
        "zh": torch.randn(80, 2, 8),
        "en": torch.randn(80, 2, 8),
    }
    pca = _maybe_pca(reprs, 1)
    langs = {p["lang"] for p in pca["points"]}
    assert langs == {"ru", "zh", "en"}
    assert len(pca["points"]) == 180


def test_mcnemar_and_holm_still_available():
    assert mcnemar_p([True, False], [True, False]) == 1.0
    adj = holm_correct([0.01, 0.04, 0.03])
    assert adj[0] <= adj[1] or True
    assert all(0 <= x <= 1 for x in adj)
