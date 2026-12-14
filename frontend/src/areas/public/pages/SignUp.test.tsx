// AI contribution: 50% or more AI-generated
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import App from "../../../app/App";
import { expectNoAxeViolations, renderWithProviders, testUser } from "../../../test/render";

const SIGNUP = "/api/auth/browser/v1/auth/signup";
const EMAIL = "new.applicant@example.test";
const PASSWORD = "  Uncommon-secret-9146!  ";
const PENDING = {
  status: 401,
  data: { flows: [{ id: "verify_email", is_pending: true }] },
  meta: { is_authenticated: false },
};

/** Answer the signup with `responses` in order; the visitor is signed out unless `signedIn`. */
function mockServer(responses: Response[], signedIn = false) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === SIGNUP && init?.method === "POST") {
      return responses.shift() ?? new Response(null, { status: 500 });
    }
    if (url === "/api/me/") {
      return signedIn
        ? Response.json(testUser("beneficiary"))
        : new Response(null, { status: 401 });
    }
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const signupCalls = (fetchMock: ReturnType<typeof mockServer>) =>
  fetchMock.mock.calls.filter(([url, init]) => url === SIGNUP && init?.method === "POST");

async function openForm() {
  const user = userEvent.setup();
  const view = renderWithProviders(<App />, { route: "/sign-up" });
  await screen.findByRole("heading", { name: "Créez votre compte" });
  return { user, ...view };
}

/** Paste rather than type: one input event per field keeps the tests fast under coverage. */
async function enter(user: ReturnType<typeof userEvent.setup>, label: string, text: string) {
  await user.click(screen.getByLabelText(label));
  await user.paste(text);
}

/** Fill a valid form; `overrides` replaces what is entered in a field, `terms: "unticked"` skips the box. */
async function fill(
  user: ReturnType<typeof userEvent.setup>,
  { terms, ...overrides }: Record<string, string> = {},
) {
  const typed = {
    Courriel: ` ${EMAIL} `,
    "Mot de passe": PASSWORD,
    "Confirmer le mot de passe": PASSWORD,
    ...overrides,
  };
  for (const [label, text] of Object.entries(typed)) {
    await enter(user, label, text);
  }
  if (terms !== "unticked") await user.click(screen.getByRole("checkbox"));
}

const submit = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole("button", { name: "Créer mon compte" }));

beforeEach(() => {
  document.cookie = "csrftoken=signup-page-test; Path=/";
});

afterEach(() => {
  vi.restoreAllMocks();
});

it("shows the French sign-up form with its labelled fields", async () => {
  mockServer([]);
  const { container } = await openForm();
  expect(screen.getByText(/reprendre votre demande/)).toBeVisible();
  expect(screen.getByLabelText("Courriel")).toHaveAttribute("type", "email");
  expect(screen.getByLabelText("Mot de passe")).toHaveAttribute("autocomplete", "new-password");
  expect(screen.getByLabelText("Confirmer le mot de passe")).toBeVisible();
  expect(screen.getByText(/au moins 10 caractères/)).toBeVisible();
  expect(screen.getByRole("radiogroup", { name: "Langue" })).toBeVisible();
  expect(screen.getByRole("radio", { name: "Français" })).toBeChecked();
  const accept = screen.getByRole("checkbox", { name: /J'accepte les conditions/ });
  expect(accept).not.toBeChecked();
  expect(accept).toHaveAttribute("aria-required", "true");
  expect(accept).toHaveAttribute("aria-invalid", "false");
  const terms = screen.getByRole("link", { name: /Lire les conditions/ });
  expect(terms).toHaveAttribute("href", "/privacy");
  expect(terms).toHaveAttribute("target", "_blank");
  expect(terms).toHaveAttribute("rel", "noopener noreferrer");
  expect(screen.getByRole("link", { name: "Retour" })).toHaveAttribute("href", "/");
  await expectNoAxeViolations(container);
});

it("shows the required errors for an empty form and sends nothing", async () => {
  const fetchMock = mockServer([]);
  const { user } = await openForm();
  await submit(user);
  expect(await screen.findByText("Vérifiez les champs et réessayez.")).toBeVisible();
  expect(screen.getAllByText("Remplissez ce champ.")).toHaveLength(3);
  expect(screen.getByText("Acceptez les conditions pour continuer.")).toBeVisible();
  expect(screen.getByRole("checkbox")).toHaveAttribute("aria-invalid", "true");
  expect(signupCalls(fetchMock)).toEqual([]);
});

it("removes the form notice once the visitor edits the fields", async () => {
  mockServer([]);
  const { user } = await openForm();
  await submit(user);
  expect(await screen.findByText("Vérifiez les champs et réessayez.")).toBeVisible();
  await fill(user);
  expect(screen.queryByText("Vérifiez les champs et réessayez.")).not.toBeInTheDocument();
});

it.each([
  [
    { "Mot de passe": "9-chars!!", "Confirmer le mot de passe": "9-chars!!" },
    "Utilisez au moins 10 caractères.",
  ],
  [
    { "Confirmer le mot de passe": "Another-secret-9146!" },
    "Entrez le même mot de passe dans les deux champs.",
  ],
  [{ terms: "unticked" }, "Acceptez les conditions pour continuer."],
  // The server drops spaces around the password, so they do not count.
  [
    { "Mot de passe": "  abcdefgh  ", "Confirmer le mot de passe": "  abcdefgh  " },
    "Utilisez au moins 10 caractères.",
  ],
])("blocks the request when %j", async (overrides, message) => {
  const fetchMock = mockServer([]);
  const { user } = await openForm();
  await fill(user, overrides);
  await submit(user);
  expect(await screen.findByText(message)).toBeVisible();
  expect(signupCalls(fetchMock)).toEqual([]);
});

it("sends the trimmed email and the exact password, then asks to confirm the email", async () => {
  const fetchMock = mockServer([Response.json(PENDING, { status: 401 })]);
  const { user, container } = await openForm();
  await fill(user);
  await submit(user);
  expect(await screen.findByRole("heading", { name: "Confirmez votre courriel" })).toHaveFocus();
  expect(
    screen.getByText(
      "Nous avons envoyé un courriel à new.applicant@example.test. Suivez le lien qu'il contient pour continuer.",
    ),
  ).toBeVisible();
  // An existing account gets a password-reset link instead: no lifetime fits both.
  expect(screen.queryByText(/24 heures/)).toBeNull();
  expect(screen.getByText(/Vérifiez vos courriels indésirables/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Connexion" })).toHaveAttribute("href", "/sign-in");
  // The same answer covers an email that already has an account: show the way back in.
  expect(screen.getByText(/Si vous aviez déjà un compte/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Mot de passe oublié?" })).toHaveAttribute(
    "href",
    "/forgot-password",
  );
  const [[, init]] = signupCalls(fetchMock);
  expect(JSON.parse(String(init?.body))).toEqual({
    email: EMAIL,
    password: PASSWORD,
    preferred_language: "fr",
    accept_terms: true,
  });
  await expectNoAxeViolations(container);
});

it("returns to the form with the email kept and the passwords cleared", async () => {
  mockServer([Response.json(PENDING, { status: 401 })]);
  const { user } = await openForm();
  await fill(user);
  await submit(user);
  await user.click(await screen.findByRole("button", { name: "Corriger mon courriel" }));
  expect(await screen.findByLabelText("Courriel")).toHaveValue(EMAIL);
  expect(screen.getByLabelText("Mot de passe")).toHaveValue("");
  expect(screen.getByLabelText("Confirmer le mot de passe")).toHaveValue("");
});

it("puts a refused password on the password field", async () => {
  const refused = { status: 400, errors: [{ param: "password", code: "password_too_common" }] };
  mockServer([Response.json(refused, { status: 400 })]);
  const { user } = await openForm();
  await fill(user);
  await submit(user);
  const message = await screen.findByText(
    "Choisissez un mot de passe moins courant et difficile à deviner.",
  );
  expect(screen.getByLabelText("Mot de passe")).toHaveAccessibleDescription(
    expect.stringContaining(message.textContent ?? ""),
  );
});

it.each([
  [429, "Trop de tentatives. Réessayez plus tard."],
  [500, "La création de compte est indisponible. Réessayez."],
])("explains a %s answer in a focused notice", async (status, message) => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  mockServer([new Response(null, { status })]);
  const { user } = await openForm();
  await fill(user);
  await submit(user);
  const notice = await screen.findByText(message);
  await waitFor(() => expect(notice.closest("[tabindex='-1']")).toHaveFocus());
  expect(screen.getByRole("heading", { name: "Créez votre compte" })).toBeVisible();
});

it("starts on English after the visitor switched the page to English", async () => {
  const fetchMock = mockServer([Response.json(PENDING, { status: 401 })]);
  const { user } = await openForm();
  await user.click(screen.getByRole("button", { name: "English" }));
  expect(await screen.findByRole("heading", { name: "Create your account" })).toBeVisible();
  expect(screen.getByRole("radio", { name: "English" })).toBeChecked();
  await enter(user, "Email address", EMAIL);
  await enter(user, "Password", PASSWORD);
  await enter(user, "Confirm password", PASSWORD);
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByRole("button", { name: "Create my account" }));
  expect(await screen.findByText(/Follow the link in it to continue/)).toBeVisible();
  const [[, init]] = signupCalls(fetchMock);
  expect(JSON.parse(String(init?.body)).preferred_language).toBe("en");
});

it("keeps the language the visitor picked when the page language changes", async () => {
  const fetchMock = mockServer([Response.json(PENDING, { status: 401 })]);
  const { user } = await openForm();
  await user.click(screen.getByRole("radio", { name: "English" }));
  await user.click(screen.getByRole("button", { name: "English" }));
  await user.click(await screen.findByRole("button", { name: "Français" }));
  expect(await screen.findByRole("radio", { name: "English" })).toBeChecked();
  await fill(user);
  await submit(user);
  await screen.findByRole("heading", { name: "Confirmez votre courriel" });
  const [[, init]] = signupCalls(fetchMock);
  expect(JSON.parse(String(init?.body)).preferred_language).toBe("en");
});

it("sends a signed-in beneficiary to their home", async () => {
  mockServer([], true);
  renderWithProviders(<App />, { route: "/sign-up" });
  expect(await screen.findByRole("heading", { name: "Accueil" })).toBeVisible();
  expect(screen.queryByRole("heading", { name: "Créez votre compte" })).not.toBeInTheDocument();
});
