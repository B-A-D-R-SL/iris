// AI contribution: 50% or more AI-generated
/** US-06: pending invitation details and confirmed actions use the captured store. */
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import App from "../../../app/App";
import type { StoreTeamPendingInvitation } from "../../../features/stores/teamApi";
import { renderWithProviders, testUser } from "../../../test/render";
import { managerTeam, mockStoreTeamApi, teamWrites } from "../../../test/storeTeam";

const invitation: StoreTeamPendingInvitation = {
  id: "00000000-0000-4000-8000-0000000000bb",
  first_name: "Sam",
  last_name: "Exemple",
  email: "sam@example.test",
  role: "store_manager",
  expires_at: "2026-12-20T17:00:00Z",
  delivery: "sent",
  language: "en",
};

const renderTeam = () => renderWithProviders(<App />, { route: "/store/team" });
const pendingRegion = () => screen.findByRole("region", { name: "Invitations en attente" });

async function openAction(label: string, title: string) {
  const region = await pendingRegion();
  await userEvent.click(within(region).getByRole("button", { name: label }));
  return within(await screen.findByRole("dialog", { name: title }));
}

it("shows pending manager details and invalidates only the confirmed invitation", async () => {
  const fetchMock = mockStoreTeamApi({
    team: { ...managerTeam, pending_invitations: [invitation] },
  });
  renderTeam();

  const region = within(await pendingRegion());
  expect(region.getByText("Sam Exemple")).toBeVisible();
  expect(region.getByText("sam@example.test")).toBeVisible();
  expect(region.getByText("Gestionnaire de commerce · Anglais")).toBeVisible();
  expect(region.getByText("Courriel envoyé")).toBeVisible();
  expect(region.getByText(/Expire le/)).toBeVisible();

  const cancelLabel = "Annuler l’invitation à sam@example.test";
  const cancelTitle = "Annuler l’invitation";
  const firstDialog = await openAction(cancelLabel, cancelTitle);
  expect(firstDialog.getByText(/Le lien ne fonctionnera plus/)).toBeVisible();
  await userEvent.click(firstDialog.getByRole("button", { name: "Conserver l’invitation" }));
  expect(teamWrites(fetchMock, "DELETE")).toEqual([]);

  const dialog = await openAction(cancelLabel, cancelTitle);
  await userEvent.click(dialog.getByRole("button", { name: cancelTitle }));
  expect(await region.findByText("Invitation annulée.")).toBeVisible();
  expect(region.queryByText("sam@example.test")).toBeNull();
  expect(screen.getByText("alex@example.test")).toBeVisible();
  const requests = teamWrites(fetchMock, "DELETE");
  expect(requests).toHaveLength(1);
  expect(requests[0][0]).toBe(`/api/store/team/invitations/${invitation.id}/`);
  expect(requests[0][1]?.headers).toMatchObject({
    "X-Account-Id": testUser("store_manager").id,
    "X-Store-Id": managerTeam.store_id,
  });
});

it("resends explicitly and reports a failed replacement email", async () => {
  let invitations = [invitation];
  const fetchMock = mockStoreTeamApi({
    read: () => Response.json({ ...managerTeam, pending_invitations: invitations }),
    resend: () => {
      invitations = [{ ...invitation, id: "replacement-invitation", delivery: "failed" }];
      return Response.json({ created: true, delivery: "failed" }, { status: 201 });
    },
  });
  renderTeam();

  const dialog = await openAction(
    "Renvoyer l’invitation à sam@example.test",
    "Renvoyer l’invitation",
  );
  expect(dialog.getByText(/Le lien précédent ne fonctionnera plus/)).toBeVisible();
  expect(teamWrites(fetchMock)).toEqual([]);
  await userEvent.click(dialog.getByRole("button", { name: "Renvoyer l’invitation" }));

  const region = within(await pendingRegion());
  expect(await region.findByText(/L’invitation a été remplacée, mais le courriel/)).toBeVisible();
  expect(await region.findByText("Le courriel n’a pas pu être envoyé")).toBeVisible();
  const requests = teamWrites(fetchMock);
  expect(requests).toHaveLength(1);
  expect(requests[0][0]).toBe(`/api/store/team/invitations/${invitation.id}/resend/`);
  expect(requests[0][1]?.headers).toMatchObject({
    "X-Account-Id": testUser("store_manager").id,
    "X-Store-Id": managerTeam.store_id,
  });
  expect(requests[0][1]?.body).toBeUndefined();
});

it("shows the server refusal and keeps the pending row after a refused cancellation", async () => {
  mockStoreTeamApi({
    team: { ...managerTeam, pending_invitations: [invitation] },
    cancel: () =>
      Response.json(
        { code: "invitation_not_found", message: "Cette invitation n’est plus en attente." },
        { status: 404 },
      ),
  });
  renderTeam();

  const dialog = await openAction(
    "Annuler l’invitation à sam@example.test",
    "Annuler l’invitation",
  );
  await userEvent.click(dialog.getByRole("button", { name: "Annuler l’invitation" }));
  expect(await dialog.findByText("Cette invitation n’est plus en attente.")).toBeVisible();
  expect(within(await pendingRegion()).getByText("sam@example.test")).toBeVisible();
});
