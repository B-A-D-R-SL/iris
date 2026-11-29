// AI contribution: 50% or more AI-generated
/** US-15: schedule migration, conflicting edits, bilingual drafts and pending saves. */
import { QueryClient } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import App from "../../../app/App";
import { storeProfileKey } from "../../../features/stores/profileApi";
import i18n from "../../../shared/i18n";
import { renderWithProviders, testUser } from "../../../test/render";
import { managerProfile, mockStoreProfileApi, profilePatches } from "../../../test/storeProfile";

const renderProfile = (queryClient?: QueryClient) =>
  renderWithProviders(<App />, { route: "/store/profile", queryClient });
const save = () =>
  userEvent.click(screen.getByRole("button", { name: "Enregistrer les modifications" }));
const saveButton = () => screen.getByRole("button", { name: "Enregistrer les modifications" });
const cancelButton = () => screen.getByRole("button", { name: "Annuler les modifications" });
const mondayClose = () => screen.getByLabelText("Heure de fermeture, Lun");
const changeMondayClose = (value: string) => fireEvent.change(mondayClose(), { target: { value } });

const closedWeek = {
  mon: null,
  tue: null,
  wed: null,
  thu: null,
  fri: null,
  sat: null,
  sun: null,
};

async function saveInitialSchedule(notes: string | null) {
  const profile = { ...managerProfile, opening_hours: { ...closedWeek, notes } };
  const fetchMock = mockStoreProfileApi({ profile });
  renderProfile();
  const email = await screen.findByLabelText(/^Courriel/);
  if (notes) expect(screen.getByText(/Lun-ven 8h-20h/)).toBeInTheDocument();
  expect(screen.queryByDisplayValue(notes ?? "not-a-note")).toBeNull();
  fireEvent.change(email, { target: { value: "new@commerce.example" } });
  await save();
  expect(await screen.findByText(/Corrigez 1 champ/)).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Erreurs à corriger" })).toHaveFocus();
  expect(profilePatches(fetchMock)).toEqual([]);
  fireEvent.change(screen.getByLabelText("Heure d’ouverture, Lun"), {
    target: { value: "09:00" },
  });
  fireEvent.change(screen.getByLabelText("Heure de fermeture, Lun"), {
    target: { value: "17:00" },
  });
  for (const day of ["Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]) {
    fireEvent.click(screen.getByLabelText(`${day} fermé`));
  }
  await save();
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
  const body = JSON.parse(String(profilePatches(fetchMock)[0][1]?.body));
  expect(body.opening_hours).toEqual({ ...closedWeek, mon: { open: "09:00", close: "17:00" } });
  if (notes) expect(screen.getByText(/Lun-ven 8h-20h/)).toBeInTheDocument();
}

it.each([null, "Lun-ven 8h-20h"])(
  "requires a structured first schedule and preserves readonly notes (%s)",
  saveInitialSchedule,
);

it("refuses closing before opening without a request", async () => {
  const fetchMock = mockStoreProfileApi();
  renderProfile();
  await screen.findByLabelText(/^Courriel/);
  changeMondayClose("07:00");
  await save();
  expect(await screen.findByText(/L’heure de fermeture doit suivre/)).toBeInTheDocument();
  expect(profilePatches(fetchMock)).toEqual([]);
});

it("keeps unsaved contacts and hours when the interface switches language", async () => {
  const fetchMock = mockStoreProfileApi();
  renderProfile();
  const email = await screen.findByLabelText(/^Courriel/);
  await userEvent.clear(email);
  await userEvent.type(email, "draft@commerce.example");
  changeMondayClose("19:00");
  const readsBefore = fetchMock.mock.calls.filter(([url]) => url === "/api/store/profile/").length;
  await act(() => i18n.changeLanguage("en"));
  expect(await screen.findByRole("heading", { name: "My store", level: 1 })).toBeInTheDocument();
  expect(screen.getByLabelText("Email address *")).toHaveValue("draft@commerce.example");
  expect(screen.getByLabelText("Mon closing time")).toHaveValue("19:00");
  expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
  expect(fetchMock.mock.calls.filter(([url]) => url === "/api/store/profile/")).toHaveLength(
    readsBefore,
  );
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(await screen.findByText("Changes saved")).toBeInTheDocument();
  expect(profilePatches(fetchMock)[0][1]?.headers).toMatchObject({ "Accept-Language": "en" });
});

it("disables all draft inputs while a save is pending", async () => {
  let release: (response: Response) => void = () => undefined;
  const answer = new Promise<Response>((resolve) => {
    release = resolve;
  });
  const fetchMock = mockStoreProfileApi({ patch: () => answer });
  renderProfile();
  const email = await screen.findByLabelText(/^Courriel/);
  await userEvent.clear(email);
  await userEvent.type(email, "pending@commerce.example");
  await save();
  await waitFor(() => expect(profilePatches(fetchMock)).toHaveLength(1));
  expect(email).toBeDisabled();
  expect(screen.getByLabelText(/^Téléphone/)).toBeDisabled();
  expect(mondayClose()).toBeDisabled();
  expect(cancelButton()).toBeDisabled();
  await act(async () => {
    release(Response.json({ ...managerProfile, email: "pending@commerce.example" }));
  });
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
  expect(email).toBeEnabled();
  expect(profilePatches(fetchMock)).toHaveLength(1);
});

function mockHoursConflict() {
  const initial = { ...managerProfile, opening_hours_version: "a".repeat(64) };
  const latest = {
    ...initial,
    opening_hours: { ...initial.opening_hours, mon: { open: "09:00", close: "18:00" } },
    opening_hours_version: "b".repeat(64),
  };
  const saved = {
    ...latest,
    opening_hours: { ...latest.opening_hours, mon: { open: "09:00", close: "19:00" } },
    opening_hours_version: "c".repeat(64),
  };
  let reads = 0;
  let patches = 0;
  const fetchMock = mockStoreProfileApi({
    read: () => {
      reads += 1;
      if (reads === 1) return Response.json(initial);
      if (reads === 2) return new Response(null, { status: 500 });
      return Response.json(latest);
    },
    patch: () =>
      patches++ === 0
        ? Response.json({ code: "opening_hours_changed" }, { status: 409 })
        : Response.json(saved),
  });
  return { fetchMock, initial, latest, saved };
}

async function refuseHoursDraft() {
  const scenario = mockHoursConflict();
  renderProfile();
  const email = await screen.findByLabelText(/^Courriel/);
  fireEvent.change(email, { target: { value: "draft@commerce.example" } });
  changeMondayClose("19:00");
  await save();
  expect(await screen.findByText("Les heures d’ouverture ont changé")).toBeInTheDocument();
  expect(profilePatches(scenario.fetchMock)[0][1]?.headers).toMatchObject({
    "X-Opening-Hours-Version": scenario.initial.opening_hours_version,
    "X-Store-Id": scenario.initial.id,
  });
  expect(saveButton()).toBeDisabled();
  expect(cancelButton()).toBeDisabled();
  return { ...scenario, email };
}

it("requires a successful refresh and review before resaving a conflicting weekly schedule", async () => {
  const { fetchMock, latest, email } = await refuseHoursDraft();
  const refresh = () => screen.getByRole("button", { name: "Actualiser le profil" });
  changeMondayClose("19:30");
  expect(saveButton()).toBeDisabled();
  await userEvent.click(refresh());
  expect(
    await screen.findByText(
      "Le profil n’a pas pu être actualisé. Réessayez avant d’annuler vos modifications.",
    ),
  ).toBeInTheDocument();
  expect(email).toHaveValue("draft@commerce.example");
  expect(mondayClose()).toHaveValue("19:30");
  expect(saveButton()).toBeDisabled();
  expect(cancelButton()).toBeDisabled();
  await userEvent.click(refresh());
  await waitFor(() => expect(cancelButton()).toBeEnabled());
  expect(email).toHaveValue("draft@commerce.example");
  expect(mondayClose()).toHaveValue("19:30");
  expect(saveButton()).toBeDisabled();
  expect(profilePatches(fetchMock)).toHaveLength(1);
  await userEvent.click(cancelButton());
  expect(email).toHaveValue(latest.email);
  expect(mondayClose()).toHaveValue("18:00");
  expect(screen.getByLabelText("Heure d’ouverture, Lun")).toHaveValue("09:00");
  expect(screen.queryByText("Les heures d’ouverture ont changé")).toBeNull();
  changeMondayClose("19:00");
  await save();
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
  expect(profilePatches(fetchMock)).toHaveLength(2);
  expect(profilePatches(fetchMock)[1][1]?.headers).toMatchObject({
    "X-Opening-Hours-Version": latest.opening_hours_version,
    "X-Store-Id": latest.id,
  });
});

it("adopts refreshed hours after a conflict even when every draft edit was reverted", async () => {
  const { fetchMock, initial, latest, email } = await refuseHoursDraft();
  const refresh = () => screen.getByRole("button", { name: "Actualiser le profil" });
  fireEvent.change(email, { target: { value: initial.email } });
  changeMondayClose("20:00");
  expect(screen.queryByText("Modifications non enregistrées")).toBeNull();
  expect(saveButton()).toBeDisabled();
  expect(cancelButton()).toBeDisabled();
  await userEvent.click(refresh());
  expect(
    await screen.findByText(
      "Le profil n’a pas pu être actualisé. Réessayez avant d’annuler vos modifications.",
    ),
  ).toBeInTheDocument();
  expect(cancelButton()).toBeDisabled();
  await userEvent.click(refresh());
  await waitFor(() => expect(cancelButton()).toBeEnabled());
  expect(screen.queryByText("Modifications non enregistrées")).toBeNull();
  expect(mondayClose()).toHaveValue("20:00");
  expect(saveButton()).toBeDisabled();
  await userEvent.click(cancelButton());
  expect(email).toHaveValue(latest.email);
  expect(mondayClose()).toHaveValue("18:00");
  expect(screen.getByLabelText("Heure d’ouverture, Lun")).toHaveValue("09:00");
  expect(screen.queryByText("Les heures d’ouverture ont changé")).toBeNull();
  expect(cancelButton()).toBeDisabled();
  expect(saveButton()).toBeDisabled();
  expect(profilePatches(fetchMock)).toHaveLength(1);
});

it("keeps a successful save when an older profile read finishes afterwards", async () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const queryKey = storeProfileKey(testUser("store_manager").id, managerProfile.id);
  const updated = {
    ...managerProfile,
    opening_hours: { ...managerProfile.opening_hours, mon: { open: "08:00", close: "19:00" } },
    opening_hours_version: "d".repeat(64),
  };
  let release: (response: Response) => void = () => undefined;
  const oldRead = new Promise<Response>((resolve) => {
    release = resolve;
  });
  let reads = 0;
  const fetchMock = mockStoreProfileApi({
    read: () => (reads++ === 0 ? Response.json(managerProfile) : oldRead),
    patch: () => Response.json(updated),
  });
  renderProfile(queryClient);
  await screen.findByLabelText(/^Courriel/);
  act(() => {
    void queryClient.refetchQueries({ queryKey });
  });
  await waitFor(() => expect(reads).toBe(2));
  changeMondayClose("19:00");
  await save();
  expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
  await act(async () => {
    release(Response.json(managerProfile));
  });
  expect(queryClient.getQueryData(queryKey)).toEqual(updated);
  expect(mondayClose()).toHaveValue("19:00");
  expect(saveButton()).toBeDisabled();
  expect(screen.getByText("Modifications enregistrées")).toBeInTheDocument();
  expect(profilePatches(fetchMock)).toHaveLength(1);
});
