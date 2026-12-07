// AI contribution: 50% or more AI-generated
import { act, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import App from "../../../app/App";
import type { HouseholdHomeSummary } from "../../../features/households/homeApi";
import { expectNoAxeViolations, renderWithProviders, testUser } from "../../../test/render";

const summary: HouseholdHomeSummary = {
  status: "approved",
  expires_at: "2026-11-30T04:30:00Z",
  days_left: 30,
  show_renewal: true,
  refresh_after_ms: null,
};

function renderHome(
  reply: (init?: RequestInit) => Response,
  language: "en" | "fr" = "en",
  currentUser = () => testUser("beneficiary", { language }),
) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/me/") return Response.json(currentUser());
      if (url === "/api/households/me/") return reply(init);
      return new Response(null, { status: 404 });
    }),
  );
  return renderWithProviders(<App />, { route: "/home" });
}

it("shows the status, Montréal expiry date and days left with a Renew button on day 30", async () => {
  const { container } = renderHome(() => Response.json(summary));

  expect(await screen.findByText("Approved")).toBeVisible();
  expect(screen.getByText("Expiry date: November 29, 2026")).toBeVisible();
  expect(screen.getByText("30 days left")).toBeVisible();
  expect(screen.getByText("Your file expires soon")).toBeVisible();
  expect(screen.getByRole("button", { name: "Renew" })).toBeDisabled();
  const nav = screen.getByRole("navigation", { name: "Main navigation" });
  expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  await expectNoAxeViolations(container);
});

it("shows the French file status and countdown without an early banner", async () => {
  renderHome(() => Response.json({ ...summary, days_left: 31, show_renewal: false }), "fr");

  expect(await screen.findByText("Approuvé")).toBeVisible();
  expect(screen.getByText("Date d’expiration : 29 novembre 2026")).toBeVisible();
  expect(screen.getByText("31 jours restants")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Renouveler" })).not.toBeInTheDocument();
});

it("translates the renewal banner and singular countdown into French", async () => {
  renderHome(() => Response.json({ ...summary, days_left: 1 }), "fr");

  expect(await screen.findByText("1 jour restant")).toBeVisible();
  expect(screen.getByText("Votre dossier expire bientôt")).toBeVisible();
  expect(screen.getByText("Le renouvellement en ligne sera offert plus tard.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Renouveler" })).toBeDisabled();
});

it.each([
  ["submitted", "Submitted", "No expiry date has been set."],
  [
    "approved",
    "Approved",
    "No expiry date is on file. Contact B.A.D.R. to check whether your file is current.",
  ],
])(
  "shows the %s file status and an explanation when expiry is missing",
  async (status, label, message) => {
    renderHome(() =>
      Response.json({
        status,
        expires_at: null,
        days_left: null,
        show_renewal: false,
        refresh_after_ms: null,
      }),
    );

    expect(await screen.findByText(label)).toBeVisible();
    expect(screen.getByText(message)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Renew" })).not.toBeInTheDocument();
  },
);

it("refreshes an open home at the server's expiry deadline and stops when expired", async () => {
  vi.useFakeTimers();
  const read = vi
    .fn(() =>
      Response.json({ ...summary, status: "renewal_needed", days_left: 0, show_renewal: false }),
    )
    .mockImplementationOnce(() =>
      Response.json({ ...summary, days_left: 0, refresh_after_ms: 1000 }),
    );
  const { unmount } = renderHome(read);

  try {
    await act(() => vi.advanceTimersByTimeAsync(200));
    expect(screen.getByText("Approved")).toBeVisible();
    expect(read).toHaveBeenCalledTimes(1);

    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByText("Renewal required")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Renew" })).not.toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(read).toHaveBeenCalledTimes(2);
  } finally {
    unmount();
    vi.useRealTimers();
  }
});
