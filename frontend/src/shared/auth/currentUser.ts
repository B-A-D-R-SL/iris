// AI contribution: 50% or more AI-generated
/**
 * The signed-in user, read from GET /api/me/ (US-01, T-01.01.2).
 *
 * The role only decides what the interface shows. Every permission is checked
 * again by the server on each request (deny by default, SEC-05).
 */
import { useQuery } from "@tanstack/react-query";

import { csrfToken } from "../api/csrf";
import type { paths } from "../api/generated";
import { isLanguage, type Language } from "../i18n/languagePreference";
import { isRole } from "./roles";

type CurrentUserResponse =
  paths["/api/me/"]["get"]["responses"][200]["content"]["application/json"];

export type CurrentUser = CurrentUserResponse;

export const CURRENT_USER_QUERY_KEY = ["current-user"] as const;

function parseCurrentUser(data: unknown): CurrentUser {
  if (typeof data !== "object" || data === null) {
    throw new Error("Invalid current user response");
  }
  const {
    id,
    name,
    role,
    store,
    language,
    can_manage_store_team = false,
  } = data as Record<string, unknown>;
  if (
    typeof id !== "string" ||
    typeof name !== "string" ||
    !isRole(role) ||
    (store !== null && typeof store !== "string") ||
    !isLanguage(language) ||
    typeof can_manage_store_team !== "boolean"
  ) {
    throw new Error("Invalid current user response");
  }
  return { id, name, role, store, language, can_manage_store_team };
}

/** Returns the signed-in user, or null when nobody is signed in. */
export async function fetchCurrentUser(): Promise<CurrentUser | null> {
  const response = await fetch("/api/me/", { headers: { Accept: "application/json" } });

  if (response.status === 401 || response.status === 403) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`Current user unavailable: ${response.status}`);
  }
  return parseCurrentUser(await response.json());
}

/** A language save the server did not take: its HTTP status, or null when no answer came. */
export class LanguageSaveError extends Error {
  readonly statusCode: number | null;

  constructor(statusCode: number | null) {
    super(`Language not saved: ${statusCode ?? "no response"}`);
    this.statusCode = statusCode;
  }
}

/** A save that never answers would hold every later save back (they run in order). */
const SAVE_TIMEOUT_MS = 15_000;

/**
 * Saves the signed-in user's language on their account (US-08) and returns the
 * account. `accountId` names the account that chose it: if another tab has
 * since signed in another account, the server refuses (409) and saves nothing.
 * Throws `LanguageSaveError` when the save is refused or gets no answer.
 */
export async function saveLanguage(language: Language, accountId: string): Promise<CurrentUser> {
  let response: Response;
  try {
    response = await fetch("/api/me/", {
      method: "PATCH",
      credentials: "same-origin",
      signal: AbortSignal.timeout(SAVE_TIMEOUT_MS),
      headers: {
        Accept: "application/json",
        "Accept-Language": language,
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken() ?? "",
        "X-Account-Id": accountId,
      },
      body: JSON.stringify({ language }),
    });
  } catch {
    throw new LanguageSaveError(null);
  }
  if (!response.ok) {
    throw new LanguageSaveError(response.status);
  }
  return parseCurrentUser(await response.json());
}

export function useCurrentUser() {
  return useQuery({
    queryKey: CURRENT_USER_QUERY_KEY,
    queryFn: fetchCurrentUser,
    staleTime: 5 * 60 * 1000,
  });
}
