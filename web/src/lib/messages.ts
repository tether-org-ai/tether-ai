import { queryOptions, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { ApiError, unwrap } from "./problem";

export type Message = components["schemas"]["MessageOut"];
export type MessagePage = components["schemas"]["MessagePage"];
export type Block = Message["blocks"][number];

/** The server's page size for messages. Pages are aligned to it, so message `i` is on page `floor(i / PAGE)`. */
export const PAGE = 200;

export const sessionQuery = (key: string) =>
  queryOptions({
    queryKey: ["sessions", "detail", key],
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/sessions/{key}", { params: { path: { key } }, signal })),
  });

/** Where messages are read from: a session in an agent, or a package that has been opened but not added anywhere. */
export type MessageSource = "session" | "package";

export const messagesPageQuery = (key: string, page: number, source: MessageSource = "session") =>
  queryOptions({
    queryKey: source === "package" ? ["packages", "messages", key, page] : ["sessions", "messages", key, page],
    queryFn: async ({ signal }) =>
      source === "package"
        ? unwrap(
            await api.GET("/api/packages/{package_id}/messages", {
              params: { path: { package_id: key }, query: { offset: page * PAGE, limit: PAGE } },
              signal,
            }),
          )
        : unwrap(
            await api.GET("/api/sessions/{key}/messages", {
              params: { path: { key }, query: { offset: page * PAGE, limit: PAGE } },
              signal,
            }),
          ),
  });

export type Slot =
  { state: "loaded"; message: Message } | { state: "loading" } | { state: "failed"; error: unknown; retry: () => void };

/**
 * The messages of a session's active path, a page of 200 at a time, loaded as they come into view. The first page
 * says how many there are in all, so the timeline is as long as the session from the start and its scroll bar is true.
 */
export function useMessages(key: string, source: MessageSource = "session") {
  const [wanted, setWanted] = useState<readonly number[]>([0]);
  const results = useQueries({ queries: wanted.map((page) => messagesPageQuery(key, page, source)) });
  const pages = new Map(wanted.flatMap((page, i) => (results[i] === undefined ? [] : [[page, results[i]] as const])));
  let total: number | undefined;
  for (const result of results) {
    if (result.data !== undefined) {
      total = result.data.total;
      break;
    }
  }

  /** Make sure the page holding message `index` is on its way. */
  const want = useCallback((index: number) => {
    const page = Math.floor(index / PAGE);
    setWanted((current) => (current.includes(page) ? current : [...current, page]));
  }, []);

  const at = (index: number): Slot => {
    const result = pages.get(Math.floor(index / PAGE));
    const message = result?.data?.items[index % PAGE];
    if (message !== undefined) return { state: "loaded", message };
    if (result?.isError === true) {
      return {
        state: "failed",
        error: result.error,
        retry: () => {
          void result.refetch();
        },
      };
    }
    return { state: "loading" };
  };

  const first = pages.get(0);
  return {
    total,
    at,
    want,
    firstPageError: first?.error ?? null,
    retryFirstPage: () => {
      void first?.refetch();
    },
    isPending: first?.isPending ?? true,
  };
}

/** The input field most worth showing on the one collapsed line of a tool call. */
const SUMMARY_KEYS = ["command", "file_path", "path", "pattern", "query", "url", "description", "prompt"] as const;
const SUMMARY_LENGTH = 100;

/** A short one-line view of a tool call's input: its command, file or query, else its first text value. */
export function summariseToolInput(input: Record<string, unknown> | undefined): string {
  if (input === undefined) return "";
  const named = SUMMARY_KEYS.map((key) => input[key]).find((value): value is string => typeof value === "string");
  const first = named ?? Object.values(input).find((value): value is string => typeof value === "string") ?? "";
  const line = first.split("\n")[0]?.trim() ?? "";
  return line.length > SUMMARY_LENGTH ? `${line.slice(0, SUMMARY_LENGTH - 1)}…` : line;
}

/** How a result's output reads as text: a string as it is, a list of blocks with its text parts joined. */
export function outputText(output: string | readonly { type: string; text?: string }[]): string {
  if (typeof output === "string") return output;
  return output
    .map((part) => (part.type === "text" ? (part.text ?? "") : `[${part.type}]`))
    .filter((part) => part !== "")
    .join("\n");
}

/** The blocks an agent puts in the user's turn. The same list as `user_words` in domain/transfer.py. */
const ADDED_TAGS = [
  "system-reminder",
  "task-notification",
  "local-command-caveat",
  "local-command-stdout",
  "tools-used-before-summary",
  "side-sessions-event",
  "ide_opened_file",
  "ide_selection",
].join("|");

/**
 * A user message's text, split into what the person typed and what the agent added around it (reminders, task
 * notices, command output). Pasted text stays, without its wrapper, and a slash command is the command typed.
 */
export function splitAdded(text: string): { words: string; added: string[] } {
  const added: string[] = [];
  const block = new RegExp(`<(${ADDED_TAGS})(?:\\s[^>]*)?>([\\s\\S]*?)</\\1(?:\\s[^>]*)?>`, "g");
  let words = text.replace(/<pasted_content(?:\s[^>]*)?>([\s\S]*?)<\/pasted_content(?:\s[^>]*)?>/g, "$1");
  words = words.replace(block, (all: string, tag: string, body: string) => {
    // a tag with more in it than its name is shown whole, so that nothing is lost from view
    added.push(all.startsWith(`<${tag}>`) && all.endsWith(`</${tag}>`) ? body.trim() : all);
    return "";
  });
  const commands = [...words.matchAll(/<command-name>([\s\S]*?)<\/command-name>/g)].map((found) =>
    (found[1] ?? "").trim().replace(/^\//, ""),
  );
  words = words
    .replace(/<command-message>([\s\S]*?)<\/command-message>\s*/g, (_all, body: string) => {
      // it normally repeats the command's name; anything else in it stays where it can be read
      if (!commands.includes(body.trim())) added.push(body.trim());
      return "";
    })
    .replace(/<command-name>([\s\S]*?)<\/command-name>/g, (_all, name: string) => name.trim())
    .replace(/\s*<command-args>([\s\S]*?)<\/command-args>/g, (_all, args: string) => ` ${args.trim()}`)
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  return { words, added };
}

export function roleLabel(message: Message): string {
  switch (message.role) {
    case "user":
      return "You";
    case "assistant":
      return message.model ?? "Assistant";
    case "system":
      return "System";
    case "tool":
      return "Tool";
  }
}

export type DeepLink =
  | { state: "none" }
  | { state: "loading" }
  | { state: "found"; index: number }
  | { state: "missing" }
  | { state: "failed"; error: unknown };

/**
 * Where the message of a deep link (`?m=<message id>`) is on the active path. The server answers with the page that
 * holds it; that page is put in the cache under its own page number, so the timeline does not ask for it again.
 * A message that is not on the active path (it is on a branch) is `missing`, which is not an error.
 */
export function useDeepLink(key: string, messageId: string | undefined): DeepLink {
  const queryClient = useQueryClient();
  const lookup = useQuery({
    queryKey: ["sessions", "messages", key, "around", messageId],
    enabled: messageId !== undefined,
    retry: false,
    queryFn: async ({ signal }) => {
      const page = unwrap(
        await api.GET("/api/sessions/{key}/messages", {
          params: { path: { key }, query: { around: messageId, limit: PAGE } },
          signal,
        }),
      );
      queryClient.setQueryData(messagesPageQuery(key, Math.floor(page.offset / PAGE)).queryKey, page);
      const inPage = page.items.findIndex((message) => message.id === messageId);
      return inPage === -1 ? null : page.offset + inPage;
    },
  });
  if (messageId === undefined) return { state: "none" };
  if (lookup.isPending) return { state: "loading" };
  if (lookup.isError) {
    return lookup.error instanceof ApiError && lookup.error.status === 404
      ? { state: "missing" }
      : { state: "failed", error: lookup.error };
  }
  return lookup.data === null ? { state: "missing" } : { state: "found", index: lookup.data };
}
