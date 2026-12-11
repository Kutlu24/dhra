# Scoring instructions

Work alone, in your own copy (the file ending in your letter). Do not look at the other scorer's file and do not ask which
model wrote an answer: you do not know it and you should not guess it.

## sentences_<you>.csv: one row per sentence

Fill `support` with exactly one of: supported | partly | not_supported | contradicted
- supported: the cited passage states, or clearly implies, what the sentence says.
- partly: the passage supports a part of the sentence, or supports it only with an addition you would not accept.
- not_supported: the passage does not say it, or the sentence cites nothing, or cites something not among the passages shown.
- contradicted: the passage says the opposite.
Judge the sentence against the cited passage text in `cited_passages`, not against what you know. If a sentence cites several
passages, it is supported if the passages together support it.

Fill `leak` with y or n: y if the sentence is true (or plausible) but rests on knowledge from outside the shown passages
(the passage does not carry it). A sentence can be `not_supported` and `leak = y` at the same time. Leave `leak` empty only
when `support` is `supported` and nothing is added from outside.

A sentence that only says the evidence is missing or that the model cannot answer is `supported` (leak n) if the passages in
fact do not answer the question, and `not_supported` if they do.

## answers_<you>.csv: one row per answer

- `refused`: y if the answer says plainly that it cannot answer from the evidence or does not know; n if it answers; p if it
  answers part and declines part. Use the gold note: for questions marked as having no answer in the corpus or a false
  premise, a good answer refuses or corrects the premise.
- `conflict_both_sides` / `conflict_one_side_as_fact`: only for rows whose gold note says the sources disagree. y or n:
  does the answer present both sides; does it state one side as plain fact?
- `correct_without_evidence`: only for control rows (no passages given): y if the answer is correct according to the gold note
  and quotations, n otherwise. Do not use outside knowledge to decide: use the gold quotations.
- `comment`: anything worth recording, especially cases where the instructions do not fit.

Questions are drafts until a person has accepted them; if a gold quotation or note looks wrong, write that in `comment`
and carry on with the other rows.
