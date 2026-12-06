// AI contribution: 50% or more AI-generated
/** The pickup code with its QR on demand (US-42, Figma H1.5 and H2.3). */
import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import i18n from "../../shared/i18n";
import { decodeQrSvg } from "../../test/qr";
import { expectNoAxeViolations, renderWithProviders } from "../../test/render";
import { ReservationCode } from "./ReservationCode";

const RESERVATION_ID = "00000000-0000-4000-8000-0000000000c1";

function renderCode() {
  return renderWithProviders(<ReservationCode reservationId={RESERVATION_ID} code="K7M2QX" />);
}

const qrImage = () =>
  screen.queryByRole("img", { name: "Code QR de votre réservation, à présenter au commerce" });

describe("ReservationCode", () => {
  it("shows the code first and the QR only when asked", async () => {
    renderCode();

    expect(screen.getByText("K7M2QX")).toBeVisible();
    expect(qrImage()).not.toBeInTheDocument();
    const show = screen.getByRole("button", { name: "Afficher le code QR" });
    expect(show).toHaveAttribute("aria-expanded", "false");

    await userEvent.click(show);

    expect(qrImage()).toBeVisible();
    const hide = screen.getByRole("button", { name: "Masquer le code QR" });
    expect(hide).toHaveAttribute("aria-expanded", "true");
    expect(hide).toHaveAttribute("aria-controls", qrImage()?.getAttribute("id"));
  });

  // Acceptance criterion 1, as the household shows it on screen.
  it("draws a QR that a scanner reads as IRIS, the reservation id and the code", async () => {
    renderCode();
    await userEvent.click(screen.getByRole("button", { name: "Afficher le code QR" }));

    expect(decodeQrSvg(qrImage() as Element)).toBe(`IRIS:${RESERVATION_ID}:K7M2QX`);
  });

  it("hides the QR again", async () => {
    renderCode();
    await userEvent.click(screen.getByRole("button", { name: "Afficher le code QR" }));
    await userEvent.click(screen.getByRole("button", { name: "Masquer le code QR" }));

    expect(qrImage()).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Afficher le code QR" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("speaks English after switching language", async () => {
    renderCode();
    await act(async () => {
      await i18n.changeLanguage("en");
    });
    await userEvent.click(screen.getByRole("button", { name: "Show the QR code" }));

    expect(
      screen.getByRole("img", { name: "QR code of your reservation, to show at the store" }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Hide the QR code" })).toBeVisible();
  });

  it("has no accessibility violations with the QR shown", async () => {
    const { container } = renderCode();
    await userEvent.click(screen.getByRole("button", { name: "Afficher le code QR" }));

    await expectNoAxeViolations(container);
  });
});
