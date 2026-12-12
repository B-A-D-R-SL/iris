// AI contribution: 50% or more AI-generated
import { QueryClient } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import axe from "axe-core";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { expect, vi } from "vitest";

import { AppProviders } from "../app/providers";
import i18n from "../shared/i18n";
import { rootOptions } from "../app/rootOptions";
import type { CurrentUser } from "../shared/auth/currentUser";
import type { Role } from "../shared/auth/roles";

/** Renders like main.tsx: real providers and root options, and a router at `route`. */
export function renderWithProviders(
  ui: ReactNode,
  {
    route = "/",
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } }),
  }: { route?: string; queryClient?: QueryClient } = {},
) {
  return render(
    <AppProviders queryClient={queryClient} env="test">
      <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
    </AppProviders>,
    { onCaughtError: rootOptions.onCaughtError },
  );
}

export function testUser(role: Role, overrides: Partial<CurrentUser> = {}): CurrentUser {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    name: "Camille R.",
    role,
    store:
      role === "store_staff" || role === "store_manager"
        ? "00000000-0000-4000-8000-0000000000aa"
        : null,
    language: "fr",
    can_manage_store_team: role === "store_manager" && overrides.store !== null,
    ...overrides,
  };
}

/** An account saved in the language the test switched to: after loading, the account's wins (US-08). */
export function inCurrentLanguage(): Partial<CurrentUser> {
  return { language: i18n.resolvedLanguage === "en" ? "en" : "fr" };
}

/** Fake account reads and the server's household-search authorization response. */
export function mockCurrentUser(user: CurrentUser | "signed-out" | "server-error") {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (url === "/api/staff/households/" && init?.method === "HEAD") {
      if (user === "signed-out") return new Response(null, { status: 401 });
      if (user === "server-error") return new Response(null, { status: 500 });
      const allowed = user.role === "intake_worker" || user.role === "admin";
      return new Response(null, { status: allowed ? 200 : 403 });
    }
    if (!url.endsWith("/api/me/")) return new Response(null, { status: 404 });
    if (user === "signed-out") return new Response(null, { status: 401 });
    if (user === "server-error") return new Response(null, { status: 500 });
    return Response.json(user);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** WCAG checks with axe (NFR-03). Token contrast is tested in app/contrast.test.ts; rendered colours still need browser review. */
export async function expectNoAxeViolations(container: Element) {
  const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
  expect(results.violations.map((violation) => `${violation.id}: ${violation.help}`)).toEqual([]);
}
