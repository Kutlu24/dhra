"""F: local text package. FORMAT NOT VERIFIED against Voyant's documentation (no network)."""

import csv
import socket

import pytest

from dhra.erasure import erase_item
from dhra.export import export_corpus
from dhra.repo import DHRARepo
from dhra.voyant_export import NOT_RECORDED, export_texts

TR = "Tokat'ta çarşı yandı; şehzade geldi."
DE = "Im Frühling wurde die Brücke in Tokat größer gebaut."
FR = "Le pont de Tokat fut réparé à l'été, où l'on s'étonna."


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path / "s")
    r.items = [r.ingest_text(t, source_id="s")[0] for t in (TR, DE, FR)]
    return r


def files(out):
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def test_two_documents_give_two_text_files_and_one_csv_with_id_and_location(repo, tmp_path):
    report = export_texts(repo, tmp_path / "pkg")
    assert report == {"documents": 3, "withheld_restricted": 0, "format_verified": False}
    got = files(tmp_path / "pkg")
    assert sum(1 for n in got if n.startswith("texts/")) == 3
    rows = list(csv.DictReader((tmp_path / "pkg" / "metadata.csv").open(encoding="utf-8")))
    assert [r["item_id"] for r in rows] == sorted(repo.items) and all(r["rep_id"] and r["source_location"] for r in rows)
    assert rows[0]["ocr_confidence"] == NOT_RECORDED and rows[0]["creator"] == NOT_RECORDED


def test_the_same_store_gives_byte_identical_packages(repo, tmp_path):
    export_texts(repo, tmp_path / "a")
    export_texts(repo, tmp_path / "b")
    assert files(tmp_path / "a") == files(tmp_path / "b")


def test_turkish_german_and_french_characters_survive(repo, tmp_path):
    export_texts(repo, tmp_path / "pkg")
    text = "".join((tmp_path / "pkg" / "texts" / f"{i}.txt").read_text(encoding="utf-8") for i in repo.items)
    for expected in ("çarşı", "şehzade", "Frühling", "größer", "réparé", "l'été"):
        assert expected in text


def test_a_restricted_source_stays_out_and_is_counted(repo, tmp_path):
    repo.events.append("classification.set", target_id=repo.items[1], label="restricted", actor="ada")
    report = export_texts(repo, tmp_path / "pkg")
    assert report["documents"] == 2 and report["withheld_restricted"] == 1
    assert repo.items[1] not in "".join(files(tmp_path / "pkg"))


def test_excluded_sources_translations_and_model_output_are_not_in_the_package(repo, tmp_path):
    from dhra.models import ExclusionReason
    from dhra.drafting import create_draft
    repo.exclude_item(item_id=repo.items[0], reason=ExclusionReason.RESEARCHER_EXCLUDED, actor="ada")
    repo.create_representation(item_id=repo.items[1], kind="translation", producer="model", producer_version="1", text="ZEBRATRANSLATION")
    create_draft(repo, kind="research_questions", text="ZEBRADRAFT", actor="model")
    export_texts(repo, tmp_path / "pkg")
    blob = b"".join(files(tmp_path / "pkg").values()).decode("utf-8", errors="ignore")
    assert "ZEBRATRANSLATION" not in blob and "ZEBRADRAFT" not in blob and repo.items[0] not in blob


def test_an_erased_source_is_in_no_file_even_in_a_package_made_before(repo, tmp_path):
    export_texts(repo, tmp_path / "pkg")
    erase_item(repo, item_id=repo.items[0], actor="ada")
    got = files(tmp_path / "pkg")
    assert repo.items[0] not in "".join(got) and "çarşı".encode() not in b"".join(got.values())
    export_texts(repo, tmp_path / "pkg")
    assert sum(1 for n in files(tmp_path / "pkg") if n.startswith("texts/")) == 2


def test_nothing_is_sent_anywhere_and_the_existing_export_is_unchanged(repo, tmp_path, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    export_texts(repo, tmp_path / "pkg")
    out = export_corpus(repo.root, tmp_path / "full")
    assert (out / "manifest.json").exists()
