// AI contribution: 50% or more AI-generated
/**
 * The pickup code and, on demand, its QR code (US-42), following Figma H1.5
 * "Reserved" and H2.3 "My reservations · QR shown": « Afficher le code QR »
 * shows the QR in the code box, and « Masquer le code QR » hides it again.
 */
import { Button } from "@mantine/core";
import { IconQrcode } from "@tabler/icons-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { PickupCode } from "./PickupCode";
import { PickupQr } from "./PickupQr";

export interface ReservationCodeProps {
  reservationId: string;
  code: string;
}

export function ReservationCode({ reservationId, code }: Readonly<ReservationCodeProps>) {
  const { t } = useTranslation();
  const [shown, setShown] = useState(false);
  const qrId = useId();
  return (
    <>
      <PickupCode code={code}>
        {shown && <PickupQr id={qrId} reservationId={reservationId} code={code} />}
      </PickupCode>
      <Button
        variant="outline"
        fullWidth
        leftSection={<IconQrcode size={20} stroke={2} aria-hidden />}
        aria-expanded={shown}
        aria-controls={shown ? qrId : undefined}
        onClick={() => setShown((current) => !current)}
      >
        {shown ? t("reservation.qr.hide") : t("reservation.qr.show")}
      </Button>
    </>
  );
}
