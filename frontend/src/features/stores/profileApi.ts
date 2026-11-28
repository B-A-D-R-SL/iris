// AI contribution: 50% or more AI-generated
/** The signed-in manager's store. Ownership and editable fields are checked by the API. */
import { csrfToken } from "../../shared/api/csrf";
import type { components } from "../../shared/api/generated";
import { DAYS } from "./storeForm";

export type ManagerStoreProfile = components["schemas"]["ManagerStoreProfile"];
export type ManagerStoreChanges = components["schemas"]["PatchedManagerStoreProfileUpdate"];
export type StoreLanguage = "fr" | "en";

export const storeProfileKey = (accountId: string, storeId: string | null) =>
  ["store-profile", accountId, storeId] as const;
export type StoreProfileQueryKey = ReturnType<typeof storeProfileKey>;

export class StoreProfileFailed extends Error {
  readonly status: number | null;
  readonly fields: Record<string, string[]>;

  constructor(status: number | null, message = "", fields: Record<string, string[]> = {}) {
    super(message);
    this.name = "StoreProfileFailed";
    this.status = status;
    this.fields = fields;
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
    isHours(value.opening_hours)
  );
}

function failedResponse(status: number, body: unknown): StoreProfileFailed {
  const message = isRecord(body) && typeof body.message === "string" ? body.message : "";
  const fields: Record<string, string[]> = {};
  if (isRecord(body) && isRecord(body.fields)) {
    for (const [field, messages] of Object.entries(body.fields)) {
      if (Array.isArray(messages) && messages.every((message) => typeof message === "string")) {
        fields[field] = messages;
      }
    }
  }
  return new StoreProfileFailed(status, message, fields);
}

function profileRequest(
  language: StoreLanguage,
  changes?: ManagerStoreChanges,
  signal?: AbortSignal,
  accountId?: string,
): RequestInit {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Accept-Language": language,
  };
  if (changes) {
    headers["Content-Type"] = "application/json";
    headers["X-CSRFToken"] = csrfToken() ?? "";
    headers["X-Account-Id"] = accountId ?? "";
  }
  return {
    method: changes ? "PATCH" : "GET",
    headers,
    credentials: "same-origin",
    body: changes ? JSON.stringify(changes) : undefined,
    signal: signal ?? AbortSignal.timeout(15_000),
  };
}

async function requestProfile(
  language: StoreLanguage,
  changes?: ManagerStoreChanges,
  signal?: AbortSignal,
  accountId?: string,
): Promise<ManagerStoreProfile> {
  let response: Response;
  try {
    response = await fetch(
      "/api/store/profile/",
      profileRequest(language, changes, signal, accountId),
    );
  } catch {
    throw new StoreProfileFailed(null);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw failedResponse(response.status, body);
  if (!isProfile(body)) throw new StoreProfileFailed(response.status);
  return body;
}

export const getStoreProfile = (language: StoreLanguage, signal?: AbortSignal) =>
  requestProfile(language, undefined, signal);

export const updateStoreProfile = (
  changes: ManagerStoreChanges,
  language: StoreLanguage,
  accountId: string,
) => requestProfile(language, changes, undefined, accountId);
