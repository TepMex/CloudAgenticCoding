from polyglot.benchmarks.build import build_full, cloze_items, split_items
from polyglot.metrics.score import score_item
from polyglot.metrics.stats import mcnemar_p


def test_full_benchmark_size_and_parallel_prompts():
    items = build_full()
    assert len(items) == 800
    cats = {}
    for item in items:
        cats[item["category"]] = cats.get(item["category"], 0) + 1
        assert set(item["prompts"]) == {"ru", "zh", "en"}
    assert cats["simple_arithmetic"] == 100
    assert cats["spatial"] == 50
    splits = split_items(items)
    assert len(splits["pilot"]) == 30
    assert len(splits["screening"]) == 100
    assert len(splits["holdout"]) == 40


def test_cloze_has_500():
    assert len(cloze_items()) == 500


def test_number_scoring():
    item = {"answer": "12", "answer_type": "number"}
    assert score_item(item, "steps...\n12")["correct"] is True
    assert score_item(item, "11")["correct"] is False


def test_mcnemar_identical():
    assert mcnemar_p([True, False], [True, False]) == 1.0
