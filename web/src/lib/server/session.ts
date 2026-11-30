/**
 * The signed-in user, checked against the API on the server. Pages that need a login
 * call this inside a <Suspense> boundary (Cache Components requires request reads there).
 */

import { cookies } from "next/headers";
import { cache } from "react";
import { redirect } from "next/navigation";

import { API_URL, SESSION_COOKIE } from "@/lib/server/api";

export type User = { id: number; email: string };

/** Wrapped in React's cache(), so the header and the page share one /me call per request. */
export const getCurrentUser = cache(async (): Promise<User> => {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) redirect("/login?reason=required");

  let response: Response;
  try {
    response = await fetch(`${API_URL}/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    throw new Error("Can't reach the server. Try again in a moment.");
  }
  // Expired or invalid token. The proxy deletes the cookie on its next 401; a new login replaces it.
  if (response.status === 401) redirect("/login?reason=expired");
  if (!response.ok) throw new Error("Can't reach the server. Try again in a moment.");
  return (await response.json()) as User;
});
