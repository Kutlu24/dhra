"""`dhra ingest-dir`: a local folder read once, then only what is new or changed."""

from __future__ import annotations

import os

from dhra.cli import main
from dhra.repo import DHRARepo


def run(store, *args):
    return main(["--store", str(store), *args])


def sources(store):
    return sorted(i.acquisition.source_id for i in DHRARepo(store).projection().items.values())


def test_a_folder_is_added_once_and_a_second_run_adds_only_what_changed(tmp_path, capsys):
    folder, store = tmp_path / "notes", tmp_path / "store"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("The bridge at Tokat was repaired in 1849.")
    (folder / "sub" / "b.md").write_text("Notes on the harbour of Smyrna.")
    (folder / ".hidden.txt").write_text("secret")
    (folder / "photo.bmp").write_bytes(b"x")
    os.symlink(folder / "a.txt", folder / "link.txt")
    run(store, "ingest-dir", str(folder))
    assert sources(store) == ["folder:notes/a.txt", "folder:notes/sub/b.md"]  # no hidden file, no link, no unknown type
    assert "photo.bmp" in capsys.readouterr().out
    run(store, "ingest-dir", str(folder))
    assert len(sources(store)) == 2  # nothing twice
    (folder / "a.txt").write_text("The bridge at Tokat was repaired in 1850.")
    run(store, "ingest-dir", str(folder))
    assert len(sources(store)) == 3 and "1 changed" in capsys.readouterr().out  # the old reading stays, the new one is added


def test_a_dry_run_changes_nothing(tmp_path, capsys):
    folder, store = tmp_path / "notes", tmp_path / "store"
    folder.mkdir()
    (folder / "a.txt").write_text("Some text about Tokat.")
    run(store, "ingest-dir", str(folder), "--dry-run")
    assert sources(store) == [] and "would add" in capsys.readouterr().out
