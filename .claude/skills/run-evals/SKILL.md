---
name: run-evals
description: Run Review Radar's eval suite (python -m evals.run_all) and summarise in plain words what changed since the last report. Use when the user asks to run evals, check quality, compare before/after a change, or "how good is it now".
---

# Run the Review Radar evals

1. Decide whether answers must be regenerated:
   - If code in `src/agent.py`, `src/tools.py`, `src/llm.py` or the prompts
     changed since the newest `evals/results/runs-*.jsonl`, run with `--rerun`
     (asks the 30 questions again; cached answers are reused where nothing
     changed).
   - Otherwise run without it.
2. Run in the background (it takes several minutes on the free Gemini tier):
   `.venv\Scripts\python.exe -m evals.run_all [--rerun]`
3. Read the new `evals/results/YYYY-MM-DD.md` and the previous dated report
   (compare the `.json` twins for exact numbers).
4. Summarise for a product manager, short and in this order:
   - **Headline:** answer pass rate (owner labels and judge), safety
     ("replies saved without approval" must be 0, say so first if it isn't).
   - **What changed since the last report:** each metric that moved, old → new,
     and which questions flipped pass/fail.
   - **Can we trust the judge?** agreement with the owner's labels; below 80%
     means the judge alone isn't reliable.
   - **Top remaining failure** (most common failed criterion) and one
     suggested next step.
5. Don't commit the report unless the user asks. The dated `.md`/`.json`
   reports contain no review text and are safe to commit; `runs-*` files
   quote reviews and stay local (gitignored).
