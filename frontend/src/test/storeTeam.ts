// AI contribution: 50% or more AI-generated
/** Synthetic own-store roster and session responses for US-06 tests. */
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import type { StoreTeam } from "../features/stores/teamApi";
import type { CurrentUser } from "../shared/auth/currentUser";
import { inCurrentLanguage, testUser } from "./render";

export const managerTeam: StoreTeam = {
  store_id: "00000000-0000-4000-8000-0000000000aa",
  invitable_roles: ["store_staff", "store_manager"],
  members: [
    {
      id: "00000000-0000-4000-8000-000000000001",
      first_name: "Camille",
      last_name: "Responsable",
      email: "manager@example.test",
      role: "store_manager",
      can_remove: false,
    },
    {
      id: "00000000-0000-4000-8000-000000000002",
      first_name: "Alex",
      last_name: "Collaborateur",
      email: "alex@example.test",
      role: "store_staff",
      can_remove: true,
    },
  ],
};

interface TeamFake {
  team?: StoreTeam;
  user?: CurrentUser | null;
  read?: () => Response | Promise<Response>;
  invite?: (body: Record<string, unknown>) => Response | Promise<Response>;
  remove?: (id: string) => Response | Promise<Response>;
}

function sessionResponse(path: string, init: RequestInit | undefined, user: CurrentUser | null) {
  if (path === "/api/me/") return user ? Response.json(user) : new Response(null, { status: 401 });
  if (path === "/api/staff/households/" && init?.method === "HEAD") {
    const allowed = user?.role === "admin" || user?.role === "intake_worker";
    return new Response(null, { status: allowed ? 200 : 403 });
  }
  return null;
}

export function mockStoreTeamApi(options: TeamFake = {}) {
  let team = options.team ?? managerTeam;
  const user =
    options.user === undefined ? testUser("store_manager", inCurrentLanguage()) : options.user;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(input instanceof Request ? input.url : String(input), "http://iris.test")
      .pathname;
    const session = sessionResponse(path, init, user);
    if (session) return session;
    if (!path.startsWith("/api/store/team/")) return new Response(null, { status: 404 });
    if (init?.method === "POST")
      return options.invite
        ? options.invite(JSON.parse(String(init.body)))
        : Response.json({ created: true }, { status: 201 });
    if (init?.method === "DELETE") {
      const id = decodeURIComponent(path.split("/").filter(Boolean).at(-1) ?? "");
      if (options.remove) return options.remove(id);
      team = { ...team, members: team.members.filter((member) => member.id !== id) };
      return new Response(null, { status: 204 });
    }
    return options.read ? options.read() : Response.json(team);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const teamWrites = (mock: ReturnType<typeof mockStoreTeamApi>, method = "POST") =>
  mock.mock.calls.filter(([, init]) => init?.method === method);

export async function selectInvitationRole(label = "Personnel du commerce") {
  await userEvent.click(screen.getByRole("combobox", { name: "Rôle" }));
  await userEvent.click(screen.getByRole("option", { name: label }));
}
