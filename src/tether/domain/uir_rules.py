"""Rules over a UIR session (SDD 6.2): the active path and tool-call pairing."""

from dataclasses import dataclass

from tether.domain.uir import ToolCallBlock, ToolResultBlock, UIRMessage, UIRSession


def active_path(session: UIRSession) -> list[UIRMessage]:
    """The chain from the root to the newest leaf: what the viewer shows and what a transfer sends.

    The newest leaf is the leaf with the latest timestamp; messages without a
    timestamp count in list order. Branches off this chain stay in the session
    as forks. A missing parent ends the chain; a parent loop is cut.
    """
    if not session.messages:
        return []
    by_id = {m.id: m for m in session.messages}
    parents = {m.parent_id for m in session.messages if m.parent_id}
    leaves = [m for m in session.messages if m.id not in parents]
    order = {m.id: i for i, m in enumerate(session.messages)}
    leaf = max(
        leaves or session.messages,
        key=lambda m: (m.timestamp.timestamp() if m.timestamp else float("-inf"), order[m.id]),
    )
    chain: list[UIRMessage] = []
    seen: set[str] = set()
    current: UIRMessage | None = leaf
    while current is not None and current.id not in seen:
        chain.append(current)
        seen.add(current.id)
        current = by_id.get(current.parent_id) if current.parent_id else None
    chain.reverse()
    return chain


@dataclass(frozen=True)
class Problem:
    message_id: str
    detail: str


class UIRValidationError(ValueError):
    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems
        super().__init__("; ".join(f"{p.message_id}: {p.detail}" for p in problems))


def problems(session: UIRSession) -> list[Problem]:
    """Every rule the active path breaks: duplicate ids, tool calls without exactly one later result,
    results without an earlier call."""
    found: list[Problem] = []
    seen_ids: set[str] = set()
    for message in session.messages:
        if message.id in seen_ids:
            found.append(Problem(message.id, "duplicate message id"))
        seen_ids.add(message.id)

    open_calls: dict[str, str] = {}  # call_id -> message id of the call
    answered: set[str] = set()
    for message in active_path(session):
        for block in message.blocks:
            if isinstance(block, ToolCallBlock):
                if block.call_id in open_calls or block.call_id in answered:
                    found.append(Problem(message.id, f"tool call {block.call_id} appears twice"))
                open_calls[block.call_id] = message.id
            elif isinstance(block, ToolResultBlock):
                if block.call_id in answered:
                    found.append(Problem(message.id, f"tool call {block.call_id} has more than one result"))
                elif block.call_id not in open_calls:
                    found.append(Problem(message.id, f"tool result {block.call_id} has no earlier call"))
                else:
                    del open_calls[block.call_id]
                    answered.add(block.call_id)
    found.extend(Problem(mid, f"tool call {cid} has no result") for cid, mid in open_calls.items())
    return found


def validate(session: UIRSession) -> None:
    """Raise UIRValidationError when the session breaks a rule. Runs after pruning and before every write."""
    found = problems(session)
    if found:
        raise UIRValidationError(found)
