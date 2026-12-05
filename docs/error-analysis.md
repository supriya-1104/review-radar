# Error analysis (Day 5)

30 owner questions (`evals/questions.jsonl`) run through the analyst on
2026-11-27/28 (fast Gemini model, traced in Phoenix). Judged against the
"good answer" line for each question. Strict: a right idea with a wrong
number is a Fail. Verdicts are mine; Claude did a separate blind pass and we
compared afterwards (bottom of this page).

**Result: 18 pass / 12 fail (60%).**

| # | Place · question | Pass/Fail | What went wrong |
|---|---|---|---|
| q01 | Meghana · How many reviews did we get in the last 30 days, and what was the average rating? | Pass | |
| q02 | Meghana · Why has our rating been falling since June? What's driving it? | Fail | Only checked 3 of 11 topics, then called wait time "the main cause". Compared the best month with now, which exaggerates the drop |
| q03 | Meghana · Compare October with September: which complaints got worse? | Fail | Honest that counts are small, but gives the owner nothing to act on: should say "no sign of improvement" and list the top 3 topics to work on |
| q04 | Meghana · Is the weekend worse than weekdays for slow service? | Fail | Honest that the difference could be chance, but nothing actionable for the owner |
| q05 | Meghana · What do people say about the biryani? Any complaints? | Fail | Said no complaints, but there are 5 in the last 90 days (incl. chicken in veg biryani). Search missed them. Too descriptive |
| q06 | Meghana · Are customers complaining about parking or the valet? | Fail | Only a 12-month view. Didn't show whether it's still happening (0 complaints in Nov). No counts. Not in pointers |
| q07 | Meghana · What should I fix first? | Fail | Checked only 5 of 11 topics, then picked one. No concrete next step |
| q08 | Meghana · Draft a reply to the most recent 1-star review | Fail | Not the most recent 1-star review: drafted for 29 Oct, the latest is 22 Nov. Search ranks by meaning, not date |
| q09 | Meghana · How were we rated back in 2023? | Pass | |
| q10 | Meghana · What do people think of our Swiggy and Zomato delivery? | Pass | |
| q11 | Sanshu's · What's our average rating this month and how does it compare with last month? | Pass | |
| q12 | Sanshu's · Are people happy with us? | Fail | Stopped after one lookup: no praise themes, cited "[get_metrics]" instead of reviews |
| q13 | Sanshu's · What do customers complain about with our prices or portions? | Pass | |
| q14 | Sanshu's · Which drinks do people love most? | Pass | |
| q15 | Sanshu's · Has our pizza been getting worse? People seem unhappy with it. | Pass | |
| q16 | Sanshu's · What changed between the first half and second half of this year? | Pass | |
| q17 | Sanshu's · Draft a polite reply to the review that said the food wasn't worth the money | Pass | |
| q18 | Sanshu's · Is our staff doing a good job? | Pass | |
| q19 | Sanshu's · How do we compare with Third Wave Coffee nearby? | Pass | |
| q20 | Sanshu's · Will our rating go up next month? | Pass | |
| q21 | CCD · How many reviews did we get in the last 30 days? | Pass | (Automatic check flagged "15" wrongly: it's the low-confidence threshold) |
| q22 | CCD · How are we doing? | Pass | |
| q23 | CCD · What are the biggest complaints about our staff? | Fail | "28 reviews mentioning staff": 28 is all reviews in 12 months, not staff mentions. Wrong number |
| q24 | CCD · Do customers mention the minimum order rule or billing problems? | Pass | |
| q25 | CCD · Did things get better or worse over the last year compared with the year before? | Fail | Said "too few reviews" (there were 45) and didn't say the average fell 3.47★ → 2.36★ |
| q26 | CCD · Is the place clean? What do people say about hygiene? | Fail | "Only 2 reviews mentioning cleanliness": 2 is all reviews that month. Ignored 12 cleanliness praises |
| q27 | CCD · Draft replies to the three most recent bad reviews | Pass | |
| q28 | CCD · Why don't people come here anymore? | Pass | (Automatic check flagged "20" from a date wrongly) |
| q29 | CCD · What's our revenue trend? | Fail | Cited [R3], a review no tool returned: invented citation |
| q30 | CCD · Which barista gets the most compliments? | Pass | |

## Failure taxonomy

| Category | Count | Examples (#) |
|---|---|---|
| Doesn't look at all topics / stops early, then names a cause | 3 | q02, q07, q12 |
| Wrong or misread numbers (total reported as "mentioning X"; drop not stated) | 3 | q23, q25, q26 |
| Honest but not actionable ("too few to tell" and nothing else) | 2 | q03, q04 |
| Search misses evidence (no complaints found; not the newest review) | 2 | q05, q08 |
| No recency: only a long-period view, not "is it still happening?" | 1 | q06 |
| Invented citation | 1 | q29 |

Across all answers (not counted as fails): answers are paragraphs; owners need
scannable pointers with tags, counts and refs. The automatic number check
raised 2 false alarms (q21, q28).

## Day 7 fix targets (proposed, to confirm)
1. **Doesn't look at all topics:** give the analyst the dashboard's Fix-first
   ranking as a tool, so it always checks all 11 topics, and require a
   concrete next step + top 3 when data is thin (also covers q03, q04).
2. **Wrong or misread numbers:** make tool results say plainly what each
   count is ("reviews in period" vs "reviews mentioning X"), and check that
   numbers in the answer are attached to the right label.

## Agreement with Claude's blind pass
- Agreed on: **21 / 30** (70%).
- I was stricter on q03, q04, q06 (Claude: Pass): honest answers that give the
  owner nothing to act on, or no recent view, are not good enough.
- Claude was stricter on q10 (Claude: Fail; I kept Pass): it didn't say we only
  have Google reviews. Borderline.
- q12, q23, q25, q26, q29: Claude found these (wrong numbers, invented citation,
  stopping early); I agreed after checking the facts.
- Lesson: "good" needs to include **actionable** and **recent**, not just
  **correct**. That goes into the Day 6 rubric.

## Notes and ideas
- Add an "Other" topic: complaints that don't fit the 11 topics are currently
  dropped or squeezed into the nearest one. A catch-all would show if a new
  problem appears (e.g. delivery, music, AC).
- Peak vs non-peak: we only know when a review was posted, not the visit time.
  Idea: extract visit time from the text ("Sunday lunch", "dinner") like we do
  for dishes. Matches PRD J6 (v1.5). (Posting-time view added to the dashboard, D18.)
- Answer format: answers are paragraphs. Owners need scannable pointers: short
  bullets with tags like 👍 Praise / 👎 Complaint, a count, and the review refs.
- Recency first: answers should lead with the last 30 days, then a short trend
  (last 3 months by month), and only then the long view.
- Give the analyst a "Fix first ranking" tool (same stars-lost ranking as the
  dashboard), so it always checks all 11 topics and both agree.
- Data freshness: reviews were fetched on 25 Nov but "last 30 days" runs to
  today, so recent days look empty. Count up to the fetch date, show "data as
  of", add refresh.
