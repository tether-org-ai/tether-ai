import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap } from "./problem";

export type Matrix = components["schemas"]["MatrixOut"];
export type Column = components["schemas"]["ColumnOut"];
export type Row = components["schemas"]["RowOut"];
export type Cell = components["schemas"]["CellOut"];
export type CellState = Cell["state"];
export type SkillDetail = components["schemas"]["SkillDetail"];
export type McpDetail = components["schemas"]["McpDetail"];

/** Matrices and details. Keys start with `skills` or `mcp`, so index events refresh them. */
export const skillsMatrixQuery = queryOptions({
  queryKey: ["skills", "matrix"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/skills", { signal })),
});

export const skillQuery = (key: string) =>
  queryOptions({
    queryKey: ["skills", "detail", key],
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/skills/{key}", { params: { path: { key } }, signal })),
  });

export const mcpMatrixQuery = queryOptions({
  queryKey: ["mcp", "matrix"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/mcp", { signal })),
});

export const mcpServerQuery = (key: string) =>
  queryOptions({
    queryKey: ["mcp", "detail", key],
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/mcp/{key}", { params: { path: { key } }, signal })),
  });

/** What each state of a cell is called, and says: shown as words next to the icon, never as colour alone. */
export const STATE_TEXT: Record<CellState, { label: string; meaning: string }> = {
  same: { label: "Same", meaning: "matches what most places have" },
  differs: { label: "Differs", meaning: "is here, but not the same as in most places" },
  absent: { label: "Absent", meaning: "is not in this place" },
};

/** The places (columns) a name is in, with its cell there. Absent places are left out. */
export function placesOf(matrix: Matrix, name: string): { column: Column; cell: Cell }[] {
  const row = matrix.rows.find((candidate) => candidate.name === name);
  if (row === undefined) return [];
  return matrix.columns.flatMap((column) => {
    const cell = row.cells[column.id];
    return cell === undefined || cell.state === "absent" ? [] : [{ column, cell }];
  });
}

/** What a skill is for, from the first of its copies that says so. */
export function descriptionOf(matrix: Matrix, name: string): string | null {
  const row = matrix.rows.find((candidate) => candidate.name === name);
  for (const cell of Object.values(row?.cells ?? {})) {
    const description = cell.detail?.description;
    if (typeof description === "string" && description !== "") return description;
  }
  return null;
}

/** `---` front matter at the top of a SKILL.md, split from the text that follows. No front matter: all is text. */
export function splitFrontMatter(source: string): { frontMatter: string | null; text: string } {
  const match = /^---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/.exec(source);
  if (match === null) return { frontMatter: null, text: source };
  return { frontMatter: match[1] ?? "", text: source.slice(match[0].length) };
}

export const MASK = "••••";

/** A value with something the server has masked in it: a whole secret, or a part of a URL or of `NAME=value`. */
export function isMasked(value: string): boolean {
  return value.includes(MASK);
}

export type RevealField = components["schemas"]["RevealRequest"]["field"];

/** The clear value of one secret, read by the server from the agent's own file. Never put in the query cache. */
export async function revealSecret(key: string, field: RevealField, name: string): Promise<string> {
  const { value } = unwrap(await api.POST("/api/mcp/reveal", { body: { key, field, name } }));
  return value;
}

/** The server as the config file would hold it, secrets still masked: what the JSON view shows. */
export function serverJson(server: McpDetail): string {
  const spec: Record<string, unknown> = {};
  if (server.command !== null) spec.command = server.command;
  if (server.args.length > 0) spec.args = server.args;
  if (server.url !== null) spec.url = server.url;
  if (Object.keys(server.env).length > 0) spec.env = server.env;
  if (Object.keys(server.headers).length > 0) spec.headers = server.headers;
  if (!server.enabled) spec.enabled = false;
  return JSON.stringify(spec, null, 2);
}
