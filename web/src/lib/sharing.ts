import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { exportFileName } from "./export";
import { unwrap } from "./problem";

export type ShareCheck = components["schemas"]["ShareCheck"];
export type SecretHit = components["schemas"]["SecretHit"];
export type PackageInfo = components["schemas"]["PackageOut"];
export type CloneProposal = components["schemas"]["CloneProposal"];
export type CloneState = components["schemas"]["CloneState"];

/** What sharing a session would put in the package: who it is shared as, the repository, and the secret check. */
export const shareCheckQuery = (key: string) =>
  queryOptions({
    queryKey: ["sessions", "share-check", key],
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/sessions/{key}/share/check", { params: { path: { key } }, signal })),
    // A check is a look at the session as it is now; reopening the dialog looks again.
    gcTime: 0,
  });

/** Write the package. `hide` is the ids of the values to replace; every other value stays as it is. */
export async function buildPackage(
  key: string,
  body: { shared_by: string; note: string; hide: string[] },
): Promise<{ blob: Blob; name: string }> {
  const answer = await api.POST("/api/sessions/{key}/share", {
    params: { path: { key } },
    body: { shared_by: body.shared_by, note: body.note === "" ? null : body.note, hide: body.hide },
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

/** Where the package's repository is on this computer, and how each checkout stands against the shared commit. */
export const clonesQuery = (id: string) =>
  queryOptions({
    queryKey: ["packages", "clones", id],
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/packages/{package_id}/clones", { params: { path: { package_id: id } }, signal })),
  });

/** What the state of a clone means to the person, in a few words. */
export function cloneStateText(state: CloneState["state"]): string {
  switch (state) {
    case "same":
      return "On the shared commit";
    case "ahead":
      return "Ahead of the shared commit";
    case "behind":
      return "Behind the shared commit";
    case "diverged":
      return "On a different line from the shared commit";
    case "missing":
      return "Does not have the shared commit yet";
    default:
      return "Could not be checked";
  }
}
