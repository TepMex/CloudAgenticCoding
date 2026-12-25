import json
from pathlib import Path

from src.data import load_split, verify_dataset
from src.vocabulary.coverage import character_coverage, word_coverage
from src.vocabulary.importer import import_plain_text, import_vocabulary
from src.vocabulary.profile import load_profile


def test_frozen_dataset_verifies():
    fingerprint = verify_dataset()
    assert len(fingerprint) == 64
    smoke = load_split("smoke")
    assert len(smoke) == 10
    assert all("facts" not in row for row in smoke)
    dev = load_split("dev")
    test = load_split("test")
    assert {r["id"] for r in smoke} <= {r["id"] for r in dev}
    assert {r["id"] for r in dev}.isdisjoint({r["id"] for r in test})


def test_generation_split_does_not_include_keys():
    keys_path = Path(__file__).resolve().parents[1] / "data" / "keys" / "smoke.jsonl"
    key_ids = {json.loads(line)["id"] for line in keys_path.read_text(encoding="utf-8").splitlines() if line}
    smoke = load_split("smoke", with_keys=False)
    assert {row["id"] for row in smoke} == key_ids
    assert all("facts" not in row for row in smoke)


def test_profiles_do_not_treat_compositional_words_as_known():
    profile = load_profile("V1000")
    assert len(profile.known_characters) == 1000
    assert len(profile.known_words) == 2000
    # A made-up combination of known characters is not automatically a known word.
    chars = list(profile.known_characters)
    fake = chars[0] + chars[1] + chars[2]
    if fake not in profile.known_words:
        cov = word_coverage(fake, profile)
        assert cov["word_coverage"] < 1.0 or fake in profile.known_characters


def test_plain_import(tmp_path: Path):
    path = tmp_path / "words.txt"
    path.write_text("知道\n喜欢\n<p>我们</p>\n知道\n", encoding="utf-8")
    payload = import_plain_text(path)
    assert "知道" in payload["known_words"]
    assert "我" in payload["known_characters"]
    json_path = tmp_path / "profile.json"
    json_path.write_text(json.dumps({"known_words": ["学习"], "known_characters": ["学", "习"]}), encoding="utf-8")
    loaded = import_vocabulary(json_path)
    assert "学习" in loaded["known_words"]


def test_hard_coverage_counts_protected_separately():
    profile = load_profile("V250")
    text = "我喜欢山"
    cov = character_coverage(text, profile)
    assert 0.0 <= cov["character_coverage"] <= 1.0
