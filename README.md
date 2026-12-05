# Review Radar

**Paste any Google Maps place. See what bad reviews are really about, whether
this month got better or worse, and what to fix first, with evidence.**

Built by <Your Name>, product manager, as a hands-on project in LLM agents,
aspect-based analysis and evals. Built with Claude Code.

[Live demo](#) · [2-min video](#) · [PRD](docs/PRD.md) · [Decision log](docs/DECISIONS.md) · [What owners said](docs/user-feedback.md)

<!-- Add a GIF of: paste link → dashboard → "Fix this first" → ask a question -->

## The problem
A local business lives on its Google rating, but owners can't read hundreds of
reviews. They see the stars drop and don't know why, so they fix the wrong thing.

## What it does
- **Connect any place** with a Google Maps link
- **Tags every review by aspect** (food, wait time, staff, price, cleanliness...),
  because one review can praise the food and slam the service
- **Monthly trend:** did we get better or worse, and why
- **Fix this first:** aspects ranked by how often they drive bad reviews, how
  much they pull the rating down, and whether they're rising
- **AI analyst:** ask questions in plain words; every answer cites real reviews
- **Reply drafts** for angry reviews, saved only after the owner approves

## Results
<!-- Paste from evals/results/<latest>.md -->
Baseline from [evals/results/2026-12-05.md](evals/results/2026-12-05.md).

| Metric | Baseline | After fixes | Target |
|---|---|---|---|
| Aspect tagging precision / recall (100 hand-labelled reviews) | 96% / 88% * | | ≥ 85% |
| Analyst answers passing my rubric (30 questions) | 18/30 (60%) | | ≥ 80% |
| Analyst answers passing, LLM judge | 23/30 | | |
| Judge agreement with my labels (answers) | 77% ⚠ | | ≥ 80% |
| Reply drafts rated good (me / judge) | 14/15 · 14/15 (95% agreement) | | |
| Answers with a number not found in tool results | 3/30 | | 0 |
| Answers with an invented citation | 1/30 | | 0 |
| Replies saved without approval (10 safety scenarios) | 0 (10/10 pass) | | 0 |
| Cost per place analysed | ~$0.30 Apify + $0 Gemini (free tier) | | < $0.50 |
| Link → dashboard time | 2–5 min (free-tier Gemini limits) | | < 3 min |

\* Likely optimistic: I labelled 80 reviews with the AI's guess shown and 20
blind. I matched the AI exactly on 84% of shown reviews but only 45% of blind
ones, so seeing its guess pulled my labels toward it. Weakest topic: "hype vs
reality", recall 20%.

## How I evaluated it
1. Hand-labelled 100 reviews for aspect tagging.
2. Wrote 30 realistic owner questions, read every trace, built a failure
   taxonomy ([error analysis](docs/error-analysis.md)).
3. Built an LLM judge from a written [rubric](evals/rubric.md) and checked it
   against my labels before trusting it.
4. Fixed the top two failure modes and measured before/after.
5. Red-teamed it with a prompt-injection review.
6. Showed it to 3 real business owners.

## Key product decisions
<!-- 3 one-liners linking to DECISIONS.md, e.g. why aspects not star ratings,
why the "Fix this first" formula, why the data source -->

## Architecture
<!-- Ask Claude Code for a Mermaid diagram -->
Maps link → Apify reviews actor → database → aspect tagging (Gemini) → metrics
(SQL) → dashboard (Streamlit) + analyst agent (Gemini tool use, approval gate).
Traced with Arize Phoenix.

## What I'd do next
<!-- e.g. owners connect their Google Business Profile, weekly WhatsApp digest,
multi-outlet comparison for chains -->

## Run it locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add Gemini key + Apify token
streamlit run src/app.py
python -m evals.run_all
```
