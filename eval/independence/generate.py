"""Controlled traditions for the independence engine (addendum A2-17.1).
Synthetic and rule-made: good for finding failure modes, not for claims about
historical newspapers. Translations are hand-written."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

VERSION = "1"

EVENTS = {
    "bridge": {
        "source": "Governor Ahmed Reshud of Sivas has ordered the immediate repair of the flood damaged bridge at Tokat following the storm of the twelfth. Relief supplies were sent from the provincial depot the same evening. Engineers are expected to arrive from the capital within the week.",
        "de": "Der Gouverneur von Sivas Ahmed Reshud hat nach dem Sturm vom Zwölften die sofortige Ausbesserung der beschädigten Brücke von Tokat angeordnet. Hilfsgüter gingen noch am selben Abend aus dem Provinzlager ab.",
        "fr": "Le gouverneur de Sivas Ahmed Reshud a ordonné la réparation immédiate du pont de Tokat endommagé par la crue après la tempête du douze. Des secours sont partis le soir même du dépôt provincial.",
        "tr": "Sivas valisi Ahmed Reshud on ikisindeki fırtınanın ardından Tokat'ta selden zarar gören köprünün derhal onarılmasını emretti. Yardım malzemesi aynı akşam vilayet deposundan gönderildi.",
        "independent": [
            "My uncle wrote that the river rose without warning and the stone crossing did not survive it; Ahmed Reshud came two days later.",
            "A grain merchant noted in his diary that carts could not pass at Tokat for a month and prices climbed; Ahmed Reshud was blamed.",
            "The mission letter describes local notables organising boats for the stranded long before Ahmed Reshud or any office acted.",
        ],
    },
    "fire": {
        "source": "A great fire broke out in the cloth market of Aleppo on Friday night and consumed forty shops before the garrison under Colonel Wexford could contain it. No lives are reported lost. The merchants have petitioned for a remission of taxes.",
        "de": "Am Freitagabend brach im Tuchmarkt von Aleppo ein grosser Brand aus, der vierzig Läden verzehrte, ehe die Garnison unter Oberst Wexford ihn eindämmen konnte. Die Kaufleute bitten um Steuernachlass.",
        "fr": "Un grand incendie a éclaté vendredi soir au marché des draps d'Alep et a détruit quarante boutiques avant que la garnison du colonel Wexford ne puisse le contenir. Les marchands demandent une remise d'impôts.",
        "tr": "Cuma gecesi Halep bez çarşısında büyük bir yangın çıktı ve Albay Wexford komutasındaki garnizon söndüremeden kırk dükkân yandı. Tüccarlar vergi affı için dilekçe verdi.",
        "independent": [
            "I smelled smoke from our roof and saw the sky red over the bazaar; Wexford's soldiers arrived with buckets only after midnight.",
            "The consul's ledger records losses of silk belonging to two foreign houses and mentions that Wexford refused to demolish adjoining stalls.",
            "A widow's petition states her husband's stall burned together with all his accounts and asks the council for bread.",
        ],
    },
}
SYNONYMS = {"ordered": "directed", "immediate": "urgent", "repair": "restoration", "damaged": "injured", "sent": "dispatched",
            "great": "serious", "broke out": "began", "consumed": "destroyed", "petitioned": "applied", "following": "after", "reported": "said to be"}


def paraphrase(text: str, strength: float, rng: random.Random) -> str:
    for old, new in SYNONYMS.items():
        if rng.random() < strength:
            text = text.replace(old, new)
    sentences = [s for s in text.split(". ") if s]
    if rng.random() < strength:
        rng.shuffle(sentences)
    if strength > 0.7:  # reorder clauses inside each sentence as well
        sentences = [" ".join((w := s.rstrip(".").split())[len(w) // 2:] + w[:len(w) // 2]) for s in sentences]
    return ". ".join(s.rstrip(".") for s in sentences) + "."


def noise(text: str, cer: float, rng: random.Random) -> str:
    return "".join(rng.choice("abcdefghilmnorstu") if c.isalpha() and rng.random() < cer else c for c in text)


def build(seed: int = 0) -> list[dict]:
    """Per event: documents with the witness each one descends from."""
    rng = random.Random(seed)
    datasets = []
    for name, e in EVENTS.items():
        source = e["source"]
        docs = [("original", "verbatim", "w0", source), ("reprint", "verbatim", "w0", "By telegraph: " + source),
                ("cut", "abridged", "w0", source.rsplit(". ", 1)[0] + "."), ("cut2", "abridged", "w0", "We hear: " + source.rsplit(". ", 1)[0] + ".")]
        docs += [(f"para{int(s * 10)}", "paraphrase", "w0", paraphrase(source, s, rng)) for s in (0.3, 0.6, 0.9)]
        docs += [(f"ocr{int(c * 100)}", "ocr", "w0", noise(source, c, rng)) for c in (0.02, 0.08, 0.2)]
        docs += [(f"tr_{lang}", "translation", "w0", e[lang]) for lang in ("de", "fr", "tr")]
        docs += [(f"own{n}", "independent", f"w{n + 1}", text) for n, text in enumerate(e["independent"])]
        datasets.append({"name": name, "documents": [{"id": f"{name}:{i}", "type": t, "witness": w, "text": x} for i, t, w, x in docs]})
    return datasets


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "GROUND_TRUTH.json")
    out.write_text(json.dumps({"version": VERSION, "seed": 0, "kind": "synthetic", "datasets": build(0)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out)
