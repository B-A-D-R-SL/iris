// AI contribution: 50% or more AI-generated
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import App from "../../../app/App";
import { expectNoAxeViolations, mockCurrentUser, renderWithProviders } from "../../../test/render";

const french = {
  title: "Politique de confidentialité",
  sectionText: [
    /gérer votre compte.*confirmer leur cueillette.*examiner votre demande/,
    /intelligence artificielle.*Revenu Québec.*ligne 199.*vérifier et corriger/,
    /18 ans ou plus.*égal ou inférieur au seuil de faible revenu.*Statistique Canada/,
    /écart entre le revenu.*nombre d’enfants.*cueillettes récentes/i,
    /traiter les renseignements personnels au Canada.*approbation du fournisseur/,
    /délais de conservation.*par défaut.*suppression automatique est en cours/i,
    /consulter ou à corriger vos renseignements personnels.*format numérique réutilisable/,
    /entièrement automatisée.*demander à une personne de revoir la décision/,
    /Retirez votre consentement à une utilisation facultative/,
    /fermeture de votre compte et la suppression des renseignements/,
  ],
  retention: [
    /fichiers d’avis de cotisation.*30 jours après la décision/,
    /renseignements confirmés.*12 mois après son expiration/,
    /ne renouvelez pas votre dossier.*12 mois après son expiration/,
    /demandes de partenariat refusées.*12 mois/,
    /envoi des courriels.*12 mois/,
    /journaux d’audit.*2 ans/,
    /conversations.*30 jours/,
    /fermeture d’un compte.*immédiatement/,
  ],
  officer: "Walid Ayadi, responsable au B.A.D.R.",
};

const english = {
  title: "Privacy policy",
  sectionText: [
    /manage your account.*confirm pickups.*review your application/,
    /artificial intelligence.*Revenu Québec.*line 199.*check and correct/,
    /18 or older.*at or below the Statistics Canada low-income cut-off/,
    /gap between your household income.*count the children.*recent pickups/i,
    /process personal information.*in Canada.*approves the provider/,
    /default retention periods B\.A\.D\.R\. plans to use.*scheduled deletion is still in development/i,
    /see or correct your personal information.*digital format you can reuse/,
    /entirely by software.*ask a person to review the decision/,
    /Withdraw consent for optional uses/,
    /close your account and delete information/,
  ],
  retention: [
    /Notice of assessment files.*30 days after a decision/,
    /Confirmed details.*12 months after it expires/,
    /don’t renew your household file.*12 months after it expires/,
    /Rejected partner applications.*12 months/,
    /Email delivery records.*12 months/,
    /audit logs.*2 years/,
    /chats.*30 days/,
    /account is closed.*right away/,
  ],
  officer: "Walid Ayadi, B.A.D.R.’s privacy officer",
};

async function expectPolicyCopy(copy: typeof french) {
  const main = within(screen.getByRole("main"));
  expect(await main.findByRole("heading", { level: 1, name: copy.title })).toBeVisible();
  for (const wording of [...copy.sectionText, ...copy.retention]) {
    expect(main.getByText(wording)).toBeVisible();
  }
  expect(main.getByText(copy.officer)).toBeVisible();
  expect(main.getByRole("link", { name: "president@badr.ca" })).toHaveAttribute(
    "href",
    "mailto:president@badr.ca",
  );
  expect(main.getByRole("link", { name: "514-324-5341" })).toHaveAttribute(
    "href",
    "tel:+15143245341",
  );
  expect(main.getByText("6432, rue Jean-Talon Est, Saint-Léonard, Québec")).toBeVisible();
}

describe("public privacy policy", () => {
  it("opens from the welcome page and explains data use and rights in both languages", async () => {
    const user = userEvent.setup();
    mockCurrentUser("signed-out");
    const { container } = renderWithProviders(<App />);

    await user.click(await screen.findByRole("link", { name: french.title }));
    await expectPolicyCopy(french);
    await expectNoAxeViolations(container);

    await user.click(screen.getByRole("button", { name: "English" }));
    await expectPolicyCopy(english);
    expect(document.documentElement).toHaveAttribute("lang", "en");
    await expectNoAxeViolations(container);
  });

  it("opens from the partner application's consent text", async () => {
    mockCurrentUser("signed-out");
    renderWithProviders(<App />, { route: "/partner/apply" });

    await userEvent.click(await screen.findByRole("link", { name: french.title }));
    expect(await screen.findByRole("heading", { level: 1, name: french.title })).toBeVisible();
  });

  it("keeps the policy and contact available when the session check fails", async () => {
    const fetch = mockCurrentUser("server-error");
    renderWithProviders(<App />, { route: "/privacy" });

    await expectPolicyCopy(french);
    expect(fetch).toHaveBeenCalledWith("/api/me/", expect.anything());
  });
});
