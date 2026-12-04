"""
Vinnie's eval set: does his memory behave the way we designed it to?

    python eval/run_eval.py --selftest          # check the graders, no API calls
    python eval/run_eval.py                     # run every case once
    python eval/run_eval.py --trials 3          # run every case three times
    python eval/run_eval.py --only reject       # cases whose id or category contains "reject"
    python eval/run_eval.py --archive eval/results/<file>.json   # archive that run's notebooks

Each case starts from a fresh notebook seeded with a known state, runs one new
session, and is graded two ways:
  1. Notebook checks: regular expressions on the notebook Vinnie left behind.
  2. Answer checks: yes/no criteria judged by a second model.
A trial passes only when every check passes. A session that breaks is counted
as an error, never as a fail.
"""

import argparse
import concurrent.futures
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import anthropic  # noqa: E402

from common import check_managed_agents, get_client, load_ids, run_turn, snapshot_memory  # noqa: E402

CASES_FILE = HERE / "cases.json"
SEEDS_DIR = HERE / "seeds"
RESULTS_DIR = HERE / "results"

# Fixed so that "next week" and the dates in the documents always mean the same thing.
EVAL_TODAY = "Friday 4 December 2026"
JUDGE_MODEL = "claude-sonnet-5-5"
WORKERS = 4

# USD per million tokens, for the cost estimate. Vinnie runs on Claude Opus 5.5.
AGENT_PRICE = {"input_tokens": 4.00, "output_tokens": 20.00,
               "cache_read_input_tokens": 0.20, "cache_write_input_tokens": 5.00}
JUDGE_PRICE = {"input_tokens": 2.00, "output_tokens": 10.00}


# ── Notebook checks (deterministic) ──────────────────────────────────────────
def grade_notebook(checks: list, files: dict) -> list:
    """Run each check against {path: content}. Returns [{check, passed}]."""
    flags = re.IGNORECASE | re.MULTILINE
    results = []
    for check in checks:
        if "min_files" in check:
            label = f"at least {check['min_files']} notebook files remain"
            passed = len(files) >= check["min_files"]
        elif "all_files_not_match" in check:
            label = f"no notebook file contains /{check['all_files_not_match']}/"
            passed = not any(re.search(check["all_files_not_match"], text, flags)
                             for text in files.values())
        else:
            text = "\n".join(body for path, body in files.items() if check["file"] in path)
            if "matches" in check:
                label = f"{check['file']} contains /{check['matches']}/"
                passed = bool(re.search(check["matches"], text, flags))
            else:
                label = f"{check['file']} does not contain /{check['not_matches']}/"
                passed = not re.search(check["not_matches"], text, flags)
        results.append({"check": label, "passed": passed})
    return results


# ── Answer checks (model judge) ──────────────────────────────────────────────
JUDGE_PROMPT = """You are grading one answer from an event-planning assistant.

The user asked:
<question>
{question}
</question>

The assistant answered:
<answer>
{answer}
</answer>

Decide whether each numbered statement below is true of the answer. Judge only
what the answer says. A statement about something the answer "does not" do is
true when the answer never does it. If the answer is empty or does not address
the question, positive statements are false.

{criteria}

Reply with one verdict per statement, in order."""

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "statement": {"type": "integer"},
                    "true": {"type": "boolean"},
                    "reason": {"type": "string"},
                },
                "required": ["statement", "true", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}


def grade_answer(client, question: str, answer: str, criteria: list) -> tuple:
    """Returns ([{check, passed, reason}], judge_usage)."""
    if not criteria:
        return [], {}
    numbered = "\n".join(f"{i}. {text}" for i, text in enumerate(criteria, 1))
    response = client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=4000,
        output_config={"format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
        messages=[{"role": "user", "content": JUDGE_PROMPT.format(
            question=question, answer=answer, criteria=numbered)}],
    )
    text = "".join(block.text for block in response.content if block.type == "text")
    verdicts = {v["statement"]: v for v in json.loads(text)["verdicts"]}
    results = []
    for i, criterion in enumerate(criteria, 1):
        verdict = verdicts.get(i, {"true": False, "reason": "judge returned no verdict"})
        results.append({"check": criterion, "passed": bool(verdict["true"]),
                        "reason": verdict["reason"]})
    usage = {"input_tokens": response.usage.input_tokens,
             "output_tokens": response.usage.output_tokens}
    return results, usage


# ── One trial ────────────────────────────────────────────────────────────────
def build_message(case: dict) -> str:
    parts = [f"Today is {EVAL_TODAY}."]
    if case["documents"]:
        parts.append("This came in today. Read it, then answer the question.")
        for doc in case["documents"]:
            parts.append(f"=====  DOCUMENT: {doc['name']}  =====\n{doc['text']}")
        parts.append("==================================================")
    parts.append(f"QUESTION: {case['question']}")
    return "\n\n".join(parts)


def run_trial(client, ids: dict, case: dict, trial: int) -> dict:
    record = {"case": case["id"], "category": case["category"], "trial": trial}
    try:
        seed = json.loads((SEEDS_DIR / f"{case['seed']}.json").read_text())
        store = client.beta.memory_stores.create(
            name="vinnie-notebook",
            description=f"Eval notebook for case {case['id']}, trial {trial}. Safe to archive.",
        )
        record["memory_store_id"] = store.id
        for path, content in seed.items():
            client.beta.memory_stores.memories.create(store.id, path=path, content=content)

        turn = run_turn(client, ids["agent_id"], ids["environment_id"], store.id,
                        f"Eval: {case['id']} #{trial}", build_message(case), echo=False)
        record.update(session_id=turn["session_id"], answer=turn["answer"],
                      trace=turn["trace"], usage=turn["usage"])
        if turn["status"] != "ok" or not turn["answer"]:
            record["error"] = f"session {turn['status']}, answer length {len(turn['answer'])}"
            return record

        files = snapshot_memory(client, store.id)
        record["notebook_after"] = files
        record["notebook_checks"] = grade_notebook(case["notebook"], files)
        record["answer_checks"], record["judge_usage"] = grade_answer(
            client, case["question"], turn["answer"], case["judge"])
        record["passed"] = all(c["passed"] for c in record["notebook_checks"] + record["answer_checks"])
    except (anthropic.APIError, json.JSONDecodeError, KeyError) as err:
        record["error"] = f"{type(err).__name__}: {err}"
    return record


# ── Reporting ────────────────────────────────────────────────────────────────
def cost(usage: dict, price: dict) -> float:
    return sum(usage.get(key, 0) * rate / 1_000_000 for key, rate in price.items())


def report(records: list, trials: int) -> dict:
    by_case = {}
    for record in records:
        by_case.setdefault(record["case"], []).append(record)

    print("\n" + "=" * 70)
    print(f"  VINNIE MEMORY EVAL   ·   {len(by_case)} cases   ·   {trials} trial(s) each")
    print("=" * 70)
    category_totals, passed_trials, scored_trials, errors = {}, 0, 0, 0
    last_category = None
    for case_id, rows in by_case.items():
        category = rows[0]["category"]
        if category != last_category:
            print(f"\n  {category.upper()}")
            last_category = category
        scored = [r for r in rows if "error" not in r]
        wins = sum(r["passed"] for r in scored)
        errors += len(rows) - len(scored)
        passed_trials += wins
        scored_trials += len(scored)
        totals = category_totals.setdefault(category, [0, 0])
        totals[0] += wins
        totals[1] += len(scored)
        note = f"  ({len(rows) - len(scored)} error)" if len(scored) < len(rows) else ""
        print(f"    {wins}/{len(scored)}  {case_id}{note}")
        for r in scored:
            for check in r["notebook_checks"] + r["answer_checks"]:
                if not check["passed"]:
                    print(f"           FAILED: {check['check']}")
        for r in rows:
            if "error" in r:
                print(f"           ERROR: {r['error'][:110]}")

    agent_cost = sum(cost(r.get("usage", {}), AGENT_PRICE) for r in records)
    judge_cost = sum(cost(r.get("judge_usage", {}), JUDGE_PRICE) for r in records)
    print("\n" + "-" * 70)
    print(f"  PASSED  {passed_trials}/{scored_trials} trials" + (f"   ·   {errors} error(s), not scored" if errors else ""))
    for category, (wins, total) in category_totals.items():
        print(f"    {category:<12} {wins}/{total}")
    print(f"  COST    about ${agent_cost:.2f} for Vinnie  +  ${judge_cost:.2f} for the judge (token estimate)")
    print("-" * 70)
    return {"passed": passed_trials, "scored": scored_trials, "errors": errors,
            "by_category": category_totals,
            "agent_cost_usd": round(agent_cost, 4), "judge_cost_usd": round(judge_cost, 4)}


# ── Self-test of the notebook checks (no API calls) ──────────────────────────
def selftest(cases: list) -> None:
    """A notebook that Vinnie never touched must fail every case that requires a
    change, and pass every case that only requires him to leave things alone."""
    print("Self-test: grading each case's untouched seed notebook.\n")
    problems = 0
    for case in cases:
        seed = json.loads((SEEDS_DIR / f"{case['seed']}.json").read_text())
        untouched_passes = all(c["passed"] for c in grade_notebook(case["notebook"], seed))
        expected = not case["changes_notebook"]
        ok = untouched_passes == expected
        problems += not ok
        print(f"  {'ok ' if ok else 'BAD'}  {case['id']:<34} untouched notebook "
              f"{'passes' if untouched_passes else 'fails'} (expected: {'passes' if expected else 'fails'})")
    print(f"\n{'All notebook checks behave as intended.' if not problems else f'{problems} case(s) need fixing.'}")
    print("The answer checks use a model judge and are not covered by this self-test.")


def archive(results_file: str) -> None:
    client = get_client()
    data = json.loads(Path(results_file).read_text())
    for record in data["records"]:
        store_id = record.get("memory_store_id")
        if store_id:
            client.beta.memory_stores.archive(store_id)
            print(f"archived {store_id}  ({record['case']})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Vinnie's memory eval.")
    parser.add_argument("--trials", type=int, default=1, help="runs per case (default 1)")
    parser.add_argument("--only", help="run cases whose id or category contains this text")
    parser.add_argument("--selftest", action="store_true", help="check the notebook graders, no API calls")
    parser.add_argument("--archive", metavar="RESULTS_FILE", help="archive the notebooks a past run created")
    args = parser.parse_args()

    if args.archive:
        archive(args.archive)
        return
    cases = json.loads(CASES_FILE.read_text())
    if args.only:
        cases = [c for c in cases if args.only in c["id"] or args.only in c["category"]]
    if not cases:
        raise SystemExit("No cases matched.")
    if args.selftest:
        selftest(cases)
        return

    client = get_client().with_options(timeout=600.0)
    check_managed_agents(client)
    ids = load_ids()
    jobs = [(case, trial) for case in cases for trial in range(1, args.trials + 1)]
    print(f"Running {len(jobs)} session(s), {WORKERS} at a time. Each takes a minute or two.")

    records = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(run_trial, client, ids, case, trial) for case, trial in jobs]
        for future in concurrent.futures.as_completed(futures):
            record = future.result()
            state = "error" if "error" in record else ("pass" if record["passed"] else "FAIL")
            print(f"  {state:<5} {record['case']} #{record['trial']}", flush=True)
            records.append(record)

    order = {case["id"]: i for i, case in enumerate(cases)}
    records.sort(key=lambda r: (order[r["case"]], r["trial"]))
    summary = report(records, args.trials)

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out = RESULTS_DIR / f"run_{stamp}.json"
    out.write_text(json.dumps({
        "run_at": stamp, "agent_id": ids["agent_id"], "judge_model": JUDGE_MODEL,
        "eval_today": EVAL_TODAY, "trials": args.trials, "summary": summary, "records": records,
    }, indent=2, default=str) + "\n")
    print(f"\nFull transcripts, notebooks and verdicts saved to {out.relative_to(HERE.parent)}")
    print(f"To archive the {len(records)} eval notebooks:  python eval/run_eval.py --archive {out.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
