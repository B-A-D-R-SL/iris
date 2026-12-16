// AI contribution: 50% or more AI-generated
/**
 * Mes réservations (US-48), following Figma Household > Pick up with the code,
 * H2.2 and H2.2a: upcoming reservations with their pickup code first, then the
 * pickup history (date, store, item, quantity, status), 20 at a time. The
 * server decides which reservations are upcoming. « Afficher le code QR »
 * shows a code's QR (US-42, H2.3); « Annuler la réservation » asks first, then
 * says at the top what happened (US-43, H3).
 */
import { Button, Title } from "@mantine/core";
import { IconShoppingBag, IconTicket } from "@tabler/icons-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { type HistoryEntry, useReservationHistory } from "../../../features/reservations/history";
import { AppBar, EmptyState, ErrorState, LoadingState, Notice } from "../../../shared/ui";
import { CancelReservationDialog } from "../components/CancelReservationDialog";
import { ReservationCard } from "../components/ReservationCard";
import household from "../household.module.css";
import { type CancelOutcome, useCancelReservation } from "../useCancelReservation";
import classes from "./Reservations.module.css";

export function Reservations() {
  const { t } = useTranslation();
  const history = useReservationHistory();
  return (
    <div className={household.palette}>
      <AppBar title={t("reservation.history.title")} />
      <HistoryContent history={history} />
    </div>
  );
}

type History = ReturnType<typeof useReservationHistory>;
type OnCancel = ReturnType<typeof useCancelReservation>["ask"];

/** The button that was pressed is gone, so focus moves to what happened. */
const focusOnArrival = (node: HTMLDivElement | null) => node?.focus();

/** H3.4: what happened to the reservation, at the top of the page. */
function CancelNotice({ outcome }: { outcome: CancelOutcome }) {
  const { t } = useTranslation();
  return (
    <div ref={focusOnArrival} tabIndex={-1} className={classes.outcome}>
      {outcome.type === "cancelled" ? (
        <Notice type="success" title={t("reservation.cancel.doneTitle")}>
          {t(outcome.late ? "reservation.cancel.doneLate" : "reservation.cancel.done", {
            title: outcome.title,
          })}
        </Notice>
      ) : (
        <Notice type="error">{t(outcome.messageKey)}</Notice>
      )}
    </div>
  );
}

/** Loading, failure, or the two sections with "show more". */
function HistoryContent({ history }: { history: History }) {
  const { t } = useTranslation();
  const cancel = useCancelReservation();

  if (history.isPending) return <LoadingState />;
  // Only a failed first load replaces the page; later failures keep what is shown.
  if (history.isLoadingError) return <ErrorState onRetry={() => void history.refetch()} />;
  // Dates read from when the shown reservations were fetched. The query fetches
  // again when the page comes back into view, so "today" moves with the data.
  const now = new Date(history.dataUpdatedAt);
  const { pages } = history.data;
  const entries = pages.flatMap((page) => page.results);
  const upcoming = entries.filter((entry) => entry.upcoming);
  const past = entries.filter((entry) => !entry.upcoming);
  // The dialog follows the latest answer: pickup may have started meanwhile.
  const asked = entries.find((entry) => entry.id === cancel.request?.id) ?? cancel.request;
  // The API counts every upcoming reservation, not only the pages loaded here.
  const upcomingCount = pages[pages.length - 1].upcoming_count;

  return (
    <div className={classes.content}>
      {cancel.outcome && <CancelNotice outcome={cancel.outcome} />}
      <UpcomingSection entries={upcoming} count={upcomingCount} now={now} onCancel={cancel.ask} />
      {past.length > 0 && (
        <EntrySection
          title={t("reservation.common.pickupHistory")}
          entries={past}
          now={now}
          onCancel={cancel.ask}
        />
      )}
      <LoadMore history={history} />
      {asked && (
        <CancelReservationDialog
          entry={asked}
          pending={cancel.pending}
          failed={cancel.failed}
          onKeep={cancel.keep}
          onConfirm={cancel.confirm}
        />
      )}
    </div>
  );
}

/** "Show more", which also asks again for a page that failed to load. */
function LoadMore({ history }: { history: History }) {
  const { t } = useTranslation();
  if (!history.hasNextPage) return null;
  return (
    <>
      {history.isFetchNextPageError && (
        <Notice type="error">{t("reservation.history.loadMoreFailed")}</Notice>
      )}
      <Button
        variant="outline"
        loading={history.isFetchingNextPage}
        onClick={() => void history.fetchNextPage()}
      >
        {t("reservation.history.loadMore")}
      </Button>
    </>
  );
}

/** The reservations still to pick up, or one clear way to make one (H2.2a). */
function UpcomingSection(props: {
  entries: HistoryEntry[];
  count: number;
  now: Date;
  onCancel: OnCancel;
}) {
  const { entries, count, now, onCancel } = props;
  const { t } = useTranslation();
  if (entries.length === 0) {
    return (
      <EmptyState
        icon={IconTicket}
        title={t("reservation.history.emptyTitle")}
        description={t("reservation.history.emptyDescription")}
        action={
          <Button component={Link} to="/listings" leftSection={<IconShoppingBag aria-hidden />}>
            {t("reservation.history.seeListings")}
          </Button>
        }
      />
    );
  }
  const title =
    count === 1
      ? t("reservation.history.upcomingOne")
      : t("reservation.history.upcomingMany", { count });
  return <EntrySection title={title} entries={entries} now={now} onCancel={onCancel} />;
}

function EntrySection(props: {
  title: string;
  entries: HistoryEntry[];
  now: Date;
  onCancel: OnCancel;
}) {
  const { title, entries, now, onCancel } = props;
  const titleId = useId();
  return (
    <section className={classes.section} aria-labelledby={titleId}>
      <Title order={2} id={titleId} className={classes.sectionTitle}>
        {title}
      </Title>
      <ul className={classes.list}>
        {entries.map((entry) => (
          <li key={entry.id}>
            <ReservationCard entry={entry} now={now} onCancel={onCancel} />
          </li>
        ))}
      </ul>
    </section>
  );
}
