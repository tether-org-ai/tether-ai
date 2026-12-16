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

/** `---` front matter at the top of a SKILL.md, split from the text that follows. No front matter: all is text. */
export function splitFrontMatter(source: string): { frontMatter: string | null; text: string } {
  const match = /^---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/.exec(source);
  if (match === null) return { frontMatter: null, text: source };
  return { frontMatter: match[1] ?? "", text: source.slice(match[0].length) };
}

export const MASK = "••••";

/** A value the server has masked: dots, then at most the last four characters. */
export function isMasked(value: string): boolean {
  return value.startsWith(MASK);
}
