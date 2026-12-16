// AI contribution: 50% or more AI-generated
import { Button, Modal, Stack, Text } from "@mantine/core";
import { useTranslation } from "react-i18next";

import type { HistoryEntry } from "../../../features/reservations/history";
import { Notice } from "../../../shared/ui";
import household from "../household.module.css";
import { formatTime } from "../listingFormat";
import classes from "./CancelReservationDialog.module.css";

export interface CancelReservationDialogProps {
  entry: HistoryEntry;
  pending: boolean;
  /** The last try failed, and trying again may work. */
  failed: boolean;
  onKeep: () => void;
  onConfirm: () => void;
}

const DIALOG_CLASSES = {
  header: classes.header,
  title: classes.title,
  body: classes.body,
};

/**
 * Confirm a cancellation (US-43), following Figma H3.3 and, once the server
 * says the pickup window has started, H3.3a: it says cancelling is still allowed, is noted as
 * late and gives no warning, so nobody is afraid to free the goods.
 */
export function CancelReservationDialog(props: Readonly<CancelReservationDialogProps>) {
  const { entry, pending, failed, onKeep, onConfirm } = props;
  const started = entry.pickup_started;
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "en" ? "en" : "fr";
  const body = started
    ? t("reservation.cancel.lateBody", {
        title: entry.title,
        time: formatTime(new Date(entry.pickup_start), language),
      })
    : t("reservation.cancel.body", { title: entry.title, quantity: entry.quantity });
  return (
    <Modal
      opened
      onClose={onKeep}
      title={t(started ? "reservation.cancel.lateTitle" : "reservation.cancel.title")}
      size={312}
      centered
      withCloseButton={false}
      className={household.palette}
      classNames={DIALOG_CLASSES}
    >
      <Stack gap={16}>
        <Text className={classes.text}>{body}</Text>
        {failed && !pending && <Notice type="error">{t("reservation.cancel.failed")}</Notice>}
        <Stack gap={8}>
          <Button color="danger" fullWidth loading={pending} onClick={onConfirm}>
            {t("reservation.cancel.button")}
          </Button>
          <Button variant="outline" fullWidth disabled={pending} onClick={onKeep}>
            {t("reservation.cancel.keep")}
          </Button>
        </Stack>
      </Stack>
    </Modal>
  );
}
