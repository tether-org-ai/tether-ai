import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import { unwrap, unwrapEmpty } from "./problem";

/** Where the app starts: set up, sign in, or carry on. Always asked fresh, so an ended sign-in is noticed. */
export const authStatusQuery = queryOptions({
  queryKey: ["auth", "status"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/auth/status", { signal })),
  staleTime: 0,
});

export const systemStatusQuery = queryOptions({
  queryKey: ["system", "status"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/system/status", { signal })),
  refetchInterval: 60_000,
});

export async function signIn(username: string, password: string): Promise<string> {
  const { username: name } = unwrap(await api.POST("/api/auth/login", { body: { username, password } }));
  return name;
}

export async function createAdmin(code: string, username: string, password: string): Promise<string> {
  const { username: name } = unwrap(await api.POST("/api/auth/setup", { body: { code, username, password } }));
  return name;
}

export async function signOut(): Promise<void> {
  unwrapEmpty(await api.POST("/api/auth/logout"));
}
