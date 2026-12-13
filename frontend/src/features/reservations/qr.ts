// AI contribution: 50% or more AI-generated
/**
 * What a reservation's QR code holds (US-42, BR-RES-013):
 * `IRIS:<reservation id>:<pickup code>`. The store's scan screen (US-44) reads
 * the 6-character code from it with `codeFromScan`.
 */
import { BrowserQRCodeSvgWriter } from "@zxing/browser";

export const QR_PREFIX = "IRIS";

export function qrPayload(reservationId: string, pickupCode: string): string {
  return `${QR_PREFIX}:${reservationId}:${pickupCode}`;
}

export interface QrModules {
  /** Modules per side, the 4-module quiet zone included. */
  size: number;
  /** One "move to the module, draw a 1 × 1 square" step per dark module. */
  path: string;
}

/**
 * The dark modules of the QR code for `payload`, as one SVG path. The zxing
 * writer the store's scanner already uses (US-44) does the encoding; drawing
 * at size 0 gives one unit per module, so CSS sets the size on screen.
 */
export function qrModules(payload: string): QrModules {
  const svg = new BrowserQRCodeSvgWriter().write(payload, 0, 0);
  const steps = Array.from(svg.querySelectorAll("rect"), (rect) => {
    return `M${rect.getAttribute("x")} ${rect.getAttribute("y")}h1v1h-1z`;
  });
  return { size: Number(svg.getAttribute("width")), path: steps.join("") };
}
