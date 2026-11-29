import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import App from "./App";
import { PROBLEMS, REPAIR_STARTER } from "./components/home/problems";

function description() {
  return screen.getByPlaceholderText(/The road in front of my house/) as HTMLTextAreaElement;
}

// The home page offers each way in twice, in the hero and again at the end: use the first.
function homeButton(name: RegExp) {
  return screen.getAllByRole("button", { name })[0];
}

function homeHeading() {
  return screen.queryByRole("heading", { level: 1, name: "Complaint ignored? Make them answer." });
}

test("opens on the home page; the first step offers the problems as opening words", () => {
  render(<App />);
  expect(homeHeading()).toBeTruthy();
  expect(screen.queryByRole("button", { name: PROBLEMS[2].label })).toBeNull();

  fireEvent.click(homeButton(/start my rti/i));
  expect(homeHeading()).toBeNull();
  const problems = within(screen.getByRole("group", { name: "Common problems" })).getAllByRole("button");
  expect(problems.map((b) => b.textContent)).toEqual(PROBLEMS.map((p) => p.label));

  fireEvent.click(screen.getByRole("button", { name: PROBLEMS[2].label }));
  expect(description().value).toBe(PROBLEMS[2].starter);
  expect(screen.getByRole("button", { name: PROBLEMS[2].label }).getAttribute("aria-pressed")).toBe("true");
});

test("picking another problem swaps only the opening words; your own words need a yes first", () => {
  render(<App />);
  fireEvent.click(homeButton(/start my rti/i));
  fireEvent.click(screen.getByRole("button", { name: PROBLEMS[0].label }));
  fireEvent.change(description(), { target: { value: PROBLEMS[0].starter + "Ring Road, near the bus stop." } });

  fireEvent.click(screen.getByRole("button", { name: PROBLEMS[3].label }));
  expect(description().value).toBe(PROBLEMS[3].starter + "Ring Road, near the bus stop.");

  fireEvent.change(description(), { target: { value: "My own words about the road." } });
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  fireEvent.click(screen.getByRole("button", { name: PROBLEMS[1].label }));
  expect(confirm).toHaveBeenCalledOnce();
  expect(description().value).toBe("My own words about the road.");

  confirm.mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: PROBLEMS[1].label }));
  expect(description().value).toBe(PROBLEMS[1].starter);
});

test("the plain start button keeps a description already in progress", () => {
  render(<App />);
  fireEvent.click(homeButton(/start my rti/i));
  fireEvent.change(description(), { target: { value: "My own words about the road." } });

  fireEvent.click(screen.getByRole("button", { name: "RTI Copilot" }));
  fireEvent.click(homeButton(/start my rti/i));

  expect(description().value).toBe("My own words about the road.");
});

test("'I got a reply' opens the reply analysis", () => {
  render(<App />);
  fireEvent.click(homeButton(/i got a reply/i));

  expect(screen.getByRole("heading", { name: "Analyse the reply" }).closest("[hidden]")).toBeNull();
});

test("a drafted application appears in My RTIs, and filing it shows the reply deadline", async () => {
  window.localStorage.clear();
  render(<App />);
  fireEvent.click(homeButton(/start my rti/i));
  fireEvent.change(description(), { target: { value: "Big pothole on Ring Road. Nobody repairs it." } });
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));

  // The built-in demo questions: answer each, then go on to the requests and the draft.
  await screen.findByText("What time period does this relate to?");
  fireEvent.click(screen.getByRole("button", { name: "Last 6 months" }));
  fireEvent.click(screen.getByRole("button", { name: "No, not sure" }));
  // Pick a type that stays "good" and one the mock marks "needs-detail", so the officer check
  // below has an excuse to show.
  fireEvent.click(screen.getByRole("button", { name: "Inspection report" }));
  fireEvent.click(screen.getByRole("button", { name: "Budget/expenditure details" }));
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));
  await screen.findByText(/has been broken down/);
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));
  // The public-info check, before the officer check.
  await screen.findByText(/might already be published/);
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));
  // The demo's "Details of amount spent" is too vague: the officer check says so.
  await screen.findByText("The officer could use an excuse on 1 of 2 requests.");
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));

  // "Your details", for the printed letter's particulars.
  await screen.findByLabelText("Your full name");
  fireEvent.change(screen.getByLabelText("Your full name"), { target: { value: "Jane Citizen" } });
  fireEvent.change(screen.getByLabelText(/Father's name/), { target: { value: "John Citizen" } });
  fireEvent.change(screen.getByLabelText("Your address"), { target: { value: "123 Ring Road" } });
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));
  await screen.findByText(/If you file today/);

  fireEvent.click(screen.getByRole("button", { name: "My RTIs (1)" }));
  expect(screen.getByText("Big pothole on Ring Road.")).toBeTruthy();
  expect(screen.getByText(/Not filed yet/)).toBeTruthy();

  const today = new Date().toISOString().slice(0, 10);
  fireEvent.change(screen.getByLabelText("Filed on"), { target: { value: today } });
  expect(screen.getByText(/Reply due by .* \(30 days left\)/)).toBeTruthy();
  expect(JSON.parse(window.localStorage.getItem("rti-copilot:my-rtis") ?? "[]")[0].filedOn).toBe(today);
});

test("the home page's inspection link leads to a suggested inspection offer", async () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: "Five records that turn a complaint into evidence." })).toBeTruthy();
  expect(screen.getByText(/Pass the officer check/)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: /repair broke again\? start with an inspection/i }));
  expect(description().value).toBe(REPAIR_STARTER);
  fireEvent.change(description(), { target: { value: REPAIR_STARTER + "Ring Road, near the bus stop." } });
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));

  await screen.findByText("What time period does this relate to?");
  fireEvent.click(screen.getByRole("button", { name: "Last 6 months" }));
  fireEvent.click(screen.getByRole("button", { name: "No, not sure" }));
  fireEvent.click(screen.getByRole("button", { name: "Work order for repair" }));
  fireEvent.click(screen.getByRole("button", { name: /^continue$/i }));

  await screen.findByText(/has been broken down/);
  expect(screen.getByText("Suggested for your complaint")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /ask to inspect the work/i }));
  expect(screen.getByText("Inspection added")).toBeTruthy();
});

test("'Check my draft' and the header both open the PIO review page, which keeps the pasted text", () => {
  render(<App />);

  fireEvent.click(homeButton(/check my draft/i));
  expect(screen.getByRole("heading", { name: "Check it like a PIO" })).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Your application"), { target: { value: "1. Copy of the work order" } });

  fireEvent.click(screen.getByRole("button", { name: "RTI Copilot" }));
  fireEvent.click(screen.getByRole("button", { name: "Check a draft" }));
  expect((screen.getByLabelText("Your application") as HTMLTextAreaElement).value).toBe("1. Copy of the work order");
});

test("the plain start button opens an empty description, never a stray starter", () => {
  render(<App />);
  fireEvent.click(homeButton(/start my rti/i));
  expect(description().value).toBe("");
});

test("the home page has its own footer; every other page has the app's", () => {
  render(<App />);
  expect(screen.getAllByRole("contentinfo")).toHaveLength(1);
  expect(screen.getByText(/Photos via Wikimedia Commons/)).toBeTruthy();

  fireEvent.click(homeButton(/i got a reply/i));
  expect(screen.queryByText(/Photos via Wikimedia Commons/)).toBeNull();
  expect(screen.getByText(/Right to Information Act, 2005 · Public Works Department/)).toBeTruthy();
});
