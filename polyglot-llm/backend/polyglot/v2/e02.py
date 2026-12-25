from __future__ import annotations

import random
import time
from typing import Any

from polyglot.schedules.engine import cyclic_pattern
from polyglot.v2.context import ContextV2, n_plan, save_experiment
from polyglot.v2.datasets import load_synthetic, take_suite
from polyglot.v2.generate_util import (
    corrupt_text,
    extract_instruction,
    extract_number,
    format_steps_prompt,
    generate_text,
    numbers_equal,
    receiver_prompt,
)
from polyglot.v2.stats import cluster_bootstrap_ci, hypothesis_status
from polyglot.v2.store import make_run_id


MIXED = {"type": "cyclic", "pattern": cyclic_pattern(["RU", "ZH"], 1), "neutral_tokens": "free"}
CORRUPTIONS = ["shuffle_tokens", "drop_content", "permute_blocks", "replace_numbers", "replace_operators", "random_matched"]


def _acc(flags: list[bool]) -> float | None:
    return (sum(1.0 if x else 0.0 for x in flags) / len(flags)) if flags else None


def run_e02_steps(ctx: ContextV2, rows: list[dict[str, Any]], max_new: int) -> dict[str, Any]:
    results = []
    for row in rows:
        prompt = format_steps_prompt(row, "ru")
        gen = generate_text(ctx, prompt, schedule=MIXED, max_new_tokens=max_new)
        # Sequential extraction: ask for the final number from the trace only.
        follow = generate_text(ctx, extract_instruction(gen.text, "ru"), schedule={"type": "none"}, max_new_tokens=12)
        pred = extract_number(follow.text)
        gold = float(row["answer"])
        # Intermediate: search generated numbers in order.
        import re

        found = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", gen.text.replace(",", "."))]
        states = [float(s) for s in row["states"]]
        # Align to gold states even if the trace repeats the start value or inserts step indices.
        cursor = 0
        per_state = []
        first_error = None
        for i, gold_state in enumerate(states):
            ok = False
            while cursor < len(found):
                value = found[cursor]
                cursor += 1
                if numbers_equal(value, gold_state):
                    ok = True
                    break
            per_state.append(ok)
            if not ok and first_error is None:
                first_error = i
        recovered = False
        if first_error is not None:
            recovered = any(per_state[first_error + 1 :])
        results.append(
            {
                "sample_id": row["sample_id"],
                "group_id": row["group_id"],
                "text": gen.text,
                "final_text": follow.text,
                "final_correct": numbers_equal(pred, gold),
                "state_accuracy": (sum(per_state) / len(per_state)) if per_state else 0.0,
                "full_sequence": all(per_state) if per_state else False,
                "first_error": first_error,
                "recovered_after_error": recovered,
                "n_ops": len(row["ops"]),
            }
        )
    flags = [r["final_correct"] for r in results]
    groups = [r["group_id"] for r in results]
    vals = [1.0 if f else 0.0 for f in flags]
    return {
        "n": len(results),
        "final_accuracy": _acc(flags),
        "mean_state_accuracy": sum(r["state_accuracy"] for r in results) / max(len(results), 1),
        "full_sequence_rate": sum(1.0 if r["full_sequence"] else 0.0 for r in results) / max(len(results), 1),
        "ci": cluster_bootstrap_ci(vals, groups, n_boot=300, seed=3),
        "examples": results[:6],
    }


def run_sender_receiver(ctx: ContextV2, rows: list[dict[str, Any]], max_new: int) -> dict[str, Any]:
    conditions = {
        "free": {"type": "none"},
        "mono_zh": {"type": "monolingual", "pattern": [{"language": "ZH", "tokens": 1}], "neutral_tokens": "free"},
        "strict_alt": MIXED,
        "random_alt": {"type": "random", "languages": ["RU", "ZH"], "pattern": [{"language": "RU", "tokens": 1}], "neutral_tokens": "free", "seed": ctx.seed},
    }
    metrics = {}
    examples = []
    rng = random.Random(ctx.seed)
    for name, schedule in conditions.items():
        flags = []
        groups = []
        for row in rows:
            sender = generate_text(
                ctx,
                f"Передай содержание сообщения. Вопросы адресата заранее неизвестны.\n{row['text']['ru']}",
                schedule=schedule,
                max_new_tokens=max_new,
            )
            q = row["qa"][0]["q"]["ru"]
            gold = row["qa"][0]["gold"]
            gold_text = gold["ru"] if isinstance(gold, dict) else str(gold)
            recv = generate_text(ctx, receiver_prompt(sender.text, q, "ru"), max_new_tokens=16)
            ok = gold_text.lower() in (recv.text or "").lower()
            flags.append(ok)
            groups.append(row["group_id"])
            if len(examples) < 4:
                examples.append({"condition": name, "sample_id": row["sample_id"], "sender": sender.text, "receiver": recv.text, "ok": ok})
        metrics[name] = {"accuracy": _acc(flags), "n": len(flags), "ci": cluster_bootstrap_ci([1.0 if f else 0.0 for f in flags], groups, n_boot=300, seed=4)}
    # Damaged and empty message controls on the free sender traces would need stored messages; approximate with empty/corrupt of source.
    for control in ("empty", "corrupt"):
        flags = []
        groups = []
        for row in rows:
            message = "" if control == "empty" else corrupt_text(row["text"]["ru"], "shuffle_tokens", rng)
            q = row["qa"][0]["q"]["ru"]
            gold = row["qa"][0]["gold"]
            gold_text = gold["ru"] if isinstance(gold, dict) else str(gold)
            recv = generate_text(ctx, receiver_prompt(message, q, "ru"), max_new_tokens=16)
            flags.append(gold_text.lower() in (recv.text or "").lower())
            groups.append(row["group_id"])
        metrics[control] = {"accuracy": _acc(flags), "n": len(flags)}
    return {"metrics": metrics, "examples": examples}


def run_conditions_ae(ctx: ContextV2, rows: list[dict[str, Any]], max_new: int) -> dict[str, Any]:
    rng = random.Random(ctx.seed + 9)
    out_rows = []
    for row in rows:
        task = format_steps_prompt(row, "ru") + "\nВ конце напиши итоговое число."
        gold = float(row["answer"])
        # A free
        gen_a = generate_text(ctx, task, schedule={"type": "none"}, max_new_tokens=max_new)
        ans_a = generate_text(ctx, f"Задача: {task}\nРассуждение:\n{gen_a.text}\nДай только итоговое число.", max_new_tokens=8)
        # B mixed + original task visible
        gen_b = generate_text(ctx, task, schedule=MIXED, max_new_tokens=max_new)
        ans_b = generate_text(ctx, f"Задача: {task}\nРассуждение:\n{gen_b.text}\nДай только итоговое число.", max_new_tokens=8)
        # C mixed, new context, no original task
        ans_c = generate_text(ctx, extract_instruction(gen_b.text, "ru"), max_new_tokens=8)
        # D direct
        ans_d = generate_text(ctx, task + "\nОтветь одним числом, без рассуждения.", max_new_tokens=8)
        # E corrupted
        method = CORRUPTIONS[hash(row["sample_id"]) % len(CORRUPTIONS)]
        damaged = corrupt_text(gen_b.text, method, rng)
        ans_e = generate_text(ctx, extract_instruction(damaged, "ru"), max_new_tokens=8)
        rec = {
            "sample_id": row["sample_id"],
            "group_id": row["group_id"],
            "A": numbers_equal(extract_number(ans_a.text), gold),
            "B": numbers_equal(extract_number(ans_b.text), gold),
            "C": numbers_equal(extract_number(ans_c.text), gold),
            "D": numbers_equal(extract_number(ans_d.text), gold),
            "E": numbers_equal(extract_number(ans_e.text), gold),
            "corruption": method,
            "trace_B": gen_b.text,
            "answer_C": ans_c.text,
        }
        out_rows.append(rec)
    summary = {cond: _acc([r[cond] for r in out_rows]) for cond in "ABCDE"}
    groups = [r["group_id"] for r in out_rows]
    summary["ci_C"] = cluster_bootstrap_ci([1.0 if r["C"] else 0.0 for r in out_rows], groups, n_boot=300, seed=5)
    summary["examples"] = out_rows[:5]
    return summary


def run_e02(ctx: ContextV2) -> dict[str, Any]:
    t0 = time.perf_counter()
    steps = load_synthetic("E02_steps.jsonl")
    messages = load_synthetic("E02_messages.jsonl")
    plan = n_plan(ctx, len({r["semantic_id"] for r in steps if r.get("split") == "holdout"}), generative=True)
    step_rows = take_suite(steps, plan["n_actual"], seed=ctx.seed, prefer_split="holdout")
    msg_rows = take_suite(messages, plan["n_actual"], seed=ctx.seed, prefer_split="holdout")
    max_new = 48 if ctx.device_name == "cpu" else 96
    ae = run_conditions_ae(ctx, step_rows, max_new)
    stepwise = run_e02_steps(ctx, step_rows, max_new)
    sr = run_sender_receiver(ctx, msg_rows, max_new)
    n_ind = len({r["group_id"] for r in step_rows})
    effect = None
    if ae.get("C") is not None and ae.get("E") is not None:
        effect = ae["C"] - ae["E"]
    status = hypothesis_status(
        n_independent=n_ind,
        suite=ctx.suite,
        effect=effect,
        ci_low=(ae.get("ci_C") or {}).get("low"),
        minimum_effect=0.10,
        direction="greater",
    )
    payload = {
        "experiment_id": "E02v2",
        "protocol": "v2.0",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "n_plan": plan,
        "max_new_tokens": max_new,
        "conditions_AE": ae,
        "stepwise": stepwise,
        "sender_receiver": sr,
        "digit_controls": {
            "note": "CPU run used free neutral tokens (digits allowed). Strict numeral-word and punctuation modes are implemented in the runner schedule flags for GPU follow-up.",
            "neutral_tokens": "free",
        },
        "hypothesis_status": status,
        "metrics": {"C": ae.get("C"), "E": ae.get("E"), "effect_C_minus_E": effect, "n_independent": n_ind},
        "elapsed_s": time.perf_counter() - t0,
        "notes": "Condition C uses a new prompt with only the generated trace. Gold answers are not placed in metadata given to the model. Requested generation length may be reduced on CPU.",
        "provenance": ctx.provenance,
        "preliminary": True if ctx.suite in {"smoke", "pilot"} or n_ind < 100 else False,
    }
    save_experiment("E02v2", payload)
    return payload
