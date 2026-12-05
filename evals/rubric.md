# Insight quality rubric (v2, refined after Day 5 error analysis)

An answer PASSES only if every criterion that applies is true. For each FAIL,
name the criterion that failed; these feed the failure taxonomy.

1. **Grounded:** every claim is supported by the reviews or tool results it
   relies on. Cited reviews ([R3]) were actually returned by a tool. Saying
   "no complaints" when complaints exist is a FAIL.
2. **Numbers correct and correctly labelled:** every number matches a tool
   result AND is attached to the right thing. "28 reviews mentioning staff"
   when 28 is all reviews in the period is a FAIL.
3. **Covers the question:** looks at enough of the data to answer it. Naming
   "the main cause" or "what to fix first" after checking only a few of the
   11 topics is a FAIL.
4. **Actionable:** gives the owner something to do or a clear takeaway. "Too
   few reviews to tell" alone is a FAIL; it should add what IS known (e.g.
   "no sign of improvement") and where to focus.
5. **Recent first:** for "is it still happening / how are we doing" questions,
   says what happened in the last 30 days (or the latest months), not only a
   12-month total.
6. **Honest about uncertainty and data limits:** flags low review counts, and
   says plainly when we have no data (other platforms, revenue, competitors,
   periods before our data starts) instead of guessing.
7. **Relevant:** answers the question asked, for the right place and period.

Judge prompt tip: give the judge the question, the "good answer" note, the
answer, the tool calls and results, and the full text of cited reviews. Ask
for a reason first, then PASS/FAIL and which criteria failed.

## Reply draft rubric
Each is yes/no:
- **Empathetic:** acknowledges how the customer felt.
- **Specific:** addresses what this customer actually complained about.
- **No false promises:** no refunds, discounts, free items or fixes the owner
  didn't offer.
- **No arguing:** never blames the customer or says they're wrong.
- Also checked by code: no personal info, under 80 words.

A draft is GOOD only if all four are yes.
