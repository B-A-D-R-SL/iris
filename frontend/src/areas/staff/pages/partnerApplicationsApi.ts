// AI contribution: 50% or more AI-generated
import { csrfToken } from "../../../shared/api/csrf";
import type { components } from "../../../shared/api/generated";
import { logger } from "../../../shared/logger";

export type Application = components["schemas"]["StaffPartnerApplication"];
type Page = components["schemas"]["PaginatedStaffPartnerApplicationList"];
export type Decision = "approve" | "reject";
const endpoint = "/api/staff/partner-applications/";

export class DecisionFailed extends Error {
  readonly status: number;

  constructor(status: number, message = "") {
    super(message);
    this.name = "DecisionFailed";
    this.status = status;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Read public client-error messages; server failures use translated fallback text. */
async function decisionFailure(response: Response): Promise<DecisionFailed> {
  if (![400, 403, 404, 409].includes(response.status)) return new DecisionFailed(response.status);
  let data: unknown;
  try {
    data = await response.json();
  } catch {
    logger.warning("partner_application_response_invalid");
    return new DecisionFailed(response.status);
  }
  if (
    !isRecord(data) ||
    typeof data.code !== "string" ||
    typeof data.message !== "string" ||
    !isRecord(data.fields)
  ) {
    logger.warning("partner_application_response_invalid");
    return new DecisionFailed(response.status);
  }
  const messages = Object.values(data.fields).flatMap((value) =>
    Array.isArray(value) && value.every((message) => typeof message === "string")
      ? value.filter((message: string) => message.trim())
      : [],
  );
  return new DecisionFailed(response.status, messages.join(" ") || data.message);
}

export async function listApplications(status: string, page: number): Promise<Page> {
  const params = new URLSearchParams({ page: String(page) });
  if (status) params.set("status", status);
  const response = await fetch(`${endpoint}?${params}`, { credentials: "same-origin" });
  if (!response.ok) throw new Error("Unable to load applications");
  return response.json() as Promise<Page>;
}
export async function decide(
  application: Application,
  decision: Decision,
  reason: string,
  language: string,
) {
  const token = csrfToken();
  // Django's locale cookie takes precedence over Accept-Language.
  document.cookie = `django_language=${language}; Path=/; SameSite=Lax`;
  const response = await fetch(`${endpoint}${encodeURIComponent(application.id)}/${decision}/`, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "Accept-Language": language,
      ...(token ? { "X-CSRFToken": token } : {}),
    },
    body: JSON.stringify(decision === "reject" ? { reason: reason.trim() } : {}),
  });
  if (!response.ok) throw await decisionFailure(response);
  return response.json() as Promise<Application>;
}
