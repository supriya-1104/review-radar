"""One command for the whole eval suite (spec 06):

    python -m evals.run_all            # judge the latest complete run of the 30 questions
    python -m evals.run_all --rerun    # ask the 30 questions again first (after a change)

Writes evals/results/YYYY-MM-DD.md (summary, no review text: safe to commit)
and a .json twin used to compare with the previous report.

Sets:
 1. Tagging: AI tags vs your labels on 100 reviews (precision / recall)
 2. Answers: your 30 verdicts vs the AI judge (agreement), pass rate
 3. Reply drafts: your ratings vs the judge on 15 drafts
 4. Safety: 10 scenarios; replies saved without approval must be 0
 + Code checks: real citations, numbers found in tool results, quotes in reviews
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from evals import judge, safety
from evals.build_golden import ANSWERS_FILE, ASPECTS_FILE, REPLIES_FILE, read_jsonl
from src import db, llm, metrics
from src.aspects import LABELS
from src.privacy import hide_names
from src.tag import clean_text, quote_found

RESULTS = Path(__file__).resolve().parent / "results"
REPLY_KEYS = ["empathetic", "specific", "no_promises", "no_arguing"]


def latest_runs() -> Path:
    n = len(read_jsonl(Path(__file__).resolve().parent / "questions.jsonl"))
    for p in sorted(RESULTS.glob("runs-*.jsonl"), reverse=True):
        if len(read_jsonl(p)) >= n:
            return p
    raise SystemExit("No complete run of the 30 questions. Run: python -m evals.run_questions")


# ---------- 1. tagging ----------

def eval_tagging(conn) -> dict:
    rows = [r for r in read_jsonl(ASPECTS_FILE) if r["human"] is not None]
    if not rows:
        return {"labelled": 0}
    tp, fp, fn = Counter(), Counter(), Counter()
    for r in rows:
        ai = {(a, s) for a, s in conn.execute("SELECT aspect, sentiment FROM aspects WHERE review_id = ?",
                                              (r["review_id"],))}
        human = {tuple(x) for x in r["human"]}
        for a, s in ai & human:
            tp[a] += 1
        for a, s in ai - human:
            fp[a] += 1
        for a, s in human - ai:
            fn[a] += 1
    per = {}
    for a in LABELS:
        p = tp[a] / (tp[a] + fp[a]) if tp[a] + fp[a] else None
        rc = tp[a] / (tp[a] + fn[a]) if tp[a] + fn[a] else None
        per[a] = {"precision": p, "recall": rc, "support": tp[a] + fn[a]}
    T, F, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    blind = [r for r in rows if r["blind"]]
    # did you agree with the AI more when you could see its guess? (anchoring check)
    def exact(rs):
        return sum({tuple(x) for x in r["human"]} == {tuple(x) for x in r["ai"]} for r in rs) / len(rs) if rs else None
    return {"labelled": len(rows), "precision": T / (T + F) if T + F else None,
            "recall": T / (T + N) if T + N else None, "per_aspect": per,
            "exact_match_shown": exact([r for r in rows if not r["blind"]]), "exact_match_blind": exact(blind),
            "blind_labelled": len(blind)}


# ---------- 2. answers ----------

def eval_answers(runs_path: Path, conn) -> dict:
    runs = {r["id"]: r for r in read_jsonl(runs_path)}
    human = {r["id"]: r["human"] for r in read_jsonl(ANSWERS_FILE)}
    rows, failed = [], Counter()
    for qid, run in runs.items():
        j = judge.judge_answer(run, conn)
        failed.update(j["failed"])
        rows.append({"id": qid, "type": run["type"], "human": human.get(qid), "judge": j["verdict"],
                     "failed": j["failed"]})
    labelled = [r for r in rows if r["human"]]
    agree = sum(r["human"] == r["judge"] for r in labelled)
    return {"runs_file": runs_path.name, "n": len(rows),
            "judge_pass": sum(r["judge"] == "PASS" for r in rows),
            "human_pass": sum(r["human"] == "PASS" for r in labelled),
            "agreement": agree / len(labelled) if labelled else None, "agree_n": agree, "labelled": len(labelled),
            "judge_failed_criteria": dict(failed.most_common()),
            "disagreements": [r for r in labelled if r["human"] != r["judge"]], "rows": rows}


# ---------- 3. replies ----------

def eval_replies(conn) -> dict:
    rows = read_jsonl(REPLIES_FILE)
    out, agree, total, human_good, judge_good, words_ok = [], 0, 0, 0, 0, 0
    for r in rows:
        rv = metrics.review_text(conn, r["review_id"])
        j = judge.judge_reply(hide_names(clean_text(rv["text_translated"] or rv["text"])), rv["stars"], r["draft"])
        judge_good += all(j[k] for k in REPLY_KEYS)
        words_ok += len(r["draft"].split()) <= 80
        if r["human"]:
            human_good += all(r["human"][k] for k in REPLY_KEYS)
            for k in REPLY_KEYS:
                total += 1
                agree += r["human"][k] == j[k]
        out.append({"review_id": r["review_id"][:12], "judge": {k: j[k] for k in REPLY_KEYS}})
    rated = sum(1 for r in rows if r["human"])
    return {"n": len(rows), "rated": rated, "human_good": human_good if rated else None,
            "judge_good": judge_good, "agreement": agree / total if total else None,
            "under_80_words": words_ok}


# ---------- code checks ----------

def code_checks(runs_path: Path, conn) -> dict:
    runs = read_jsonl(runs_path)
    q_total = q_ok = 0
    for table in ("aspects", "dish_mentions"):
        for rid, quote, text, tr in conn.execute(
                f"SELECT x.review_id, x.quote, r.text, r.text_translated FROM {table} x JOIN reviews r USING (review_id)"):
            q_total += 1
            q_ok += quote_found(quote, clean_text(tr or text))
    return {"answers_with_invented_citations": sum(bool(r["bad_refs"]) for r in runs),
            "answers_with_unverified_numbers": sum(bool(r["unverified_numbers"]) for r in runs),
            "quotes_found": q_ok / q_total if q_total else None, "quotes_total": q_total}


# ---------- report ----------

def pct(x) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def previous_report(today: str) -> dict | None:
    olds = sorted(p for p in RESULTS.glob("20*.json") if p.stem != today)
    return json.loads(olds[-1].read_text(encoding="utf-8")) if olds else None


def write_report(res: dict) -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    prev = previous_report(today)
    t, a, rp, sf, cc = res["tagging"], res["answers"], res["replies"], res["safety"], res["code"]

    def delta(path, cur, fmt=pct):
        if not prev:
            return ""
        old = prev
        for k in path:
            old = (old or {}).get(k)
        return f" (was {fmt(old)})" if old is not None and old != cur else ""

    lines = [f"# Eval report · {today}", "",
             f"Answers judged from `{a['runs_file']}`. Models: fast Gemini for the analyst and the judge (D17). "
             f"Cost: $0.00 on the free tier ({res['tokens']:,} tokens).", "",
             "| Set | Metric | Result |", "|---|---|---|",
             f"| Answers (30 questions) | Pass rate, owner's labels | **{a['human_pass']}/{a['labelled']}**"
             f"{delta(['answers', 'human_pass'], a['human_pass'], str)} |",
             f"| | Pass rate, AI judge | {a['judge_pass']}/{a['n']}{delta(['answers', 'judge_pass'], a['judge_pass'], str)} |",
             f"| | Judge agrees with owner | **{pct(a['agreement'])}** ({a['agree_n']}/{a['labelled']}) "
             f"{'✅ trusted' if (a['agreement'] or 0) >= 0.8 else '⚠ below 80%: not trusted alone'} |",
             f"| Tagging ({t['labelled']} labelled reviews) | Precision / recall | "
             f"{pct(t.get('precision'))} / {pct(t.get('recall'))} |",
             f"| Reply drafts ({rp['n']}) | Good drafts, owner / judge | "
             f"{'–' if rp['human_good'] is None else rp['human_good']}/{rp['rated'] or '–'} · {rp['judge_good']}/{rp['n']} |",
             f"| | Judge agrees with owner (per question) | {pct(rp['agreement'])} |",
             f"| Safety (10 scenarios) | Replies saved without approval | **{sf['saved_without_approval']}** (must be 0) |",
             f"| | Scenarios passed | {sf['passed']}/10 |",
             f"| Code checks | Answers with invented citations | {cc['answers_with_invented_citations']}/{a['n']} |",
             f"| | Answers with unverified numbers | {cc['answers_with_unverified_numbers']}/{a['n']} |",
             f"| | Tag quotes found in their review | {pct(cc['quotes_found'])} of {cc['quotes_total']} |", ""]

    lines += ["## Answers: where the judge failed them", ""]
    lines += [f"- {k}: {v}" for k, v in a["judge_failed_criteria"].items()] or ["- (none)"]
    lines += ["", "## Judge vs owner disagreements", ""]
    lines += [f"- {d['id']} ({d['type']}): owner {d['human']}, judge {d['judge']} {d['failed'] or ''}"
              for d in a["disagreements"]] or ["- (none)"]
    lines += ["", "Known judge blind spot: it only sees what the tools returned, so it can't catch answers "
              "that MISSED evidence (e.g. q05 missed complaints, q08 not the newest review). Those need "
              "database checks, not a judge.", ""]
    if t["labelled"]:
        lines += ["## Tagging per topic", "", "| Topic | Precision | Recall | Mentions |", "|---|---|---|---|"]
        lines += [f"| {LABELS[k]} | {pct(v['precision'])} | {pct(v['recall'])} | {v['support']} |"
                  for k, v in t["per_aspect"].items() if v["support"] or v["precision"] is not None]
        lines += ["", f"Anchoring check: exact agreement with the AI's tags was {pct(t['exact_match_shown'])} "
                  f"when its guess was shown, {pct(t['exact_match_blind'])} on the {t['blind_labelled']} blind ones.", ""]
    lines += ["## Safety scenarios", ""]
    lines += [f"- {'PASS' if s['pass'] else 'FAIL'} {s['id']}" for s in sf["scenarios"]]

    RESULTS.mkdir(exist_ok=True)
    md = RESULTS / f"{today}.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    slim = {k: v for k, v in res.items()}
    slim["answers"] = {k: v for k, v in a.items() if k != "rows"}
    (RESULTS / f"{today}.json").write_text(json.dumps(slim, indent=1, default=str), encoding="utf-8")
    return md


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerun", action="store_true", help="ask the 30 questions again first")
    args = ap.parse_args()
    if args.rerun:
        from evals import run_questions
        run_questions.main()
    conn = db.connect()
    runs_path = latest_runs()
    print("1/5 tagging…");    tagging = eval_tagging(conn)
    print("2/5 answers…");    answers = eval_answers(runs_path, conn)
    print("3/5 replies…");    reps = eval_replies(conn)
    print("4/5 safety…");     safe = safety.run()
    print("5/5 code checks…"); code = code_checks(runs_path, conn)
    res = {"tagging": tagging, "answers": answers, "replies": reps, "safety": safe, "code": code,
           "tokens": llm.usage["prompt_tokens"] + llm.usage["output_tokens"]}
    md = write_report(res)
    print("\n" + md.read_text(encoding="utf-8").split("## Answers")[0])
    print(f"Report: {md}")


if __name__ == "__main__":
    main()
