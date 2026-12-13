// AI contribution: 50% or more AI-generated
// Shared fakes and steps for the walk-in registration screen tests (US-17).
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, vi } from "vitest";

import App from "../app/App";
import type { WalkInDraft } from "../features/households/walkInApi";
import type { Role } from "../shared/auth/roles";
import { inCurrentLanguage, renderWithProviders, testUser } from "./render";

export const ID = "6f1c2c1e-0000-4000-8000-000000000017";

/** A saved draft as the API returns it (generated data only). */
export function draft(overrides: Partial<WalkInDraft> = {}): WalkInDraft {
  return {
    id: ID,
    channel: "walk_in",
    status: "draft",
    email: null,
    preferred_language: "fr",
    phone: "+15145550156",
    street_number: "",
    street_name: "",
    unit: "",
    city: "Montréal",
    postal_code: "",
    identity_checked_in_person: true,
    consent_data_processing_at: "2026-11-02T14:05:00Z",
    consent_text_version: "2026-11-v1",
    members: [
      {
        id: "m1",
        first_name: "Nadia",
        last_name: "Démo",
        date_of_birth: "1990-04-12",
        relation: "holder",
      },
    ],
    created_by_email: "sophie@example.org",
    created_at: "2026-11-02T14:05:00Z",
    updated_at: "2026-11-02T14:05:00Z",
    verified_by_email: "sophie@example.org",
    verified_at: "2026-11-02T14:05:00Z",
    max_people: 15,
    ...overrides,
  } as WalkInDraft;
}

export type Handler = () => Response;

/** Fakes /api/me/ and the walk-in endpoints. */
export function mockApi({
  role = "intake_worker",
  create = () => Response.json(draft(), { status: 201 }),
  update = () => Response.json(draft()),
  read = () => Response.json(draft()),
}: { role?: Role; create?: Handler; update?: Handler; read?: Handler } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = input instanceof Request ? input.url : String(input);
    const method = init?.method ?? "GET";
    if (url.endsWith("/api/me/")) return Response.json(testUser(role, inCurrentLanguage()));
    if (url.endsWith("/api/staff/households/") && method === "POST") return create();
    if (url.endsWith(`/api/staff/households/${ID}/`) && method === "PATCH") return update();
    if (url.endsWith(`/api/staff/households/${ID}/`) && method === "GET") return read();
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function sentBody(fetchMock: ReturnType<typeof mockApi>, method: "POST" | "PATCH") {
  const calls = fetchMock.mock.calls.filter(([, init]) => init?.method === method);
  const last = calls.at(-1);
  if (!last) throw new Error(`Nothing was sent with ${method}`);
  return JSON.parse(last[1]?.body as string) as Record<string, unknown>;
}

export const sent = (fetchMock: ReturnType<typeof mockApi>, method: string) =>
  fetchMock.mock.calls.some(([, init]) => init?.method === method);

export const button = (name: string) => screen.getByRole("button", { name });

export async function fillHolder() {
  await userEvent.type(screen.getByLabelText("Prénom"), "Nadia");
  await userEvent.type(screen.getByLabelText("Nom de famille"), "Démo");
  await userEvent.type(screen.getByLabelText("Date de naissance"), "1990-04-12");
  await userEvent.type(screen.getByLabelText("Téléphone"), "5145550156");
}

export const checkId = () =>
  userEvent.click(
    screen.getByRole("checkbox", { name: /Pièce d'identité avec photo vérifiée en personne/ }),
  );

export const giveConsent = () =>
  userEvent.click(
    screen.getByRole("checkbox", {
      name: /J'accepte que B\.A\.D\.R\. utilise ces renseignements/,
    }),
  );

/** A draft on the members step with `count` people, the holder included. */
export function draftWithPeople(count: number, overrides: Partial<WalkInDraft> = {}) {
  const others = Array.from({ length: count - 1 }, (_, index) => ({
    id: `m${index + 2}`,
    first_name: `Enfant${index + 2}`,
    last_name: "Démo",
    date_of_birth: "2017-01-03",
    relation: "child" as const,
  }));
  return draft({
    street_number: "1234A",
    street_name: "rue Saint-Denis",
    postal_code: "H2X 1Y4",
    members: [...draft().members, ...others],
    ...overrides,
  });
}

export async function openMembersStep(saved: WalkInDraft) {
  mockApi({ read: () => Response.json(saved) });
  renderWithProviders(<App />, { route: `/staff/walk-in/${ID}` });
  await screen.findByRole("heading", { name: "3. Membres du foyer" });
}

/** Fixes today at November 2, 2026, 9:00, for the birth date checks. */
export function fixWalkInToday() {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 10, 2, 9, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });
}
