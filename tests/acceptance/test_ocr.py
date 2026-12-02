"""Reading page images. No network: model services are replaced by doubles;
tesseract and poppler run for real where installed."""

from __future__ import annotations

import io
import shutil
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from dhra import ocr
from dhra.connections import ConnectionStore
from dhra.ocr import AnthropicEngine, OCRError, OpenAIVisionEngine, PageReading, check_endpoint, load_ocr_profiles, page_numbers
from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.limits import Limits

SITE = "https://testserver"


def png(text="DHRA"):
    image = Image.new("RGB", (300, 80), "white")
    ImageDraw.Draw(image).text((10, 30), text, fill="black")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def scan(pages=3):
    images = [Image.new("RGB", (200, 200), "white") for _ in range(pages)]
    out = io.BytesIO()
    images[0].save(out, "PDF", save_all=True, append_images=images[1:])
    return out.getvalue()


class Fake:
    external = True
    producer = "fake:model"

    def __init__(self, fail_on=None):
        self.calls, self.fail_on = 0, fail_on

    def read_page(self, image, media_type, hint):
        self.calls += 1
        if self.calls == self.fail_on:
            raise OCRError("service unavailable")
        return PageReading(f"reading number {self.calls}", "model-1")


def upload(client, data, name, **form):
    return client.post("/ingest", data={"source_id": "s", **form}, files={"file": (name, data)}, follow_redirects=False)


def wait(client):
    for _ in range(200):
        body = client.get("/jobs").text
        if "location.reload" not in body:
            return body
        time.sleep(0.05)
    raise AssertionError("job did not finish")


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


@pytest.fixture
def client(repo):
    return TestClient(build_app(repo, session_secret="s" * 40), base_url=SITE)


@pytest.fixture
def fake_server_model(monkeypatch):
    engine = Fake()
    monkeypatch.setenv("DHRA_OCR_MODELS", '[{"id":"lab","kind":"openai","base_url":"http://10.0.0.1/v1","model":"m","api_key":"k"}]')
    monkeypatch.setattr(ocr.OCRProfile, "engine", lambda self: engine)
    return engine


def start(client, item_id, **form):
    form.setdefault("engine", "server:lab")
    form.setdefault("consent", "1")
    return client.post(f"/ocr/{item_id}", data=form, follow_redirects=False)


def test_empty_file_is_refused(repo, client):
    assert upload(client, b"", "a.pdf").status_code == 400
    assert not repo.projection().items


def test_image_is_kept_unread_without_tesseract(repo, client, monkeypatch):
    monkeypatch.setattr("dhra.web.app.tesseract_languages", lambda: [])
    r = upload(client, png(), "a.png")
    assert r.status_code == 303 and r.headers["location"].startswith("/ocr/")
    assert next(iter(repo.projection().representations.values())).producer == "not_read"


def test_unreadable_image_is_refused(repo, client):
    assert upload(client, b"not an image", "a.png", read_later="1").status_code == 400
    assert not repo.projection().items


@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="needs poppler")
def test_scanned_pdf_is_read_page_by_page(repo, client, fake_server_model):
    r = upload(client, scan(), "scan.pdf")
    assert r.headers["location"].startswith("/ocr/")
    item_id = r.headers["location"].rsplit("/", 1)[1]
    assert client.get(f"/ocr/{item_id}").status_code == 200
    assert start(client, item_id, pages="1-2").status_code == 303
    wait(client)
    reps = repo.projection().representations.values()
    read = next(r for r in reps if r.producer == "fake:model")
    assert "[page 1]\nreading number 1" in read.text and "[page 2]" in read.text and "[page 3]" not in read.text
    assert read.producer_version == "model-1" and "not verified" in read.quality.notes
    assert sum(e["type"] == "model.invoked" and e["purpose"] == "ocr" for e in repo.events.read_all()) == 2
    assert client.get(f"/item/{item_id}", follow_redirects=False).headers["location"].split("/")[3] == read.rep_id


@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="needs poppler")
def test_a_failing_page_keeps_what_was_read(repo, client, fake_server_model):
    fake_server_model.fail_on = 2
    item_id = upload(client, scan(), "scan.pdf").headers["location"].rsplit("/", 1)[1]
    start(client, item_id)
    body = wait(client)
    assert "service unavailable" in body
    read = next(r for r in repo.projection().representations.values() if r.producer == "fake:model")
    assert "1 of 3" in read.quality.notes


def test_external_service_needs_consent(repo, client, fake_server_model):
    item_id = upload(client, png(), "a.png", read_later="1").headers["location"].rsplit("/", 1)[1]
    assert start(client, item_id, consent="").status_code == 400
    assert fake_server_model.calls == 0


def test_server_model_pages_count_against_the_users_limit(tmp_path, fake_server_model):
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", limits=Limits(llm_per_day=1, free_disk_mb=0))
    c = TestClient(app, base_url=SITE, follow_redirects=False)
    c.post("/signup", data={"username": "anna", "password": "password-123", "password_confirm": "password-123"})
    item_id = upload(c, png(), "a.png", read_later="1").headers["location"].rsplit("/", 1)[1]
    start(c, item_id)
    wait(c)
    start(c, item_id)
    assert "failed" in wait(c)
    assert fake_server_model.calls == 1


def test_guests_of_a_shared_installation_cannot_store_keys(tmp_path):
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", limits=Limits(free_disk_mb=0))
    c = TestClient(app, base_url=SITE)
    r = c.post("/connections", data={"label": "x", "kind": "anthropic", "api_key": "sk-test"})
    assert r.status_code == 403


def test_key_is_stored_encrypted_and_never_shown(repo, client):
    r = client.post("/connections", data={"label": "mine", "kind": "anthropic", "api_key": "sk-ant-SECRET123"})
    assert r.status_code == 200 and "claude-fable-5-2" in r.text and "SECRET123" not in r.text
    path = repo.root / "connections.json"
    assert "SECRET123" not in path.read_text() and path.stat().st_mode & 0o777 == 0o600
    assert "SECRET123" not in repo.events.path.read_text()
    cid = ConnectionStore(repo.root, "s" * 40).list()[0].id
    assert ConnectionStore(repo.root, "s" * 40).engine(cid).producer == "anthropic:claude-fable-5-2"
    with pytest.raises(OCRError):
        ConnectionStore(repo.root, "other").engine(cid)
    client.post(f"/connections/{cid}/remove")
    assert not ConnectionStore(repo.root, "s" * 40).list()


@pytest.mark.parametrize("url", ["http://api.example.com/v1", "https://127.0.0.1/v1", "https://10.1.2.3/v1",
                                 "https://[::1]/v1", "https://u:p@example.com/v1"])
def test_user_endpoints_must_be_public_https(url):
    with pytest.raises(OCRError):
        check_endpoint(url)


def test_name_resolving_inside_is_refused_at_request_time(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.1.5", 443))])
    engine = OpenAIVisionEngine("https://inside.example/v1", "k", "m", public_only=True)
    with pytest.raises(OCRError):
        engine.read_page(b"x", "image/png", "")


def test_openai_compatible_request_carries_the_image():
    seen = {}

    class Session:
        def post(self, url, **kw):
            seen.update(url=url, **kw)
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"choices": [{"message": {"content": "abc"}}]})

    engine = OpenAIVisionEngine("http://lab/v1", "k", "m", public_only=False, session=Session())
    assert engine.read_page(b"x", "image/png", "Kurrent").text == "abc"
    parts = seen["json"]["messages"][0]["content"]
    assert "Kurrent" in parts[0]["text"] and parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


class FakeClaude:
    def __init__(self, stop_reason="end_turn"):
        self.kwargs = None
        message = SimpleNamespace(stop_reason=stop_reason, model="claude-fable-5-2",
                                  content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text="line one")])

        class Stream:
            def __enter__(s):
                return SimpleNamespace(get_final_message=lambda: message)

            def __exit__(s, *a):
                return False

        def stream(**kw):
            self.kwargs = kw
            return Stream()

        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=stream))
        self.messages = SimpleNamespace(stream=stream)


def test_claude_request_shape():
    fake = FakeClaude()
    reading = AnthropicEngine("k", client=fake).read_page(b"x", "image/png", "")
    assert reading.text == "line one" and fake.kwargs["model"] == "claude-fable-5-2"
    assert fake.kwargs["fallbacks"] == "default" and "temperature" not in fake.kwargs and "thinking" not in fake.kwargs
    other = FakeClaude()
    AnthropicEngine("k", "claude-haiku-5-5", client=other).read_page(b"x", "image/png", "")
    assert "fallbacks" not in other.kwargs


def test_claude_refusal_and_missing_key():
    with pytest.raises(OCRError):
        AnthropicEngine("k", client=FakeClaude("refusal")).read_page(b"x", "image/png", "")
    with pytest.raises(OCRError):
        AnthropicEngine("")


def test_page_ranges():
    assert page_numbers("", 3) == [1, 2, 3]
    assert page_numbers("3, 1-2", 5) == [1, 2, 3]
    for bad in ("0", "4", "2-1", "a"):
        with pytest.raises(OCRError):
            page_numbers(bad, 3)


def test_operator_profiles_are_validated():
    assert load_ocr_profiles({}) == []
    with pytest.raises(ValueError):
        load_ocr_profiles({"DHRA_OCR_MODELS": '[{"id":"a","kind":"openai","model":"m","api_key":"k"}]'})
    profile = load_ocr_profiles({"DHRA_OCR_MODELS": '[{"id":"c","kind":"anthropic","api_key":"sk-secret"}]'})[0]
    assert profile.model == "claude-fable-5-2" and "sk-secret" not in repr(profile)


def test_multi_user_server_without_a_secret_keeps_no_keys(tmp_path):
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", limits=Limits(free_disk_mb=0))
    c = TestClient(app, base_url=SITE, follow_redirects=False)
    c.post("/signup", data={"username": "anna", "password": "password-123", "password_confirm": "password-123"})
    r = c.post("/connections", data={"label": "x", "kind": "anthropic", "api_key": "sk-test"})
    assert r.status_code == 403 and not list(tmp_path.rglob("connections*"))


def test_local_key_file_is_kept_outside_the_data(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_KEY_DIR", str(tmp_path / "keys"))
    repo = DHRARepo(tmp_path / "store")
    c = TestClient(build_app(repo), base_url=SITE)
    assert c.post("/connections", data={"label": "x", "kind": "anthropic", "api_key": "sk-test"}).status_code == 200
    assert (tmp_path / "keys" / "connections.key").stat().st_mode & 0o777 == 0o600
    assert not list(repo.root.rglob("*.key"))
    monkeypatch.setenv("DHRA_KEY_DIR", str(repo.root / "k"))
    assert c.get("/connections").status_code == 500


def test_gemini_connection_uses_googles_address(tmp_path):
    store = ConnectionStore(tmp_path, "s" * 40)
    engine = store.engine(store.add(label="g", kind="gemini", api_key="AIzaTest"))
    assert engine.producer == "gemini:gemini-4-neon" and engine._client.config.base_url == ocr.GEMINI_BASE_URL
