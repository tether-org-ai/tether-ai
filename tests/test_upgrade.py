"""An upgrade from the last 0.2 release keeps the sign-in, the history and the undo (task 28.6).

The old release is the code at its tag, run as its own server on a data folder and a home. Then this code is run on the
same two: the person is still signed in with the cookie the old server gave, sees the change made before, and undoes it
to the byte. The index is Tether.ai's own copy of what it read, so it is built again and not compared.
"""

import http.cookiejar
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

RELEASE = "v0.2.1"
ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "home" / "claude" / "2.1.339"
SESSION = "d7afa19a-b296-4261-aa15-53e5ff43b65e"
USERNAME, PASSWORD = "admin", "a password made for this test"


@pytest.fixture
def old_code(tmp_path: Path) -> Path:
    """The `src` folder of the last 0.2 release, from this repository's tag."""
    command = ["git", "-C", str(ROOT), "-c", "safe.directory=*", "archive", RELEASE, "src"]
    made = subprocess.run(command, capture_output=True, check=False)  # noqa: S603 - fixed arguments
    if made.returncode != 0:
        assert not os.environ.get("CI"), f"CI must check out the tags: {made.stderr.decode()}"
        pytest.skip(f"the tag {RELEASE} is not in this checkout")
    with tarfile.open(fileobj=io.BytesIO(made.stdout)) as archive:
        archive.extractall(tmp_path / "old", filter="data")
    return tmp_path / "old" / "src"


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class Client:
    """A browser's side of the API: it keeps the sign-in cookie and names its own origin."""

    def __init__(self, cookies: http.cookiejar.CookieJar) -> None:
        self.url = ""
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))

    def call(self, path: str, body: object = None) -> Any:
        data = None if body is None else json.dumps(body).encode()
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        request = urllib.request.Request(f"{self.url}{path}", data=data, headers=headers)  # noqa: S310 - localhost
        with self.opener.open(request, timeout=30) as answer:
            text = answer.read()
        return json.loads(text) if text else None

    def change(self, path: str, body: object) -> str:
        """Start a change and wait for it. Gives the id of the operation."""
        job = self.call(path, body)["job_id"]
        for _ in range(300):
            state = self.call(f"/api/jobs/{job}")
            assert state["status"] != "failed", state
            if state["status"] == "done":
                return str((state.get("result") or {}).get("operation_id", ""))
            time.sleep(0.1)
        raise AssertionError("the change did not finish")

    def session(self, native_id: str) -> str | None:
        """The key of a session, by the name of its transcript, once it is listed."""
        for item in self.call("/api/sessions?archived=true")["items"]:
            detail = self.call(f"/api/sessions/{item['key']}")
            if any(source["path"].endswith(f"{native_id}.jsonl") for source in detail["sources"]):
                return str(item["key"])
        return None


def free_port() -> int:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        return int(taken.getsockname()[1])


@contextmanager
def serving(client: Client, env: dict[str, str], log: Path) -> Iterator[None]:
    port = free_port()
    client.url = f"http://127.0.0.1:{port}"
    command = [sys.executable, "-m", "tether", "serve", "--no-browser", "--port", str(port)]
    with log.open("w") as out:
        server = subprocess.Popen(command, env=env, stdout=out, stderr=out)  # noqa: S603 - fixed arguments
    try:
        for _ in range(300):
            assert server.poll() is None, log.read_text()
            try:
                client.call("/api/health")
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.1)
        yield
    finally:
        server.terminate()
        server.wait(timeout=20)


def listed(client: Client) -> str:
    for _ in range(300):
        if key := client.session(SESSION):
            return key
        time.sleep(0.1)
    raise AssertionError("the session was never listed")


def test_an_upgrade_keeps_the_sign_in_the_history_and_the_undo(old_code: Path, tmp_path: Path) -> None:
    home, data = tmp_path / "home", tmp_path / "data"
    shutil.copytree(FIXTURE, home)
    for path in home.rglob("*"):
        os.utime(path, (1_790_000_000, 1_790_000_000))  # long ago: nothing looks in use
    (tmp_path / "password").write_text(PASSWORD)
    before = tree(home)
    kept = {name: value for name, value in os.environ.items() if not name.startswith(("TETHER_", "XDG_", "COV_"))}
    env = kept | {"HOME": str(home), "TETHER_HOME": str(data), "TETHER_ENABLE_WRITES": "1"}
    admin = {"TETHER_ADMIN_USERNAME": USERNAME, "TETHER_ADMIN_PASSWORD_FILE": str(tmp_path / "password")}
    client = Client(http.cookiejar.CookieJar())

    with serving(client, env | admin | {"PYTHONPATH": str(old_code)}, tmp_path / "old.log"):
        client.call("/api/auth/login", {"username": USERNAME, "password": PASSWORD})
        with pytest.raises(urllib.error.HTTPError, match="404"):
            client.call("/api/sync?kind=skills")  # new in 0.3: this server is the old code
        key = listed(client)
        plan = client.call("/api/plans/delete", {"session": key})
        operation = client.change(f"/api/plans/{plan['id']}/apply", {})
        assert tree(home) != before

    with serving(client, env, tmp_path / "new.log"):
        signed_in = client.call("/api/auth/status")
        history = client.call("/api/operations")["operations"]
        client.change(f"/api/operations/{operation}/undo", {})
        restored = tree(home)
        again = listed(client)

    assert (signed_in["authenticated"], signed_in["username"], signed_in["setup_required"]) == (True, USERNAME, False)
    assert [(done["id"], done["status"]) for done in history] == [(operation, "applied")]
    assert restored == before
    assert again == key
    assert str(old_code) not in (tmp_path / "new.log").read_text()
