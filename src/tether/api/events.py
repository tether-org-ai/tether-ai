"""Server-Sent Events (SDD 11.3, 13.5): the web app learns that something changed without polling.

One stream per open page. It carries `index.changed`, `job.progress`, `job.done`, `warning`, `watcher.degraded` and
`watcher.recovered`. The stream belongs to a sign-in: it ends when that session expires or is ended, and checking for
that does not count as activity, so an open page cannot keep a session alive. A slow reader loses events rather than
slowing the server (the event bus drops them), and the page refetches after a `dropped` notice.
"""

import json
from collections.abc import AsyncIterator, Awaitable, Callable

import anyio.to_thread
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from tether.api.deps import AuthDep, ServicesDep, SignedIn
from tether.services.events import Event, EventBus

router = APIRouter(tags=["events"])
POLL_S = 1.0
"""How long the stream waits for an event before checking that the reader and the sign-in are still there."""
KEEPALIVE_S = 15.0
RETRY_MS = 3000


def frame(event: Event) -> str:
    """One event in the SSE wire format. The data is one line of JSON, so no event can break the framing."""
    return f"event: {event.type}\ndata: {json.dumps(event.data, separators=(',', ':'), default=str)}\n\n"


async def event_stream(
    bus: EventBus,
    *,
    alive: Callable[[], bool],
    disconnected: Callable[[], Awaitable[bool]],
    poll: float = POLL_S,
    keepalive: float = KEEPALIVE_S,
) -> AsyncIterator[str]:
    """Frames for one reader, until the reader leaves or `alive()` turns false. The subscription is always closed."""
    waited = 0.0
    with bus.subscribe() as subscription:
        yield f"retry: {RETRY_MS}\n\n"
        yield frame(Event("ready"))
        while True:
            event = await anyio.to_thread.run_sync(subscription.get, poll)
            if await disconnected() or not await anyio.to_thread.run_sync(alive):
                return
            if event is not None:
                waited = 0.0
                if subscription.dropped:
                    subscription.dropped = 0
                    yield frame(Event("dropped"))
                yield frame(event)
                continue
            waited += poll
            if waited >= keepalive:
                waited = 0.0
                yield ": keepalive\n\n"


@router.get("/events", response_class=StreamingResponse)
async def events(request: Request, services: ServicesDep, auth: AuthDep, session: SignedIn) -> StreamingResponse:
    """The live event stream (`text/event-stream`)."""
    stream = event_stream(
        services.bus,
        alive=lambda: auth.session_alive(session.id),
        disconnected=request.is_disconnected,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
