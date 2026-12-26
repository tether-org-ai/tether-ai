"""Two copies on different kernels must not share a data folder: SQLite's locks do not reach across (SDD 14.1)."""

import threading
from pathlib import Path

import pytest

from tether.infra import presence
from tether.infra.presence import DataFolderInUse, Presence, check


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(presence, "WATCH_S", 0.3)
    monkeypatch.setattr(presence, "LOOK_S", 0.02)
    return tmp_path


def beating(server: Presence) -> threading.Event:
    stop = threading.Event()

    def beat() -> None:
        while not stop.wait(0.05):
            server.beat()

    threading.Thread(target=beat, daemon=True).start()
    return stop


def test_an_empty_folder_is_free(run: Path) -> None:
    check(run, kernel="here")
    check(run / "not-made-yet", kernel="here")


def test_a_running_copy_on_another_kernel_is_refused_and_named(run: Path) -> None:
    mac = Presence(run, kernel="mac", where="macOS")
    mac.beat()
    stop = beating(mac)
    try:
        with pytest.raises(DataFolderInUse, match=r"Another copy of Tether.ai \(macOS\)") as refused:
            check(run, kernel="docker")
    finally:
        stop.set()
    assert "TETHER_HOME" in str(refused.value)


def test_a_copy_on_the_same_kernel_is_allowed_at_once(run: Path) -> None:
    Presence(run, kernel="here", where="Linux").beat()
    check(run, kernel="here")


def test_what_a_crashed_copy_left_is_cleared_away(run: Path) -> None:
    Presence(run, kernel="mac", where="macOS").beat()
    check(run, kernel="docker")
    assert list(run.iterdir()) == []


def test_a_copy_that_stops_leaves_nothing(run: Path) -> None:
    server = Presence(run, kernel="mac", where="macOS")
    server.beat()
    server.leave()
    server.leave()
    assert list(run.iterdir()) == []


def test_a_file_that_makes_no_sense_does_not_stop_a_start(run: Path) -> None:
    (run / "server-odd.json").write_text("not json")
    check(run, kernel="here")


def test_this_kernel_has_a_name_that_stays_the_same() -> None:
    assert presence.kernel_id() == presence.kernel_id() != ""
