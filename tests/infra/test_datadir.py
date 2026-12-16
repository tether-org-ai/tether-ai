import stat
from pathlib import Path

import pytest

from tether.infra.datadir import DataDir, write_private

posix_only = pytest.mark.skipif(not hasattr(stat, "S_IMODE"), reason="POSIX permissions")


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@posix_only
def test_ensure_creates_a_private_tree(tmp_path: Path) -> None:
    data = DataDir(tmp_path / "home").ensure()
    for folder in (data.root, data.snapshots, data.plans, data.inbox, data.run, data.logs):
        assert folder.is_dir()
        assert mode(folder) == 0o700
    assert data.problems() == []


@posix_only
def test_ensure_tightens_an_existing_open_folder(tmp_path: Path) -> None:
    root = tmp_path / "home"
    root.mkdir(mode=0o755)
    root.chmod(0o755)
    assert DataDir(root).problems()
    DataDir(root).ensure()
    assert mode(root) == 0o700


@posix_only
def test_private_files_and_problem_report(tmp_path: Path) -> None:
    data = DataDir(tmp_path / "home").ensure()
    write_private(data.config_file, b"[server]\n")
    assert mode(data.config_file) == 0o600
    assert data.config_file.read_bytes() == b"[server]\n"
    data.config_file.chmod(0o644)
    assert any("config.toml" in p for p in data.problems())


def test_paths_follow_the_layout(tmp_path: Path) -> None:
    data = DataDir(tmp_path)
    assert data.history_db == tmp_path / "history.db"
    assert data.index_db == tmp_path / "index.db"
    assert data.problems() == [] or data.root.exists()


def refuse_chmod_of(monkeypatch: pytest.MonkeyPatch, refused: Path) -> None:
    """Make chmod fail on one folder as it does on a folder owned by another user (a mount point, a container's
    /data)."""
    real = Path.chmod

    def chmod(self: Path, mode: int, *, follow_symlinks: bool = True) -> None:
        if self == refused:
            raise PermissionError(1, "Operation not permitted", str(self))
        real(self, mode, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "chmod", chmod)


@posix_only
def test_a_data_folder_owned_by_another_user_is_used_with_its_contents_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "data"
    root.mkdir(mode=0o777)
    refuse_chmod_of(monkeypatch, root)
    data = DataDir(root).ensure()
    for folder in (data.snapshots, data.plans, data.inbox, data.run, data.logs):
        assert mode(folder) == 0o700


@posix_only
def test_a_subfolder_that_cannot_be_made_private_is_still_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "data"
    refuse_chmod_of(monkeypatch, root / "run")
    with pytest.raises(PermissionError):
        DataDir(root).ensure()
