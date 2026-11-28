// AI contribution: 50% or more AI-generated
import { describe, expect, it, vi } from "vitest";

import { managerProfile } from "../../test/storeProfile";
import {
  getStoreProfile,
  storeProfileKey,
  StoreProfileFailed,
  updateStoreProfile,
} from "./profileApi";

describe("manager profile requests", () => {
  it("reads the session's profile and writes with CSRF, locale and the captured account", async () => {
    const fetchMock = vi.fn(async () => Response.json(managerProfile));
    vi.stubGlobal("fetch", fetchMock);
    document.cookie = "csrftoken=profile-csrf; path=/";
    const signal = new AbortController().signal;
    await expect(getStoreProfile("fr", signal)).resolves.toEqual(managerProfile);
    expect(fetchMock.mock.calls[0]).toEqual([
      "/api/store/profile/",
      expect.objectContaining({
        method: "GET",
        credentials: "same-origin",
        signal,
        headers: { Accept: "application/json", "Accept-Language": "fr" },
      }),
    ]);
    await updateStoreProfile({ email: "new@commerce.example" }, "en", "captured-account");
    expect(fetchMock.mock.calls[1]).toEqual([
      "/api/store/profile/",
      expect.objectContaining({
        method: "PATCH",
        credentials: "same-origin",
        body: '{"email":"new@commerce.example"}',
        headers: expect.objectContaining({
          "X-CSRFToken": "profile-csrf",
          "X-Account-Id": "captured-account",
          "Accept-Language": "en",
        }),
      }),
    ]);
    document.cookie = "csrftoken=; Max-Age=0; path=/";
  });

  it("keeps cache identities separate for different accounts and stores", () => {
    expect(storeProfileKey("account-a", "store-a")).not.toEqual(
      storeProfileKey("account-b", "store-a"),
    );
    expect(storeProfileKey("account-a", "store-a")).not.toEqual(
      storeProfileKey("account-a", "store-b"),
    );
  });

  it.each([401, 403, 404, 409, 500])("preserves a %i refusal", async (status) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({ code: "refused", message: "Refused", fields: {} }, { status }),
      ),
    );
    await expect(getStoreProfile("fr")).rejects.toMatchObject({ status, message: "Refused" });
  });

  it("keeps typed field errors while ignoring malformed error fields", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json(
          {
            message: "Invalid",
            fields: { phone: ["Invalid phone"], email: 123, opening_hours: [null] },
          },
          { status: 400 },
        ),
      ),
    );
    await expect(updateStoreProfile({ phone: "invalid" }, "fr", "account")).rejects.toMatchObject({
      status: 400,
      fields: { phone: ["Invalid phone"] },
    });
  });

  it.each([
    null,
    { ...managerProfile, opening_hours: { mon: "invalid" } },
    { ...managerProfile, phone: null },
  ])("refuses an unreadable successful response", async (body) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json(body)),
    );
    await expect(getStoreProfile("fr")).rejects.toBeInstanceOf(StoreProfileFailed);
  });

  it("represents a lost connection without exposing a technical message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Network unavailable");
      }),
    );
    await expect(getStoreProfile("fr")).rejects.toMatchObject({ status: null, message: "" });
  });
});
