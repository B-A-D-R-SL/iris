// AI contribution: 50% or more AI-generated
/** Synthetic manager profile and API responses for US-15 browser tests. */
import { vi } from "vitest";

import type { ManagerStoreProfile } from "../features/stores/profileApi";
import type { CurrentUser } from "../shared/auth/currentUser";
import { inCurrentLanguage, testUser } from "./render";

const OPEN = { open: "08:00", close: "20:00" };
export const managerProfile: ManagerStoreProfile = {
  id: "00000000-0000-4000-8000-0000000000aa",
  name: "Épicerie du quartier",
  street_number: "1234",
  street_name: "rue Exemple",
  unit: "B",
  city: "Montréal",
  postal_code: "H2X 1Y4",
  phone: "+15145550110",
  email: "contact@commerce.example",
  opening_hours: {
    mon: OPEN,
    tue: OPEN,
    wed: OPEN,
    thu: OPEN,
    fri: OPEN,
    sat: null,
    sun: null,
    notes: null,
  },
  opening_hours_version: "initial-hours-version",
  pickup_instructions: "Porte arrière, sonnez",
  is_active: true,
};

interface ProfileApiFake {
  profile?: ManagerStoreProfile;
  user?: CurrentUser | null;
  read?: () => Response | Promise<Response>;
  patch?: (body: Record<string, unknown>) => Response | Promise<Response>;
}

function patchedProfile(profile: ManagerStoreProfile, body: Record<string, unknown>) {
  const week = body.opening_hours;
  if (typeof week !== "object" || week === null) return { ...profile, ...body };
  return {
    ...profile,
    ...body,
    opening_hours: { ...week, notes: profile.opening_hours.notes },
    opening_hours_version: "updated-hours-version",
  };
}

export function mockStoreProfileApi(options: ProfileApiFake = {}) {
  const profile = options.profile ?? managerProfile;
  const user =
    options.user === undefined ? testUser("store_manager", inCurrentLanguage()) : options.user;
  const staffSearchStatus = user?.role === "admin" || user?.role === "intake_worker" ? 200 : 403;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(input instanceof Request ? input.url : String(input), "http://iris.test")
      .pathname;
    if (path === "/api/me/")
      return user ? Response.json(user) : new Response(null, { status: 401 });
    if (path === "/api/staff/households/" && init?.method === "HEAD") {
      return new Response(null, { status: staffSearchStatus });
    }
    if (path !== "/api/store/profile/") return new Response(null, { status: 404 });
    if (init?.method !== "PATCH") return options.read ? options.read() : Response.json(profile);
    const body = JSON.parse(String(init.body)) as Record<string, unknown>;
    if (options.patch) return options.patch(body);
    return Response.json(patchedProfile(profile, body));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function profilePatches(fetchMock: ReturnType<typeof mockStoreProfileApi>) {
  return fetchMock.mock.calls.filter(([, init]) => init?.method === "PATCH");
}
