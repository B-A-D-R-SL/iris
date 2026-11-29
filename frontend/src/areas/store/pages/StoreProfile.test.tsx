// AI contribution: 50% or more AI-generated
/** US-15: the real routed manager page, its restricted writes and session boundary. */
import { QueryClient } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import App from "../../../app/App";
import { storeProfileKey } from "../../../features/stores/profileApi";
import { CURRENT_USER_QUERY_KEY } from "../../../shared/auth/currentUser";
import { expectNoAxeViolations, renderWithProviders, testUser } from "../../../test/render";
import { managerProfile, mockStoreProfileApi, profilePatches } from "../../../test/storeProfile";

const renderProfile = (queryClient?: QueryClient) =>
  renderWithProviders(<App />, { route: "/store/profile", queryClient });
const loaded = () => screen.findByLabelText(/^Courriel/);
const save = () =>
  userEvent.click(screen.getByRole("button", { name: "Enregistrer les modifications" }));
const profileClient = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });
const refetchProfile = (queryClient: QueryClient) =>
  act(async () => {
    await queryClient.refetchQueries({ queryKey: ["store-profile"] });
  });
const refreshedProfile = {
  ...managerProfile,
  email: "latest@commerce.example",
  phone: "+15145550220",
  opening_hours: { ...managerProfile.opening_hours, mon: { open: "09:00", close: "18:00" } },
  opening_hours_version: "e".repeat(64),
};

async function editAllDetails(email: HTMLElement) {
  await userEvent.clear(email);
  await userEvent.type(email, "nouveau@commerce.example");
  const phone = screen.getByLabelText(/^Téléphone/);
  await userEvent.clear(phone);
  await userEvent.type(phone, "5145550220");
  const instructions = screen.getByRole("textbox", { name: /^Instructions pour la cueillette/ });
  await userEvent.clear(instructions);
  await userEvent.type(instructions, "Entrée principale");
  fireEvent.change(screen.getByLabelText("Heure de fermeture, Lun"), {
    target: { value: "19:00" },
  });
}

function expectFourChanges(init?: RequestInit) {
  const body = JSON.parse(String(init?.body));
  expect(Object.keys(body).sort()).toEqual([
    "email",
    "opening_hours",
    "phone",
    "pickup_instructions",
  ]);
  expect(body).toMatchObject({
    email: "nouveau@commerce.example",
    phone: "+15145550220",
    pickup_instructions: "Entrée principale",
    opening_hours: { mon: { open: "08:00", close: "19:00" } },
  });
  expect(body.opening_hours).not.toHaveProperty("notes");
}

it("shows readonly identity, four editable details and the manager's selected tab accessibly", async () => {
  mockStoreProfileApi();
  const { container } = renderProfile();
  await loaded();
  expect(screen.getByText(managerProfile.name)).toBeInTheDocument();
  expect(screen.getByText("1234 rue Exemple, B")).toBeInTheDocument();
  expect(screen.getByText(/Pour modifier le nom ou l’adresse/)).toBeInTheDocument();
  expect(screen.getByText(/Il ne change pas votre courriel de connexion/)).toBeInTheDocument();
  expect(screen.queryByRole("textbox", { name: /Nom du magasin|Code postal|Ville/ })).toBeNull();
  expect(screen.queryByRole("switch")).toBeNull();
  expect(screen.getByLabelText(/^Téléphone/)).toHaveValue("(514) 555-0110");
  const nav = screen.getByRole("navigation", { name: "Navigation principale" });
  expect(within(nav).getByRole("link", { name: "Mon commerce" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expectNoAxeViolations(container);
});

it("saves only four changed fields, with CSRF and the captured manager identity", async () => {
  const fetchMock = mockStoreProfileApi();
  document.cookie = "csrftoken=manager-csrf; path=/";
  renderProfile();
  const email = await loaded();
  await editAllDetails(email);
  await save();
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
  const requests = profilePatches(fetchMock);
  expect(requests).toHaveLength(1);
  const [path, init] = requests[0];
  expect(path).toBe("/api/store/profile/");
  expect(init?.headers).toMatchObject({
    "X-Account-Id": testUser("store_manager").id,
    "X-CSRFToken": "manager-csrf",
    "X-Store-Id": managerProfile.id,
    "X-Opening-Hours-Version": managerProfile.opening_hours_version,
  });
  expectFourChanges(init);
  expect(screen.getByRole("button", { name: "Enregistrer les modifications" })).toBeDisabled();
  expect(screen.getByLabelText(/^Courriel/)).toHaveValue("nouveau@commerce.example");
  expect(fetchMock.mock.calls.some(([url]) => String(url).startsWith("/api/staff/stores/"))).toBe(
    false,
  );
  document.cookie = "csrftoken=; Max-Age=0; path=/";
});

it("discards edits without a request and does not send an unchanged form", async () => {
  const fetchMock = mockStoreProfileApi();
  renderProfile();
  const email = await loaded();
  expect(screen.getByRole("button", { name: "Enregistrer les modifications" })).toBeDisabled();
  await userEvent.clear(email);
  await userEvent.type(email, "autre@commerce.example");
  expect(screen.getByLabelText("Courriel *")).toHaveValue("autre@commerce.example");
  await userEvent.click(screen.getByRole("button", { name: "Annuler les modifications" }));
  expect(email).toHaveValue(managerProfile.email);
  expect(screen.queryByText("Modifications non enregistrées")).toBeNull();
  expect(profilePatches(fetchMock)).toEqual([]);
});

it("retains a refused draft and displays the server's field errors", async () => {
  mockStoreProfileApi({
    patch: () =>
      Response.json(
        {
          message: "Vérifiez le courriel.",
          fields: { email: ["Courriel refusé par le serveur."] },
        },
        { status: 400 },
      ),
  });
  renderProfile();
  const email = await loaded();
  await userEvent.clear(email);
  await userEvent.type(email, "refuse@commerce.example");
  await save();
  expect(await screen.findByText("Courriel refusé par le serveur.")).toBeInTheDocument();
  await waitFor(() =>
    expect(screen.getByRole("group", { name: "Erreurs à corriger" })).toHaveFocus(),
  );
  expect(email).toHaveValue("refuse@commerce.example");
  expect(screen.getByText("Les modifications n’ont pas été enregistrées")).toBeInTheDocument();
});

it("clears an old save failure on correction without clearing other errors or moving focus", async () => {
  const fetchMock = mockStoreProfileApi({
    patch: () =>
      Response.json(
        {
          message: "Vérifiez les coordonnées.",
          fields: {
            email: ["Courriel refusé par le serveur."],
            phone: ["Téléphone refusé par le serveur."],
          },
        },
        { status: 400 },
      ),
  });
  renderProfile();
  const email = await loaded();
  const summary = screen.getByRole("group", { name: "Erreurs à corriger" });
  fireEvent.change(email, { target: { value: "" } });
  await save();
  expect(summary).toHaveFocus();
  expect(profilePatches(fetchMock)).toEqual([]);
  fireEvent.change(email, { target: { value: "refuse@commerce.example" } });
  await save();
  expect(await screen.findByText("Courriel refusé par le serveur.")).toBeInTheDocument();
  await waitFor(() => expect(summary).toHaveFocus());
  expect(screen.getByText("Les modifications n’ont pas été enregistrées")).toBeInTheDocument();

  await userEvent.clear(email);
  expect(email).toHaveFocus();
  expect(screen.queryByText("Les modifications n’ont pas été enregistrées")).toBeNull();
  expect(screen.queryByText("Vérifiez les coordonnées.")).toBeNull();
  expect(screen.queryByText("Courriel refusé par le serveur.")).toBeNull();
  expect(screen.getByText("Téléphone refusé par le serveur.")).toBeInTheDocument();
  await userEvent.type(email, "ok@ex.io");
  expect(email).toHaveValue("ok@ex.io");
  expect(email).toHaveFocus();
  expect(screen.getByText("Modifications non enregistrées")).toBeInTheDocument();
  expect(profilePatches(fetchMock)).toHaveLength(1);
});

it("keeps a network-failed draft and saves it on retry", async () => {
  let calls = 0;
  mockStoreProfileApi({
    patch: (body) => {
      if (calls++ === 0) throw new TypeError("offline");
      return Response.json({ ...managerProfile, ...body });
    },
  });
  renderProfile();
  const email = await loaded();
  await userEvent.clear(email);
  await userEvent.type(email, "retry@commerce.example");
  await save();
  expect(await screen.findByText(/La connexion a été perdue/)).toBeInTheDocument();
  expect(email).toHaveValue("retry@commerce.example");
  await save();
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
});

it("lets a deactivated store update details without activation controls", async () => {
  mockStoreProfileApi({ profile: { ...managerProfile, is_active: false } });
  renderProfile();
  const email = await loaded();
  expect(screen.getByText("Ce commerce est désactivé")).toBeInTheDocument();
  expect(screen.queryByRole("switch")).toBeNull();
  await userEvent.clear(email);
  await userEvent.type(email, "inactive@commerce.example");
  await save();
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
});

it.each(["store_staff", "beneficiary", "intake_worker", "admin", "signed-out"] as const)(
  "does not request a profile for %s",
  async (role) => {
    const user = role === "signed-out" ? null : testUser(role);
    const fetchMock = mockStoreProfileApi({ user });
    renderProfile();
    const heading =
      role === "signed-out"
        ? "Connexion"
        : role === "store_staff"
          ? "Publier une offre"
          : role === "beneficiary"
            ? "Offres"
            : "Foyers";
    await screen.findByRole("heading", { name: heading, level: 1 });
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/store/profile/")).toBe(false);
    expect(screen.queryByRole("link", { name: "Mon commerce" })).toBeNull();
  },
);

it("explains a manager account without profile access", async () => {
  mockStoreProfileApi({ read: () => new Response(null, { status: 403 }) });
  renderProfile();
  expect(
    await screen.findByText("Le profil de votre commerce est indisponible"),
  ).toBeInTheDocument();
  expect(screen.queryByLabelText(/^Courriel/)).toBeNull();
  expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
});

it("never shows a response for another store under a stale account identity", async () => {
  mockStoreProfileApi({
    profile: { ...managerProfile, id: "different-store", name: "Other store" },
  });
  renderProfile();
  expect(
    await screen.findByText(/Le compte connecté ou son commerce a changé/),
  ).toBeInTheDocument();
  expect(screen.queryByText("Other store")).toBeNull();
  expect(screen.queryByLabelText(/^Courriel/)).toBeNull();
});

it("loads a different session's profile without carrying the previous draft", async () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  let profile = managerProfile;
  mockStoreProfileApi({ read: () => Response.json(profile) });
  renderProfile(queryClient);
  const email = await loaded();
  await userEvent.clear(email);
  await userEvent.type(email, "old-draft@commerce.example");
  profile = { ...managerProfile, id: "new-store", email: "new-store@commerce.example" };
  await act(async () => {
    queryClient.setQueryData(
      CURRENT_USER_QUERY_KEY,
      testUser("store_manager", { id: "new-account", store: "new-store" }),
    );
  });
  await waitFor(() =>
    expect(screen.getByLabelText(/^Courriel/)).toHaveValue("new-store@commerce.example"),
  );
  expect(screen.queryByDisplayValue("old-draft@commerce.example")).toBeNull();
});

it.each([401, 403, 404])("hides the cached form after a background %i refusal", async (status) => {
  const queryClient = profileClient();
  let refused = false;
  mockStoreProfileApi({
    read: () => (refused ? new Response(null, { status }) : Response.json(managerProfile)),
  });
  renderProfile(queryClient);
  await loaded();
  refused = true;
  await refetchProfile(queryClient);
  expect(
    await screen.findByText("Le profil de votre commerce est indisponible"),
  ).toBeInTheDocument();
  expect(screen.queryByLabelText(/^Courriel/)).toBeNull();
  expect(screen.queryByText(managerProfile.name)).toBeNull();
});

it.each(["network", "server"])(
  "keeps a dirty draft after a background %s failure",
  async (failure) => {
    const queryClient = profileClient();
    let refused = false;
    mockStoreProfileApi({
      read: () => {
        if (!refused) return Response.json(managerProfile);
        if (failure === "network") throw new TypeError("offline");
        return new Response(null, { status: 500 });
      },
    });
    renderProfile(queryClient);
    const email = await loaded();
    fireEvent.change(email, { target: { value: "draft@ex.io" } });
    refused = true;
    await refetchProfile(queryClient);
    expect(email).toHaveValue("draft@ex.io");
    expect(screen.getByText("Modifications non enregistrées")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enregistrer les modifications" })).toBeEnabled();
    expect(screen.queryByText("Le profil de votre commerce est indisponible")).toBeNull();
  },
);

it("updates pristine fields and their baseline after a successful background refresh", async () => {
  const queryClient = profileClient();
  let profile = managerProfile;
  const fetchMock = mockStoreProfileApi({ read: () => Response.json(profile) });
  renderProfile(queryClient);
  const email = await loaded();
  profile = refreshedProfile;
  await refetchProfile(queryClient);
  await waitFor(() => expect(email).toHaveValue(refreshedProfile.email));
  expect(screen.getByLabelText(/^Téléphone/)).toHaveValue("(514) 555-0220");
  expect(screen.getByLabelText("Heure de fermeture, Lun")).toHaveValue("18:00");
  expect(screen.getByRole("button", { name: "Enregistrer les modifications" })).toBeDisabled();
  expect(screen.queryByText("Modifications non enregistrées")).toBeNull();
  expect(profilePatches(fetchMock)).toEqual([]);
});

it("preserves a dirty draft on refresh and discards it into the latest profile", async () => {
  const queryClient = profileClient();
  let profile = managerProfile;
  const fetchMock = mockStoreProfileApi({ read: () => Response.json(profile) });
  renderProfile(queryClient);
  const email = await loaded();
  fireEvent.change(email, { target: { value: "draft@ex.io" } });
  profile = refreshedProfile;
  await refetchProfile(queryClient);
  expect(email).toHaveValue("draft@ex.io");
  expect(screen.getByLabelText(/^Téléphone/)).toHaveValue("(514) 555-0110");
  expect(screen.getByLabelText("Heure de fermeture, Lun")).toHaveValue("20:00");
  await userEvent.click(screen.getByRole("button", { name: "Annuler les modifications" }));
  expect(email).toHaveValue(refreshedProfile.email);
  expect(screen.getByLabelText(/^Téléphone/)).toHaveValue("(514) 555-0220");
  expect(screen.getByLabelText("Heure de fermeture, Lun")).toHaveValue("18:00");
  expect(screen.getByRole("button", { name: "Enregistrer les modifications" })).toBeDisabled();
  expect(profilePatches(fetchMock)).toEqual([]);
});

it("does not patch untouched old fields when a dirty draft outlives a refresh", async () => {
  const queryClient = profileClient();
  let profile = managerProfile;
  const fetchMock = mockStoreProfileApi({
    read: () => Response.json(profile),
    patch: (body) => Response.json({ ...profile, ...body }),
  });
  renderProfile(queryClient);
  const email = await loaded();
  fireEvent.change(email, { target: { value: "draft@ex.io" } });
  profile = refreshedProfile;
  await refetchProfile(queryClient);
  await save();
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
  const requests = profilePatches(fetchMock);
  expect(requests).toHaveLength(1);
  expect(JSON.parse(String(requests[0][1]?.body))).toEqual({ email: "draft@ex.io" });
  expect(requests[0][1]?.headers).not.toHaveProperty("X-Opening-Hours-Version");
  expect(screen.getByLabelText(/^Téléphone/)).toHaveValue("(514) 555-0220");
});

it("discards the old-store draft when a refused save refreshes a changed assignment", async () => {
  const queryClient = profileClient();
  const user = testUser("store_manager");
  let profile = managerProfile;
  const fetchMock = mockStoreProfileApi({
    user,
    read: () => Response.json(profile),
    patch: () => {
      user.store = "new-store";
      profile = { ...refreshedProfile, id: "new-store" };
      return Response.json({ code: "store_changed" }, { status: 409 });
    },
  });
  renderProfile(queryClient);
  const email = await loaded();
  fireEvent.change(email, { target: { value: "old-draft@ex.io" } });
  await save();
  await waitFor(() =>
    expect(screen.getByLabelText(/^Courriel/)).toHaveValue(refreshedProfile.email),
  );
  expect(screen.queryByDisplayValue("old-draft@ex.io")).toBeNull();
  expect(screen.queryByText("Modifications non enregistrées")).toBeNull();
  expect(screen.getByRole("button", { name: "Enregistrer les modifications" })).toBeDisabled();
  expect(profilePatches(fetchMock)).toHaveLength(1);
  expect(profilePatches(fetchMock)[0][1]?.headers).toMatchObject({
    "X-Account-Id": user.id,
    "X-Store-Id": managerProfile.id,
  });
  const queryKey = storeProfileKey(user.id, user.store);
  expect(queryClient.getQueryData(queryKey)).toEqual(profile);
});
