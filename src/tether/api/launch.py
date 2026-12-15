"""Opening the browser on this machine when `tether serve` starts (SDD 11.2.1).

Only the server knows the page worth opening: with no admin yet that is the setup link, whose one-time code is made at
start-up and lives nowhere else; with an admin it is the home page. So `tether serve` does not open the browser itself.
It asks, through one environment variable, and the server opens the right page once it has made its choice. Tests, the
container and `--no-browser` never ask.
"""

import os
import threading
import webbrowser

OPEN_BROWSER_ENV = "TETHER_OPEN_BROWSER"
DELAY_S = 1.0  # the socket opens just after start-up finishes; give it a moment so the page loads


def request_browser() -> None:
    """Ask the server this process is about to start to open the browser (called by `tether serve`)."""
    os.environ[OPEN_BROWSER_ENV] = "1"


def open_browser(url: str) -> bool:
    """Open `url` shortly, if `tether serve` asked. The request is used up, so a server that restarts does not open a
    second window. Returns whether a window was scheduled."""
    if os.environ.pop(OPEN_BROWSER_ENV, "") != "1":
        return False
    timer = threading.Timer(DELAY_S, webbrowser.open, args=(url,))
    timer.daemon = True
    timer.start()
    return True
