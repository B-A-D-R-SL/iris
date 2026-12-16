// AI contribution: 50% or more AI-generated
/**
 * POST /api/reservations/{id}/cancel/ (US-43). The server decides whether the
 * reservation can still be cancelled and whether it counts as late; this client
 * sends the request and says what went wrong.
 */
import { csrfToken } from "../../shared/api/csrf";
import type { components } from "../../shared/api/generated";
import type { HistoryEntry } from "./history";

export type CancelledReservation = components["schemas"]["CancelledReservation"];

/** The server refused, or answered something unexpected. */
export class CancelFailed extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string) {
    super(`Reservation not cancelled: ${status} ${code}`);
    this.name = "CancelFailed";
    this.status = status;
    this.code = code;
  }
}

/** Whether the answer confirms that this reservation is cancelled. */
function confirms(value: unknown, reservationId: string): value is CancelledReservation {
  if (typeof value !== "object" || value === null) return false;
  const { id, status, late_cancel: late } = value as Record<string, unknown>;
  return id === reservationId && status === "cancelled" && typeof late === "boolean";
}

/** Cancels one of the signed-in household's reservations. */
export async function cancelReservation(reservationId: string): Promise<CancelledReservation> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = csrfToken();
  if (token) headers["X-CSRFToken"] = token;
  const response = await fetch(`/api/reservations/${reservationId}/cancel/`, {
    method: "POST",
    headers,
    credentials: "same-origin",
  });
  const answer: unknown = await response.json().catch(() => null);
  if (response.ok) {
    if (confirms(answer, reservationId)) return answer;
    throw new CancelFailed(response.status, "unexpected_response");
  }

  const error = answer as { code?: unknown } | null;
  const code = typeof error?.code === "string" ? error.code : "request_refused";
  throw new CancelFailed(response.status, code);
}

/** The session ended: only signing in again helps, not another try. */
export function isSignedOut(error: unknown): boolean {
  return error instanceof CancelFailed && error.status === 401;
}

// Trying again cannot change these answers.
const FINAL_REFUSALS: Record<string, string> = {
  unknown_reservation: "reservation.cancel.unknown",
  already_picked_up: "reservation.cancel.alreadyPickedUp",
  already_cancelled: "reservation.cancel.alreadyCancelled",
  window_ended: "reservation.cancel.windowEnded",
};

/**
 * The message key when the reservation cannot be cancelled any more, or null
 * when trying again may work (a lost connection, a server error).
 */
export function finalRefusalKey(error: unknown): string | null {
  if (!(error instanceof CancelFailed) || !Object.hasOwn(FINAL_REFUSALS, error.code)) return null;
  return FINAL_REFUSALS[error.code];
}

// Why the server no longer lists a reservation as upcoming, by its status.
const CHANGES: Partial<Record<HistoryEntry["status"], string>> = {
  picked_up: "reservation.cancel.alreadyPickedUp",
  cancelled: "reservation.cancel.alreadyCancelled",
  cancelled_by_store: "reservation.cancel.alreadyCancelled",
};

/**
 * The message key when the reservations, read again, show that this one can no
 * longer be cancelled (or no longer list it), or null while it is upcoming.
 */
export function changedKey(entry: HistoryEntry | undefined): string | null {
  if (!entry) return "reservation.cancel.unknown";
  if (entry.upcoming) return null;
  return CHANGES[entry.status] ?? "reservation.cancel.windowEnded";
}
