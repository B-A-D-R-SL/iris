// AI contribution: 50% or more AI-generated
/** US-06: real manager route, invitations, refusals and bilingual drafts. */
import { QueryClient } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import App from "../../../app/App";
import { CURRENT_USER_QUERY_KEY } from "../../../shared/auth/currentUser";
import i18n from "../../../shared/i18n";
import { expectNoAxeViolations, renderWithProviders, testUser } from "../../../test/render";
import {
  managerTeam,
  mockStoreTeamApi,
  selectInvitationRole,
  teamWrites,
} from "../../../test/storeTeam";

const renderTeam = (queryClient?: QueryClient) =>
  renderWithProviders(<App />, { route: "/store/team", queryClient });
const loaded = () => screen.findByRole("heading", { name: "Membres du commerce" });
const invite = () => userEvent.click(screen.getByRole("button", { name: "Créer l’invitation" }));
function fillInvitation(overrides: Record<string, string> = {}) {
  const values = {
    Prénom: " Sam ",
    "Nom de famille": " Exemple ",
    Courriel: " sam@example.test ",
    ...overrides,
  };
  for (const [label, value] of Object.entries(values))
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
}
const client = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });
const refetchTeam = (queryClient: QueryClient) =>
  act(async () => {
    await queryClient.refetchQueries({ queryKey: ["store-team"] });
  });

it("shows the own-store roster and manager tab accessibly", async () => {
  mockStoreTeamApi();
  const { container } = renderTeam();
  await loaded();
  expect(screen.getByText("alex@example.test")).toBeVisible();
  expect(screen.getByText("manager@example.test")).toBeVisible();
  const roster = screen.getByRole("region", { name: "Membres du commerce" });
  expect(within(roster).getByText("Personnel du commerce")).toBeVisible();
  expect(
    screen.getByText("Tous les champs sont obligatoires, sauf ceux marqués « facultatif »."),
  ).toBeVisible();
  expect(screen.queryByLabelText(/Commerce|Mot de passe/)).toBeNull();
  const navigation = screen.getByRole("navigation", { name: "Navigation principale" });
  expect(within(navigation).getByRole("link", { name: "Équipe" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(
    screen.queryByRole("button", { name: "Retirer l’accès de Camille Responsable" }),
  ).toBeNull();
  await expectNoAxeViolations(container);
});

it.each(["store_staff", "store_manager"] as const)(
  "invites %s with only allowed fields and captured identity",
  async (role) => {
    const fetchMock = mockStoreTeamApi();
    document.cookie = "csrftoken=team-csrf; path=/";
    renderTeam();
    await loaded();
    fillInvitation();
    await selectInvitationRole(role === "store_manager" ? "Gestionnaire de commerce" : undefined);
    await invite();
    expect(await screen.findByText("Invitation créée pour sam@example.test.")).toBeVisible();
    const requests = teamWrites(fetchMock);
    expect(requests).toHaveLength(1);
    expect(requests[0][0]).toBe("/api/store/team/");
    expect(JSON.parse(String(requests[0][1]?.body))).toEqual({
      first_name: "Sam",
      last_name: "Exemple",
      email: "sam@example.test",
      role,
    });
    expect(requests[0][1]?.headers).toMatchObject({
      "X-CSRFToken": "team-csrf",
      "Accept-Language": "fr",
      "X-Account-Id": testUser("store_manager").id,
      "X-Store-Id": managerTeam.store_id,
    });
    expect(screen.getByLabelText("Prénom")).toHaveValue("");
    expect(screen.queryByText("sam@example.test")).toBeNull();
    expect(
      fetchMock.mock.calls.filter(
        ([url, options]) => url === "/api/store/team/" && options?.method === "GET",
      ),
    ).toHaveLength(2);
    document.cookie = "csrftoken=; Max-Age=0; path=/";
  },
);

it("requires an explicit choice and offers only roles returned by the API", async () => {
  const fetchMock = mockStoreTeamApi({
    team: { ...managerTeam, invitable_roles: ["store_manager"] },
  });
  renderTeam();
  await loaded();
  fillInvitation();
  await invite();
  expect(await screen.findByText("Remplissez ce champ.")).toBeVisible();
  expect(teamWrites(fetchMock)).toEqual([]);
  await userEvent.click(screen.getByRole("combobox", { name: "Rôle" }));
  expect(screen.queryByRole("option", { name: "Personnel du commerce" })).toBeNull();
  await userEvent.click(screen.getByRole("option", { name: "Gestionnaire de commerce" }));
  await invite();
  expect(await screen.findByText("Invitation créée pour sam@example.test.")).toBeVisible();
  expect(JSON.parse(String(teamWrites(fetchMock)[0][1]?.body)).role).toBe("store_manager");
});

it("sends the chosen email language and reports an immediate delivery failure", async () => {
  const fetchMock = mockStoreTeamApi({
    invite: () => Response.json({ created: true, delivery: "failed" }, { status: 201 }),
  });
  renderTeam();
  await loaded();
  fillInvitation();
  await selectInvitationRole();
  await userEvent.click(
    screen.getByRole("combobox", { name: "Langue du courriel d’invitation (facultatif)" }),
  );
  await userEvent.click(screen.getByRole("option", { name: "Anglais" }));
  await invite();

  expect(
    await screen.findByText(/L’invitation a été créée pour sam@example\.test, mais le courriel/),
  ).toBeVisible();
  expect(screen.queryByText("Invitation créée pour sam@example.test.")).toBeNull();
  const request = teamWrites(fetchMock)[0][1];
  expect(JSON.parse(String(request?.body))).toMatchObject({ language: "en" });
  expect(request?.headers).toMatchObject({ "Accept-Language": "fr" });
});

it.each(["store_staff", "beneficiary", "intake_worker", "admin", "signed-out"] as const)(
  "does not load the team for %s",
  async (role) => {
    const fetchMock = mockStoreTeamApi({ user: role === "signed-out" ? null : testUser(role) });
    renderTeam();
    const heading =
      role === "signed-out"
        ? "Connexion"
        : role === "store_staff"
          ? "Publier une offre"
          : role === "beneficiary"
            ? "Accueil"
            : "Foyers";
    await screen.findByRole("heading", { name: heading, level: 1 });
    expect(fetchMock.mock.calls.some(([url]) => String(url).startsWith("/api/store/team/"))).toBe(
      false,
    );
    expect(screen.queryByRole("link", { name: "Équipe" })).toBeNull();
  },
);

it("hides the Team tab and redirects when the API declines the manager's capability", async () => {
  const fetchMock = mockStoreTeamApi({
    user: testUser("store_manager", { can_manage_store_team: false }),
  });
  renderTeam();
  await screen.findByRole("heading", { name: "Publier une offre", level: 1 });
  expect(screen.queryByRole("link", { name: "Équipe" })).toBeNull();
  expect(fetchMock.mock.calls.some(([url]) => url === "/api/store/team/")).toBe(false);
});

it.each([
  ["Prénom", " ", "Remplissez ce champ."],
  ["Nom de famille", "x".repeat(101), "Entrez au plus 100 caractères."],
  ["Courriel", "invalid", "Entrez un courriel valide."],
])("validates %s without sending the invitation", async (label, value, message) => {
  const fetchMock = mockStoreTeamApi();
  renderTeam();
  await loaded();
  fillInvitation({ [label]: value });
  await selectInvitationRole();
  await invite();
  expect(await screen.findByText(message)).toBeVisible();
  expect(screen.getByRole("group", { name: "Erreurs de l’invitation" })).toHaveFocus();
  expect(screen.getByLabelText(label)).toHaveValue(value);
  expect(teamWrites(fetchMock)).toEqual([]);
});

it("keeps server field errors and clears only the old failure when a field changes", async () => {
  mockStoreTeamApi({
    invite: () =>
      Response.json(
        {
          message: "Vérifiez les renseignements.",
          fields: { email: ["Courriel déjà utilisé."], last_name: ["Nom refusé par le serveur."] },
        },
        { status: 400 },
      ),
  });
  renderTeam();
  await loaded();
  fillInvitation();
  await selectInvitationRole();
  await invite();
  expect(await screen.findByText("Courriel déjà utilisé.")).toBeVisible();
  expect(screen.getByText("L’invitation n’a pas été créée")).toBeVisible();
  await waitFor(() =>
    expect(screen.getByRole("group", { name: "Erreurs de l’invitation" })).toHaveFocus(),
  );
  const email = screen.getByLabelText("Courriel");
  expect(email).toHaveValue("sam@example.test");
  await userEvent.clear(email);
  expect(email).toHaveFocus();
  expect(screen.queryByText("L’invitation n’a pas été créée")).toBeNull();
  expect(screen.getByText("Nom refusé par le serveur.")).toBeVisible();
  await act(() => i18n.changeLanguage("en"));
  expect(screen.queryByText("Nom refusé par le serveur.")).toBeNull();
  expect(screen.getByLabelText("Last name")).toHaveValue(" Exemple ");
});

it("keeps a failed invitation draft and retries without duplicate submission", async () => {
  let calls = 0;
  const fetchMock = mockStoreTeamApi({
    invite: () => {
      if (calls++ === 0) throw new TypeError("offline");
      return Response.json({ created: true, delivery: "pending" }, { status: 201 });
    },
  });
  renderTeam();
  await loaded();
  fillInvitation();
  await selectInvitationRole();
  await invite();
  expect(
    await screen.findByText("La demande a échoué. Vos renseignements sont conservés. Réessayez."),
  ).toBeVisible();
  expect(screen.getByLabelText("Prénom")).toHaveValue(" Sam ");
  await invite();
  expect(await screen.findByText("Invitation créée pour sam@example.test.")).toBeVisible();
  expect(teamWrites(fetchMock)).toHaveLength(2);
});

it("keeps the draft and disables all invitation controls while pending", async () => {
  let release: (response: Response) => void = () => undefined;
  const answer = new Promise<Response>((resolve) => {
    release = resolve;
  });
  const fetchMock = mockStoreTeamApi({ invite: () => answer });
  renderTeam();
  await loaded();
  fillInvitation();
  await selectInvitationRole();
  await invite();
  await waitFor(() => expect(teamWrites(fetchMock)).toHaveLength(1));
  expect(screen.getByLabelText("Prénom")).toBeDisabled();
  expect(screen.getByLabelText("Courriel")).toBeDisabled();
  expect(screen.getByRole("combobox", { name: "Rôle" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Créer l’invitation" })).toBeDisabled();
  await invite();
  expect(teamWrites(fetchMock)).toHaveLength(1);
  await act(async () => {
    release(Response.json({ created: true, delivery: "pending" }, { status: 201 }));
  });
  expect(await screen.findByText("Invitation créée pour sam@example.test.")).toBeVisible();
  expect(screen.getByLabelText("Prénom")).toBeEnabled();
});

it("keeps a draft when language changes and submits in the new language", async () => {
  const fetchMock = mockStoreTeamApi();
  renderTeam();
  await loaded();
  fillInvitation();
  await selectInvitationRole();
  const reads = fetchMock.mock.calls.length;
  await act(() => i18n.changeLanguage("en"));
  expect(screen.getByLabelText("First name")).toHaveValue(" Sam ");
  expect(screen.getByLabelText("Email address")).toHaveValue("sam@example.test");
  expect(fetchMock.mock.calls).toHaveLength(reads);
  await userEvent.click(screen.getByRole("button", { name: "Create invitation" }));
  expect(await screen.findByText("Invitation created for sam@example.test.")).toBeVisible();
  expect(teamWrites(fetchMock)[0][1]?.headers).toMatchObject({ "Accept-Language": "en" });
});

it.each([401, 403, 404, 409])(
  "hides cached member details after a background %i refusal",
  async (status) => {
    const queryClient = client();
    let refused = false;
    mockStoreTeamApi({
      read: () => (refused ? new Response(null, { status }) : Response.json(managerTeam)),
    });
    renderTeam(queryClient);
    await loaded();
    refused = true;
    await refetchTeam(queryClient);
    expect(await screen.findByText("L’équipe de votre commerce est indisponible")).toBeVisible();
    expect(screen.queryByText("alex@example.test")).toBeNull();
    expect(screen.queryByLabelText("Prénom")).toBeNull();
  },
);

it("renders the API's stale-session refusal only in the language of that request", async () => {
  const fetchMock = mockStoreTeamApi({
    read: () =>
      Response.json(
        { code: "store_changed", message: "Votre commerce a changé." },
        { status: 409 },
      ),
  });
  renderTeam();
  expect(await screen.findByText("Votre commerce a changé.")).toBeVisible();
  expect(screen.queryByText("alex@example.test")).toBeNull();
  expect(screen.queryByLabelText("Prénom")).toBeNull();
  const reads = fetchMock.mock.calls.length;
  await act(() => i18n.changeLanguage("en"));
  expect(screen.getByText("Your store’s team is unavailable")).toBeVisible();
  expect(screen.getByText("Check your Internet connection, then try again.")).toBeVisible();
  expect(screen.queryByText("Votre commerce a changé.")).toBeNull();
  expect(fetchMock.mock.calls).toHaveLength(reads);
});

it("shows a retry when refreshing the roster fails and restores the team after a successful read", async () => {
  const queryClient = client();
  let failed = false;
  mockStoreTeamApi({
    read: () => (failed ? new Response(null, { status: 500 }) : Response.json(managerTeam)),
  });
  renderTeam(queryClient);
  await loaded();
  failed = true;
  await refetchTeam(queryClient);
  expect(await screen.findByText("L’équipe de votre commerce est indisponible")).toBeVisible();
  expect(screen.queryByText("alex@example.test")).toBeNull();
  expect(screen.queryByLabelText("Prénom")).toBeNull();
  failed = false;
  await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
  await loaded();
  expect(screen.getByRole("button", { name: "Créer l’invitation" })).toBeEnabled();
});

it("replaces the old account's draft when the session identity changes", async () => {
  const queryClient = client();
  let team = managerTeam;
  mockStoreTeamApi({ read: () => Response.json(team) });
  renderTeam(queryClient);
  await loaded();
  fillInvitation();
  team = { ...managerTeam, store_id: "new-store", members: [] };
  await act(async () => {
    queryClient.setQueryData(
      CURRENT_USER_QUERY_KEY,
      testUser("store_manager", { id: "new-account", store: "new-store" }),
    );
  });
  await screen.findByText("Aucun membre à afficher");
  expect(screen.getByLabelText("Prénom")).toHaveValue("");
  expect(screen.queryByText("alex@example.test")).toBeNull();
});
