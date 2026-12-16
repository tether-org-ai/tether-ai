"""Opening the browser on this machine when `tether serve` starts (SDD 11.2.1).

Only the server knows which page is worth opening: the setup page while there is no admin, the home page once there is
one. So `tether serve` does not open the browser itself. It asks, through one environment variable, and the server opens
the right page once it has made its choice. Tests, the container and `--no-browser` never ask.

The address handed to the browser never carries a secret. `webbrowser.open` runs the user's browser or `xdg-open` with
the address as a program argument, and any other user of the machine can read a program's arguments (`ps`,
`/proc/<pid>/cmdline`). The one-time setup code exists to keep those users out, so it is printed on the console for its
owner to type, and is not part of what is opened.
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
