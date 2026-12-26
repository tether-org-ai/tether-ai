import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { exportFileName } from "./export";
import { unwrap } from "./problem";

export type ShareCheck = components["schemas"]["ShareCheck"];
export type TextCount = components["schemas"]["TextCount"];
export type PackageInfo = components["schemas"]["PackageOut"];

/** What sharing a session would put in the package: who it is shared as, the repository, and the pictures. */
export const shareCheckQuery = (key: string) =>
  queryOptions({
    queryKey: ["sessions", "share-check", key],
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/sessions/{key}/share/check", { params: { path: { key } }, signal })),
    // A check is a look at the session as it is now; reopening the dialog looks again.
    gcTime: 0,
  });

/** How often each text is in the session, in the same order. The texts go in the body, never in an address. */
export async function findTexts(key: string, texts: string[]): Promise<TextCount[]> {
  const answer = await api.POST("/api/sessions/{key}/share/find", { params: { path: { key } }, body: { texts } });
  return unwrap(answer).found;
}

/** Write the package. Every one of `hide` is replaced wherever it is; everything else stays as it is. */
export async function buildPackage(
  key: string,
  body: { shared_by: string; note: string; hide: string[] },
): Promise<{ blob: Blob; name: string }> {
  const answer = await api.POST("/api/sessions/{key}/share", {
    params: { path: { key } },
    body: { shared_by: body.shared_by, note: body.note === "" ? null : body.note, hide_texts: body.hide },
    parseAs: "blob",
  });
  return {
    blob: unwrap<Blob>(answer),
    name: exportFileName(answer.response.headers.get("content-disposition"), "session.tether"),
  };
}

/** Send a `.tether` file to be checked and opened. Nothing is added to an agent. */
export async function uploadPackage(file: File): Promise<PackageInfo> {
  return unwrap(
    await api.POST("/api/packages", {
      // The file is the body as it is; the type says it is a string only because OpenAPI has no name for bytes.
      body: file as unknown as string,
      bodySerializer: (body: unknown) => body as BodyInit,
      headers: { "content-type": "application/octet-stream" },
    }),
  );
}

export const packageQuery = (id: string) =>
  queryOptions({
    queryKey: ["packages", "detail", id],
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/packages/{package_id}", { params: { path: { package_id: id } }, signal })),
  });

/** The folders in `path`, or in the home folder: what the folder browser shows. */
export const foldersQuery = (path: string | null) =>
  queryOptions({
    queryKey: ["folders", path],
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/folders", { params: { query: path === null ? {} : { path } }, signal })),
    // A folder that cannot be opened says so at once, and one that was opened before is looked at again.
    retry: false,
    gcTime: 0,
  });
