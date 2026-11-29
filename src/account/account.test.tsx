import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "../App";
import type { TrackedRti } from "../components/tracker/tracking";
import { accountApi } from "./api";
import { showGoogleButton } from "./google";

vi.mock("./google", () => ({ showGoogleButton: vi.fn() }));

const ACCOUNT = { name: "Asha Verma", email: "asha@example.com" };
const RTI: TrackedRti = {
  key: "case-1",
  caseId: "case-1",
  title: "Pothole on Ring Road",
  createdAt: "2026-11-20T10:00:00.000Z",
  updatedAt: "2026-11-20T10:00:00.000Z",
  requests: [],
  draftText: "To the PIO",
};

let google: (credential: string) => void;

beforeEach(() => {
  window.localStorage.clear();
  vi.stubEnv("VITE_API_URL", "http://api.test");
  vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "test-client.apps.googleusercontent.com");
  vi.mocked(showGoogleButton).mockImplementation(async (parent, _clientId, onCredential) => {
    google = onCredential;
    parent.textContent = "Google's button";
  });
  vi.spyOn(accountApi, "signIn").mockResolvedValue({ token: "token-1", account: ACCOUNT });
  vi.spyOn(accountApi, "sync").mockImplementation(async (_token, upserts) => ({ rtis: upserts, rejected: [] }));
  vi.spyOn(accountApi, "signOut").mockResolvedValue();
});

afterEach(() => {
  vi.unstubAllEnvs();
});

async function signIn() {
  fireEvent.click(screen.getAllByRole("button", { name: "Sign in with Google" })[0]);
  await screen.findByText("Google's button");
  await act(async () => google("credential"));
  await screen.findByRole("button", { name: "Your account: Asha Verma" });
}

test("without a Google client id there is no sign-in, and Google is never contacted", () => {
  vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "");
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "My RTIs" }));

  expect(screen.queryByRole("button", { name: "Sign in with Google" })).toBeNull();
  expect(screen.getByText("This list lives only in this browser.")).toBeTruthy();
  expect(showGoogleButton).not.toHaveBeenCalled();
});

test("Google is loaded only once someone asks to sign in", async () => {
  render(<App />);
  expect(showGoogleButton).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Sign in with Google" }));
  expect(await screen.findByText("Google's button")).toBeTruthy();
  expect(vi.mocked(showGoogleButton).mock.calls[0][1]).toBe("test-client.apps.googleusercontent.com");
  const promise = screen.getByText(/Everything also works without signing in/);
  expect(within(promise).getByRole("link", { name: "Privacy" }).getAttribute("href")).toBe("/privacy.html");

  fireEvent.click(screen.getByRole("button", { name: "Close" }));
  expect(screen.queryByText("Google's button")).toBeNull();
});

test("signing in keeps this browser's RTIs in the account; signing out takes them off this computer", async () => {
  window.localStorage.setItem("rti-copilot:my-rtis", JSON.stringify([RTI]));
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "My RTIs (1)" }));
  expect(screen.getByRole("heading", { name: "Keep your RTIs on every device" })).toBeTruthy();

  await signIn();

  expect(await screen.findByText("The RTI you had in this browser was added to your account.")).toBeTruthy();
  expect(screen.getByText("Saved to your account")).toBeTruthy();
  expect(screen.getByText(/Signed in as asha@example.com/)).toBeTruthy();
  expect(vi.mocked(accountApi.sync).mock.calls[0][1].map((rti) => rti.key)).toEqual(["case-1"]);
  expect(screen.queryByRole("heading", { name: "Keep your RTIs on every device" })).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Your account: Asha Verma" }));
  expect(screen.getByText("My RTIs saved to your account")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

  await screen.findByRole("button", { name: "Sign in with Google" });
  expect(accountApi.signOut).toHaveBeenCalledWith("token-1");
  fireEvent.click(screen.getByRole("button", { name: "My RTIs" }));
  expect(screen.queryByText("Pothole on Ring Road")).toBeNull();
});

test("a half-written application survives signing in, and signing out clears it", async () => {
  const description = () => screen.getByPlaceholderText(/The road in front of my house/) as HTMLTextAreaElement;
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Draft your RTI" }));
  fireEvent.change(description(), { target: { value: "The road outside my house is broken." } });

  await signIn();
  expect(description().value).toBe("The road outside my house is broken.");

  fireEvent.click(screen.getByRole("button", { name: "Your account: Asha Verma" }));
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await screen.findByRole("button", { name: "Sign in with Google" });
  expect(description().value).toBe("");
});

test("a refused sign-in says why and can be tried again", async () => {
  vi.mocked(accountApi.signIn).mockRejectedValueOnce(new Error("Google sign-in could not be verified. Please try again."));
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Sign in with Google" }));
  await screen.findByText("Google's button");
  await act(async () => google("credential"));

  expect((await screen.findByRole("alert")).textContent).toMatch(/could not be verified/);
  await act(async () => google("credential"));
  expect(await screen.findByRole("button", { name: "Your account: Asha Verma" })).toBeTruthy();
});

test("when Google's script cannot load, it says so and can be tried again", async () => {
  vi.mocked(showGoogleButton).mockRejectedValueOnce(new Error("blocked"));
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Sign in with Google" }));

  expect(await screen.findByText(/could not be loaded/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Google's button")).toBeTruthy();
});

test("a saved reply opens again at its findings, with its appeal", async () => {
  const passage = { id: "P-1", page: 1, paragraph: 1, text: "Deposit Rs. 46 for the copies." };
  const saved: TrackedRti = {
    ...RTI,
    requests: [
      { id: "RQ-001", category: "Work order", title: "Copy of the work order", authority: "PWD", period: "1 year", quality: "good" },
    ],
    reply: {
      fileName: "reply.pdf",
      analysedAt: "2026-11-28T10:00:00.000Z",
      pages: 1,
      ocrUsed: false,
      passages: [passage],
      results: [{ requestId: "RQ-001", label: "NON_RESPONSIVE", explanation: "The work order is not mentioned.", evidence: [passage] }],
      summary: "They did not send the work order.",
      appealText: "To, The First Appellate Authority",
    },
  };
  window.localStorage.setItem(
    "rti-copilot:account",
    JSON.stringify({ token: "token-1", account: ACCOUNT, rtis: [saved], changed: [], deleted: [] }),
  );
  vi.mocked(accountApi.sync).mockResolvedValue({ rtis: [saved], rejected: [] });
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "My RTIs (1)" }));
  const row = within(screen.getByRole("list", { name: "Your applications" })).getByRole("listitem");
  expect(within(row).getByText(/first appeal drafted/)).toBeTruthy();

  fireEvent.click(within(row).getByRole("button", { name: "Open the findings" }));

  expect(screen.getByText("They did not send the work order.")).toBeTruthy();
  expect(screen.getByText("The work order is not mentioned.")).toBeTruthy();
  const visible = () => screen.getAllByRole("button", { name: /^continue$/i }).find((b) => !b.closest("[hidden]"))!;
  fireEvent.click(visible());
  expect(screen.getByText("To, The First Appellate Authority")).toBeTruthy();
  await waitFor(() => expect(accountApi.sync).toHaveBeenCalled());
});
