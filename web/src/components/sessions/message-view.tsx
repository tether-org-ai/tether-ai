import { ChevronRight, GitBranch, Link2, Pencil } from "lucide-react";
import { useState, type ReactNode } from "react";

import { cn } from "../../lib/cn";
import { formatClock, formatCount, formatMoment } from "../../lib/format";
import { outputText, roleLabel, splitAdded, summariseToolInput, type Block, type Message } from "../../lib/messages";
import { Markdown } from "./markdown";

/**
 * A grey row that opens to its content, as the design draws a tool call or a thinking line. The content is only made
 * once opened, so long outputs cost nothing.
 */
function Collapsible({
  summary,
  tone = "normal",
  children,
}: {
  summary: ReactNode;
  tone?: "normal" | "error";
  children: () => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <details
      className={cn("rounded-button bg-page text-[13px]", tone === "error" && "border border-danger")}
      onToggle={(event) => {
        setOpen(event.currentTarget.open);
      }}
    >
      <summary className="flex cursor-pointer flex-wrap items-center gap-[10px] px-3 py-2 select-none">
        <ChevronRight
          aria-hidden="true"
          className={cn("size-3.5 shrink-0 transition-transform", open && "rotate-90")}
        />
        {summary}
      </summary>
      {open && <div className="border-t border-line px-3 py-2">{children()}</div>}
    </details>
  );
}

function Pre({ children }: { children: string }) {
  return <pre className="max-h-96 overflow-auto font-mono text-label break-words whitespace-pre-wrap">{children}</pre>;
}

export function BlockView({ block }: { block: Block }) {
  switch (block.type) {
    case "text":
      return <Markdown>{block.text}</Markdown>;
    case "thinking":
      return (
        <Collapsible
          summary={<span className="text-quiet">Thinking. Read-only, and it can&apos;t move to other agents.</span>}
        >
          {() => <Markdown>{block.text}</Markdown>}
        </Collapsible>
      );
    case "tool_call":
      return (
        <Collapsible
          summary={
            <>
              <span className="font-medium">{block.name}</span>
              <code className="min-w-0 flex-1 basis-[200px] truncate font-mono text-code text-body-2">
                {summariseToolInput(block.input)}
              </code>
            </>
          }
        >
          {() => <Pre>{JSON.stringify(block.input ?? {}, null, 2)}</Pre>}
        </Collapsible>
      );
    case "tool_result": {
      const text = outputText(block.output);
      const lines = text === "" ? 0 : text.split("\n").length;
      return (
        <Collapsible
          tone={block.is_error ? "error" : "normal"}
          summary={
            <>
              <span className={cn("font-medium", block.is_error && "text-danger-fg")}>
                {block.is_error ? "Error" : "Result"}
              </span>
              <span className="text-label text-quiet">
                {lines === 0 ? "empty" : `${formatCount(lines)} ${lines === 1 ? "line" : "lines"}`}
              </span>
            </>
          }
        >
          {() => <Pre>{text}</Pre>}
        </Collapsible>
      );
    }
    case "image":
      return (
        <p className="text-meta text-quiet">
          [Image, {block.media_type}
          {block.path ? `: ${block.path}` : ""}]
        </p>
      );
  }
}

/** A text block of the user's turn: their own words, and what the agent added around them folded away. */
function UserText({ text }: { text: string }) {
  const { words, added } = splitAdded(text);
  return (
    <>
      {added.length > 0 && (
        <Collapsible summary={<span className="text-quiet">Added by the app, not typed by you</span>}>
          {() => <Pre>{added.join("\n\n")}</Pre>}
        </Collapsible>
      )}
      {words !== "" && <Markdown>{words}</Markdown>}
    </>
  );
}

/** A user turn in which the person typed nothing: every block is one the agent added. */
function onlyAdded(message: Message): boolean {
  return (
    message.role === "user" &&
    message.blocks.length > 0 &&
    message.blocks.every((block) => {
      if (block.type !== "text") return false;
      const { words, added } = splitAdded(block.text);
      return words === "" && added.length > 0;
    })
  );
}

/** What the person has picked to leave out of a fork (FR-SES-09, FR-SES-10): whole messages, and tool outputs. */
export interface PruneChoice {
  removed: ReadonlySet<string>;
  /** Tool call ids whose output is replaced by a short note. */
  shortened: ReadonlySet<string>;
  toggleRemoved: (messageId: string) => void;
  toggleShortened: (callId: string) => void;
}

/**
 * One message of the active path as a panel: who said it and when ("You, 09:12", "Claude, 09:12"), its blocks, and a
 * marker where the conversation branched. `speaker` names the agent for an assistant message; without it the model is
 * the name.
 */
export function MessageView({
  message,
  speaker,
  highlighted = false,
  onCopyLink,
  onEdit,
  prune,
}: {
  message: Message;
  speaker?: string | undefined;
  highlighted?: boolean;
  onCopyLink?: ((messageId: string) => void) | undefined;
  /** Change this message's words. Only offered for a message that has text, and when changes are allowed. */
  onEdit?: ((message: Message) => void) | undefined;
  /** While choosing what to leave out of a fork: a box on the message, and one on each tool output. */
  prune?: PruneChoice | undefined;
}) {
  const injected = onlyAdded(message);
  const mine = message.role === "user" && !injected;
  // Neither you nor the agent wrote these: tool results, system notes and what the app put in your turn.
  const aside = injected || message.role === "tool" || message.role === "system";
  const label = injected ? "App" : message.role === "assistant" && speaker !== undefined ? speaker : roleLabel(message);
  const clock = message.timestamp === null ? "" : formatClock(message.timestamp);
  return (
    <article
      aria-label={`${label}${message.timestamp ? `, ${formatMoment(message.timestamp)}` : ""}`}
      data-message-id={message.id}
      data-highlighted={highlighted || undefined}
      className={cn(
        "flex flex-col gap-2.5 rounded-panel border",
        mine && "border-mine-line bg-mine p-4",
        aside && "border-dashed px-4 py-3",
        !mine && !aside && "border-line bg-surface p-4",
        highlighted && "ring-2 ring-focus",
        prune?.removed.has(message.id) && "opacity-50",
      )}
    >
      <header className="-mb-1.5 flex items-center gap-2 text-label text-quiet">
        {prune !== undefined && (
          <label className="flex items-center gap-1 text-ink">
            <input
              type="checkbox"
              checked={prune.removed.has(message.id)}
              onChange={() => {
                prune.toggleRemoved(message.id);
              }}
            />
            Remove
          </label>
        )}
        <span className={cn(mine && "font-medium text-mine-ink")}>
          <span>{label}</span>
          {message.timestamp && clock !== "" && (
            <>
              , <time dateTime={message.timestamp}>{clock}</time>
            </>
          )}
        </span>
        {message.surface && <span>{message.surface}</span>}
        {onCopyLink !== undefined && (
          <button
            type="button"
            aria-label="Copy a link to this message"
            title="Copy a link to this message"
            onClick={() => {
              onCopyLink(message.id);
            }}
            className="rounded-control p-0.5 hover:bg-hover hover:text-ink"
          >
            <Link2 aria-hidden="true" className="size-3.5" />
          </button>
        )}
        {onEdit !== undefined &&
          (message.role === "user" || message.role === "assistant") &&
          message.blocks.some((block) => block.type === "text") && (
            <button
              type="button"
              aria-label="Edit this message"
              title="Edit this message"
              onClick={() => {
                onEdit(message);
              }}
              className="rounded-control p-0.5 hover:bg-hover hover:text-ink"
            >
              <Pencil aria-hidden="true" className="size-3.5" />
            </button>
          )}
        {message.usage && (message.usage.input_tokens != null || message.usage.output_tokens != null) && (
          <span className="ml-auto tabular-nums">
            {message.usage.estimated ? "about " : ""}
            {formatCount(message.usage.input_tokens ?? 0)} in · {formatCount(message.usage.output_tokens ?? 0)} out
          </span>
        )}
      </header>
      {message.blocks.map((block, index) => (
        <div key={index} className="flex flex-col gap-1.5">
          {message.role === "user" && block.type === "text" ? (
            <UserText text={block.text} />
          ) : (
            <BlockView block={block} />
          )}
          {prune !== undefined && block.type === "tool_result" && !prune.removed.has(message.id) && (
            <label className="flex items-center gap-1 text-label text-ink">
              <input
                type="checkbox"
                checked={prune.shortened.has(block.call_id)}
                onChange={() => {
                  prune.toggleShortened(block.call_id);
                }}
              />
              Shorten this output
            </label>
          )}
        </div>
      ))}
      {message.other_branches > 0 && (
        <p className="flex items-center gap-1 text-label text-quiet">
          <GitBranch aria-hidden="true" className="size-3.5" />
          {message.other_branches} other {message.other_branches === 1 ? "branch" : "branches"} from here
        </p>
      )}
    </article>
  );
}
