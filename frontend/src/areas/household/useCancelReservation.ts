// AI contribution: 50% or more AI-generated
import { type QueryClient, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import {
  cancelReservation,
  finalRefusalKey,
  isSignedOut,
} from "../../features/reservations/cancel";
import type { HistoryEntry } from "../../features/reservations/history";
import { CURRENT_USER_QUERY_KEY } from "../../shared/auth/currentUser";

/** What the page says once the dialog has closed. */
export type CancelOutcome =
  { type: "cancelled"; title: string; late: boolean } | { type: "refused"; messageKey: string };

/** The units are on offer again, so the listings changed too. */
function readAgain(client: QueryClient) {
  for (const queryKey of [["reservations", "mine"], ["listings"], ["listing"]]) {
    void client.invalidateQueries({ queryKey });
  }
}

/**
 * Cancelling from "Mes réservations" (US-43, Figma H3): ask, send, then show the
 * outcome on the page and read the reservations and listings again. An error
 * that a new try may fix stays in the dialog (`failed`).
 */
export function useCancelReservation() {
  const client = useQueryClient();
  const trigger = useRef<HTMLElement | null>(null);
  const [request, setRequest] = useState<HistoryEntry | null>(null);
  const [outcome, setOutcome] = useState<CancelOutcome | null>(null);

  const finish = (result: CancelOutcome) => {
    setRequest(null);
    setOutcome(result);
    readAgain(client);
  };

  const mutation = useMutation({
    mutationFn: (entry: HistoryEntry) => cancelReservation(entry.id),
    onSuccess: ({ late_cancel: late }, { title }) => finish({ type: "cancelled", title, late }),
    onError: (error) => {
      // Without a user, the route guard shows sign-in and then comes back here.
      if (isSignedOut(error)) client.setQueryData(CURRENT_USER_QUERY_KEY, null);
      const messageKey = finalRefusalKey(error);
      if (messageKey) finish({ type: "refused", messageKey });
    },
  });

  const ask = (entry: HistoryEntry, button: HTMLElement) => {
    trigger.current = button;
    mutation.reset();
    setOutcome(null);
    setRequest(entry);
    // The server says whether pickup has started; this page may have been open a while.
    void client.invalidateQueries({ queryKey: ["reservations", "mine"] });
  };
  const keep = () => {
    if (mutation.isPending) return; // too late to change one's mind
    setRequest(null);
    trigger.current?.focus();
  };
  const confirm = () => {
    if (request) mutation.mutate(request);
  };

  return {
    request,
    outcome,
    pending: mutation.isPending,
    failed: mutation.isError,
    ask,
    keep,
    confirm,
  };
}
