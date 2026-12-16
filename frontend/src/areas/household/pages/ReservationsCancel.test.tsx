// AI contribution: 50% or more AI-generated
/** Cancelling from "Mes réservations" (US-43), following Figma H3. */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../../../app/App";
import type { HistoryEntry } from "../../../features/reservations/history";
import i18n from "../../../shared/i18n";
import { expectNoAxeViolations, renderWithProviders } from "../../../test/render";
import {
  cancelRequests,
  entry,
  historyPage,
  historyRequests,
  mockHistoryApi,
  pickedUp,
} from "./testReservations";

const BREAD = "Pains de la veille × 1";
const CANCEL = "Annuler la réservation";
const KEEP = "Garder ma réservation";

const refuse = (code: string, status = 409) =>
  Response.json({ code, message: "server text", fields: {} }, { status });

/** A small fake server: cancelling moves the reservation to the history. */
function mockServer(reservation: HistoryEntry = entry(), late = reservation.pickup_started) {
  let current = reservation;
  return mockHistoryApi(
    () => historyPage([current, pickedUp()]),
    (id) => {
      current = { ...current, status: "cancelled", upcoming: false, pickup_code: null };
      return Response.json({ id, status: "cancelled", late_cancel: late });
    },
  );
}

/** Opens the page, then the dialog from the bread reservation. */
async function askToCancel() {
  const view = renderWithProviders(<App />, { route: "/reservations" });
  const bread = await screen.findByRole("article", { name: BREAD });
  const button = within(bread).getByRole("button", { name: `${CANCEL} : ${BREAD}` });
  await userEvent.click(button);
  return { ...view, button, dialog: await screen.findByRole("dialog") };
}

const press = (dialog: HTMLElement, name: string) =>
  userEvent.click(within(dialog).getByRole("button", { name }));

beforeEach(() => {
  // Thursday 12 November 2026, 09:00 in Montreal; the bread is picked up 16 h – 18 h.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-11-12T14:00:00Z"));
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Cancel a reservation (US-43)", () => {
  // Acceptance criterion 1, as the household sees it.
  it("asks first, then says the units are offered again and moves the card to the history", async () => {
    const fetchMock = mockServer();
    const { dialog } = await askToCancel();

    expect(dialog).toHaveAccessibleName("Annuler cette réservation?");
    expect(dialog).toHaveTextContent(
      "« Pains de la veille × 1 » sera offert à un autre foyer. La cueillette n'a pas commencé : aucun avertissement.",
    );
    expect(cancelRequests(fetchMock)).toEqual([]);
    await expectNoAxeViolations(document.body);

    await press(dialog, CANCEL);

    const done = await screen.findByRole("status");
    expect(done).toHaveTextContent("Réservation annulée");
    expect(done).toHaveTextContent(
      "« Pains de la veille » est de nouveau offert aux autres foyers.",
    );
    expect(done).not.toHaveTextContent("annulation tardive");
    expect(done.parentElement).toHaveFocus();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(cancelRequests(fetchMock)).toEqual([entry().id]);
    const bread = screen.getByRole("article", { name: BREAD });
    expect(await within(bread).findByText("Annulée")).toBeVisible();
    expect(within(bread).queryByRole("button")).toBeNull();
    expect(screen.getByRole("heading", { name: "Aucune réservation en cours" })).toBeVisible();
    // On arrival, when asking, and once cancelled.
    expect(historyRequests(fetchMock)).toHaveLength(3);
    await expectNoAxeViolations(document.body);
  });

  // Acceptance criterion 2, as the household sees it.
  it("says it is noted as late, without a warning, once the server says pickup started", async () => {
    // This device's clock still reads 9 h, before the window: the server decides.
    const fetchMock = mockServer(entry({ pickup_started: true }));
    const { dialog } = await askToCancel();

    expect(dialog).toHaveAccessibleName("Annuler maintenant?");
    expect(dialog).toHaveTextContent(
      "La cueillette de « Pains de la veille » a commencé à 16 h. Vous pouvez quand même annuler : ce sera noté comme annulation tardive, sans avertissement.",
    );
    await press(dialog, CANCEL);

    const done = await screen.findByRole("status");
    expect(done).toHaveTextContent("Réservation annulée");
    expect(done).toHaveTextContent(
      "La cueillette avait commencé : c'est noté comme annulation tardive, sans avertissement.",
    );
    expect(cancelRequests(fetchMock)).toHaveLength(1);
  });

  it("shows the reservation as cancelled even when reading the list again fails", async () => {
    let cancelled = false;
    const fetchMock = mockHistoryApi(
      () => (cancelled ? new Response(null, { status: 503 }) : historyPage([entry()])),
      (id) => {
        cancelled = true;
        return Response.json({ id, status: "cancelled", late_cancel: false });
      },
    );
    const { dialog } = await askToCancel();
    await press(dialog, CANCEL);

    expect(await screen.findByRole("status")).toHaveTextContent("Réservation annulée");
    await waitFor(() => expect(historyRequests(fetchMock)).toHaveLength(3));
    const bread = screen.getByRole("article", { name: BREAD });
    expect(within(bread).getByText("Annulée")).toBeVisible();
    // No code, no QR code and no cancel button.
    expect(bread).not.toHaveTextContent("K7M2QX");
    expect(within(bread).queryByRole("button")).toBeNull();
    expect(screen.getByRole("heading", { name: "Aucune réservation en cours" })).toBeVisible();
  });

  it("asks the server again when opened, in case pickup started since the page loaded", async () => {
    let started = false;
    mockHistoryApi(() => historyPage([entry({ pickup_started: started })]));
    renderWithProviders(<App />, { route: "/reservations" });
    const button = await screen.findByRole("button", { name: `${CANCEL} : ${BREAD}` });
    started = true;
    await userEvent.click(button);

    expect(await screen.findByRole("dialog", { name: "Annuler maintenant?" })).toBeVisible();
  });

  it.each([
    [
      "was picked up",
      [entry({ status: "picked_up", upcoming: false, pickup_started: true, pickup_code: null })],
      "Cette réservation a déjà été récupérée.",
    ],
    ["is no longer listed", [], "Cette réservation est introuvable."],
  ])("stops asking and sends nothing when the reservation %s", async (_case, latest, message) => {
    let opened = false;
    const fetchMock = mockHistoryApi(() => historyPage(opened ? latest : [entry()]));
    renderWithProviders(<App />, { route: "/reservations" });
    const button = await screen.findByRole("button", { name: `${CANCEL} : ${BREAD}` });
    opened = true;
    await userEvent.click(button);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(alert.parentElement).toHaveFocus();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(cancelRequests(fetchMock)).toEqual([]);
  });

  it("says it was late when pickup started while the dialog was open", async () => {
    mockServer(entry({ pickup_started: false }), true);
    const { dialog } = await askToCancel();
    expect(dialog).toHaveAccessibleName("Annuler cette réservation?");
    await press(dialog, CANCEL);

    expect(await screen.findByRole("status")).toHaveTextContent("annulation tardive");
  });

  it("keeps the reservation, sends nothing and returns to the button", async () => {
    const fetchMock = mockServer();
    const { dialog, button } = await askToCancel();

    await press(dialog, KEEP);

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(button).toHaveFocus();
    expect(cancelRequests(fetchMock)).toEqual([]);
  });

  it("offers it only on upcoming reservations", async () => {
    mockServer();
    renderWithProviders(<App />, { route: "/reservations" });

    await screen.findByRole("article", { name: BREAD });
    expect(screen.getAllByRole("button", { name: new RegExp(CANCEL) })).toHaveLength(1);
  });

  it.each([
    ["already_picked_up", 409, "Cette réservation a déjà été récupérée."],
    ["already_cancelled", 409, "Cette réservation est déjà annulée."],
    ["window_ended", 409, "La plage de cueillette est terminée."],
    ["unknown_reservation", 404, "Cette réservation est introuvable."],
  ])("explains %s and reads the reservations again", async (code, status, message) => {
    const fetchMock = mockHistoryApi(
      () => historyPage([entry()]),
      () => refuse(code, status),
    );
    const { dialog } = await askToCancel();
    await press(dialog, CANCEL);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(alert).not.toHaveTextContent("server text");
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(historyRequests(fetchMock)).toHaveLength(3));
  });

  it("stays open after a failure, so the household can try again", async () => {
    let fail = true;
    const fetchMock = mockHistoryApi(
      () => historyPage([entry()]),
      (id) => {
        if (fail) throw new TypeError("Failed to fetch");
        return Response.json({ id, status: "cancelled", late_cancel: false });
      },
    );
    const { dialog } = await askToCancel();
    await press(dialog, CANCEL);

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "La réservation n'a pas pu être annulée. Réessayez.",
    );
    fail = false;
    await press(dialog, CANCEL);

    expect(await screen.findByRole("status")).toHaveTextContent("Réservation annulée");
    expect(cancelRequests(fetchMock)).toHaveLength(2);
  });

  it("checks the list instead of claiming success after an unclear answer", async () => {
    let current = entry();
    mockHistoryApi(
      () => historyPage([current]),
      () => {
        current = entry({ status: "cancelled", upcoming: false, pickup_code: null });
        return Response.json({});
      },
    );
    const { dialog } = await askToCancel();
    await press(dialog, CANCEL);

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByRole("alert")).toHaveTextContent("Cette réservation est déjà annulée.");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("asks to sign in again when the session has ended", async () => {
    mockHistoryApi(
      () => historyPage([entry()]),
      () => refuse("not_authenticated", 401),
    );
    const { dialog } = await askToCancel();
    await press(dialog, CANCEL);

    expect(await screen.findByRole("heading", { name: "Connexion" })).toBeVisible();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("sends one request while waiting, and cannot be closed meanwhile", async () => {
    let answer: (response: Response) => void = () => undefined;
    const fetchMock = mockHistoryApi(
      () => historyPage([entry()]),
      () => new Promise<Response>((resolve) => (answer = resolve)),
    );
    const { dialog } = await askToCancel();
    const confirm = within(dialog).getByRole("button", { name: CANCEL });
    await userEvent.click(confirm);
    await waitFor(() => expect(confirm).toBeDisabled());
    await userEvent.click(confirm, { pointerEventsCheck: 0 });
    await userEvent.keyboard("{Escape}");

    expect(screen.getByRole("dialog")).toBeVisible();
    expect(cancelRequests(fetchMock)).toHaveLength(1);
    await act(async () =>
      answer(Response.json({ id: entry().id, status: "cancelled", late_cancel: false })),
    );
    expect(await screen.findByRole("status")).toHaveTextContent("Réservation annulée");
  });

  it("reads in English, before and during the window", async () => {
    let started = false;
    mockHistoryApi(
      () => historyPage([entry({ pickup_started: started })]),
      (id) => Response.json({ id, status: "cancelled", late_cancel: started }),
    );
    const { dialog } = await askToCancel();
    await act(() => i18n.changeLanguage("en"));

    expect(dialog).toHaveAccessibleName("Cancel this reservation?");
    expect(dialog).toHaveTextContent("Pickup has not started: no warning.");
    await press(dialog, "Keep my reservation");
    started = true;
    await userEvent.click(screen.getByRole("button", { name: /^Cancel the reservation/ }));
    const late = await screen.findByRole("dialog", { name: "Cancel now?" });
    expect(late).toHaveTextContent("Pickup for “Pains de la veille” started at 4 p.m.");
    await press(late, "Cancel the reservation");

    expect(await screen.findByRole("status")).toHaveTextContent(
      "“Pains de la veille” is available to other households again. Pickup had started: this was noted as a late cancellation, with no warning.",
    );
  });
});
