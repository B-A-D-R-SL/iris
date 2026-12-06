// AI contribution: 50% or more AI-generated
/** US-02 online signup and email confirmation through allauth's browser API. */
import { sendAuthRequest } from "../../shared/auth/api";
import { logger } from "../../shared/logger";
import { PASSWORD_POLICY_CODES } from "./passwordReset";

export interface SignUpInput {
  email: string;
  password: string;
  preferredLanguage: "fr" | "en";
  acceptTerms: boolean;
}

export type SignUpErrorCode =
  "invalidEmail" | "weakPassword" | "termsRequired" | "invalidLink" | "rateLimited" | "unavailable";

export class SignUpError extends Error {
  readonly code: SignUpErrorCode;

  constructor(code: SignUpErrorCode) {
    super(code);
    this.code = code;
    this.name = "SignUpError";
  }
}

/** "signedIn": this browser now has the session; "confirmed": the person signs in next. */
export type ConfirmResult = "signedIn" | "confirmed";

interface Answer {
  status: number;
  body: Record<string, unknown>;
}

function record(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

/** Post to allauth; a network failure or a body that is not JSON answers status 0. */
async function post(path: string, payload: object, language: string): Promise<Answer> {
  const locale = language === "en" ? "en" : "fr";
  // Django reads this cookie before Accept-Language, so keep both in step.
  document.cookie = `django_language=${locale}; Path=/; SameSite=Lax`;
  try {
    const response = await sendAuthRequest("POST", path, locale, payload);
    if (response.status === 429) return { status: 429, body: {} };
    return { status: response.status, body: record(await response.json()) };
  } catch {
    return { status: 0, body: {} };
  }
}

/** The same answer for a new and an existing email: confirm it before signing in. */
function verificationPending(answer: Answer): boolean {
  const flows = record(answer.body.data).flows;
  return (
    answer.status === 401 &&
    Array.isArray(flows) &&
    flows.some((flow) => record(flow).id === "verify_email" && record(flow).is_pending === true)
  );
}

function signUpFailure(answer: Answer): SignUpErrorCode {
  if (answer.status === 429) return "rateLimited";
  const errors = answer.status === 400 ? answer.body.errors : null;
  if (!Array.isArray(errors)) return "unavailable";
  const fields = errors.map(record);
  const has = (param: string, codes?: Set<string>) =>
    fields.some((field) => field.param === param && (!codes || codes.has(String(field.code))));
  if (has("email")) return "invalidEmail";
  if (has("password", PASSWORD_POLICY_CODES)) return "weakPassword";
  if (has("accept_terms")) return "termsRequired";
  return "unavailable";
}

export async function signUp(input: SignUpInput, language: string): Promise<void> {
  const answer = await post(
    "/signup",
    {
      email: input.email,
      password: input.password,
      preferred_language: input.preferredLanguage,
      accept_terms: input.acceptTerms,
    },
    language,
  );
  if (verificationPending(answer)) return;
  const code = signUpFailure(answer);
  if (code === "unavailable") logger.error("signup_failed_unexpectedly");
  throw new SignUpError(code);
}

const CONFIRM_FAILURES: Partial<Record<number, SignUpErrorCode>> = {
  400: "invalidLink",
  429: "rateLimited",
};

export async function confirmEmail(key: string, language: string): Promise<ConfirmResult> {
  const answer = await post("/email/verify", { key }, language);
  const authenticated = record(answer.body.meta).is_authenticated;
  if (answer.status === 200 && authenticated === true) return "signedIn";
  if (answer.status === 401 && authenticated === false) return "confirmed";
  const code = CONFIRM_FAILURES[answer.status] ?? "unavailable";
  if (code === "unavailable") logger.error("email_confirmation_failed_unexpectedly");
  throw new SignUpError(code);
}
