// AI contribution: 50% or more AI-generated
/**
 * Reads back a QR code drawn by `qrModules` or `PickupQr` (US-42), so tests
 * check what a scanner would read rather than how it was built.
 */
import { BinaryBitmap, HybridBinarizer, QRCodeReader, RGBLuminanceSource } from "@zxing/library";

/** Pixels per module: zxing reads a code drawn a few pixels per module reliably. */
const SCALE = 4;
const MODULE = /M(\d+) (\d+)h1v1h-1z/g;

/** Decodes the dark modules of a `size` × `size` code given as `qrModules` draws them. */
export function decodeQrPath(size: number, path: string): string {
  const width = size * SCALE;
  const pixels = new Uint8ClampedArray(width * width).fill(255);
  for (const [, x, y] of path.matchAll(MODULE)) {
    for (let dy = 0; dy < SCALE; dy += 1) {
      const row = (Number(y) * SCALE + dy) * width;
      pixels.fill(0, row + Number(x) * SCALE, row + (Number(x) + 1) * SCALE);
    }
  }
  const source = new RGBLuminanceSource(pixels, width, width);
  return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(source))).getText();
}

/** Decodes a QR code rendered on screen by `PickupQr`. */
export function decodeQrSvg(svg: Element): string {
  const size = Number(svg.getAttribute("viewBox")?.split(" ")[2]);
  const path = svg.querySelector("path")?.getAttribute("d") ?? "";
  return decodeQrPath(size, path);
}
