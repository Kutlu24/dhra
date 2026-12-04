# Independence benchmark (addendum A2-17)

`generate.py` writes `GROUND_TRUTH.json` (synthetic, rule-made, two events; translations hand-written by an AI
assistant and unchecked). `run.py` compares the strict and the legacy rule and writes `results/`.

Read with care: the strict rule never grants E2 without a recorded judgement, so its false-E2 rate here is zero **by
construction**. The informative numbers are the legacy false-E2 rate and the descent recall (what the signals catch).
Not done: a licensed public-domain reuse benchmark and historian-annotated dependencies (needs the owner).
