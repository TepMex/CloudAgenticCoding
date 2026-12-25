from __future__ import annotations

import csv
import io
import json
import sqlite3
import zipfile
from pathlib import Path
from typing import Any

from src.vocabulary.han import han_chars, nfkc, strip_html
from src.vocabulary.profile import Profile, profile_from_mapping

HTML_FIELDS = ("front", "back", "word", "hanzi", "expression", "simplified")


def _clean_token(text: str) -> str:
    return nfkc(strip_html(text)).strip()


def _extract_han_words(text: str) -> list[str]:
    cleaned = _clean_token(text)
    words: list[str] = []
    buf: list[str] = []
    for ch in cleaned:
        if han_chars(ch):
            buf.append(ch)
        else:
            if buf:
                words.append("".join(buf))
                buf = []
    if buf:
        words.append("".join(buf))
    return words


def _ingest_text_blob(blob: str, words: set[str], chars: set[str], pinyin: list[str]) -> None:
    for word in _extract_han_words(blob):
        words.add(word)
        chars.update(han_chars(word))
    # crude pinyin capture
    for part in _clean_token(blob).replace("/", " ").split():
        if part.isascii() and any(c.isalpha() for c in part) and not part.isupper():
            if any(v in part.lower() for v in "aeiouü"):
                pinyin.append(part)


def import_plain_text(path: Path) -> dict[str, Any]:
    words: set[str] = set()
    chars: set[str] = set()
    pinyin: list[str] = []
    text = path.read_text(encoding="utf-8", errors="ignore")
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv", ".txt"}:
        dialect = "excel-tab" if suffix == ".tsv" or "\t" in text.splitlines()[0] else "excel"
        try:
            reader = csv.reader(io.StringIO(text), dialect=dialect)
            rows = list(reader)
        except csv.Error:
            rows = [[line] for line in text.splitlines()]
        # Anki txt often starts with headers beginning with #
        for row in rows:
            if not row:
                continue
            if str(row[0]).startswith("#"):
                continue
            for cell in row:
                _ingest_text_blob(str(cell), words, chars, pinyin)
    else:
        for line in text.splitlines():
            _ingest_text_blob(line, words, chars, pinyin)
    return {
        "known_characters": sorted(chars),
        "known_words": sorted(words),
        "protected_terms": [],
        "word_familiarity": {},
        "pinyin": sorted(set(pinyin)),
        "card_states": {},
        "fsrs": {},
        "source": str(path),
    }


def import_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        words: set[str] = set()
        chars: set[str] = set()
        pinyin: list[str] = []
        for item in data:
            if isinstance(item, str):
                _ingest_text_blob(item, words, chars, pinyin)
            elif isinstance(item, dict):
                for key in HTML_FIELDS:
                    if key in item:
                        _ingest_text_blob(str(item[key]), words, chars, pinyin)
                if "pinyin" in item:
                    pinyin.append(str(item["pinyin"]))
        return {
            "known_characters": sorted(chars),
            "known_words": sorted(words),
            "protected_terms": [],
            "word_familiarity": {},
            "pinyin": sorted(set(pinyin)),
            "source": str(path),
        }
    if isinstance(data, dict) and ("known_characters" in data or "known_words" in data):
        profile = profile_from_mapping(path.stem, data, source=str(path))
        payload = profile.to_dict()
        payload["source"] = str(path)
        return payload
    raise ValueError("unsupported JSON vocabulary format")


def import_apkg(path: Path) -> dict[str, Any]:
    words: set[str] = set()
    chars: set[str] = set()
    pinyin: list[str] = []
    card_states: dict[str, int] = {}
    fsrs: dict[str, Any] = {}
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        db_name = "collection.anki21" if "collection.anki21" in names else "collection.anki2"
        if db_name not in names:
            raise ValueError("APKG does not contain an Anki collection")
        raw = zf.read(db_name)
    tmp = path.with_suffix(".anki2.tmp")
    tmp.write_bytes(raw)
    try:
        conn = sqlite3.connect(tmp)
        conn.row_factory = sqlite3.Row
        notes = conn.execute("SELECT id, flds FROM notes").fetchall()
        cards = conn.execute("SELECT nid, queue, type, ivl, factor, reps, lapses FROM cards").fetchall()
        by_nid: dict[int, list[sqlite3.Row]] = {}
        for card in cards:
            by_nid.setdefault(int(card["nid"]), []).append(card)
        for note in notes:
            fields = str(note["flds"]).split("\x1f")
            extracted: list[str] = []
            for field in fields:
                extracted.extend(_extract_han_words(field))
                _ingest_text_blob(field, words, chars, pinyin)
            state_cards = by_nid.get(int(note["id"]), [])
            if extracted and state_cards:
                card_states[extracted[0]] = int(state_cards[0]["queue"])
        # FSRS parameters live in col.decks / config JSON in newer Anki; keep raw if present.
        try:
            col = conn.execute("SELECT decks, conf FROM col").fetchone()
            if col:
                fsrs["col_conf_present"] = True
        except sqlite3.Error:
            pass
        conn.close()
    finally:
        if tmp.exists():
            tmp.unlink()
    familiarity = {}
    return {
        "known_characters": sorted(chars),
        "known_words": sorted(words),
        "protected_terms": [],
        "word_familiarity": familiarity,
        "pinyin": sorted(set(pinyin)),
        "card_states": card_states,
        "fsrs": fsrs,
        "source": str(path),
        "note": "FSRS retrievability is stored only when present; it is not treated as guaranteed literary comprehension.",
    }


def import_vocabulary(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".json":
        return import_json(p)
    if suffix == ".apkg":
        return import_apkg(p)
    if suffix in {".txt", ".csv", ".tsv"}:
        return import_plain_text(p)
    raise ValueError(f"unsupported vocabulary file: {p}")


def save_personal_profile(payload: dict[str, Any], dest: Path) -> Profile:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return profile_from_mapping("PERSONAL", payload, source=str(dest))
