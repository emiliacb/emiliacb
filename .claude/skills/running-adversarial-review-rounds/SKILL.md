---
name: running-adversarial-review-rounds
description: Use when modelling or rendering work is checked against references (photos, drawings, scans, a target render) and is about to be called matching or done; when you reviewed your own work and found it good; when a reviewer round, a fresh reviewer or a REVIEW NEEDED report is due; when reviewer tables hold more rows than you can answer one by one; or when the drawings or sheets you compare may come from an earlier state of the model.
---

# Running Adversarial Review Rounds

## Overview
You can't see your own errors: you know what you meant to build, and you see that. A **fresh** reviewer that gets only the references and the current result, and is told to prove you wrong, finds what you skip. The work goes in rounds: open rows first, every row of the last review answered, all your own checks re-run on the current state, every difference fixed, then a fresh review. It stops only when two reviews in a row find nothing unfixed.

## When to use
- Any modelling or rendering work checked against references: a replica against photos (matching-reference-photos runs this as method 7 of its rounds), a model against drawings or a scan, a render against a target image.
- Before you call such work matching or done, and every time you are tempted to review it yourself.

`DIFFS.md` below is the file where you keep one row per difference; "reference" is a photo, a drawing or whatever you compare against; "measurement error" is how far your alignment is off (for photos, the camera error).

## The round, in this order
1. **The rows left open last round, first**: fix each one, or show the change you tried, with before and after images that show it makes another reference worse. "Another view constrains it" or "not moved this round" without that trial is not a reason. Before trying a change, check `DIFFS.md` for the same change tried and reverted in an earlier round.
2. **Every row of the last review's tables, answered** in `DIFFS.md`: fixed, with before and after images, or why not, shown with an image. A number is never an answer. Where a row disagrees with your measurement or with an earlier review, measure it in the aligned full-size image (pixel coordinates, never a zoom) and answer with that measurement and its image. Neither note decides it. Many rows: group them into topics (below).
3. **All your comparison methods on every reference, from the current model**, none skipped (for photos: all seven methods of matching-reference-photos, on every aligned photo). A round with a method skipped is not a round: run it before fixing anything.
4. **Fix every difference larger than the measurement error**, re-render, and run the methods again on what you changed. Build quick trials in their own folder, never over the comparison builds a running pipeline reads.
5. **A fresh reviewer per reference** (below).

Keep going round after round. Stop only when, two rounds in a row, the reviewers find no form difference in the critical parts that you haven't fixed or shown to be the measurement error's. Write each round's changes and the reviewer's top-5 in `DIFFS.md`.

## Before every review: everything from the current state
- Re-render every image from the current model first, rebuild every sheet assembled from renders, and redraw every render drawing on the new renders: never send images or drawings of an earlier state.
- **Redraw the render's drawing on the current render every round**, after every model change and before every review: an old drawing on a new render shows differences that are gone and hides new ones (on a test, moving one part 0.1 m put a stale drawn edge 18 px off the current render's edge). Redraw the reference's drawing too when its alignment changed. (`draw_overlay.py` in matching-reference-photos records the pixels each drawing was made on, and its `--pair` refuses a stale one.)
- The sheets use different colour keys (silhouette, blend, depth): every sheet you make yourself must print its key in the image.

## Building the reviewer prompt
The prompt is exactly two parts, in this order:
1. The text of `reviewer.md` (in this folder), unchanged.
2. The list of image files for **one** reference: crops of reference | render, the quadrant sheets coarse to fine (`L0_whole`, `L1_strip_*`, then the cells, then splits), drawing overlays, line-follow sheets (where each surface boundary ends, measured: matching-reference-photos `follow_line.py`), depth images, void x-rays and sections, plus at least one image that shows the whole object.

That is the whole prompt. The reviewer works from the images alone: it never sees `DIFFS.md`, your notes, your fixes, your measurements or what you think is still wrong, and never what you found or fixed.

- **One fresh reviewer per reference, every round**: one reviewer given 120 images lost its notes on the first 30 before it wrote its tables. If a reviewer says it lost images, split them again.
- If you can't start a reviewer yourself, stop with `REVIEW NEEDED` (below).

## Saving the reviews
Save each reviewer's answer verbatim, as it came back, in its own file (for example `reviews/round<N>_<reference>.md`) before you answer it. Never edit or summarise a saved review: your answers go in `DIFFS.md`, each with the row's id.

## Many rows: group them into topics, never drop one
With hundreds of rows over several reviewers and references: give every row an id (reviewer, photo, table, row number). Sort the rows by part, then by the kind of difference (position, size, outline, section or curvature, a line's direction, a missing or extra feature, paint), and make one topic of each part and kind: rows from different photos and reviewers that describe the same thing go together. Keep a table of every row id and its topic, and check that its count equals the number of rows given. Work and answer per topic, with its crops, then copy the topic's answer to each of its rows, saying which of them it settles and which it doesn't. A topic is closed only when every row in it is answered; a row that the topic's fix doesn't settle becomes a topic of its own.

## A row closes only with evidence
- A row of `DIFFS.md` closes only when every method that can see that part agrees. Any method that shows a difference reopens it.
- **A number never closes what you can see.** If the images show a different form (another section, curvature, thickness or depth), a matching point, a small residual or a triangulated position does not close the row: where a part is and what shape it has are separate checks.
- **An outline match alone never closes a shading or form row.** The same outline can hold another form (measured: a round and an oval section with outlines at IoU 0.993 put their shading lines 22 px apart). Settle it with a second view, a render relit under the reference's light, and a profile across the shading line (matching-reference-photos, differences.md); if none settles it, the row stays open with the images of each.
- A row closes with images: before and after, from the current model, and you say so in its "Re-checked" column.

## Two different stops
Each one has its own first line:

| You stop because | Your report starts with | It holds | What comes back |
|---|---|---|---|
| A round is over and you can't start a reviewer yourself | `REVIEW NEEDED` | the image files for `reviewer.md`, one list per reference | the reviewer's tables: save them, answer them (round step 2) and start the next round |
| The rounds are over: two reviews in a row found no unfixed form difference in the critical parts | `USER CHECK` | the comparisons, `DIFFS.md` and the differences you still see | the user's feedback, then finals |

A `REVIEW NEEDED` report is the end of a round: it holds only the review images, and the next round follows it. If you are a subagent, returning `USER CHECK` **is** the wait for the user: stop there.

## Common mistakes
- Reviewing your own work and finding it good.
- Telling the reviewer what you fixed, or giving it `DIFFS.md` or your notes: it then checks your list, not the object.
- One reviewer for every reference, or the same reviewer again next round.
- Sending renders, sheets or drawings of an earlier model.
- Answering a row with a number, or closing a form row because the outline matches.
- Summarising a review instead of saving it verbatim; dropping rows when there are hundreds.
- Stopping after one clean review: it takes two in a row.
- Starting `USER CHECK` while the round's review is still due: that stop is `REVIEW NEEDED`.
