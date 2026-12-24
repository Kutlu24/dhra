# Mutation test of the answer checks

`python eval/mutation/run.py [--per-text 12] [--seed N] [--out results/NAME.json]` takes true sentences from the pinned corpus,
breaks each in known ways and counts what the chat's deterministic checks say: `flagged` (a finding), `hinted` ("look here
first") or `missed`. No model, no network, a few seconds. `tests/acceptance/test_mutation.py` runs a smaller version with every
test run, so that a check cannot get weaker unnoticed.

What it shows, and what it does not:
- Formal faults (a place never shown, altered quotations in any kind of quotation mark, a quotation given to the wrong passage)
  are noticed. Changed numbers and denials are mostly hinted at. Names are not compared in German, where every noun has a capital.
- An invention with a valid place, and a real quotation beside an unrelated claim, are **not** noticed. They are faults of meaning;
  a person decides. The test keeps this on record.
- The faults are made by rule. The shares are not error rates of any model, and must not be quoted as such.
- The unbroken sentences repeat the source word for word, so false alarms on real, paraphrasing answers are more frequent than here.
