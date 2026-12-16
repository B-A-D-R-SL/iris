// AI contribution: 50% or more AI-generated
import { act, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import i18n from "../../../shared/i18n";
import { renderWithProviders } from "../../../test/render";
import { FailedEmails } from "./FailedEmails";

it("shows recipient, missing address, and template in both languages", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      Response.json({
        results: [
          {
            id: "1",
            to_email: "person@example.test",
            template_key: "file_approved",
            created_at: "2026-12-01T12:00:00Z",
          },
          {
            id: "2",
            to_email: "",
            template_key: "file_rejected",
            created_at: "2026-12-01T11:00:00Z",
          },
        ],
        next: null,
        previous: null,
      }),
    ),
  );
  renderWithProviders(<FailedEmails />);
  expect(await screen.findByText("person@example.test")).toBeInTheDocument();
  expect(screen.getByText("Dossier approuvé")).toBeInTheDocument();
  expect(screen.getByText("Destinataire")).toBeInTheDocument();
  expect(screen.getByText("Destinataire indisponible")).toBeInTheDocument();
  await act(async () => {
    await i18n.changeLanguage("en");
  });
  expect(screen.getByText("Recipient")).toBeInTheDocument();
  expect(screen.getByText("File approved")).toBeInTheDocument();
  expect(screen.getByText("Recipient unavailable")).toBeInTheDocument();
  expect(screen.getByText("person@example.test")).toBeInTheDocument();
});

it("shows an error for an invalid response", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ results: null })));
  renderWithProviders(<FailedEmails />);
  expect(await screen.findByRole("button", { name: /réessayer|try again/i })).toBeInTheDocument();
});
