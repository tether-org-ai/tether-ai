import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap, unwrapEmpty } from "./problem";

export type AdminAccount = components["schemas"]["AccountBody"];
export type SignIn = components["schemas"]["SessionBody"];
export type AccountChange = components["schemas"]["ChangeResult"];

/** The admin's own account and sign-ins. They live under `auth`, which events never refresh: the screens do it. */
export const adminAccountQuery = queryOptions({
  queryKey: ["auth", "account"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/auth/account", { signal })),
});

export const signInsQuery = queryOptions({
  queryKey: ["auth", "sessions"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/auth/sessions", { signal })),
});

/** Change the username, the password or both. The current password is always needed. */
export async function changeAccount(change: {
  currentPassword: string;
  newUsername?: string;
  newPassword?: string;
}): Promise<AccountChange> {
  return unwrap(
    await api.PATCH("/api/auth/account", {
      body: {
        current_password: change.currentPassword,
        ...(change.newUsername === undefined ? {} : { new_username: change.newUsername }),
        ...(change.newPassword === undefined ? {} : { new_password: change.newPassword }),
      },
    }),
  );
}

export async function endSignIn(id: string): Promise<void> {
  unwrapEmpty(await api.DELETE("/api/auth/sessions/{session_id}", { params: { path: { session_id: id } } }));
}

/** Every sign-in ends, this browser's included. */
export async function endAllSignIns(): Promise<number> {
  return unwrap(await api.DELETE("/api/auth/sessions")).ended;
}

/** A short name for a browser from its user-agent text, or the text itself when it is not one we know. */
export function browserName(userAgent: string | null): string {
  if (userAgent === null || userAgent === "") return "Unknown client";
  const known: [RegExp, string][] = [
    [/Edg\//, "Edge"],
    [/OPR\/|Opera/, "Opera"],
    [/Firefox\//, "Firefox"],
    [/Chrome\//, "Chrome"],
    [/Safari\//, "Safari"],
    [/curl\//, "curl"],
  ];
  const found = known.find(([pattern]) => pattern.test(userAgent));
  return found === undefined ? userAgent : found[1];
}
