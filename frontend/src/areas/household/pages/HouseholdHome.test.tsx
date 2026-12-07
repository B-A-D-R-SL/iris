// AI contribution: 50% or more AI-generated
import { screen, within } from "@testing-library/react";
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
