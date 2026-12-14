// AI contribution: 50% or more AI-generated
/**
 * The reservation's QR code (US-42), drawn in the pickup code box as on Figma
 * H2.3 "My reservations · QR shown": dark modules on a white square. It holds
 * `IRIS:<reservation id>:<pickup code>` (BR-RES-013).
 */
import { useMemo } from "react";
import { useTranslation } from "react-i18next";

import classes from "./PickupCode.module.css";
import { qrModules, qrPayload } from "./qr";

export interface PickupQrProps {
  id?: string;
  reservationId: string;
  code: string;
}

export function PickupQr({ id, reservationId, code }: Readonly<PickupQrProps>) {
  const { t } = useTranslation();
  const { size, path } = useMemo(
    () => qrModules(qrPayload(reservationId, code)),
    [reservationId, code],
  );
  return (
    <svg
      id={id}
      className={classes.qr}
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={t("reservation.qr.label")}
      shapeRendering="crispEdges"
    >
      {/* Rounded corners of about 8 px at 168 px, in module units. */}
      <rect width={size} height={size} rx={2} className={classes.qrBackground} />
      <path d={path} className={classes.qrModules} />
    </svg>
  );
}
