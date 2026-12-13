// AI contribution: 50% or more AI-generated
import { expect, it, vi } from "vitest";

import { logger } from "../../shared/logger";
import { managerTeam } from "../../test/storeTeam";
import {
  getStoreTeam,
  inviteStoreTeam,
  removeStoreTeam,
  storeTeamKey,
  StoreTeamFailed,
} from "./teamApi";

const expected = { accountId: "manager-account", storeId: managerTeam.store_id };
const values = {
  first_name: " Sam ",
  last_name: " Exemple ",
  email: " sam@example.test ",
  role: "store_staff" as const,
};

it("sends only invite fields with CSRF, locale and captured account/store preconditions", async () => {
  const fetchMock = vi.fn(async () =>
    Response.json({ created: true, delivery: "pending" }, { status: 201 }),
  );
  vi.stubGlobal("fetch", fetchMock);
  document.cookie = "csrftoken=team-csrf; path=/";
  await inviteStoreTeam(
    { ...values, store: "other", password: "secret" } as typeof values,
    "fr",
    expected,
  );
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/store/team/",
    expect.objectContaining({
      method: "POST",
      credentials: "same-origin",
      body: JSON.stringify({
        first_name: "Sam",
        last_name: "Exemple",
        email: "sam@example.test",
        role: "store_staff",
      }),
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "Accept-Language": "fr",
        "X-CSRFToken": "team-csrf",
        "X-Account-Id": expected.accountId,
        "X-Store-Id": expected.storeId,
      },
    }),
  );
  document.cookie = "csrftoken=; Max-Age=0; path=/";
});

it("accepts a 204 removal without reading JSON and encodes the member target", async () => {
  const response = new Response(null, { status: 204 });
  const json = vi.spyOn(response, "json");
  const fetchMock = vi.fn(async () => response);
  vi.stubGlobal("fetch", fetchMock);
  await expect(removeStoreTeam("member/id", "en", expected)).resolves.toBeUndefined();
  expect(json).not.toHaveBeenCalled();
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/store/team/member%2Fid/",
    expect.objectContaining({
      method: "DELETE",
      body: undefined,
      headers: expect.objectContaining({
        "X-Account-Id": expected.accountId,
        "X-Store-Id": expected.storeId,
        "Accept-Language": "en",
      }),
    }),
  );
});

it("reads a typed roster and keeps account/store cache keys separate", async () => {
  const fetchMock = vi.fn(async () => Response.json(managerTeam));
  vi.stubGlobal("fetch", fetchMock);
  await expect(getStoreTeam("fr", undefined, expected)).resolves.toEqual(managerTeam);
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/store/team/",
    expect.objectContaining({
      method: "GET",
      headers: {
        Accept: "application/json",
        "Accept-Language": "fr",
        "X-Account-Id": expected.accountId,
        "X-Store-Id": expected.storeId,
      },
    }),
  );
  expect(storeTeamKey("one", "store")).not.toEqual(storeTeamKey("two", "store"));
  expect(storeTeamKey("one", "store")).not.toEqual(storeTeamKey("one", "other"));
});

it.each([401, 403, 404, 409, 500])(
  "preserves the API's %i refusal and machine code",
  async (status) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({ code: "store_changed", message: "Refused", fields: {} }, { status }),
      ),
    );
    await expect(getStoreTeam("fr")).rejects.toMatchObject({
      status,
      code: "store_changed",
      message: "Refused",
      responseLanguage: "fr",
    });
  },
);

it.each([200, 409])("logs malformed JSON once and preserves HTTP %i", async (status) => {
  const warning = vi.spyOn(logger, "warning").mockImplementation(() => {});
  try {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("<html>private response text</html>", { status })),
    );

    await expect(getStoreTeam("en", undefined, expected)).rejects.toMatchObject({
      name: "StoreTeamFailed",
      status,
      message: "",
    });
    expect(warning.mock.calls).toEqual([["store_team_response_invalid", { statusCode: status }]]);
  } finally {
    warning.mockRestore();
  }
});

it("keeps JSON read cancellation as a request failure without warning about the response", async () => {
  const caller = new AbortController();
  const response = Response.json(managerTeam);
  const warning = vi.spyOn(logger, "warning").mockImplementation(() => {});
  vi.spyOn(response, "json").mockImplementation(async () => {
    caller.abort();
    throw caller.signal.reason;
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response),
  );

  try {
    await expect(getStoreTeam("en", caller.signal)).rejects.toMatchObject({
      status: null,
      message: "",
    });
    expect(warning).not.toHaveBeenCalled();
  } finally {
    warning.mockRestore();
  }
});

it("keeps valid field errors and rejects malformed field entries exactly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      Response.json(
        {
          code: "validation_error",
          message: "Invalid",
          fields: { email: ["Choose another email"], role: 12, first_name: [null] },
        },
        { status: 400 },
      ),
    ),
  );
  const request = inviteStoreTeam(values, "fr", expected);
  await expect(request).rejects.toHaveProperty("status", 400);
  await expect(request).rejects.toHaveProperty("fields", { email: ["Choose another email"] });
});

it.each([
  null,
  { ...managerTeam, store_id: null },
  { ...managerTeam, invitable_roles: undefined },
  { ...managerTeam, invitable_roles: ["admin"] },
  { ...managerTeam, members: [{ ...managerTeam.members[0], can_remove: "yes" }] },
  { ...managerTeam, members: [{ ...managerTeam.members[0], role: "admin" }] },
])("refuses an invalid successful roster", async (body) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(body)),
  );
  await expect(getStoreTeam("fr")).rejects.toBeInstanceOf(StoreTeamFailed);
});

it("does not claim creation when the successful response lacks confirmation", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({}, { status: 201 })),
  );
  await expect(inviteStoreTeam(values, "fr", expected)).rejects.toMatchObject({ status: 201 });
});

function stalledFetch() {
  const fetchMock = vi.fn(
    (_input: RequestInfo | URL, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        const signal = init?.signal;
        if (signal?.aborted) reject(signal.reason);
        else signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

it("combines the query's cancellation with the fifteen-second timeout", async () => {
  const caller = new AbortController();
  const timeout = new AbortController();
  const timer = vi.spyOn(AbortSignal, "timeout").mockReturnValue(timeout.signal);
  const fetchMock = stalledFetch();
  const request = getStoreTeam("fr", caller.signal);
  const refusal = expect(request).rejects.toMatchObject({ status: null, message: "" });
  timeout.abort(new DOMException("timed out", "TimeoutError"));
  await refusal;
  expect(caller.signal.aborted).toBe(false);
  expect(fetchMock.mock.calls[0][1]?.signal?.aborted).toBe(true);
  expect(timer).toHaveBeenCalledWith(15_000);
  timer.mockRestore();
});

it("propagates query cancellation to the request", async () => {
  const caller = new AbortController();
  const fetchMock = stalledFetch();
  const request = getStoreTeam("en", caller.signal);
  const refusal = expect(request).rejects.toHaveProperty("status", null);
  caller.abort();
  await refusal;
  expect(fetchMock.mock.calls[0][1]?.signal?.aborted).toBe(true);
});
