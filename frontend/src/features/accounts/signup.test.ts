// AI contribution: 50% or more AI-generated
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { confirmEmail, signUp, type SignUpInput } from "./signup";

const AUTH = "/api/auth/browser/v1/auth";
const input: SignUpInput = {
  email: "new-applicant@example.invalid",
  password: "  Uncommon-secret-9146!  ",
  preferredLanguage: "fr",
  acceptTerms: true,
};
const pending = {
  status: 401,
  data: { flows: [{ id: "login" }, { id: "verify_email", is_pending: true }] },
  meta: { is_authenticated: false },
};

function respond(body: unknown, status: number) {
  const fetchMock = vi.fn(async () => Response.json(body, { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function invalid(param: string, code: string) {
  return { status: 400, errors: [{ param, code, message: "server text" }] };
}

beforeEach(() => {
  document.cookie = "csrftoken=signup-test; Path=/";
});

afterEach(() => {
  vi.restoreAllMocks();
});

it("signs up with the four fields, the CSRF token and the page language", async () => {
  const fetchMock = respond(pending, 401);
  await expect(signUp(input, "en")).resolves.toBeUndefined();
  expect(fetchMock).toHaveBeenCalledWith(`${AUTH}/signup`, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      "Accept-Language": "en",
      "Content-Type": "application/json",
      "X-CSRFToken": "signup-test",
    },
    body: JSON.stringify({
      email: input.email,
      password: input.password,
      preferred_language: "fr",
      accept_terms: true,
    }),
  });
  expect(document.cookie).toContain("django_language=en");
});

it.each([
  [invalid("email", "invalid"), 400, "invalidEmail"],
  [invalid("password", "password_too_common"), 400, "weakPassword"],
  [invalid("password", "password_too_similar"), 400, "weakPassword"],
  [invalid("accept_terms", "terms_required"), 400, "termsRequired"],
  [invalid("preferred_language", "invalid_choice"), 400, "unavailable"],
  [{ status: 400, errors: "email" }, 400, "unavailable"],
  [{ status: 409 }, 409, "unavailable"],
  [{ status: 429 }, 429, "rateLimited"],
  [{ ...pending, data: { flows: [{ id: "verify_email" }] } }, 401, "unavailable"],
  [{ status: 200, meta: { is_authenticated: true } }, 200, "unavailable"],
])("classifies a signup answer %j (HTTP %s) as %s", async (body, status, code) => {
  respond(body, status);
  await expect(signUp(input, "fr")).rejects.toMatchObject({ code });
});

it("logs an unexpected signup answer without personal data", async () => {
  const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
  respond({ status: 409 }, 409);
  await expect(signUp(input, "fr")).rejects.toMatchObject({ code: "unavailable" });
  const [[entry]] = error.mock.calls as [[string]];
  expect(JSON.parse(entry)).toMatchObject({ event: "signup_failed_unexpectedly" });
  expect(entry).not.toContain(input.email);
});

it("does not log an answer the form explains", async () => {
  const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
  respond(invalid("accept_terms", "terms_required"), 400);
  await expect(signUp(input, "fr")).rejects.toMatchObject({ code: "termsRequired" });
  expect(error).not.toHaveBeenCalled();
});

it("maps a network failure without keeping its text", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("internal detail")));
  await expect(signUp(input, "fr")).rejects.toMatchObject({
    code: "unavailable",
    message: "unavailable",
  });
});

it("confirms an email and posts only the key", async () => {
  const fetchMock = respond({ status: 200, meta: { is_authenticated: true } }, 200);
  await expect(confirmEmail("key:abc", "fr")).resolves.toBe("signedIn");
  expect(fetchMock).toHaveBeenCalledWith(
    `${AUTH}/email/verify`,
    expect.objectContaining({ body: JSON.stringify({ key: "key:abc" }) }),
  );
});

it("reports a confirmation from another browser as confirmed but signed out", async () => {
  respond({ status: 401, data: { flows: [] }, meta: { is_authenticated: false } }, 401);
  await expect(confirmEmail("key:abc", "fr")).resolves.toBe("confirmed");
});

it.each([
  [{ status: 400, errors: [{ param: "key", code: "invalid_or_expired_key" }] }, 400, "invalidLink"],
  [{ status: 429 }, 429, "rateLimited"],
  [{ status: 409 }, 409, "unavailable"],
  [{ status: 200, meta: { is_authenticated: false } }, 200, "unavailable"],
  [{ status: 401, meta: {} }, 401, "unavailable"],
])("classifies a confirmation answer %j (HTTP %s) as %s", async (body, status, code) => {
  respond(body, status);
  await expect(confirmEmail("key:abc", "fr")).rejects.toMatchObject({ code });
});

it("logs an unexpected confirmation answer", async () => {
  const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  await expect(confirmEmail("key:abc", "fr")).rejects.toMatchObject({ code: "unavailable" });
  const [[entry]] = error.mock.calls as [[string]];
  expect(JSON.parse(entry)).toMatchObject({ event: "email_confirmation_failed_unexpectedly" });
  expect(entry).not.toContain("key:abc");
});
