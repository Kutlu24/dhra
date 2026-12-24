"""Chat answers as claims with looked-up quotations, hints, warnings that stay, and the second reading."""

import json

import pytest
from fastapi.testclient import TestClient

from dhra import claim_answers, second_look, signals
from dhra.chat import answer, answer_style
from dhra.citation_support import human_decisions
from dhra.citations import annotate, check_answer
from dhra.models import Locator, Passage
from dhra.repo import DHRARepo
from dhra.web.app import build_app
from tests.acceptance.test_presentation import _client

TEXT = "The bridge at Tokat was repaired in 1849 after a storm. The governor did not pay for the work."
OTHER = "The bridge at Sivas was closed in winter by eight men."


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path)
    r.places = []
    for text in (TEXT, OTHER):
        item, rep = r.ingest_text(text, source_id="s")
        r.places.append(Locator(item, rep, 0, len(text)))
    return r


def shown(repo):
    return [Passage(locator=l, text=t, score=1.0, rationale="") for l, t in zip(repo.places, (TEXT, OTHER))]


def reply(*claims, not_answered=""):
    return json.dumps({"claims": [dict(zip(("claim", "excerpt", "quote"), c)) for c in claims], "not_answered": not_answered})


def checked(repo, *claims, **kw):
    return claim_answers.check(repo, claim_answers.parse(reply(*claims, **kw), shown(repo)), shown(repo))


def test_each_claim_says_what_became_of_its_quotation(repo):
    c = checked(repo, ("The bridge was repaired in 1849.", 1, "repaired in 1849"), ("The bridge was closed.", 1, "closed in winter"),
                ("It was rebuilt in marble.", 1, "rebuilt in marble"), ("It was repaired.", 1, ""), ("It fell down.", 7, "repaired in 1849"))
    assert [r["quote_state"] for r in c["rows"]] == ["found", "elsewhere", "not_found", "no_quote", "elsewhere"]
    assert [r["valid_place"] for r in c["rows"]] == [True, True, True, True, False]
    assert c["unknown"] == ["excerpt 7"] and c["misplaced_quotes"] == ["closed in winter", "repaired in 1849"]
    assert "rebuilt in marble" in c["unverified_quotes"] and c["without_quote"] == ["It was repaired."]


def test_a_short_quotation_must_be_whole_words(repo):
    assert checked(repo, ("Men closed it.", 2, "eight men"))["rows"][0]["quote_state"] == "found"
    assert checked(repo, ("Men closed it.", 2, "eight me"))["rows"][0]["quote_state"] == "not_found"


@pytest.mark.parametrize("quote, state", [
    ("The bridge at Tokat … repaired in 1849 after", "found"),
    ("repaired in 1849 … The bridge at Tokat", "not_found"),     # not in this order
    ("The governor … paid", "not_found"),                        # a part too short to look up
    ("The governor did [indeed] pay for the work", "not_found"),  # a word the source does not have
    ("…", "no_quote"), ("[...]", "no_quote"), ("was repaired in 18", "not_found"),
])
def test_a_quotation_must_be_the_sources_own_words(repo, quote, state):
    assert checked(repo, ("The bridge was repaired.", 1, quote))["rows"][0]["quote_state"] == state


def test_a_quotation_in_many_parts_costs_little_time():
    import time

    text, began = "a b c " * 700, time.perf_counter()
    for parts in (8, 300):
        assert not claim_answers._in(" … ".join(["a b c"] * (parts - 1) + ["x y z"]), text)
    assert claim_answers._in("a b c … b c a … c a b", text)
    assert time.perf_counter() - began < 1


def test_sources_of_earlier_answers_count_for_the_classification(repo):
    from dhra import labels
    from dhra.chat import _items_of

    history = [{"role": "assistant", "text": "In other words.", "evidence": [{"locator": {"item_id": repo.places[1].item_id}}]}, {"role": "user", "text": "q"}]
    assert _items_of(history) == {repo.places[1].item_id}
    seen = {}
    real = labels.label_of_text
    with pytest.MonkeyPatch.context() as m:
        m.setattr(labels, "label_of_text", lambda r, content, item_ids=(): seen.update(ids=set(item_ids)) or real(r, content, item_ids))
        client, _ = _client("The bridge was repaired in 1849 [1].")
        answer(repo, client, question="When was the bridge at Tokat repaired?", history=history)
    assert repo.places[1].item_id in seen["ids"]


def test_places_in_the_form_are_bounded():
    from dhra.web.app import MAX_TURN_PASSAGES, MAX_TURNS, _clean_history

    place = lambda a, b: {"locator": {"item_id": "a", "rep_id": "b", "start": a, "end": b}, "text": ""}
    turn = {"role": "assistant", "text": "x", "evidence": [place(0, 9)] * 50 + [place(0, 10**7), place(9, 3)] + [place(n, n + 5) for n in range(1, 99)]}
    clean = _clean_history(json.dumps([turn] * 500))
    assert len(clean) == MAX_TURNS and all(len(t["evidence"]) == MAX_TURN_PASSAGES for t in clean)
    assert all(p["locator"]["end"] < 200 for p in clean[0]["evidence"])


def test_a_number_the_quotation_leaves_out_is_said(repo):
    text = "The Cimbri were a mighty 5 people and held forty 10 towns."
    p = [Passage(locator=repo.places[0], text=text, score=1.0, rationale="")]
    state = lambda q: claim_answers.check(repo, claim_answers.parse(reply(("They were mighty.", 1, q)), p), p)["rows"][0]["quote_state"]
    assert state("were a mighty people and held") == "numbers_left_out" and state("a mighty 5 people") == "found"
    assert state("were a mighty 15 people") == "not_found"  # a number the quotation adds or changes is an error


def test_an_honest_refusal_is_not_an_unsourced_statement(repo):
    c = checked(repo, not_answered="The excerpts do not say who built the bridge.")
    assert c["declined"] and not (c["uncited"] or c["cites_nothing"] or c["no_valid_citation"] or c["unknown"])


def test_a_reply_that_was_cut_off_keeps_its_whole_claims_and_says_so(repo):
    text = reply(("The bridge was repaired.", 1, "was repaired in 1849"), ("It was closed.", 2, "closed in winter"))
    got = claim_answers.parse(text[:text.index("closed in winter")], shown(repo))
    assert len(got["claims"]) == 1 and got["cut_off"]


@pytest.mark.parametrize("raw", ["", "no", "{}", '{"claims": 3}', '{"claims": []}', "[1]", '{"claims": [{"claim": 4}]}', "{" * 50])
def test_other_replies_are_no_structured_answer(repo, raw):
    assert claim_answers.parse(raw, shown(repo)) is None


def test_the_chat_falls_back_to_prose_and_checks_it(repo):
    client, _ = _client("The bridge was repaired in 1849 [1]. The king paid for all of it.")
    r = answer(repo, client, question="When was the bridge at Tokat repaired?", history=[], style="claims")
    assert r.structured is None and len(r.check["cited"]) == 1 and r.check["uncited"] == ["The king paid for all of it."]


def test_the_model_sees_numbers_and_the_conversation_gets_real_places(repo):
    client, session = _client(reply(("The bridge was repaired in 1849.", 1, "repaired in 1849")))
    r = answer(repo, client, question="When was the bridge at Tokat repaired?", history=[], style="claims")
    assert '- [1] "' in session.calls[0]["messages"][-1]["content"]
    assert claim_answers.place(r.evidence[0]) in r.answer and r.check["rows"][0]["quote_state"] == "found"


def test_style_is_the_operators_choice():
    assert answer_style({}) == "claims" and answer_style({"DHRA_CHAT_STYLE": "prose"}) == "prose"


# --- typography and quotation marks -------------------------------------------------------------


def test_a_place_written_with_another_dash_is_the_same_place(repo):
    l = repo.places[0]
    c = check_answer(repo, f"The bridge was repaired in 1849 [{l.item_id}/{l.rep_id}:0\u2011{l.end}].", [l])
    assert len(c["cited"]) == 1 and not c["uncited"]


def test_a_full_stop_inside_a_quotation_does_not_cut_the_sentence(repo):
    l = repo.places[0]
    text = f"The source says \u201cafter a storm. The governor did not pay\u201d in this place [{l.item_id}/{l.rep_id}:0-{l.end}]."
    c = check_answer(repo, text, [l], passages=shown(repo)[:1])
    assert not c["uncited"] and not c["unverified_quotes"] and "".join(s["text"] for s in annotate(text)) == text


def test_apostrophes_are_not_quotation_marks(repo):
    text = "I don't think the king's men or the soldiers' wives repaired it in '49, and it wasn't the governors' doing."
    c = check_answer(repo, text, repo.places, passages=shown(repo))
    assert not c["unverified_quotes"] and not c["short_quotes"]


# --- hints --------------------------------------------------------------------------------------


def kinds(sentence, passage, **kw):
    return [d["kind"] for d in signals.differences(sentence, [passage], **kw)]


def test_hints_point_at_numbers_names_and_denials():
    assert kinds("The bridge at Tokat was repaired in 1859.", TEXT) == [signals.NUMBER]
    assert kinds("The bridge was closed by eighty men.", OTHER) == [signals.NUMBER]
    assert kinds("The bridge was closed by 8 men.", OTHER) == []  # "eight" in the passage
    assert kinds("The bridge at Amasya was repaired.", TEXT) == [signals.NAME]
    assert kinds("The governor did pay for the work.", TEXT) == [signals.DENIAL]
    assert kinds("The governor did not pay for the work.", TEXT) == []
    assert kinds("The bridge at Tokat was repaired in 1859.", TEXT, question="Was it in 1859?") == []


def test_number_words_are_read_as_one_number():
    assert signals.numbers("one hundred and fifty-seven men, two or three carts, 1,500 sheep, sixty\u2011two rams") == {157, 2, 3, 1500, 62}


# --- the page -----------------------------------------------------------------------------------


@pytest.fixture
def web(repo, monkeypatch):
    for k in ("DHRA_GLM_BASE_URL", "DHRA_GLM_API_KEY", "DHRA_GLM_MODEL"):
        monkeypatch.setenv(k, "https://x.invalid/v1")
    says = []
    monkeypatch.setattr("dhra.llm.LLMClient.complete", lambda self, messages, **kw: says.pop(0))
    return TestClient(build_app(repo)), says


def history_of(page):
    import html
    import re

    return html.unescape(re.search(r'name="history_json" value="([^"]*)"', page).group(1))


BAD = ("The bridge was rebuilt in marble.", 1, "rebuilt in marble <b>")


def test_an_earlier_answer_keeps_its_warning_when_the_conversation_goes_on(web):
    client, says = web
    says += [reply(BAD), reply(("The bridge was repaired in 1849.", 1, "repaired in 1849"))]
    first = client.post("/chat", data={"message": "bridge at Tokat", "history_json": "[]"}).text
    assert 'data-state="bad"' in first and "rebuilt in marble &lt;b&gt;" in first and "<b>" not in first.split("claim-rows")[1].split("</ol>")[0]
    second = client.post("/chat", data={"message": "bridge at Tokat", "history_json": history_of(first)}).text
    assert second.count('data-state="bad"') == 1 and second.count("Warning: this answer cites") == 1


def test_a_check_sent_with_the_form_is_not_believed(web, repo):
    client, says = web
    says += [reply(BAD), reply(not_answered="The excerpts do not say.")]
    turns = json.loads(history_of(client.post("/chat", data={"message": "bridge at Tokat", "history_json": "[]"}).text))
    turns[1] |= {"check": {"cited": [], "unknown": [], "uncited": []}, "problem": False}
    turns[1]["evidence"][0]["text"] = "rebuilt in marble <b>"  # nor is the wording of a source
    page = client.post("/chat", data={"message": "bridge at Tokat", "history_json": json.dumps(turns)}).text
    assert page.count('data-state="bad"') == 1


def test_the_second_reading_orders_claims_and_confirms_nothing(web, repo):
    client, says = web
    says += [reply(("The bridge was repaired in 1849.", 1, "repaired in 1849"), ("The governor paid.", 1, "pay for the work"), ("A storm came.", 1, "after a storm")),
             json.dumps([{"n": 1, "problem": "none", "why": ""}, {"n": 2, "problem": "opposite", "why": "it says he did not"}, {"n": 3, "problem": "all fine!"}])]
    page = client.post("/chat", data={"message": "bridge at Tokat", "history_json": "[]"}).text
    result = client.post("/chat/second-look", data={"history_json": history_of(page), "turn": 1}).text
    section = result.split('id="second-look"')[1].split("</section>")[0]
    order = [section.index(x) for x in ("The governor paid.", "A storm came.", "The bridge was repaired in 1849.")]
    assert order == sorted(order)  # doubtful, unread, nothing noted
    assert "this is not a confirmation" in section and "The model gave no usable answer" in section
    assert human_decisions(repo) == {} and not [e for e in repo.events.read_all() if e["type"].startswith("support.")]


def test_the_second_reading_answers_only_from_its_list(repo):
    client, _ = _client('[{"n": 1, "problem": "supported", "why": "yes"}, {"n": 9, "problem": "none"}]')
    assert second_look.look(repo, client, [("The bridge was repaired.", repo.places[0])]) == [{"state": "not_read", "problem": "", "why": ""}]


@pytest.mark.parametrize("turn", ["-1", "0", "5"])
def test_a_turn_that_is_no_answer_is_refused(web, turn):
    client, _ = web
    history = json.dumps([{"role": "user", "text": None}])
    assert client.post("/chat/second-look", data={"history_json": history, "turn": turn}).status_code == 400


def test_a_persons_decision_shows_beside_the_claim(web, repo):
    from dhra.citation_support import decide

    client, says = web
    says += [reply(("The bridge was repaired in 1849.", 1, "repaired in 1849"))] * 2
    page = client.post("/chat", data={"message": "bridge at Tokat", "history_json": "[]"}).text
    place = json.loads(history_of(page))[1]["structured"]["claims"][0]["place"]
    item, rest = place.split("/"); rep, span = rest.split(":"); a, b = map(int, span.split("-"))
    decide(repo, sentence="The bridge was repaired in 1849.", locator=Locator(item, rep, a, b), supports=True, actor="r")
    again = client.post("/chat", data={"message": "bridge at Tokat", "history_json": "[]"}).text
    assert "A researcher confirmed that this passage supports" in again
