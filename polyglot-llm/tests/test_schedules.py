from polyglot.schedules.engine import parse_schedule


def test_cyclic_token_switch():
    sched = parse_schedule(
        {
            "type": "cyclic",
            "pattern": [{"language": "RU", "tokens": 1}, {"language": "ZH", "tokens": 1}],
            "neutral_tokens": "counted",
        }
    )
    state = sched.initial_state()
    assert sched.required_language(state) == "RU"
    sched.observe(state, "RU", "кот")
    assert sched.required_language(state) == "ZH"
    sched.observe(state, "ZH", "猫")
    assert sched.required_language(state) == "RU"


def test_free_neutral_does_not_advance():
    sched = parse_schedule(
        {
            "type": "cyclic",
            "pattern": [{"language": "RU", "tokens": 1}, {"language": "ZH", "tokens": 1}],
            "neutral_tokens": "free",
        }
    )
    state = sched.initial_state()
    sched.observe(state, "SPACE", " ")
    assert sched.required_language(state) == "RU"
    sched.observe(state, "RU", "кот")
    assert sched.required_language(state) == "ZH"


def test_disable_after():
    sched = parse_schedule(
        {
            "type": "monolingual",
            "pattern": [{"language": "EN", "tokens": 1}],
            "disable_after": 2,
            "neutral_tokens": "counted",
        }
    )
    state = sched.initial_state()
    sched.observe(state, "EN", "the")
    sched.observe(state, "EN", "cat")
    assert sched.required_language(state) is None


def test_block_length_four():
    sched = parse_schedule(
        {
            "type": "cyclic",
            "pattern": [{"language": "RU", "tokens": 4}, {"language": "ZH", "tokens": 4}],
            "neutral_tokens": "counted",
        }
    )
    state = sched.initial_state()
    for _ in range(3):
        sched.observe(state, "RU", "а")
        assert sched.required_language(state) == "RU"
    sched.observe(state, "RU", "а")
    assert sched.required_language(state) == "ZH"
