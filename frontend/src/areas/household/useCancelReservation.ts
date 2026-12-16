// AI contribution: 50% or more AI-generated
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { cancelReservation, finalRefusalKey } from "../../features/reservations/cancel";
import type { HistoryEntry } from "../../features/reservations/history";

/** The reservation being cancelled, and whether its pickup had started when asked. */
export interface CancelRequest {
  entry: HistoryEntry;
  started: boolean;
}

/** What the page says once the dialog has closed. */
export type CancelOutcome =
  { type: "cancelled"; title: string } | { type: "refused"; messageKey: string };

/**
 * Cancelling from "Mes réservations" (US-43, Figma H3): ask, send, then show the
 * outcome on the page and read the reservations and listings again. An error
 * that a new try may fix stays in the dialog (`failed`).
 */
export function useCancelReservation() {
  const client = useQueryClient();
  const trigger = useRef<HTMLElement | null>(null);
  const [request, setRequest] = useState<CancelRequest | null>(null);
  const [outcome, setOutcome] = useState<CancelOutcome | null>(null);

  const finish = (result: CancelOutcome) => {
    setRequest(null);
    setOutcome(result);
    // The units are on offer again, so the listings changed too.
    for (const queryKey of [["reservations", "mine"], ["listings"], ["listing"]]) {
      void client.invalidateQueries({ queryKey });
    }
  };

  const mutation = useMutation({
    mutationFn: (entry: HistoryEntry) => cancelReservation(entry.id),
    onSuccess: (_cancelled, entry) => finish({ type: "cancelled", title: entry.title }),
    onError: (error) => {
      const messageKey = finalRefusalKey(error);
      if (messageKey) finish({ type: "refused", messageKey });
    },
  });

  const ask = (entry: HistoryEntry, button: HTMLElement) => {
    trigger.current = button;
    mutation.reset();
    setOutcome(null);
    setRequest({ entry, started: new Date(entry.pickup_start) <= new Date() });
  };
  const keep = () => {
    if (mutation.isPending) return; // too late to change one's mind
    setRequest(null);
    trigger.current?.focus();
  };
  const confirm = () => {
    if (request) mutation.mutate(request.entry);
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
