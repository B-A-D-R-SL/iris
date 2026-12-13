// AI contribution: 50% or more AI-generated
/** US-06: confirmed server-advertised removals and stale-session writes. */
import { QueryClient } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import App from "../../../app/App";
import { storeTeamKey } from "../../../features/stores/teamApi";
import { CURRENT_USER_QUERY_KEY } from "../../../shared/auth/currentUser";
import { renderWithProviders, testUser } from "../../../test/render";
import {
  managerTeam,
  mockStoreTeamApi,
  selectInvitationRole,
  teamWrites,
} from "../../../test/storeTeam";

const renderTeam = (queryClient?: QueryClient) =>
  renderWithProviders(<App />, { route: "/store/team", queryClient });
const loaded = () => screen.findByText("alex@example.test");
const openRemoval = () =>
  userEvent.click(screen.getByRole("button", { name: "Retirer l’accès de Alex Collaborateur" }));
const confirm = () => userEvent.click(screen.getByRole("button", { name: "Confirmer le retrait" }));

it("confirms the named removal and sends no request when cancelled", async () => {
  const fetchMock = mockStoreTeamApi();
  renderTeam();
  await loaded();
  await openRemoval();
  const dialog = await screen.findByRole("dialog", { name: "Retirer l’accès au commerce" });
  expect(within(dialog).getByText(/Alex Collaborateur \(alex@example.test\)/)).toBeVisible();
  expect(
    within(dialog).getByText(/Son compte sera désactivé.*Pour rétablir son accès/),
  ).toBeVisible();
  await userEvent.click(within(dialog).getByRole("button", { name: "Annuler" }));
  expect(teamWrites(fetchMock, "DELETE")).toEqual([]);
  expect(screen.getByText("alex@example.test")).toBeVisible();
});

it("removes only the selected member after the API confirms and restores useful focus", async () => {
  const fetchMock = mockStoreTeamApi();
  renderTeam();
  await loaded();
  await openRemoval();
  await confirm();
  expect(await screen.findByText("L’accès au commerce a été retiré.")).toBeVisible();
  expect(screen.queryByText("alex@example.test")).toBeNull();
  expect(screen.getByText("manager@example.test")).toBeVisible();
  await waitFor(() =>
    expect(screen.getByRole("heading", { name: "Membres du commerce" })).toHaveFocus(),
  );
  const requests = teamWrites(fetchMock, "DELETE");
  expect(requests).toHaveLength(1);
  expect(requests[0][0]).toBe(`/api/store/team/${managerTeam.members[1].id}/`);
  expect(requests[0][1]?.headers).toMatchObject({
    "Accept-Language": "fr",
    "X-Account-Id": testUser("store_manager").id,
    "X-Store-Id": managerTeam.store_id,
  });
});

it("keeps a refused removal open and the member visible without optimistic deletion", async () => {
  mockStoreTeamApi({
    remove: () =>
      Response.json(
        { code: "member_not_removable", message: "Ce membre ne peut pas être retiré.", fields: {} },
        { status: 403 },
      ),
  });
  renderTeam();
  await loaded();
  await openRemoval();
  await confirm();
  expect(await screen.findByText("Ce membre ne peut pas être retiré.")).toBeVisible();
  expect(screen.getByText("alex@example.test")).toBeVisible();
  expect(screen.getByRole("dialog")).toBeVisible();
  expect(screen.getByRole("button", { name: "Confirmer le retrait" })).toBeEnabled();
  expect(screen.queryByText("L’accès au commerce a été retiré.")).toBeNull();
});

it("does not repeat or close a removal while the request is pending", async () => {
  let release: (response: Response) => void = () => undefined;
  const answer = new Promise<Response>((resolve) => {
    release = resolve;
  });
  const fetchMock = mockStoreTeamApi({ remove: () => answer });
  renderTeam();
  await loaded();
  await openRemoval();
  await confirm();
  await waitFor(() => expect(teamWrites(fetchMock, "DELETE")).toHaveLength(1));
  expect(screen.getByRole("button", { name: "Annuler" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Confirmer le retrait" })).toBeDisabled();
  await userEvent.keyboard("{Escape}");
  expect(screen.getByRole("dialog")).toBeVisible();
  await act(async () => {
    release(new Response(null, { status: 204 }));
  });
  expect(await screen.findByText("L’accès au commerce a été retiré.")).toBeVisible();
  expect(teamWrites(fetchMock, "DELETE")).toHaveLength(1);
});

it("does not replay an old roster response after a confirmed removal", async () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const queryKey = storeTeamKey(testUser("store_manager").id, managerTeam.store_id);
  let release: (response: Response) => void = () => undefined;
  const oldRead = new Promise<Response>((resolve) => {
    release = resolve;
  });
  const updated = { ...managerTeam, members: [managerTeam.members[0]] };
  let reads = 0;
  mockStoreTeamApi({
    read: () => {
      reads += 1;
      if (reads === 2) return oldRead;
      return Response.json(reads === 1 ? managerTeam : updated);
    },
  });
  renderTeam(queryClient);
  await loaded();
  act(() => {
    void queryClient.refetchQueries({ queryKey });
  });
  await waitFor(() => expect(reads).toBe(2));
  await openRemoval();
  await confirm();
  expect(await screen.findByText("L’accès au commerce a été retiré.")).toBeVisible();
  await act(async () => {
    release(Response.json(managerTeam));
  });
  expect(queryClient.getQueryData(queryKey)).toEqual(updated);
  expect(screen.queryByText("alex@example.test")).toBeNull();
});

it("uses the captured store and discards the draft when a refused invite refreshes reassignment", async () => {
  const user = testUser("store_manager");
  let team = managerTeam;
  const fetchMock = mockStoreTeamApi({
    user,
    read: () => Response.json(team),
    invite: () => {
      user.store = "new-store";
      team = { ...managerTeam, store_id: "new-store", members: [] };
      return Response.json(
        { code: "store_changed", message: "Le commerce a changé.", fields: {} },
        { status: 409 },
      );
    },
  });
  renderTeam();
  await loaded();
  fireEvent.change(screen.getByLabelText("Prénom"), { target: { value: "Old draft" } });
  fireEvent.change(screen.getByLabelText("Nom de famille"), { target: { value: "Exemple" } });
  fireEvent.change(screen.getByLabelText("Courriel"), { target: { value: "old@example.test" } });
  await selectInvitationRole();
  await userEvent.click(screen.getByRole("button", { name: "Créer l’invitation" }));
  await screen.findByText("Aucun membre à afficher");
  expect(screen.getByLabelText("Prénom")).toHaveValue("");
  expect(teamWrites(fetchMock)).toHaveLength(1);
  expect(teamWrites(fetchMock)[0][1]?.headers).toMatchObject({
    "X-Account-Id": user.id,
    "X-Store-Id": managerTeam.store_id,
  });
});

it("keeps a new account's draft and cache isolated from an old invitation completing", async () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  let release: (response: Response) => void = () => undefined;
  const answer = new Promise<Response>((resolve) => {
    release = resolve;
  });
  let team = managerTeam;
  const fetchMock = mockStoreTeamApi({ read: () => Response.json(team), invite: () => answer });
  renderTeam(queryClient);
  await loaded();
  fireEvent.change(screen.getByLabelText("Prénom"), { target: { value: "Old" } });
  fireEvent.change(screen.getByLabelText("Nom de famille"), { target: { value: "Draft" } });
  fireEvent.change(screen.getByLabelText("Courriel"), { target: { value: "old@example.test" } });
  await selectInvitationRole();
  await userEvent.click(screen.getByRole("button", { name: "Créer l’invitation" }));
  await waitFor(() => expect(teamWrites(fetchMock)).toHaveLength(1));
  team = { ...managerTeam, store_id: "new-store", members: [] };
  const next = testUser("store_manager", { id: "new-account", store: "new-store" });
  await act(async () => {
    queryClient.setQueryData(CURRENT_USER_QUERY_KEY, next);
  });
  await screen.findByText("Aucun membre à afficher");
  fireEvent.change(screen.getByLabelText("Prénom"), { target: { value: "New draft" } });
  await act(async () => {
    release(Response.json({ created: true, delivery: "pending" }, { status: 201 }));
  });
  await waitFor(() => expect(queryClient.isMutating()).toBe(0));
  expect(screen.getByLabelText("Prénom")).toHaveValue("New draft");
  expect(screen.queryByText("Invitation créée pour old@example.test.")).toBeNull();
  expect(queryClient.getQueryData(storeTeamKey(next.id, next.store))).toEqual(team);
  expect(teamWrites(fetchMock)).toHaveLength(1);
  expect(teamWrites(fetchMock)[0][1]?.headers).toMatchObject({
    "X-Account-Id": testUser("store_manager").id,
    "X-Store-Id": managerTeam.store_id,
  });
});
