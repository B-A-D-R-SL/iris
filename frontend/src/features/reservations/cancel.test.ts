// AI contribution: 50% or more AI-generated
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  CancelFailed,
  cancelReservation,
  changedKey,
  finalRefusalKey,
  isSignedOut,
} from "./cancel";
import type { HistoryEntry } from "./history";

const ID = "00000000-0000-4000-8000-000000000301";

function mockFetch(response: Response) {
  const fetchMock = vi.fn<typeof fetch>(async () => response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  document.cookie = "csrftoken=; max-age=0";
});

describe("cancelReservation (US-43)", () => {
  it("posts to the reservation with the CSRF token and returns the answer", async () => {
    document.cookie = "csrftoken=token-123";
    const answer = { id: ID, status: "cancelled", late_cancel: true };
    const fetchMock = mockFetch(Response.json(answer));

    await expect(cancelReservation(ID)).resolves.toEqual(answer);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`/api/reservations/${ID}/cancel/`);
    expect(init).toMatchObject({ method: "POST", headers: { "X-CSRFToken": "token-123" } });
  });

  it.each([
    ["is empty", {}],
    ["is not an object", null],
    ["is about another reservation", { id: "other", status: "cancelled", late_cancel: false }],
    ["has another status", { id: ID, status: "reserved", late_cancel: false }],
    ["does not say whether it was late", { id: ID, status: "cancelled" }],
  ])("does not claim success when a 200 %s", async (_case, answer) => {
    mockFetch(Response.json(answer));
    await expect(cancelReservation(ID)).rejects.toMatchObject({
      status: 200,
      code: "unexpected_response",
    });
  });

  it("reports the server's refusal code", async () => {
    mockFetch(Response.json({ code: "window_ended", message: "…", fields: {} }, { status: 409 }));
    await expect(cancelReservation(ID)).rejects.toMatchObject({
      status: 409,
      code: "window_ended",
    });
  });

  it("gives a generic code when the answer is not JSON", async () => {
    mockFetch(new Response("<html>", { status: 502 }));
    await expect(cancelReservation(ID)).rejects.toMatchObject({
      status: 502,
      code: "request_refused",
    });
  });
});

describe("isSignedOut", () => {
  it.each([
    ["a 401", new CancelFailed(401, "not_authenticated"), true],
    ["a 403", new CancelFailed(403, "permission_denied"), false],
    ["a lost connection", new TypeError("Failed to fetch"), false],
  ])("after %s", (_case, error, expected) => {
    expect(isSignedOut(error)).toBe(expected);
  });
});

describe("changedKey", () => {
  it.each([
    ["picked_up", false, "reservation.cancel.alreadyPickedUp"],
    ["cancelled", false, "reservation.cancel.alreadyCancelled"],
    ["cancelled_by_store", false, "reservation.cancel.alreadyCancelled"],
    ["no_show", false, "reservation.cancel.windowEnded"],
    // Not closed yet, but its window has ended.
    ["reserved", false, "reservation.cancel.windowEnded"],
    ["reserved", true, null],
  ] as const)("for %s, upcoming %s", (status, upcoming, key) => {
    expect(changedKey({ status, upcoming } as HistoryEntry)).toBe(key);
  });

  it("says a reservation that is no longer listed was not found", () => {
    expect(changedKey(undefined)).toBe("reservation.cancel.unknown");
  });
});

describe("finalRefusalKey", () => {
  it.each([
    ["unknown_reservation", "reservation.cancel.unknown"],
    ["already_picked_up", "reservation.cancel.alreadyPickedUp"],
    ["already_cancelled", "reservation.cancel.alreadyCancelled"],
    ["window_ended", "reservation.cancel.windowEnded"],
  ])("explains %s", (code, key) => {
    expect(finalRefusalKey(new CancelFailed(409, code))).toBe(key);
  });

  it.each([
    ["a server error", new CancelFailed(500, "request_refused")],
    ["an inherited property name", new CancelFailed(409, "toString")],
    ["a lost connection", new TypeError("Failed to fetch")],
  ])("lets the household try again after %s", (_case, error) => {
    expect(finalRefusalKey(error)).toBeNull();
  });
});
