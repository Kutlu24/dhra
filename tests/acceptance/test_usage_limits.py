"""Usage limits of a shared installation. No network: the model call itself is
replaced, everything around it is real."""

from __future__ import annotations

import json
import re
import threading
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from dhra.llm import LLMClient, LLMConfig
from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.limits import MB, Ledger, LimitReached, LimitedLLMClient, Limits, Usage

SITE = "https://testserver"


class Mailer:
    def __init__(self):
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append((to, body))


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    calls = []
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://model.example/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "k")
    monkeypatch.setattr(LLMClient, "complete", lambda self, messages, **kw: calls.append(messages) or "A question?")
    return calls


def app_with(tmp_path, **limits):
    limits.setdefault("free_disk_mb", 0)
    return build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", limits=Limits(**limits))


def user(app, name="anna"):
    c = TestClient(app, base_url=SITE, follow_redirects=False)
    r = c.post("/signup", data={"username": name, "password": "password-123", "password_confirm": "password-123"})
    assert r.status_code == 303, r.text
    return c


def add(c, text="The bridge at Tokat was repaired in 1849.", source="s"):
    return c.post("/ingest", data={"source_id": source, "text": text})


def ask(c):
    return c.post("/assistant/research-questions", data={"context_query": "Tokat", "actor": "a"})


def test_model_requests_per_user_and_day(tmp_path, fake_model):
    app = app_with(tmp_path, llm_per_day=2, llm_per_hour=0)
    anna, ben = user(app), user(app, "ben")
    add(anna), add(ben)
    assert [ask(anna).status_code for _ in range(3)] == [303, 303, 429]
    assert ask(ben).status_code == 303 and len(fake_model) == 3
    assert "2 / 2" in anna.get("/account").text


def test_model_requests_per_hour_and_for_the_whole_installation(tmp_path):
    hourly = app_with(tmp_path / "h", llm_per_hour=1)
    anna = user(hourly)
    add(anna)
    assert [ask(anna).status_code for _ in range(2)] == [303, 429]
    shared = app_with(tmp_path / "t", llm_per_day_total=1)
    first, second = user(shared), user(shared, "ben")
    add(first), add(second)
    assert ask(first).status_code == 303 and ask(second).status_code == 429


def test_chat_keeps_showing_evidence_when_the_limit_is_reached(tmp_path, fake_model):
    anna = user(app_with(tmp_path, llm_per_day=1))
    add(anna)
    for _ in range(2):
        r = anna.post("/chat", data={"message": "Tokat", "history_json": "[]"})
    assert r.status_code == 200 and "limit of 1 model requests" in r.text and "Tokat" in r.text
    assert len(fake_model) == 1


def test_every_model_call_is_asked_for_not_only_every_page(tmp_path, fake_model):
    usage = Usage(Limits(llm_per_day=2, llm_per_hour=0, llm_input_chars=50), Ledger(tmp_path / "u.json"))

    def ask_limit(characters, estimated_tokens):
        refusal = usage.llm("u:1", False, characters=characters, estimated_tokens=estimated_tokens)
        return refusal.key if refusal else None

    client = LimitedLLMClient(LLMConfig("https://m", "k", "m"), ask_limit)
    with pytest.raises(LimitReached, match="input_too_long"):
        client.complete([{"role": "user", "content": "x" * 51}])
    client.complete([{"role": "user", "content": "a"}])
    client.complete([{"role": "user", "content": "b"}])
    with pytest.raises(LimitReached, match="llm_day"):
        client.complete([{"role": "user", "content": "c"}])
    assert len(fake_model) == 2


def test_model_concurrency_rejects_busy_work_without_spending_quota(tmp_path):
    usage = Usage(Limits(llm_concurrent=1), Ledger(tmp_path / "u.json"))
    with usage.model_slot():
        with pytest.raises(LimitReached, match="busy"):
            with usage.model_slot():
                pass
    assert usage.ledger.used("llm") == 0


def test_estimated_model_tokens_have_user_and_shared_project_budgets(tmp_path):
    usage = Usage(Limits(llm_per_hour=0, llm_token_estimate_per_day=100,
                         llm_token_estimate_per_day_total=500, llm_token_estimate_per_project_day=80),
                  Ledger(tmp_path / "u.json"))
    assert usage.llm("u:anna", False, estimated_tokens=60, project_id="p1") is None
    assert usage.llm("u:ben", False, estimated_tokens=30, project_id="p1").key == "limit.project_tokens"
    assert usage.ledger.used("llm_tokens", "u:ben") == 0
    assert usage.llm("u:anna", False, estimated_tokens=50, project_id="p2").key == "limit.model_tokens"
    assert usage.llm("u:ben", False, estimated_tokens=30, project_id="p2") is None


def test_counts_survive_a_restart_and_start_again_next_day(tmp_path):
    day = ["2026-12-01"]
    path = tmp_path / "usage.json"
    Ledger(path, today=lambda: day[0]).take("llm", "u:1", per_user=1)
    assert Ledger(path, today=lambda: day[0]).take("llm", "u:1", per_user=1) == "user"
    day[0] = "2026-12-02"
    assert Ledger(path, today=lambda: day[0]).take("llm", "u:1", per_user=1) is None
    path.write_text("broken")
    assert Ledger(path).used("llm") == 0


def test_storage_text_and_source_limits(tmp_path):
    anna = user(app_with(tmp_path, storage_mb=1, text_mb=1, sources=2))
    big_text = anna.post("/ingest", data={"source_id": "t"}, files={"file": ("a.txt", b"x" * (2 * MB), "text/plain")})
    assert big_text.status_code == 413  # would not fit (pasted fields are capped at 1 MB by the form parser already)
    big_pdf = anna.post("/ingest", data={"source_id": "p"}, files={"file": ("a.pdf", b"%PDF" + b"0" * (2 * MB), "application/pdf")})
    assert big_pdf.status_code == 413
    assert add(anna).status_code == 303 and add(anna, "second", "t").status_code == 303
    r = add(anna, "third", "u")
    assert r.status_code == 413 and "2 sources" in r.json()["detail"]


def test_a_full_store_takes_nothing_new_but_can_be_emptied(tmp_path):
    app = app_with(tmp_path, text_mb=1)
    anna = user(app)
    item = add(anna).headers["location"].rsplit("/", 1)[1]
    store = next((tmp_path / "accounts" / "users").iterdir()) / "store"
    DHRARepo(store).events.append("tool.invoked", tool="t", purpose="x" * MB, parameters={})
    note = anna.post("/annotate", data={"target_type": "item", "target_id": item, "text": "n", "actor": "a"})
    assert note.status_code == 413
    assert anna.post("/lang/de").status_code != 413
    assert anna.post(f"/account/sources/{item}/delete", data={"confirm": "yes"}).status_code == 303


def test_a_nearly_full_disk_stops_uploads(tmp_path):
    anna = user(app_with(tmp_path, free_disk_mb=10**9))
    assert add(anna).status_code == 413


def test_interpreter_and_check_requests_are_counted(tmp_path, monkeypatch):
    monkeypatch.setattr("dhra.interpreter.speech.synthesize", lambda text, lang="": b"mp3")
    monkeypatch.setattr("dhra.event_watch.check_events", lambda repo: ([], []))
    anna = user(app_with(tmp_path, speech_per_day=2, checks_per_day=1))
    codes = [anna.post("/interpreter/tts", data={"text": "hi", "language": "en"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    speak = anna.post("/interpreter/rooms/abc/speak", data={"language": "en"}, files={"audio": ("a.webm", b"x", "audio/webm")})
    assert speak.status_code == 429
    assert [anna.post("/events/check").status_code for _ in range(2)] == [303, 429]


def signup(app, name, password="password-123"):
    return TestClient(app, base_url=SITE, follow_redirects=False).post(
        "/signup", data={"username": name, "password": password, "password_confirm": password})


def test_only_accounts_that_were_created_count(tmp_path):
    app = app_with(tmp_path, new_accounts_per_day=2)
    user(app)
    assert signup(app, "anna").status_code == 200  # name taken
    assert signup(app, "ben", "short").status_code == 200
    assert signup(app, "ben").status_code == 303
    assert signup(app, "carl").status_code == 429


def mail_app(tmp_path, **limits):
    mailer = Mailer()
    app = build_app(DHRARepo(tmp_path / "m"), accounts_dir=tmp_path / "m-acc", session_secret="s" * 32, public_url=SITE,
                    mailer=mailer, sign_in_providers={}, limits=Limits(free_disk_mb=0, **limits))
    return app, mailer, TestClient(app, base_url=SITE, follow_redirects=False)


def confirm(client, mailer, password="password-123"):
    token = parse_qs(urlsplit(re.search(r"https://\S+", mailer.sent[-1][1]).group(0)).query)["token"][0]
    return client.post("/signup/confirm", data={"token": token, "password": password, "password_confirm": password})


def test_strangers_cannot_use_up_the_mails_existing_accounts_need(tmp_path):
    _, mailer, c = mail_app(tmp_path, signup_mails_per_day=2)
    c.post("/signup/email", data={"email": "owner@example.org"})
    assert confirm(c, mailer).status_code == 303
    assert c.post("/signup/email", data={"email": "stranger@example.org"}).status_code == 200
    # the sign-up budget is gone: same refusal whether or not the address has an account
    refused = [c.post("/signup/email", data={"email": e}) for e in ("new@example.org", "owner@example.org")]
    assert [r.status_code for r in refused] == [429, 429] and len(mailer.sent) == 2
    assert c.post("/password/forgot", data={"email": "owner@example.org"}).status_code == 200
    assert len(mailer.sent) == 3 and "/password/reset?" in mailer.sent[-1][1]


def test_sign_up_mails_are_capped_per_network_address(tmp_path):
    _, mailer, c = mail_app(tmp_path, signup_mails_per_ip_per_day=1)
    codes = [c.post("/signup/email", data={"email": f"{n}@example.org"}).status_code for n in "ab"]
    assert codes == [200, 429] and len(mailer.sent) == 1


def test_a_refused_or_failed_email_confirmation_does_not_count(tmp_path):
    _, mailer, c = mail_app(tmp_path, new_accounts_per_day=1)
    c.post("/signup/email", data={"email": "a@example.org"})
    assert confirm(c, mailer, "short").status_code == 200
    assert confirm(c, mailer).status_code == 303


def test_a_creation_that_raises_is_given_back(tmp_path):
    usage = Usage(Limits(new_accounts_per_day=1), Ledger(tmp_path / "u.json"))
    with pytest.raises(RuntimeError):
        with usage.new_account() as allowed:
            assert allowed
            raise RuntimeError("disk")
    assert usage.ledger.used("accounts") == 0


def test_exempt_addresses_keep_the_installation_totals_only(tmp_path):
    usage = Usage(Limits(llm_per_day=1, llm_per_hour=1, llm_per_day_total=3, free_disk_mb=0), Ledger(tmp_path / "u.json"))
    assert [usage.llm("u:1", True) for _ in range(3)] == [None] * 3
    assert usage.llm("u:1", True).key == "limit.total"


def test_deleting_an_account_removes_its_counts(tmp_path):
    app = app_with(tmp_path)
    anna = user(app)
    add(anna), ask(anna)
    data = tmp_path / "accounts" / "usage.json"
    assert any(k.startswith("u:") for k in json.loads(data.read_text())["counts"]["llm"])
    assert anna.post("/account/delete", data={"confirm_name": "anna", "password": "password-123"}).status_code == 200
    counts = json.loads(data.read_text())["counts"]["llm"]
    assert list(counts) == ["*"] and counts["*"] == 1


def test_settings_come_from_the_environment_and_typos_are_loud():
    limits = Limits.from_env({"DHRA_LIMIT_LLM_PER_DAY": "7", "DHRA_LIMIT_STORAGE_MB": "0", "DHRA_LIMIT_EXEMPT_EMAILS": " A@Unibe.ch ,"})
    assert (limits.llm_per_day, limits.storage_mb, limits.exempt_emails) == (7, 0, frozenset({"a@unibe.ch"}))
    for bad in ("-1", "many", "1.5"):
        with pytest.raises(ValueError):
            Limits.from_env({"DHRA_LIMIT_LLM_PER_DAY": bad})


def test_an_account_without_an_address_can_be_exempted_by_id():
    limits = Limits.from_env({"DHRA_LIMIT_EXEMPT_USERS": " 01ABC ,"})
    assert limits.exempts("01ABC", None)
    assert not limits.exempts("01XYZ", None)
    assert not Limits.from_env({}).exempts("01ABC", None)


def test_without_accounts_there_are_no_limits(tmp_path, fake_model, monkeypatch):
    monkeypatch.setenv("DHRA_LIMIT_LLM_PER_DAY", "1")
    c = TestClient(build_app(DHRARepo(tmp_path / "s")), follow_redirects=False)
    add(c)
    assert [ask(c).status_code for _ in range(2)] == [303, 303]


def test_rejected_interpreter_requests_do_not_count(tmp_path, monkeypatch):
    monkeypatch.setattr("dhra.interpreter.speech.synthesize", lambda text, lang="": b"mp3")
    anna = user(app_with(tmp_path, speech_per_day=1, speech_per_day_total=1))
    for _ in range(5):  # a room that does not exist
        r = anna.post("/interpreter/rooms/deadbeef/speak", data={"language": "en"}, files={"audio": ("a.webm", b"x", "audio/webm")})
        assert r.status_code == 404
    assert anna.post("/interpreter/tts", data={"text": "hi", "language": "en"}).status_code == 200
    assert anna.post("/interpreter/tts", data={"text": "hi", "language": "en"}).status_code == 429


def test_visitors_who_are_not_signed_in_cannot_use_up_the_users_budget(tmp_path, monkeypatch):
    monkeypatch.setattr("dhra.interpreter.speech.synthesize", lambda text, lang="": b"mp3")
    app = app_with(tmp_path, speech_per_day=100, speech_per_day_total=20)
    visitor = TestClient(app, base_url=SITE, follow_redirects=False)
    codes = [visitor.post("/interpreter/tts", data={"text": "hi", "language": "en"}).status_code for _ in range(4)]
    assert codes == [200, 200, 429, 429]  # a tenth of the total
    assert user(app).post("/interpreter/tts", data={"text": "hi", "language": "en"}).status_code == 200


def test_simultaneous_uploads_cannot_pass_the_source_limit_together(tmp_path, monkeypatch):
    app = app_with(tmp_path, sources=1)
    anna = user(app)
    real = DHRARepo.ingest_text

    def slow(self, *args, **kwargs):
        time.sleep(0.3)  # long enough for the others to ask for room, if nothing held them back
        return real(self, *args, **kwargs)

    monkeypatch.setattr(DHRARepo, "ingest_text", slow)
    codes: list[int] = []
    threads = [threading.Thread(target=lambda i=i: codes.append(add(anna, f"text {i}", f"s{i}").status_code)) for i in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [303, 413, 413, 413, 413]


# --- tiers, soft limits, slowing, waiting for a slot, the panel --------------------------------------------------------------


def test_product_defaults_are_flexible_and_the_library_defaults_stay_strict(monkeypatch):
    for var in [v for v in __import__("os").environ if v.startswith("DHRA_LIMIT_")]:
        monkeypatch.delenv(var)
    deployed = Limits.from_env()
    assert (deployed.academic_percent, deployed.student_percent, deployed.hard_percent) == (300, 100, 300)
    assert deployed.queue_wait_seconds == 20 and deployed.slowdown_seconds == 0
    assert Limits().hard_percent == 100 and Limits().queue_wait_seconds == 0  # code that builds Limits by hand is unchanged
    monkeypatch.setenv("DHRA_LIMIT_SLOWDOWN_SECONDS", "8")
    monkeypatch.setenv("DHRA_LIMIT_HARD_PERCENT", "200")
    assert (Limits.from_env().slowdown_seconds, Limits.from_env().hard_percent) == (8, 200)


def test_the_academic_tier_gets_a_larger_share_and_the_student_tier_can_pass_its_soft_limit_up_to_the_hard_one(tmp_path):
    usage = Usage(Limits(llm_per_day=2, llm_per_hour=0, hard_percent=200, academic_percent=300, free_disk_mb=0), Ledger(tmp_path / "u.json"))
    usage.tier_of = lambda who: "academic" if who == "u:prof" else "student"
    student = [usage.llm("u:stu", False, characters=10) for _ in range(5)]
    assert [r is None for r in student] == [True, True, True, True, False]  # soft 2, hard 4: refused only at the hard one
    prof = [usage.llm("u:prof", False, characters=10) for _ in range(13)]
    assert [r is None for r in prof].count(True) == 12  # soft 6, hard 12
    assert usage.llm("u:free", True, characters=10) is None  # exempt: no per-person limit


def test_past_the_soft_limit_a_request_is_slowed_only_when_the_operator_set_a_delay(tmp_path):
    ledger = Ledger(tmp_path / "u.json")
    flexible = Usage(Limits(llm_per_day=2, llm_per_hour=0, hard_percent=300, free_disk_mb=0), ledger)
    for _ in range(3):
        flexible.llm("u:anna", False, characters=10)
    assert flexible.slowdown("u:anna", False) == 0.0  # flexible: nothing yet
    slowing = Usage(Limits(llm_per_day=2, llm_per_hour=0, hard_percent=300, slowdown_seconds=7, free_disk_mb=0), ledger)
    assert slowing.slowdown("u:anna", False) == 7.0 and slowing.slowdown("u:ben", False) == 0.0 and slowing.slowdown("u:anna", True) == 0.0


def test_the_client_is_slowed_before_it_takes_a_model_slot(tmp_path):
    order = []

    class Probe(LimitedLLMClient):
        def complete(self, messages, **kw):  # the real class, with the network call replaced below
            return super().complete(messages, **kw)

    import contextlib

    @contextlib.contextmanager
    def slot():
        order.append("slot")
        yield

    client = Probe(LLMConfig(base_url="https://m.example/v1", api_key="k", model="m"), lambda c, e: None, slot, lambda: order.append("slowed"))
    LLMClient.complete, original = (lambda self, messages, **kw: "ok"), LLMClient.complete
    try:
        assert client.complete([{"role": "user", "content": "hi"}]) == "ok"
    finally:
        LLMClient.complete = original
    assert order == ["slowed", "slot"]


def test_a_busy_model_makes_a_request_wait_its_turn_instead_of_turning_it_away(tmp_path):
    def run(wait):
        usage = Usage(Limits(llm_concurrent=1, queue_wait_seconds=wait, free_disk_mb=0), Ledger(tmp_path / f"u{wait}.json"))
        gate = threading.Event()
        def hold():
            with usage.model_slot():
                gate.wait(2)

        holder = threading.Thread(target=hold)
        holder.start()
        time.sleep(0.2)
        threading.Timer(0.4, gate.set).start()
        try:
            with usage.model_slot():
                return "served"
        except LimitReached:
            return "turned away"
        finally:
            gate.set()
            holder.join()

    assert run(0) == "turned away" and run(3) == "served"


def test_the_panel_shows_tier_use_and_where_things_stand_on_the_account_and_chat_pages(tmp_path, fake_model):
    app = app_with(tmp_path, llm_per_day=10, llm_per_hour=0, hard_percent=200)
    anna = user(app)
    add(anna)
    for _ in range(9):
        ask(anna)
    page = anna.get("/account").text
    assert "student" in page and "9" in page and "/ 10" in page and "most of today" in page and "00:00 UTC" in page
    assert 'data-state="warn"' in page
    chat = anna.get("/chat").text
    assert "quota-line" in chat and "9 / 10" in chat
    ask(anna), ask(anna)  # past the soft limit: still working
    assert 'data-state="over"' in anna.get("/account").text
    for _ in range(12):
        ask(anna)
    assert 'data-state="refused"' in anna.get("/account").text and "limit is reached" in anna.get("/account").text


def test_the_operator_can_set_a_tier_from_the_command_line(tmp_path, capsys, monkeypatch):
    from dhra.accounts import AccountStore
    from dhra.cli import main

    app = app_with(tmp_path)
    user(app, "prof")
    monkeypatch.setenv("DHRA_ACCOUNTS_DIR", str(tmp_path / "accounts"))
    main(["user-tier", "prof", "academic"])
    store = AccountStore(tmp_path / "accounts")
    assert store.get_by_username("prof").tier == "academic" and "tier academic" in capsys.readouterr().out
    main(["user-tier", "prof", "student"])
    assert AccountStore(tmp_path / "accounts").get_by_username("prof").tier == "student"


def test_waiting_and_slowing_are_bounded_and_a_refused_request_is_not_slowed_first(tmp_path, monkeypatch):
    slept = []
    monkeypatch.setattr("dhra.web.limits.time.sleep", lambda s: slept.append(s))
    ledger = Ledger(tmp_path / "u.json")
    usage = Usage(Limits(llm_per_day=1, llm_per_hour=0, hard_percent=300, slowdown_seconds=5, queue_max_waiting=1, free_disk_mb=0), ledger)
    usage.llm("u:a", False, characters=10)
    usage.llm("u:a", False, characters=10)  # past the soft limit of 1
    usage.pause("u:a", False)
    assert slept == [5.0]
    usage.llm("u:a", False, characters=10)  # 3 of 3: the hard limit is reached now
    usage.pause("u:a", False)
    assert slept == [5.0]  # a request that is refused anyway does not wait first
    assert usage._sleepers.acquire(blocking=False)  # the one place for a slowed request is taken
    fresh = Usage(Limits(llm_per_day=1, llm_per_hour=0, hard_percent=300, slowdown_seconds=5, queue_max_waiting=1, free_disk_mb=0),
                  Ledger(tmp_path / "v.json"))
    for _ in range(2):
        fresh.llm("u:b", False, characters=10)
    assert fresh._sleepers.acquire(blocking=False)
    with pytest.raises(LimitReached):
        fresh.pause("u:b", False)  # no place left: turned away as busy, no extra worker is held


def test_only_a_bounded_number_of_requests_wait_for_a_busy_model(tmp_path):
    usage = Usage(Limits(llm_concurrent=1, queue_wait_seconds=2, queue_max_waiting=1, free_disk_mb=0), Ledger(tmp_path / "u.json"))
    gate, results = threading.Event(), []

    def hold():
        with usage.model_slot():
            gate.wait(3)

    def wait_in_line():
        try:
            with usage.model_slot():
                results.append("served")
        except LimitReached:
            results.append("busy")

    holder = threading.Thread(target=hold)
    holder.start()
    time.sleep(0.2)
    first = threading.Thread(target=wait_in_line)
    first.start()
    time.sleep(0.2)
    wait_in_line()  # the line already has its one waiter: this one is turned away at once
    assert results == ["busy"]
    gate.set()
    holder.join()
    first.join()
    assert results == ["busy", "served"]


def test_the_operator_sees_demand_tiers_and_who_needs_attention_first(tmp_path, monkeypatch, fake_model):
    app = app_with(tmp_path, llm_per_day=3, llm_per_hour=0, llm_per_day_total=10, hard_percent=300, slowdown_seconds=4)
    anna, ben = user(app), user(app, "ben")
    add(anna), add(ben)
    for _ in range(4):
        ask(anna)  # past the soft limit of 3: slowed
    ask(ben)
    ids = {p.name: p for p in (tmp_path / "accounts" / "users").iterdir()}
    assert len(ids) == 2
    assert anna.get("/admin").status_code == 404  # not an operator
    monkeypatch.setenv("DHRA_ADMINS", ",".join(ids))
    page = anna.get("/admin").text
    assert "Demand today" in page and "5" in page and "slowing" in page and "4 s" in page
    assert page.index("<td>anna") < page.index("<td>ben")  # the one past the soft limit comes first
    assert 'data-state="slowed"' in page and "nearly used up" not in page
    for _ in range(4):
        ask(ben)
    assert "nearly used up" in anna.get("/admin").text  # 80% of the installation-wide limit
