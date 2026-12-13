// AI contribution: 50% or more AI-generated
// Walk-in registration (US-17), step 3: adding, limiting and saving members.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import App from "../../../../app/App";
import { renderWithProviders } from "../../../../test/render";
import {
  ID,
  button,
  draft,
  draftWithPeople,
  fixWalkInToday,
  mockApi,
  openMembersStep,
  sentBody,
} from "../../../../test/walkInRegistration";

fixWalkInToday();

it("Walk-in registration stops adding people at 15, the holder included, and allows it again after a removal", async () => {
  await openMembersStep(draftWithPeople(15));

  expect(screen.getByRole("region", { name: "Personne 15" })).toBeVisible();
  expect(button("Ajouter une personne")).toBeDisabled();
  const limit = "Maximum de 15 personnes atteint, personne responsable incluse.";
  expect(screen.getByText(limit)).toBeVisible();

  await userEvent.click(button("Retirer la personne 15"));

  expect(button("Ajouter une personne")).toBeEnabled();
  expect(screen.queryByText(limit)).not.toBeInTheDocument();
});

// rule: BR-HH-001
it("Walk-in registration takes the household limit from the server", async () => {
  await openMembersStep(draftWithPeople(3, { max_people: 3 }));

  expect(button("Ajouter une personne")).toBeDisabled();
  expect(
    screen.getByText("Maximum de 3 personnes atteint, personne responsable incluse."),
  ).toBeVisible();
});

it("Walk-in registration keeps adding people when the server has no limit, and leaves the refusal to it", async () => {
  await openMembersStep(draftWithPeople(15, { max_people: null }));

  expect(button("Ajouter une personne")).toBeEnabled();
  expect(screen.queryByText(/Maximum de/)).not.toBeInTheDocument();
});

it("Walk-in registration saves a new member and sends their ID on the next edit", async () => {
  const child = {
    first_name: "Léo",
    last_name: "Démo",
    date_of_birth: "2017-01-03",
    relation: "child" as const,
  };
  const savedChild = { ...child, id: "m2" };
  const ready = draft({
    street_number: "1234A",
    street_name: "rue Saint-Denis",
    postal_code: "H2X 1Y4",
  });
  const fetchMock = mockApi({
    read: () => Response.json(ready),
    update: () => Response.json({ ...ready, members: [savedChild, ...ready.members] }),
  });
  renderWithProviders(<App />, { route: `/staff/walk-in/${ID}` });
  await screen.findByRole("heading", { name: "3. Membres du foyer" });
  await userEvent.click(button("Ajouter une personne"));
  const person = screen.getByRole("region", { name: "Personne 2" });
  await userEvent.type(within(person).getByLabelText("Prénom"), child.first_name);
  await userEvent.type(within(person).getByLabelText("Nom de famille"), child.last_name);
  await userEvent.type(within(person).getByLabelText("Date de naissance"), child.date_of_birth);
  await userEvent.click(
    within(person).getByRole("combobox", { name: "Lien avec la personne responsable" }),
  );
  await userEvent.click(await screen.findByRole("option", { name: "Enfant" }));
  await userEvent.click(button("Continuer"));

  await screen.findByRole("heading", { name: "4. Vérification" });
  expect(sentBody(fetchMock, "PATCH").members).toEqual([child]);
  expect(screen.getByText("Montréal (QC) H2X 1Y4")).toBeVisible();
  expect(screen.getByText("Personnes dans le foyer : 2")).toBeVisible();

  await userEvent.click(button("Retour"));
  const firstName = within(screen.getByRole("region", { name: "Personne 2" })).getByLabelText(
    "Prénom",
  );
  await userEvent.clear(firstName);
  await userEvent.type(firstName, "Léon");
  await userEvent.click(button("Continuer"));

  await screen.findByRole("heading", { name: "4. Vérification" });
  expect(sentBody(fetchMock, "PATCH").members).toEqual([{ ...savedChild, first_name: "Léon" }]);
});

it("returns from review to Members when the server refuses a member edit", async () => {
  const ready = draft({
    street_number: "1234A",
    street_name: "rue Saint-Denis",
    postal_code: "H2X 1Y4",
  });
  const message = "Une personne ayant un avis doit avoir au moins 18 ans.";
  const update = vi.fn(() => Response.json(ready));
  mockApi({ read: () => Response.json(ready), update });
  renderWithProviders(<App />, { route: `/staff/walk-in/${ID}` });
  await screen.findByRole("heading", { name: "3. Membres du foyer" });
  await userEvent.click(button("Continuer"));
  await screen.findByRole("heading", { name: "4. Vérification" });

  update.mockReturnValueOnce(
    Response.json(
      { code: "validation_error", message, fields: { members: [message] } },
      { status: 400 },
    ),
  );
  await userEvent.click(button("Enregistrer le brouillon"));

  const members = await screen.findByRole("region", { name: "3. Membres du foyer" });
  expect(within(members).getByText(message)).toBeVisible();
});
