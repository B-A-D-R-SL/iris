// AI contribution: 50% or more AI-generated
import { Button, Title } from "@mantine/core";
import { IconBuildingStore, IconClock, IconMapPin } from "@tabler/icons-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import type { HistoryEntry } from "../../../features/reservations/history";
import { ReservationCode } from "../../../features/reservations/ReservationCode";
import { Notice, StatusBadge } from "../../../shared/ui";
import classes from "../pages/Reservations.module.css";
import { useReservationText } from "../useReservationText";

export interface ReservationCardProps {
  entry: HistoryEntry;
  now: Date;
  /** Asks to cancel this reservation (US-43); gets the button, to return focus to it. */
  onCancel: (entry: HistoryEntry, button: HTMLElement) => void;
}

/**
 * One reservation (H2.2): item × quantity and status, then store, address and
 * date. The code, and its QR on demand (US-42), appear only when the API sends
 * a code (upcoming reservations). Those can also be cancelled (US-43, H3.2).
 */
export function ReservationCard({ entry, now, onCancel }: ReservationCardProps) {
  const { t } = useTranslation();
  const text = useReservationText();
  const titleId = useId();
  const summary = t("reservation.reserve.summary", {
    title: entry.title,
    quantity: entry.quantity,
  });

  return (
    <article
      className={classes.card}
      aria-labelledby={titleId}
      data-upcoming={entry.upcoming || undefined}
    >
      <div className={classes.cardHead}>
        <Title order={3} id={titleId} className={classes.cardTitle}>
          {summary}
        </Title>
        <StatusBadge record="reservation" status={entry.status} />
      </div>
      <ul className={classes.facts}>
        <li className={classes.fact}>
          <IconBuildingStore size={16} stroke={1.75} aria-hidden />
          {entry.store.name}
        </li>
        <li className={classes.fact} data-muted>
          <IconMapPin size={16} stroke={1.75} aria-hidden />
          {text.address(entry.store)}
        </li>
        <li className={classes.fact}>
          <IconClock size={16} stroke={1.75} aria-hidden />
          {text.when(entry, now)}
        </li>
      </ul>
      {entry.pickup_code && <ReservationCode reservationId={entry.id} code={entry.pickup_code} />}
      {entry.upcoming && (
        <CancelButton summary={summary} onClick={(button) => onCancel(entry, button)} />
      )}
      {entry.status === "cancelled_by_store" && (
        <Notice>{t("reservation.history.cancelledByStore")}</Notice>
      )}
    </article>
  );
}

/** Each card has one, so its accessible name says which reservation it cancels. */
function CancelButton(props: { summary: string; onClick: (button: HTMLElement) => void }) {
  const { summary, onClick } = props;
  const { t } = useTranslation();
  return (
    <Button
      variant="subtle"
      fullWidth
      aria-label={t("reservation.cancel.buttonFor", { summary })}
      onClick={(event) => onClick(event.currentTarget)}
    >
      {t("reservation.cancel.button")}
    </Button>
  );
}
