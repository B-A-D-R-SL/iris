// AI contribution: 50% or more AI-generated
/** US-15: schedule migration, bilingual drafts and saves already in flight. */
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import App from "../../../app/App";
import i18n from "../../../shared/i18n";
import { renderWithProviders } from "../../../test/render";
import { managerProfile, mockStoreProfileApi, profilePatches } from "../../../test/storeProfile";

const renderProfile = () => renderWithProviders(<App />, { route: "/store/profile" });
const save = () =>
  userEvent.click(screen.getByRole("button", { name: "Enregistrer les modifications" }));

describe("the manager's weekly schedule", () => {
  it.each([null, "Lun-ven 8h-20h"])(
    "requires a structured first schedule and preserves readonly notes (%s)",
    async (notes) => {
      const profile = {
        ...managerProfile,
        opening_hours: {
          mon: null,
          tue: null,
          wed: null,
          thu: null,
          fri: null,
          sat: null,
          sun: null,
          notes,
        },
      };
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
      expect(body.opening_hours).toEqual({
        mon: { open: "09:00", close: "17:00" },
        tue: null,
        wed: null,
        thu: null,
        fri: null,
        sat: null,
        sun: null,
      });
      if (notes) expect(screen.getByText(/Lun-ven 8h-20h/)).toBeInTheDocument();
    },
  );

  it("refuses closing before opening without a request", async () => {
    const fetchMock = mockStoreProfileApi();
    renderProfile();
    await screen.findByLabelText(/^Courriel/);
    fireEvent.change(screen.getByLabelText("Heure de fermeture, Lun"), {
      target: { value: "07:00" },
    });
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
    fireEvent.change(screen.getByLabelText("Heure de fermeture, Lun"), {
      target: { value: "19:00" },
    });
    const readsBefore = fetchMock.mock.calls.filter(
      ([url]) => url === "/api/store/profile/",
    ).length;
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
    expect(screen.getByLabelText("Heure de fermeture, Lun")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Annuler les modifications" })).toBeDisabled();
    await act(async () => {
      release(Response.json({ ...managerProfile, email: "pending@commerce.example" }));
    });
    expect(await screen.findByText("Modifications enregistrées")).toBeInTheDocument();
    expect(email).toBeEnabled();
    expect(profilePatches(fetchMock)).toHaveLength(1);
  });
});
