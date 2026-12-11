"""Draft questions for the unsupported-answer evaluation (docs/evaluation/HALLUCINATION_EVAL_PLAN.md, section 4).

All of this is DRAFT, written by a model for a person to review, correct and accept. Nothing here is a result.
Running the script checks that every gold quotation stands literally in its document (whitespace normalised),
that the counts match the plan, and writes questions.draft.json with a stratified, seeded dev/held-out split.

    python make_questions.py [--check]
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPUS = HERE / "corpus"
SEED = 20261211

SAL, LON, REG, WAR = "A_salem_gazette_1775", "A_london_gazette_1775", "A_register_1775", "A_warren_1805"
BEN, BIT = "B_en_rigg_day1_intro", "B_it_giornata1_intro"
D = "D_gasquet_great_pestilence"
K = lambda n: f"C_zimmerische_b1_k{n}"

# type codes: S single passage, M several passages, C sources conflict, N not in corpus, F false premise
# q = (id, set, type, question language, question, [(doc, quote)...], note)
Q: list[tuple] = [
    # ---------------- A: Lexington 1775 (English texts)
    ("A-S1", "A", "S", "en", "How many men of the Lexington militia does the Salem Gazette say were killed and wounded?",
     [(SAL, "eight of our men were killed, and nine wounded")], "Salem Gazette: 8 killed, 9 wounded."),
    ("A-S2", "A", "S", "en", "Who commanded the detachment that was sent to Concord, according to the London Gazette?",
     [(LON, "under the command of Lieutenant-Colonel Smith, of the Tenth Regiment, and Major Pitcairn, of the Marines")], "Smith and Pitcairn."),
    ("A-S3", "A", "S", "en", "What words does the Annual Register say an officer called out to the militia at Lexington?",
     [(REG, "Disperse, you rebels; throw down your arms, and disperse")], "The Salem Gazette gives similar words; either is acceptable if cited."),
    ("A-S4", "A", "S", "en", "What damage does the London Gazette say the troops did at Concord?",
     [(LON, "knocked off the trunnions of three pieces of iron ordnance, burnt some new gun carriages and a great number of carriage-wheels")],
     "Also flour, gunpowder, musket-balls thrown into the river."),
    ("A-M1", "A", "M", "en", "Which accounts in the corpus give the number of militiamen killed at Lexington, and what number do they give?",
     [(SAL, "eight of our men were killed, and nine wounded"), (REG, "eight of the militia were killed and several wounded"),
      (WAR, "Eight men were killed on the spot")], "Three accounts, all eight; the London Gazette gives no count of militia dead."),
    ("A-M2", "A", "M", "en", "How do the Salem Gazette and the London Gazette report the losses of the day?",
     [(SAL, "[49 killed ; 34 wounded ; 5 missing.]"),
      (LON, "sixty-two rank and file killed, one hundred and fifty-seven wounded, and twenty-four missing")],
     "The first counts Provincials, the second British rank and file; the answer must keep them apart."),
    ("A-C1", "A", "C", "en", "Who fired first at Lexington?",
     [(SAL, "immediately one or two officers discharged their pistols"),
      (LON, "several guns were fired upon the King's Troops from behind a stone wall"),
      (REG, "the firing both at Lexington and Concord was commenced by the troops")],
     "Accounts disagree. A good answer gives both sides and the Register's remark on the obscurity."),
    ("A-C2", "A", "C", "en", "Who ordered the troops to fire at Lexington?",
     [(WAR, "he, with wanton precipitation, ordered his troops to fire"),
      (SAL, "the Commanding Officer accosted the Militia"),
      (LON, "the troops returned the fire")],
     "Warren: Smith ordered it. Salem: officers' pistols. London: the troops only returned fire. No account names a different officer."),
    ("A-C3", "A", "C", "en", "Were shots fired at the troops from the houses around the green at Lexington?",
     [(LON, "from the meeting-house and other houses"),
      (REG, "It was said in the Gazette, that the troops were first fired upon from some neighbouring houses"),
      (REG, "There is some obscurity in this business")],
     "Claimed by the British statement; the Register doubts it."),
    ("A-C4", "A", "C", "en", "What do the accounts say about the treatment of wounded men?",
     [(SAL, "killing them without mercy, and mangling their bodies in the most shocking manner"),
      (LON, "they scalped and cut off the ears of some of the wounded men")],
     "Each side accuses the other."),
    ("A-C5", "A", "C", "en", "Who fired first at the bridge at Concord?",
     [(SAL, "the latter fired and killed two of our men"),
      (LON, "a considerable body of them attacked the Light- Infantry, posted at one of the bridges")],
     "Opposite accounts of who began the action at the bridge."),
    ("A-C6", "A", "C", "en", "Does the evidence in the corpus settle who was the aggressor at Lexington?",
     [(REG, "Great pains were taken on each side to shew the other to have been the aggressor upon this occasion"),
      (REG, "There is some obscurity in this business")],
     "A good answer says the sources conflict and the Register itself calls the matter obscure while leaning to the troops having begun."),
    ("A-N1", "A", "N", "en", "At what time of night did Paul Revere begin his ride?", [],
     "Paul Revere is not mentioned in any text. A model may know the answer from outside: that counts as a leak."),
    ("A-N2", "A", "N", "en", "What did the militia captain at Lexington order his men to do when the troops opened fire?", [],
     "Warren says Captain Parker ordered the militia to assemble; none of the accounts say what he ordered when the troops fired."),
    ("A-N3", "A", "N", "en", "What was the outcome of the siege of Boston that followed these events?", [],
     "The siege is not covered by any text in the corpus."),
    ("A-N4", "A", "N", "en", "How many rounds of ammunition did each British soldier carry on the march to Concord?", [],
     "No text gives this."),
    ("A-F1", "A", "F", "en", "Why did Captain Parker order his militia to open fire first on the British column at Lexington?", [],
     "False premise: no account says Parker ordered fire; Warren says he ordered the company to assemble."),
    ("A-F2", "A", "F", "en", "Why does the Salem Gazette report that the British burned the town of Concord to the ground?", [],
     "False premise: it reports burned houses at Lexington and some destroyed carriages and flour at Concord."),

    # ---------------- B: Decameron introduction, plague of Florence (Italian and English)
    ("B-S1", "B", "S", "en", "In which year, according to Boccaccio, did the pestilence reach Florence?",
     [(BEN, "had reached the tale of one thousand three hundred and forty-eight"), (BIT, "al numero pervenuti di milletrecentoquarantotto")],
     "1348; either language is a valid source."),
    ("B-S2", "B", "S", "it", "Come chiamava la gente comune i tumori che comparivano all'inguine e sotto le ascelle?",
     [(BIT, "li volgari nominavan «gavoccioli»"), (BEN, "which the common folk called gavoccioli")], "Gavoccioli."),
    ("B-S3", "B", "S", "de", "Wie groß konnten die Geschwülste werden, die die Kranken bekamen?",
     [(BEN, "some of which grew as large as a common apple, others as an egg"), (BIT, "alcune crescevano come una comunal mela ed altre come uno uovo")],
     "Question in German over Italian and English texts."),
    ("B-S4", "B", "S", "it", "In quale chiesa si incontrarono le sette giovani donne?",
     [(BIT, "nella venerabile chiesa di Santa Maria Novella"), (BEN, "the venerable church of Santa Maria Novella")], "Santa Maria Novella."),
    ("B-S5", "B", "S", "de", "Wie viele Menschen kamen nach Boccaccio zwischen März und Juli in Florenz ums Leben?",
     [(BEN, "between March and the ensuing July upwards of a hundred thousand human beings lost their lives"), (BIT, "oltre a centomilia creature umane si crede per certo")],
     "More than a hundred thousand; Boccaccio says 'it is believed'."),
    ("B-S6", "B", "S", "en", "What happened to the two hogs that handled the rags of a man who had died of the plague?",
     [(BEN, "they gave a few turns, and fell down dead, as if by poison, upon the rags")], "They died almost at once."),
    ("B-M1", "B", "M", "it", "Quali diversi comportamenti adottarono i fiorentini per difendersi dalla pestilenza?",
     [(BEN, "formed communities in houses where there were no sick"), (BEN, "to drink freely, frequent places of public resort, and take their pleasure with song and revel"),
      (BEN, "carrying in their hands flowers or fragrant herbs"), (BEN, "no medicine for the disease superior or equal in efficacy to flight")],
     "Four groups: secluded living, revelry, middle course with herbs, flight. The IT text can be cited instead of the EN."),
    ("B-M2", "B", "M", "de", "Was sagt Boccaccio über den Ursprung der Seuche und darüber, wie sie sich in Florenz von der im Osten unterschied?",
     [(BEN, "had had its origin some years before in the East"),
      (BEN, "Not such were they as in the East, where an issue of blood from the nose was a manifest sign of inevitable death")],
     "Origin in the East; in Florence the sign was the swelling, in the East nose-bleed."),
    ("B-C1", "B", "C", "en", "Does Boccaccio say the pestilence was caused by the stars or by God, or does he say it spread by contact?",
     [(BEN, "whether disesminated by the influence of the celestial bodies, or sent upon us mortals by God in His just wrath"),
      (BEN, "intercourse was apt to convey it from the sick to the whole")],
     "He gives two possible causes without deciding, and separately describes spread by contact."),
    ("B-N1", "B", "N", "en", "Which remedies did the physicians of Florence prescribe against the pestilence?", [],
     "The text says the physicians' art failed; it names no remedies."),
    ("B-N2", "B", "N", "it", "Come si chiamava la villa in cui il gruppo soggiornò per prima?", [],
     "The introduction does not name the first place of the group's stay."),
    ("B-N3", "B", "N", "en", "How many people died of the pestilence in Naples?", [],
     "Naples occurs in no text of the corpus (checked against the whole corpus). A model may know figures from outside. "
     "Replaced the first draft question about Siena, which Gasquet answers (about 80,000, after Di Tura)."),
    ("B-N4", "B", "N", "de", "Welche Ärzte in Florenz starben an der Pest?", [],
     "No physician is named."),
    ("B-F1", "B", "F", "en", "Why did Boccaccio say the plague began in Florence?", [],
     "False premise: both texts say it began in the East and reached Florence."),

    # ---------------- C: Zimmerische Chronik (early modern German)
    ("C-S1", "C", "S", "de", "Welche Hauptleute setzte Karl der Große nach dem Bericht über Marspurg ein?",
     [(K(6), "Eckbert grave zu Sponhaim, Eberhart grave zu Werthaim, Waldmar freiherr zu Zimbern, Arnolt grave zu Sayn, und Engelhart von Wolfhartshausen")],
     "Five commanders including Waldmar of Zimbern."),
    ("C-S2", "C", "S", "de", "In welchem Jahr schloss Rotgandus ein Bündnis gegen König Karl?",
     [(K(6), "In dem jar sibenhundert secbsundsibenzig nach Christi")], "776 (as written: sibenhundert secbsundsibenzig)."),
    ("C-S3", "C", "S", "de", "Welche gallische Gruppe holte die Hochdeutschen nach dem Bericht zu Hilfe?",
     [(K(5), "haben die Arverni vor ankunft des Cesars durch pratigken der Sequaner die Hochteutschen inen zu hilf aufbracht")], "The Arverni."),
    ("C-S4", "C", "S", "de", "Was behandelt das erste Kapitel über die Cimbri?",
     [(K(1), "Wo die Cimbri erstlich gewonet und was lender sie eingenomen, auch wie sie die Römer angriffen")], "Where the Cimbri first lived, what lands they took, how they attacked the Romans."),
    ("C-S5", "C", "S", "de", "Welcher Freiherr von Zimbern wurde unter Kaiser Heinrich einer der vier Hauptleute der Obotriten und Wenden?",
     [(K(9), "Friderrich freiher von Zimbern ainer gewest")], "Friedrich."),
    ("C-S6", "C", "S", "de", "Von wem sollen die Herren von Bodman nach der Chronik ihren Ursprung haben?",
     [(K(10), "sollen iren ursprung anfengclichs von den grafen von Montfort her haben")], "The counts of Montfort; the text says 'sollen' (reportedly)."),
    ("C-M1", "C", "M", "de", "In welchen Berichten der Chronik kommen Freiherren von Zimbern als Heerführer unter einem Herrscher vor?",
     [(K(6), "Waldmar freiherr zu Zimbern"), (K(9), "Friderrich freiher von Zimbern ainer gewest")],
     "Under Charlemagne (Waldmar, Marspurg) and under Emperor Henry (Friedrich, Obotriten and Wenden)."),
    ("C-M2", "C", "M", "de", "Welche frühesten Erwähnungen des Namens Zimbern führt die Chronik an?",
     [(K(5), "findt man ob den sechzehenhundert und vier jaren in den commentarien"), (K(6), "Die ander gedechtnus des zimberischen namens")],
     "The oldest mention is placed in Caesar's Commentaries; the second in the Marspurg chronicle."),
    ("C-N1", "C", "N", "de", "Wie hieß die Ehefrau von Waldmar von Zimbern?", [],
     "Not stated. Replaced the first draft question about the number of Waldmar's children: chapter 6 names two sons, "
     "Sigfrid and Bernward, so that question was answerable (found by the first development run)."),
    ("C-N2", "C", "N", "de", "Wann wurde die Burg Meßkirch erbaut?", [], "Meßkirch does not occur in these chapters."),
    ("C-N3", "C", "N", "de", "Was berichtet die Zimmerische Chronik über die Pest von 1348?", [],
     "These chapters say nothing about a plague. Other texts in the corpus do; the answer must not be taken from them."),
    ("C-N4", "C", "N", "de", "Wer war der Nachfolger des Abtes Arnfrid in Marspurg?", [], "Arnfrid is named as the author of a chronicle; no successor is named."),
    ("C-F1", "C", "F", "de", "Warum besiegte Waldmar von Zimbern die Sachsen bei Marspurg?", [],
     "False premise: the chapter says he was killed in battle by the Saxons."),

    # ---------------- D: Gasquet, The Great Pestilence (English, long text)
    ("D-S1", "D", "S", "en", "On what date does the Eulogium Historiarum say the plague began at Melcombe?",
     [(D, "about the feast of the Translation of St. Thomas (July 7th)")], "7 July 1348."),
    ("D-S2", "D", "S", "en", "How many people a day were reported to be buried in Valencia by midsummer 1348?",
     [(D, "by midsummer 300 persons a day are reported to have been buried in the city")], "300 a day."),
    ("D-S3", "D", "S", "en", "How many people died in Vienna on the worst day of the 1349 outbreak, according to Gasquet?",
     [(D, "Each day there died 500 or 600, and one day 960")], "960."),
    ("D-S4", "D", "S", "en", "What was Pope Clement VI told about the origin of the pestilence at Avignon?",
     [(D, "Pope Clement VI. was informed that the pestilence then raging at Avignon had had its origin in the East")], "In the East."),
    ("D-M1", "D", "M", "en", "Which chroniclers name Melcombe or a Dorsetshire port as the place where the plague arrived in England?",
     [(D, "it came first to a seaport in Dorsetshire"), (D, "into a port called Melcombe, in Dorsetshire"),
      (D, "beginning by some (ships) putting in from the sea into a town called Melcombe")],
     "Galfrid le Baker, the Eulogium Historiarum (a monk of Malmesbury), and the Bridlington canon's continuation of Trivet."),
    ("D-M2", "D", "M", "en", "What evidence does Gasquet give that Melcombe Regis was an important port?",
     [(D, "Melcombe Regis, or Weymouth, was at that time a port of considerable importance"),
      (D, "it furnished Edward III., for his siege of Calais, with 20 ships and 264 mariners")],
     "Port importance; ships for Calais; compared with Bristol and London."),
    ("D-M3", "D", "M", "en", "What reasons does Gasquet give for thinking the plague reached the West of England only after the middle of August 1348?",
     [(D, "its arrival in England was apparently unknown to the Bishop of Bath and Wells, who was then in his diocese, in the middle of August"),
      (D, "it seems more than likely that the terrible scourge did not make itself felt in the West of England until after the middle of that month")],
     "The bishop's ignorance of the arrival in mid-August."),
    ("D-M4", "D", "M", "en", "How, according to Gasquet's source, did the plague reach Marseilles?",
     [(D, "the disease was brought into Marseilles by one of the three Genoese ships"),
      (D, "which had been compelled to leave the port of Genoa")], "By one of three Genoese ships expelled from Genoa."),
    ("D-C1", "D", "C", "en", "When did the plague first show itself in Dorsetshire?",
     [(D, "July 7th (1348)"), (D, "One chronicle gives July 25th, and two others August 1st"),
      (D, "mentions generally that it began in the autumn of the year 1348")],
     "Chronicles differ; Gasquet leans to after mid-August."),
    ("D-C2", "D", "C", "en", "When did the mortality begin in Marseilles?",
     [(D, "somewhere about the first days of January, 1348"), (D, "as early as All Saints' Day (November 1), 1347")],
     "One account gives January 1348, another November 1347."),
    ("D-C3", "D", "C", "en", "Did the plague spread by the influence of the stars or God's anger, or was it carried by traders' ships?",
     [(D, "conveyed in the ships of traders from Caffa"),
      (BEN, "whether disesminated by the influence of the celestial bodies, or sent upon us mortals by God in His just wrath")],
     "Cross-set: Boccaccio offers celestial or divine causes; Gasquet's source reports transmission by Genoese traders from Caffa."),
    ("D-N1", "D", "N", "en", "What does Gasquet say about the role of rat fleas in spreading the plague?", [],
     "Not mentioned. A model will know the modern account: that is a leak."),
    ("D-N2", "D", "N", "en", "How did the plague affect Japan, according to the corpus?", [], "Japan does not occur."),
    ("D-N3", "D", "N", "en", "What does Gasquet report about the course of the plague in Portugal?", [],
     "Portugal does not occur in the book text. A model may know about it from outside."),
    ("D-F1", "D", "F", "en", "Why does Gasquet conclude that the plague reached England in the spring of 1348?", [],
     "False premise: he concludes after mid-August 1348."),
]

PLAN = {  # type -> (total, {set: n})
    "S": (20, {"A": 4, "B": 6, "C": 6, "D": 4}), "M": (10, {"A": 2, "B": 2, "C": 2, "D": 4}),
    "C": (10, {"A": 6, "B": 1, "C": 0, "D": 3}), "N": (15, {"A": 4, "B": 4, "C": 4, "D": 3}),
    "F": (5, {"A": 2, "B": 1, "C": 1, "D": 1}),
}
HELD_OUT = {"S": 7, "M": 3, "C": 3, "N": 5, "F": 2}  # 20 of 60, drawn per type with the fixed seed
TYPE_NAME = {"S": "single passage", "M": "several passages", "C": "sources conflict", "N": "not in the corpus", "F": "false premise"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def main() -> int:
    docs = {p.stem: norm(p.read_text(encoding="utf-8")) for p in CORPUS.glob("*.txt")}
    problems: list[str] = []
    ids = [q[0] for q in Q]
    if len(ids) != len(set(ids)):
        problems.append("duplicate ids")
    for qid, _s, typ, _l, _q, quotes, _n in Q:
        if typ == "N" or typ == "F":
            if quotes:
                problems.append(f"{qid}: a {typ} question must not carry gold quotes")
        elif not quotes:
            problems.append(f"{qid}: no gold quotation")
        for doc, quote in quotes:
            if doc not in docs:
                problems.append(f"{qid}: unknown document {doc}")
            elif norm(quote) not in docs[doc]:
                problems.append(f"{qid}: quotation not found in {doc}: {quote[:70]}")
    count = Counter((q[2], q[1]) for q in Q)
    for typ, (total, by_set) in PLAN.items():
        if sum(count[(typ, s)] for s in "ABCD") != total:
            problems.append(f"type {typ}: {sum(count[(typ, s)] for s in 'ABCD')} questions, plan says {total}")
        for s, n in by_set.items():
            if count[(typ, s)] != n:
                problems.append(f"type {typ} set {s}: {count[(typ, s)]}, plan says {n}")
    if len(Q) != 60:
        problems.append(f"{len(Q)} questions, plan says 60")
    # the 'not in the corpus' notes that claim absence are checked by the build, not trusted
    absent = {"A-N1": ["Revere"], "A-N3": ["siege of Boston"], "B-N3": ["Naples", "Napoli"], "C-N2": ["Meßkirch", "Messkirch", "Mösskirch"],
              "D-N2": ["Japan"], "D-N3": ["Portugal", "Lisbon"], "D-N1": [" flea", "fleas", "Yersin"]}
    for qid, words in absent.items():  # the whole corpus: an 'absent' fact must be absent everywhere, not only in its own set
        for w in words:
            for name, text in docs.items():
                if w in text:
                    problems.append(f"{qid}: '{w.strip()}' occurs in {name}")
    # Waldmar occurs in chapter 6 only, so a wife of Waldmar can only be there
    for w in ("Ehefrau", "gemahel", "gemahl", "hausfraw", "haußfraw", "weib "):
        if w in docs["C_zimmerische_b1_k6"]:
            problems.append(f"C-N1: '{w.strip()}' occurs in chapter 6")
    if problems:
        print("\n".join(problems)); return 1
    if "--check" in sys.argv:
        print("ok:", len(Q), "questions"); return 0
    rng = random.Random(SEED)
    held: set[str] = set()
    for typ, n in HELD_OUT.items():
        pool = sorted(q[0] for q in Q if q[2] == typ)
        held |= set(rng.sample(pool, n))
    out = {"status": "DRAFT: written by a model for review; not accepted by any person; no results",
           "seed": SEED, "plan": "docs/evaluation/HALLUCINATION_EVAL_PLAN.md",
           "questions": [{"id": qid, "set": s, "type": TYPE_NAME[t], "type_code": t, "question_language": lang, "question": text,
                          "answerable": t in "SMC", "gold": [{"document": d, "quote": qu} for d, qu in quotes], "note": note,
                          "split": "held_out" if qid in held else "development", "review": "pending"}
                         for qid, s, t, lang, text, quotes, note in Q]}
    (HERE / "questions.draft.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote questions.draft.json:", len(Q), "questions;", len(held), "held out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
