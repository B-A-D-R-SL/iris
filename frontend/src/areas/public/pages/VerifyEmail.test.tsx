// AI contribution: 50% or more AI-generated
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation, useNavigate } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import App from "../../../app/App";
import i18n from "../../../shared/i18n";
import { expectNoAxeViolations, renderWithProviders, testUser } from "../../../test/render";

const VERIFY = "/api/auth/browser/v1/auth/email/verify";
const KEY = "MQ:1tSignd:example-key";
// The emailed link encodes the key's colons.
const LINK = `/verify-email/${encodeURIComponent(KEY)}`;
const SIGNED_IN = { status: 200, meta: { is_authenticated: true } };
const CONFIRMED = { status: 401, data: { flows: [] }, meta: { is_authenticated: false } };

/** Answer the confirmation with `answer`; /api/me/ follows `profile` once it is confirmed. */
function mockServer(
  answer: Response,
  profile: "signed-in" | "signed-out" | "broken" = "signed-out",
) {
  let confirmed = false;
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === VERIFY && init?.method === "POST") {
      confirmed = true;
      return answer.clone();
    }
    if (url === "/api/me/") {
      if (confirmed && profile === "signed-in") return Response.json(testUser("beneficiary"));
      return new Response(null, { status: confirmed && profile === "broken" ? 500 : 401 });
    }
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const verifyCalls = (fetchMock: ReturnType<typeof mockServer>) =>
  fetchMock.mock.calls.filter(([url, init]) => url === VERIFY && init?.method === "POST");

function LocationProbe() {
  return <div data-testid="location">{useLocation().pathname}</div>;
}

async function open(route = LINK) {
  const user = userEvent.setup();
  const view = renderWithProviders(
    <>
      <App />
      <LocationProbe />
    </>,
    { route },
  );
  await screen.findByRole("heading", { name: "Confirmez votre courriel" });
  return { user, ...view };
}

const press = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(screen.getByRole("button", { name: "Confirmer mon courriel" }));

beforeEach(() => {
  document.cookie = "csrftoken=verify-page-test; Path=/";
});

afterEach(() => {
  vi.restoreAllMocks();
});

it("takes the key out of the address and posts it only when the button is pressed", async () => {
  const fetchMock = mockServer(Response.json(CONFIRMED, { status: 401 }));
  const { user, container } = await open();
  await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(/^\/verify-email$/));
  expect(screen.getByText(/Appuyez sur le bouton/)).toBeVisible();
  expect(verifyCalls(fetchMock)).toEqual([]);
  await expectNoAxeViolations(container);
  await press(user);
  await screen.findByText(/Votre courriel est confirmé/);
  const [[, init]] = verifyCalls(fetchMock);
  expect(JSON.parse(String(init?.body))).toEqual({ key: KEY });
});

it("signs in the browser that signed up and opens the beneficiary home", async () => {
  mockServer(Response.json(SIGNED_IN), "signed-in");
  const { user } = await open();
  await press(user);
  expect(await screen.findByRole("heading", { name: "Offres" })).toBeVisible();
  expect(screen.getByTestId("location")).toHaveTextContent(/^\/listings$/);
});

it("says the email is confirmed when the session cannot be loaded after signing in", async () => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
  mockServer(Response.json(SIGNED_IN), "broken");
  const { user } = await open();
  await press(user);
  expect(await screen.findByText(/Votre courriel est confirmé/)).toBeVisible();
  expect(warn).toHaveBeenCalledWith(
    expect.stringContaining('"event":"email_confirmation_profile_unavailable"'),
  );
  expect(warn.mock.calls.flat().join(" ")).not.toContain(KEY);
});

function LeaveForPrivacy() {
  const navigate = useNavigate();
  return <button onClick={() => void navigate("/privacy")}>Leave</button>;
}

it("keeps the visitor where they went if they leave before the session loads", async () => {
  let loadProfile = () => {};
  const profileLoads = new Promise<void>((resolve) => (loadProfile = resolve));
  const server = mockServer(Response.json(SIGNED_IN), "signed-in");
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (url === "/api/me/" && verifyCalls(server).length > 0) await profileLoads;
    return server(url, init);
  });
  const user = userEvent.setup();
  renderWithProviders(
    <>
      <App />
      <LeaveForPrivacy />
      <LocationProbe />
    </>,
    { route: LINK },
  );
  await press(user);
  await waitFor(() => expect(server).toHaveBeenCalledWith("/api/me/", expect.anything()));
  await user.click(screen.getByRole("button", { name: "Leave" }));
  await act(async () => {
    loadProfile();
    await profileLoads;
  });
  expect(
    await screen.findByRole("heading", { name: "Politique de confidentialité" }),
  ).toBeVisible();
  expect(screen.getByTestId("location")).toHaveTextContent(/^\/privacy$/);
});

it("confirms without a session in another browser and offers to sign in", async () => {
  mockServer(Response.json(CONFIRMED, { status: 401 }));
  const { user, container } = await open();
  await press(user);
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Votre courriel est confirmé. Vous pouvez maintenant vous connecter.",
  );
  expect(screen.getByRole("link", { name: "Connexion" })).toHaveAttribute("href", "/sign-in");
  expect(screen.queryByRole("button", { name: "Confirmer mon courriel" })).not.toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("explains an invalid, expired or used link and offers to sign in for a new one", async () => {
  const refused = { status: 400, errors: [{ param: "key", code: "invalid_or_expired_key" }] };
  mockServer(Response.json(refused, { status: 400 }));
  const { user } = await open();
  await press(user);
  const notice = await screen.findByText(/Ce lien est invalide, a expiré ou a déjà été utilisé/);
  await waitFor(() => expect(notice.closest("[tabindex='-1']")).toHaveFocus());
  expect(screen.getByText(/connectez-vous pour recevoir un nouveau lien/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Connexion" })).toHaveAttribute("href", "/sign-in");
  expect(screen.queryByRole("button", { name: "Confirmer mon courriel" })).not.toBeInTheDocument();
});

it.each([
  [429, "Trop de tentatives. Réessayez plus tard."],
  [500, "La confirmation du courriel est indisponible. Réessayez."],
])("explains a %s answer and lets the visitor try again", async (status, message) => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const fetchMock = mockServer(new Response(null, { status }));
  const { user } = await open();
  await press(user);
  expect(await screen.findByText(message)).toBeVisible();
  await press(user);
  await waitFor(() => expect(verifyCalls(fetchMock)).toHaveLength(2));
});

it("explains an address opened without a key", async () => {
  const fetchMock = mockServer(Response.json(CONFIRMED, { status: 401 }));
  await open("/verify-email");
  expect(screen.getByText(/Ce lien est invalide/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Connexion" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Confirmer mon courriel" })).not.toBeInTheDocument();
  expect(verifyCalls(fetchMock)).toEqual([]);
});

it("speaks English", async () => {
  await i18n.changeLanguage("en");
  mockServer(Response.json(CONFIRMED, { status: 401 }));
  const user = userEvent.setup();
  renderWithProviders(<App />, { route: LINK });
  expect(await screen.findByRole("heading", { name: "Confirm your email" })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Confirm my email" }));
  expect(await screen.findByText("Your email is confirmed. You can now sign in.")).toBeVisible();
});
