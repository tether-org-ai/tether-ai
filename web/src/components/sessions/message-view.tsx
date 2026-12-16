import { ChevronRight, GitBranch, Link2 } from "lucide-react";
import { useState, type ReactNode } from "react";

import { cn } from "../../lib/cn";
import { formatCount, formatMoment } from "../../lib/format";
import { outputText, roleLabel, summariseToolInput, type Block, type Message } from "../../lib/messages";
import { Badge } from "../ui/badge";
import { Markdown } from "./markdown";

/** A collapsed line that opens to its content. The content is only made once opened, so long outputs cost nothing. */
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
      className={cn("rounded-md border bg-surface-2 text-sm", tone === "error" ? "border-danger" : "border-border")}
      onToggle={(event) => {
        setOpen(event.currentTarget.open);
      }}
    >
      <summary className="flex cursor-pointer items-center gap-2 px-3 py-1.5 select-none">
        <ChevronRight aria-hidden="true" className={cn("size-4 shrink-0 transition-transform", open && "rotate-90")} />
        {summary}
      </summary>
      {open && <div className="border-t border-border px-3 py-2">{children()}</div>}
    </details>
  );
}

function Pre({ children }: { children: string }) {
  return <pre className="max-h-96 overflow-auto font-mono text-xs break-words whitespace-pre-wrap">{children}</pre>;
}

export function BlockView({ block }: { block: Block }) {
  switch (block.type) {
    case "text":
      return <Markdown>{block.text}</Markdown>;
    case "thinking":
      return (
        <Collapsible
          summary={
            <>
              <span>Thinking</span>
              <Badge tone="neutral">read-only</Badge>
            </>
          }
        >
          {() => <Markdown>{block.text}</Markdown>}
        </Collapsible>
      );
    case "tool_call":
      return (
        <Collapsible
          summary={
            <>
              <span className="font-mono font-semibold">{block.name}</span>
              <span className="min-w-0 flex-1 truncate font-mono text-muted">{summariseToolInput(block.input)}</span>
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
              <span>{block.is_error ? "Error" : "Result"}</span>
              <span className="text-muted">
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
        <p className="text-sm text-muted">
          [Image, {block.media_type}
          {block.path ? `: ${block.path}` : ""}]
        </p>
      );
  }
}

/** One message of the active path: who said it, when, its blocks, and a marker where the conversation branched. */
export function MessageView({
  message,
  highlighted = false,
  onCopyLink,
}: {
  message: Message;
  highlighted?: boolean;
  onCopyLink?: ((messageId: string) => void) | undefined;
}) {
  const label = roleLabel(message);
  return (
    <article
      aria-label={`${label}${message.timestamp ? `, ${formatMoment(message.timestamp)}` : ""}`}
      data-message-id={message.id}
      data-highlighted={highlighted || undefined}
      className={cn(
        "flex flex-col gap-2 rounded-lg border p-4",
        message.role === "user" ? "border-border bg-surface" : "border-transparent",
        highlighted && "ring-2 ring-accent",
      )}
    >
      <header className="flex items-center gap-2 text-xs text-muted">
        <span className="font-semibold text-text">{label}</span>
        {message.timestamp && <time dateTime={message.timestamp}>{formatMoment(message.timestamp)}</time>}
        {message.surface && <span>{message.surface}</span>}
        {onCopyLink !== undefined && (
          <button
            type="button"
            aria-label="Copy a link to this message"
            title="Copy a link to this message"
            onClick={() => {
              onCopyLink(message.id);
            }}
            className="rounded p-0.5 hover:bg-surface-2 hover:text-text"
          >
            <Link2 aria-hidden="true" className="size-3.5" />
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
        <BlockView key={index} block={block} />
      ))}
      {message.other_branches > 0 && (
        <p className="flex items-center gap-1 text-xs text-muted">
          <GitBranch aria-hidden="true" className="size-3.5" />
          {message.other_branches} other {message.other_branches === 1 ? "branch" : "branches"} from here
        </p>
      )}
    </article>
  );
}
