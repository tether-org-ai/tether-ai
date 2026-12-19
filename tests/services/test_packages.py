"""Opening a package: the checks that stop a bad file before anything is read from it (SDD 9.5)."""

import hashlib
import io
import json
import stat
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tether.domain.sharing import MANIFEST, SESSION_FILE
from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource
from tether.services.packages import PackageError, open_package
from tether.services.sharing import build_package

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def a_session() -> UIRSession:
    return UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n1"),
        title="Fix it",
        cwd="/work/app",
        created_at=NOW,
        updated_at=NOW,
        messages=[UIRMessage(id="m1", role="user", blocks=[TextBlock(text="hello")])],
    )


def good() -> bytes:
    return build_package(a_session(), shared_by="Dana", now=NOW).content


def write(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "in.tether"
    path.write_bytes(data)
    return path


def rebuilt(entries: list[tuple[str, bytes, int]]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name, (2026, 12, 18, 12, 0, 0))
            info.external_attr = mode << 16
            archive.writestr(info, data)
    return out.getvalue()


def entries_of(data: bytes) -> list[tuple[str, bytes, int]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return [(i.filename, archive.read(i), 0o644) for i in archive.infolist()]


def open_it(tmp_path: Path, data: bytes, max_mb: int = 50) -> None:
    open_package(write(tmp_path, data), tmp_path / "inbox", max_mb=max_mb)


def test_a_good_package_opens_into_the_inbox(tmp_path: Path) -> None:
    opened = open_package(write(tmp_path, good()), tmp_path / "inbox", max_mb=50)

    assert opened.manifest.shared_by == "Dana"
    assert opened.session.messages[0].blocks[0] == TextBlock(text="hello")
    assert (opened.folder / SESSION_FILE).is_file()
    assert (opened.folder / MANIFEST).stat().st_mode & 0o777 == 0o600
    assert opened.folder.parent == tmp_path / "inbox"


@pytest.mark.parametrize(
    "name", ["../evil.json", "/etc/passwd", "media/../../x", "a\\b", "media/notahash.png", "extra.txt", "nested/"]
)
def test_an_entry_with_a_bad_name_is_refused(tmp_path: Path, name: str) -> None:
    entries = [*entries_of(good()), (name, b"x", 0o644)]

    with pytest.raises(PackageError):
        open_it(tmp_path, rebuilt(entries))
    assert not (tmp_path / "inbox").exists()


def test_a_link_is_refused(tmp_path: Path) -> None:
    link = f"media/{'a' * 64}.png"
    entries = [*entries_of(good()), (link, b"/etc/passwd", stat.S_IFLNK | 0o777)]

    with pytest.raises(PackageError, match="link"):
        open_it(tmp_path, rebuilt(entries))


def test_a_file_changed_after_the_manifest_was_written_is_refused(tmp_path: Path) -> None:
    entries = [(n, b"{}" if n == SESSION_FILE else d, m) for n, d, m in entries_of(good())]

    with pytest.raises(PackageError, match="changed"):
        open_it(tmp_path, rebuilt(entries))


def test_a_file_the_manifest_does_not_list_is_refused(tmp_path: Path) -> None:
    extra = f"media/{hashlib.sha256(b'x').hexdigest()}.png"

    with pytest.raises(PackageError, match="not the ones"):
        open_it(tmp_path, rebuilt([*entries_of(good()), (extra, b"x", 0o644)]))


def test_the_manifest_must_come_first(tmp_path: Path) -> None:
    entries = list(reversed(entries_of(good())))

    with pytest.raises(PackageError, match="first"):
        open_it(tmp_path, rebuilt(entries))


def test_a_duplicate_entry_is_refused(tmp_path: Path) -> None:
    entries = entries_of(good())

    with pytest.warns(UserWarning, match="Duplicate"), pytest.raises(PackageError, match="twice"):
        open_it(tmp_path, rebuilt([*entries, entries[1]]))


def test_something_that_is_not_a_zip_or_not_a_manifest_is_refused(tmp_path: Path) -> None:
    with pytest.raises(PackageError, match="not a zip"):
        open_it(tmp_path, b"hello")
    only = rebuilt([(MANIFEST, json.dumps({"format": 2}).encode(), 0o644)])
    with pytest.raises(PackageError, match="manifest"):
        open_it(tmp_path, only)


def test_a_file_over_the_limit_is_refused_before_it_is_read(tmp_path: Path) -> None:
    with pytest.raises(PackageError, match="larger"):
        open_it(tmp_path, good() + b"0" * 2 * 1024 * 1024, max_mb=1)


def test_a_package_that_expands_like_a_bomb_is_refused(tmp_path: Path) -> None:
    entries = entries_of(good())
    big = b"0" * (30 * 1024 * 1024)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data, _ in entries:
            archive.writestr(name, big if name == SESSION_FILE else data)

    with pytest.raises(PackageError, match=r"expands|larger"):
        open_it(tmp_path, out.getvalue(), max_mb=50)
