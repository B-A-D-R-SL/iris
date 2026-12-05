// AI contribution: 50% or more AI-generated
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import App from "../../../app/App";
import { renderWithProviders } from "../../../test/render";

const LOGIN = "/api/auth/browser/v1/auth/login";
const PENDING = {
  status: 401,
  data: { flows: [{ id: "login" }, { id: "verify_email", is_pending: true }] },
  meta: { is_authenticated: false },
};

function CurrentPath() {
  return <output data-testid="current-path">{useLocation().pathname}</output>;
}

/** The account exists but its email is not confirmed: allauth sends a new link. */
function mockUnconfirmed() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) =>
      url === LOGIN && init?.method === "POST"
        ? Response.json(PENDING, { status: 401 })
        : new Response(null, { status: 401 }),
    ),
  );
}

async function signIn(email: string, password: string, submit: string) {
  const user = userEvent.setup();
  await user.click(screen.getByRole("textbox", { name: email }));
  await user.paste("new.applicant@example.test");
  await user.click(screen.getByLabelText(password));
  await user.paste("Uncommon-secret-9146!");
  await user.click(screen.getByRole("button", { name: submit }));
}

beforeEach(() => {
  document.cookie = "csrftoken=ready; path=/";
});

afterEach(() => {
  vi.restoreAllMocks();
});

it("asks an unconfirmed account to confirm its email and stays on sign-in", async () => {
  const logged = vi.spyOn(console, "error").mockImplementation(() => undefined);
  mockUnconfirmed();
  renderWithProviders(
    <>
      <App />
      <CurrentPath />
    </>,
    { route: "/sign-in" },
  );
  await screen.findByRole("heading", { name: "Connexion" });
  await signIn("Courriel", "Mot de passe", "Connexion");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Confirmez votre courriel avant de vous connecter. Le lien que nous vous avons envoyé est valide 24 heures. Pour en recevoir un nouveau, connectez-vous de nouveau après 3 minutes.",
  );
  expect(screen.getByRole("textbox", { name: "Courriel" })).not.toHaveAttribute(
    "aria-invalid",
    "true",
  );
  expect(screen.getByTestId("current-path")).toHaveTextContent(/^\/sign-in$/);
  expect(logged).not.toHaveBeenCalled();
});

it("links the sign-in page to account creation (Figma R2.1)", async () => {
  mockUnconfirmed();
  renderWithProviders(<App />, { route: "/sign-in" });
  const link = await screen.findByRole("link", { name: "Créer un compte" });
  expect(link).toHaveAttribute("href", "/sign-up");
  expect(link.parentElement).toHaveTextContent(/^Pas encore de compte\? Créer un compte$/);
});

it("explains an unconfirmed account in English", async () => {
  mockUnconfirmed();
  renderWithProviders(<App />, { route: "/sign-in" });
  await userEvent.click(await screen.findByRole("button", { name: "English" }));
  expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute(
    "href",
    "/sign-up",
  );
  await signIn("Email address", "Password", "Sign in");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Confirm your email before signing in. The link we sent you is valid for 24 hours. To get a new one, sign in again after 3 minutes.",
  );
});
