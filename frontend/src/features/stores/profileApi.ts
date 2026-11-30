// AI contribution: 50% or more AI-generated
/** The signed-in manager's store. Ownership and editable fields are checked by the API. */
import { csrfToken } from "../../shared/api/csrf";
import type { components } from "../../shared/api/generated";
import { DAYS } from "./storeForm";

export type ManagerStoreProfile = components["schemas"]["ManagerStoreProfile"];
export type ManagerStoreChanges = components["schemas"]["PatchedManagerStoreProfileUpdate"];
export type StoreLanguage = "fr" | "en";

interface ProfilePreconditions {
  accountId: string;
  storeId: string;
  openingHoursVersion: string;
}

interface ProfilePatch {
  changes: ManagerStoreChanges;
  expected: ProfilePreconditions;
}

export const storeProfileKey = (accountId: string, storeId: string | null) =>
  ["store-profile", accountId, storeId] as const;
export type StoreProfileQueryKey = ReturnType<typeof storeProfileKey>;

export class StoreProfileFailed extends Error {
  readonly status: number | null;
  readonly fields: Record<string, string[]>;
  readonly code: string;

  constructor(
    status: number | null,
    message = "",
    fields: Record<string, string[]> = {},
    code = "",
  ) {
    super(message);
    this.name = "StoreProfileFailed";
    this.status = status;
    this.fields = fields;
    this.code = code;
  }
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isNullableText = (value: unknown) => value === null || typeof value === "string";

function isHours(value: unknown): boolean {
  if (!isRecord(value)) return false;
  return Object.entries(value).every(([day, range]) => {
    if (day === "notes") return isNullableText(range);
    return (
      DAYS.some((known) => known === day) &&
      (range === null ||
        (isRecord(range) && typeof range.open === "string" && typeof range.close === "string"))
    );
  });
}

function isProfile(value: unknown): value is ManagerStoreProfile {
  if (!isRecord(value)) return false;
  const textFields = [
    "id",
    "name",
    "street_number",
    "street_name",
    "city",
    "postal_code",
    "phone",
    "email",
  ];
  return (
    textFields.every((field) => typeof value[field] === "string") &&
    isNullableText(value.unit) &&
    isNullableText(value.pickup_instructions) &&
    typeof value.is_active === "boolean" &&
    typeof value.opening_hours_version === "string" &&
    isHours(value.opening_hours)
  );
}

function failedResponse(status: number, body: unknown): StoreProfileFailed {
  const message = isRecord(body) && typeof body.message === "string" ? body.message : "";
  const code = isRecord(body) && typeof body.code === "string" ? body.code : "";
  const fields: Record<string, string[]> = {};
  if (isRecord(body) && isRecord(body.fields)) {
    for (const [field, messages] of Object.entries(body.fields)) {
      if (Array.isArray(messages) && messages.every((message) => typeof message === "string")) {
        fields[field] = messages;
      }
    }
  }
  return new StoreProfileFailed(status, message, fields, code);
}

function profileRequest(
  language: StoreLanguage,
  signal: AbortSignal,
  patch?: ProfilePatch,
): RequestInit {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Accept-Language": language,
  };
  if (patch) {
    headers["Content-Type"] = "application/json";
    headers["X-CSRFToken"] = csrfToken() ?? "";
    headers["X-Account-Id"] = patch.expected.accountId;
    headers["X-Store-Id"] = patch.expected.storeId;
    if (patch.changes.opening_hours !== undefined) {
      headers["X-Opening-Hours-Version"] = patch.expected.openingHoursVersion;
    }
  }
  return {
    method: patch ? "PATCH" : "GET",
    headers,
    credentials: "same-origin",
    body: patch ? JSON.stringify(patch.changes) : undefined,
    signal,
  };
}

async function requestProfile(
  language: StoreLanguage,
  signal?: AbortSignal,
  patch?: ProfilePatch,
): Promise<ManagerStoreProfile> {
  const timeout = AbortSignal.timeout(15_000);
  const requestSignal = signal ? AbortSignal.any([signal, timeout]) : timeout;
  let response: Response;
  let body: unknown;
  try {
    response = await fetch("/api/store/profile/", profileRequest(language, requestSignal, patch));
    body = await response.json().catch((error: unknown) => {
      if (requestSignal.aborted) throw error;
      return null;
    });
  } catch {
    throw new StoreProfileFailed(null);
  }
  if (!response.ok) throw failedResponse(response.status, body);
  if (!isProfile(body)) throw new StoreProfileFailed(response.status);
  return body;
}

export const getStoreProfile = (language: StoreLanguage, signal?: AbortSignal) =>
  requestProfile(language, signal);

export const updateStoreProfile = (
  changes: ManagerStoreChanges,
  language: StoreLanguage,
  expected: ProfilePreconditions,
) => requestProfile(language, undefined, { changes, expected });
