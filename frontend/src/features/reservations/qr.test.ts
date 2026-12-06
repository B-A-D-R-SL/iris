// AI contribution: 50% or more AI-generated
/** US-42 acceptance criterion 1: the QR encodes IRIS:<reservation id>:<code>. */
import { describe, expect, it } from "vitest";

import { codeFromScan } from "../../areas/store/pages/confirmCode";
import { decodeQrPath } from "../../test/qr";
import { QR_PREFIX, qrModules, qrPayload } from "./qr";

const RESERVATION_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6";

describe("qrPayload (BR-RES-013)", () => {
  it("is IRIS, the reservation id and the pickup code, separated by colons", () => {
    expect(qrPayload(RESERVATION_ID, "K7M2QX")).toBe(`IRIS:${RESERVATION_ID}:K7M2QX`);
    expect(QR_PREFIX).toBe("IRIS");
  });
});

describe("qrModules", () => {
  it("draws a code that a scanner reads back as the payload", () => {
    const payload = qrPayload(RESERVATION_ID, "K7M2QX");
    const { size, path } = qrModules(payload);

    expect(decodeQrPath(size, path)).toBe(payload);
  });

  it("keeps the 4-module quiet zone around the code", () => {
    const { size, path } = qrModules(qrPayload(RESERVATION_ID, "K7M2QX"));
    const positions = [...path.matchAll(/M(\d+) (\d+)/g)].flatMap(([, x, y]) => [
      Number(x),
      Number(y),
    ]);

    expect(Math.min(...positions)).toBe(4);
    expect(Math.max(...positions)).toBe(size - 5);
  });

  it("draws a different code for every reservation", () => {
    const first = qrModules(qrPayload(RESERVATION_ID, "K7M2QX"));
    const other = qrModules(qrPayload(RESERVATION_ID, "K7M2QY"));

    expect(other.path).not.toBe(first.path);
  });

  it("refuses to draw an empty payload", () => {
    expect(() => qrModules("")).toThrow();
  });
});

// The store's scan screen (US-44) must read the code from the household's QR.
describe("the store's scanner and the household's QR", () => {
  it.each(["K7M2QX", "ABC234", "23456Z"])("reads the code %s from the QR's text", (code) => {
    expect(codeFromScan(qrPayload(RESERVATION_ID, code))).toBe(code);
  });
});
