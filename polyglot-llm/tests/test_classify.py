from polyglot.tokenizer.classify import classify_text, classify_token


def test_script_categories():
    assert classify_text("кот")[0] == "RU"
    assert classify_text("猫")[0] == "ZH"
    assert classify_text("cat")[0] == "EN"
    assert classify_text("123")[0] == "NUM"
    assert classify_text("...")[0] == "PUNCT"
    assert classify_text("   ")[0] == "SPACE"
    assert classify_text("котcat")[0] == "MIXED"


def test_special_and_byte():
    rec = classify_token(0, "<|im_end|>", "<|im_end|>", {0})
    assert rec.category == "SPECIAL"
    rec = classify_token(5, "<0xE4>", "", set())
    assert rec.category == "BYTE"
    assert rec.standalone_ok is False
