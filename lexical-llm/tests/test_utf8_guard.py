from src.tokenizer.utf8_guard import Utf8Error, Utf8Guard, split_complete_utf8


def test_split_complete_and_pending():
    text, pending = split_complete_utf8("中".encode("utf-8")[:2])
    assert text == ""
    assert pending == "中".encode("utf-8")[:2]
    text, pending = split_complete_utf8("中".encode("utf-8"))
    assert text == "中"
    assert pending == b""


def test_forbidden_character_cannot_be_assembled_from_fragments():
    known = {"我", "你", "人"}
    forbidden = "禁"
    encoded = forbidden.encode("utf-8")
    assert len(encoded) == 3
    fragments = [bytes([encoded[0]]), bytes([encoded[1]]), bytes([encoded[2]])]
    # Also include the allowed character fragments and EOS-like empty.
    token_bytes = fragments + ["我".encode("utf-8"), "你".encode("utf-8"), b"."]
    guard = Utf8Guard(token_bytes, known_characters=known, unrestricted=False)
    pending = b""
    history = ""
    assembled = []
    for token_id in range(3):
        decision = guard.simulate(pending, token_id, history)
        assembled.append(decision.ok)
        if decision.ok:
            history += decision.text
            pending = decision.pending
    # At least the completing fragment must be rejected; the forbidden char must not appear.
    assert forbidden not in history
    assert assembled[-1] is False or assembled[0] is False


def test_allowed_character_can_be_assembled_from_fragments():
    known = {"中"}
    encoded = "中".encode("utf-8")
    token_bytes = [bytes([encoded[0]]), bytes([encoded[1]]), bytes([encoded[2]])]
    guard = Utf8Guard(token_bytes, known_characters=known)
    pending = b""
    history = ""
    for token_id in range(3):
        decision = guard.simulate(pending, token_id, history)
        assert decision.ok, (token_id, decision)
        history += decision.text
        pending = decision.pending
    assert history == "中"
    assert pending == b""


def test_protected_term_is_not_added_as_global_characters():
    guard = Utf8Guard(
        ["沈".encode(), "月".encode(), "山".encode()],
        known_characters={"山"},
        protected_terms={"沈月"},
    )
    # Exact protected term is allowed.
    d1 = guard.simulate(b"", 0, "")
    assert d1.ok
    d2 = guard.simulate(d1.pending, 1, d1.text)
    assert d2.ok
    assert guard.unknown_after_protected("沈月") == []
    # The same characters outside the term remain unknown.
    assert "沈" in guard.unknown_after_protected("沈山")
    assert guard.history_is_closed("山")
    assert guard.history_is_closed("禁")  # leftover unknown does not open a protected prefix
    assert not guard.history_is_closed("沈")
    # After an unfinished protected prefix, only a continuation of that term is legal.
    bad = guard.simulate(b"", 2, "沈")
    assert not bad.ok
    good = guard.simulate(b"", 1, "沈")
    assert good.ok
