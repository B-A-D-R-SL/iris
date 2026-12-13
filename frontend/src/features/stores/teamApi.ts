// AI contribution: 50% or more AI-generated
/** Own-store team requests; the API authorizes membership and every removal. */
import { csrfToken } from "../../shared/api/csrf";
import type { components } from "../../shared/api/generated";
import { logger } from "../../shared/logger";

export type StoreTeam = components["schemas"]["StoreTeam"];
export type StoreTeamMember = components["schemas"]["StoreTeamMember"];
export type StoreTeamInvitation = components["schemas"]["StoreTeamInvitation"];
export type StoreTeamRole = StoreTeamInvitation["role"];
export type TeamLanguage = "fr" | "en";
export interface TeamIdentity {
  accountId: string;
  storeId: string;
}
type TeamReadIdentity = { accountId: string; storeId: string | null };
interface TeamRequest {
  method?: "POST" | "DELETE";
  expected?: TeamReadIdentity;
  body?: StoreTeamInvitation;
}
const TEAM = "/api/store/team/";

export const storeTeamKey = (accountId: string, storeId: string | null) =>
  ["store-team", accountId, storeId] as const;
export type StoreTeamKey = ReturnType<typeof storeTeamKey>;

export class StoreTeamFailed extends Error {
  readonly status: number | null;
  readonly fields: Record<string, string[]>;
  readonly code: string;
  readonly responseLanguage?: TeamLanguage;
  constructor(
    status: number | null,
    message = "",
    fields: Record<string, string[]> = {},
    code = "",
    responseLanguage?: TeamLanguage,
  ) {
    super(message);
    this.name = "StoreTeamFailed";
    this.status = status;
    this.fields = fields;
    this.code = code;
    this.responseLanguage = responseLanguage;
  }
}

const record = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function isStoreTeamRole(value: unknown): value is StoreTeamRole {
  return value === "store_staff" || value === "store_manager";
}

function isMember(value: unknown): value is StoreTeamMember {
  return (
    record(value) &&
    ["id", "first_name", "last_name", "email"].every((key) => typeof value[key] === "string") &&
    isStoreTeamRole(value.role) &&
    typeof value.can_remove === "boolean"
  );
}

function refusal(status: number, body: unknown, language: TeamLanguage): StoreTeamFailed {
  const fields: Record<string, string[]> = {};
  if (record(body) && record(body.fields)) {
    for (const [field, messages] of Object.entries(body.fields)) {
      if (Array.isArray(messages) && messages.every((message) => typeof message === "string")) {
        fields[field] = messages;
      }
    }
  }
  return new StoreTeamFailed(
    status,
    record(body) && typeof body.message === "string" ? body.message : "",
    fields,
    record(body) && typeof body.code === "string" ? body.code : "",
    language,
  );
}

function requestOptions(
  language: TeamLanguage,
  signal: AbortSignal,
  request?: TeamRequest,
): RequestInit {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Accept-Language": language,
  };
  if (request?.method) {
    headers["X-CSRFToken"] = csrfToken() ?? "";
  }
  if (request?.body) headers["Content-Type"] = "application/json";
  if (request?.expected) headers["X-Account-Id"] = request.expected.accountId;
  if (request?.expected?.storeId) headers["X-Store-Id"] = request.expected.storeId;
  return {
    method: request?.method ?? "GET",
    credentials: "same-origin",
    headers,
    signal,
    body: request?.body ? JSON.stringify(request.body) : undefined,
  };
}

async function requestTeam(
  path: string,
  language: TeamLanguage,
  signal?: AbortSignal,
  request?: TeamRequest,
) {
  const timeout = AbortSignal.timeout(15_000);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  let response: Response;
  let body: unknown;
  try {
    response = await fetch(path, requestOptions(language, combined, request));
    body =
      response.status === 204
        ? null
        : await response.json().catch((error: unknown) => {
            if (combined.aborted) throw error;
            logger.warning("store_team_response_invalid", { statusCode: response.status });
            return null;
          });
  } catch {
    throw new StoreTeamFailed(null);
  }
  if (!response.ok) throw refusal(response.status, body, language);
  return { status: response.status, body };
}

export async function getStoreTeam(
  language: TeamLanguage,
  signal?: AbortSignal,
  expected?: TeamReadIdentity,
): Promise<StoreTeam> {
  const { status, body } = await requestTeam(TEAM, language, signal, { expected });
  if (
    status !== 200 ||
    !record(body) ||
    typeof body.store_id !== "string" ||
    !Array.isArray(body.invitable_roles) ||
    !body.invitable_roles.every(isStoreTeamRole) ||
    !Array.isArray(body.members) ||
    !body.members.every(isMember)
  )
    throw new StoreTeamFailed(status);
  return body as StoreTeam;
}

export async function inviteStoreTeam(
  values: StoreTeamInvitation,
  language: TeamLanguage,
  expected: TeamIdentity,
) {
  const body: StoreTeamInvitation = {
    first_name: values.first_name.trim(),
    last_name: values.last_name.trim(),
    email: values.email.trim(),
    role: values.role,
  };
  const result = await requestTeam(TEAM, language, undefined, { method: "POST", expected, body });
  if (result.status !== 201 || !record(result.body) || result.body.created !== true) {
    throw new StoreTeamFailed(result.status);
  }
}

export async function removeStoreTeam(
  memberId: string,
  language: TeamLanguage,
  expected: TeamIdentity,
) {
  const result = await requestTeam(`${TEAM}${encodeURIComponent(memberId)}/`, language, undefined, {
    method: "DELETE",
    expected,
  });
  if (result.status !== 204) throw new StoreTeamFailed(result.status);
}
