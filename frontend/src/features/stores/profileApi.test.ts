// AI contribution: 50% or more AI-generated
import { expect, it, vi } from "vitest";

import { managerProfile } from "../../test/storeProfile";
import {
  getStoreProfile,
  storeProfileKey,
  StoreProfileFailed,
  updateStoreProfile,
} from "./profileApi";

const expected = {
  accountId: "captured-account",
  storeId: managerProfile.id,
  openingHoursVersion: managerProfile.opening_hours_version,
};

it("reads the session's profile and writes with CSRF, locale and the captured account and store", async () => {
  const fetchMock = vi.fn(async () => Response.json(managerProfile));
  vi.stubGlobal("fetch", fetchMock);
  document.cookie = "csrftoken=profile-csrf; path=/";
  await expect(getStoreProfile("fr", new AbortController().signal)).resolves.toEqual(
    managerProfile,
  );
  expect(fetchMock.mock.calls[0]).toEqual([
    "/api/store/profile/",
    expect.objectContaining({
      method: "GET",
      credentials: "same-origin",
      headers: { Accept: "application/json", "Accept-Language": "fr" },
    }),
  ]);
  await updateStoreProfile({ email: "new@commerce.example" }, "en", expected);
  expect(fetchMock.mock.calls[1]).toEqual([
    "/api/store/profile/",
    expect.objectContaining({
      method: "PATCH",
      credentials: "same-origin",
      body: '{"email":"new@commerce.example"}',
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": "profile-csrf",
        "X-Account-Id": expected.accountId,
        "X-Store-Id": expected.storeId,
        "Accept-Language": "en",
      },
    }),
  ]);
  document.cookie = "csrftoken=; Max-Age=0; path=/";
});

it("includes the captured schedule version when replacing opening hours", async () => {
  const fetchMock = vi.fn<(input: string, init: RequestInit) => Promise<Response>>(async () =>
    Response.json(managerProfile),
  );
  vi.stubGlobal("fetch", fetchMock);
  const { mon, tue, wed, thu, fri, sat, sun } = managerProfile.opening_hours;
  const opening_hours = { mon, tue, wed, thu, fri, sat, sun };

  await updateStoreProfile({ opening_hours }, "en", expected);

  expect(fetchMock.mock.calls[0][1].headers).toMatchObject({
    "X-Opening-Hours-Version": expected.openingHoursVersion,
  });
  expect(fetchMock.mock.calls[0][1].body).toBe(JSON.stringify({ opening_hours }));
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
  await expect(getStoreProfile("fr")).rejects.toMatchObject({
    status,
    code: "refused",
    message: "Refused",
  });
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
  const request = updateStoreProfile({ phone: "invalid" }, "fr", expected);
  await expect(request).rejects.toHaveProperty("status", 400);
  await expect(request).rejects.toHaveProperty("fields", { phone: ["Invalid phone"] });
});

it.each([
  null,
  { ...managerProfile, opening_hours: { mon: "invalid" } },
  { ...managerProfile, opening_hours_version: null },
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

function abortableRead(signal: AbortSignal): Promise<never> {
  return new Promise((_resolve, reject) => {
    const abort = () => reject(signal.reason);
    if (signal.aborted) abort();
    else signal.addEventListener("abort", abort, { once: true });
  });
}

it("still cancels an in-flight read when the query cancels", async () => {
  const caller = new AbortController();
  vi.stubGlobal(
    "fetch",
    vi.fn((_input: string, { signal }: { signal: AbortSignal }) => abortableRead(signal)),
  );

  const refused = expect(getStoreProfile("fr", caller.signal)).rejects.toMatchObject({
    status: null,
  });
  caller.abort();
  await refused;
});

it.each(["headers", "body"])(
  "times out a read stalled on %s even with a query signal",
  async (stage) => {
    vi.useFakeTimers();
    const timeout = vi.spyOn(AbortSignal, "timeout").mockImplementation((delay) => {
      const controller = new AbortController();
      setTimeout(() => controller.abort(new DOMException("Timed out", "TimeoutError")), delay);
      return controller.signal;
    });
    try {
      const caller = new AbortController();
      vi.stubGlobal(
        "fetch",
        vi.fn(async (_input: string, { signal }: { signal: AbortSignal }) =>
          stage === "headers" ? abortableRead(signal) : { json: () => abortableRead(signal) },
        ),
      );

      const refused = expect(getStoreProfile("fr", caller.signal)).rejects.toMatchObject({
        status: null,
      });
      expect(timeout).toHaveBeenCalledWith(15_000);
      await vi.advanceTimersByTimeAsync(15_000);
      await refused;
      expect(caller.signal.aborted).toBe(false);
    } finally {
      timeout.mockRestore();
      vi.useRealTimers();
    }
  },
);
