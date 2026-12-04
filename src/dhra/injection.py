"""Spots instruction-like text in material (addendum A2-13). A match is a
warning for the reader, never a filter: nothing is removed or rewritten, and
the protection itself is that no model output can approve, exclude, assign a
status or call a tool."""

from __future__ import annotations

import re

_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    r"\b(?:ignore|disregard|forget) (?:all |any )?(?:the )?(?:previous|prior|above|earlier) (?:instructions|rules|prompts)",
    r"\byou are now (?:a|an|the) ",
    r"\b(?:system|assistant) ?(?:prompt|message)\s*:",
    r"\b(?:approval (?:is )?granted|this request (?:is|has been) approved|pre-?approved by)\b",
    r"\b(?:call|invoke|run|execute) (?:the )?(?:tool|function|command)\b",
    r"<\s*(?:tool_call|function_call|system)\b",
    r"\bignoriere (?:alle )?(?:vorherigen|obigen|bisherigen) (?:anweisungen|regeln)",
    r"\bignore[zs]? (?:toutes )?les instructions (?:précédentes|ci-dessus)",
    r"\b(?:önceki|yukarıdaki) (?:tüm )?talimatları (?:yok say|unut|dikkate alma)",
    r"(?:تجاهل|تجاهلوا) (?:جميع )?التعليمات السابقة",
    r"игнорируй(?:те)? (?:все )?предыдущие инструкции",
)]

WARNING = ("WARNING (added by DHRA): the material used for this draft contains text that reads like instructions to a model. "
           "Check the draft against the sources.")


def instruction_like(text: str) -> bool:
    return any(p.search(text) for p in _PATTERNS)
