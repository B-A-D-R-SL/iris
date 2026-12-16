// AI contribution: 50% or more AI-generated
import { type QueryClient, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import {
  cancelReservation,
  changedKey,
  finalRefusalKey,
  isSignedOut,
} from "../../features/reservations/cancel";
import {
  type HistoryEntry,
  refreshHistory,
  showCancelled,
} from "../../features/reservations/history";
import { CURRENT_USER_QUERY_KEY } from "../../shared/auth/currentUser";

/** What the page says once the dialog has closed. */
export type CancelOutcome =
  { type: "cancelled"; title: string; late: boolean } | { type: "refused"; messageKey: string };

/** The units are on offer again, so the listings changed too. */
function readAgain(client: QueryClient) {
  refreshHistory(client);
  for (const queryKey of [["listings"], ["listing"]]) {
    void client.invalidateQueries({ queryKey });
  }
}

/** Sends the cancellation; `finish` gets every answer another try cannot change. */
function useSendCancellation(client: QueryClient, finish: (result: CancelOutcome) => void) {
  return useMutation({
    mutationFn: (entry: HistoryEntry) => cancelReservation(entry.id),
    onSuccess: ({ late_cancel: late }, { id, title }) => {
      showCancelled(client, id);
      finish({ type: "cancelled", title, late });
    },
    onError: (error) => {
      // Without a user, the route guard shows sign-in and then comes back here.
      if (isSignedOut(error)) return void client.setQueryData(CURRENT_USER_QUERY_KEY, null);
      const messageKey = finalRefusalKey(error);
      if (messageKey) finish({ type: "refused", messageKey });
      // It may have been cancelled without a clear answer: the list will tell.
      else refreshHistory(client);
    },
  });
}

/** Once the reservation can no longer be cancelled, say why instead of asking. */
function followChanges(
  entries: HistoryEntry[],
  request: HistoryEntry | null,
  outcome: CancelOutcome | null,
  pending: boolean,
): { request: HistoryEntry | null; outcome: CancelOutcome | null } {
  // While it is being sent, the server's answer decides.
  if (!request || pending) return { request, outcome };
  const latest = entries.find((entry) => entry.id === request.id);
  const messageKey = changedKey(latest);
  if (messageKey) return { request: null, outcome: { type: "refused", messageKey } };
  return { request: latest ?? request, outcome };
}

/**
 * Cancelling from "Mes réservations" (US-43, Figma H3): ask, send, then show the
 * outcome on the page and read the reservations and listings again. An error
 * that a new try may fix stays in the dialog (`failed`). `entries` are the
 * reservations now shown: if the one asked about changes, the dialog follows it.
 */
export function useCancelReservation(entries: HistoryEntry[]) {
  const client = useQueryClient();
  const trigger = useRef<HTMLElement | null>(null);
  const [request, setRequest] = useState<HistoryEntry | null>(null);
  const [outcome, setOutcome] = useState<CancelOutcome | null>(null);

  const finish = (result: CancelOutcome) => {
    setRequest(null);
    setOutcome(result);
    readAgain(client);
  };

  const mutation = useSendCancellation(client, finish);

  const ask = (entry: HistoryEntry, button: HTMLElement) => {
    trigger.current = button;
    mutation.reset();
    setOutcome(null);
    setRequest(entry);
    // The server says whether pickup has started; this page may have been open a while.
    refreshHistory(client);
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
    ...followChanges(entries, request, outcome, mutation.isPending),
    pending: mutation.isPending,
    failed: mutation.isError,
    ask,
    keep,
    confirm,
  };
}
