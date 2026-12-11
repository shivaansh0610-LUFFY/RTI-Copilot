import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import type { ClarifyQuestion, InformationRequest } from "../../types";
import { decomposeGrievance, getClarifyQuestions, typedRecordTitle } from "./mocks";
import { ClarifyStep, PublicInfoStep, RequestsStep } from "./steps";

// --- Clarify: a location to type, and an answer of one's own next to the options ---

const LOCATION: ClarifyQuestion = {
  key: "location",
  question: "Where exactly is the problem? Type the road name or a nearby landmark.",
  options: [],
};
const PERIOD: ClarifyQuestion = { key: "period", question: "What time period?", options: ["Last 6 months", "Last 1 year"] };
const RECORDS: ClarifyQuestion = {
  key: "recordTypes",
  question: "What type of record are you seeking?",
  options: ["Inspection report", "Work order for repair"],
  multi: true,
};

function Clarify({ questions, onAnswers }: { questions: ClarifyQuestion[]; onAnswers: (a: Record<string, string>) => void }) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  return (
    <ClarifyStep
      questions={questions}
      answers={answers}
      error=""
      onSelect={(key, value) => {
        const next = { ...answers, [key]: value };
        setAnswers(next);
        onAnswers(next);
      }}
    />
  );
}

test("a question with no options is a text box to type the answer in", () => {
  const onAnswers = vi.fn();
  render(<Clarify questions={[LOCATION]} onAnswers={onAnswers} />);

  fireEvent.change(screen.getByLabelText(/where exactly is the problem/i), { target: { value: "Vikas Marg" } });

  expect(onAnswers).toHaveBeenLastCalledWith({ location: "Vikas Marg" });
  expect(screen.queryByRole("button")).toBeNull();
});

test("a typed answer replaces the picked option, and picking an option clears it", () => {
  const onAnswers = vi.fn();
  render(<Clarify questions={[PERIOD]} onAnswers={onAnswers} />);
  const own = screen.getByRole("textbox", { name: /or type your own answer/i }) as HTMLInputElement;

  fireEvent.click(screen.getByRole("button", { name: "Last 1 year" }));
  fireEvent.change(own, { target: { value: "Since March 2025" } });
  expect(onAnswers).toHaveBeenLastCalledWith({ period: "Since March 2025" });
  expect(screen.getByRole("button", { name: "Last 1 year" }).getAttribute("aria-pressed")).toBe("false");

  fireEvent.click(screen.getByRole("button", { name: "Last 6 months" }));
  expect(onAnswers).toHaveBeenLastCalledWith({ period: "Last 6 months" });
  expect(own.value).toBe("");
});

test("on a pick-several question, a typed record type is kept next to the picked ones", () => {
  const onAnswers = vi.fn();
  render(<Clarify questions={[RECORDS]} onAnswers={onAnswers} />);

  fireEvent.click(screen.getByRole("button", { name: "Inspection report" }));
  fireEvent.change(screen.getByRole("textbox", { name: /or type your own answer/i }), {
    target: { value: "Muster roll" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Work order for repair" }));

  expect(onAnswers).toHaveBeenLastCalledWith({ recordTypes: "Inspection report; Muster roll; Work order for repair" });
});

// --- The offline templates ask where, and use what was typed ---

test("the offline questions ask where only when the grievance names no place", async () => {
  const keys = async (grievance: string) => (await getClarifyQuestions(undefined, grievance)).questions.map((q) => q.key);

  expect((await keys("The road outside my house is broken")).at(0)).toBe("location");
  expect(await keys("Potholes on Vikas Marg")).not.toContain("location");
  expect(await keys("Broken road\nLocation: Ring Road, near AIIMS")).not.toContain("location");
});

test("the offline requests carry the typed place and the typed record types", async () => {
  const requests = await decomposeGrievance(undefined, {
    location: "Vikas Marg",
    recordTypes: "Inspection report; muster roll",
  });

  expect(requests.map((r) => r.title)).toEqual([
    "Copy of the most recent inspection/quality-check report for the road (location: Vikas Marg)",
    "Copy of the muster roll (location: Vikas Marg)",
  ]);
  expect(typedRecordTitle("Details of the bills.")).toBe("Details of the bills");
});

// --- Requests: a clearer wording offered for the citizen's own request ---

const REQUEST: InformationRequest = {
  id: "RQ-001",
  category: "Work order",
  title: "Copy of the work order for the road repair",
  authority: "PWD",
  period: "Last 1 year",
  quality: "good",
  source: "generated",
};

function renderRequests(onSuggest: (title: string) => Promise<string | undefined>) {
  const onAdd = vi.fn(() => Promise.resolve());
  render(
    <RequestsStep
      requests={[REQUEST]}
      isFollowUp={false}
      suggestInspection={false}
      onAdd={onAdd}
      onSuggest={onSuggest}
      onAddInspection={() => {}}
      onRemove={() => {}}
      error=""
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: /add your own request/i }));
  fireEvent.change(screen.getByLabelText(/what information do you want/i), {
    target: { value: "who repaired the road and when" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Add request" }));
  return onAdd;
}

test("a suggested wording is offered, and the citizen can use it", async () => {
  const onAdd = renderRequests(() => Promise.resolve("Copy of the work order for the repair of Vikas Marg"));

  expect(await screen.findByText("Copy of the work order for the repair of Vikas Marg")).toBeTruthy();
  expect(onAdd).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Use this wording" }));
  expect(onAdd).toHaveBeenCalledWith("Copy of the work order for the repair of Vikas Marg", "");
});

test("the citizen can keep their own wording instead", async () => {
  const onAdd = renderRequests(() => Promise.resolve("Copy of the work order for the repair of Vikas Marg"));

  fireEvent.click(await screen.findByRole("button", { name: "Keep my wording" }));
  expect(onAdd).toHaveBeenCalledWith("who repaired the road and when", "");
});

test("with no suggestion the request is added as typed", async () => {
  const onAdd = renderRequests(() => Promise.resolve(undefined));

  await vi.waitFor(() => expect(onAdd).toHaveBeenCalledWith("who repaired the road and when", ""));
  expect(screen.queryByText("Suggested wording")).toBeNull();
});

// --- Public info: no "Why ask for this" again, and found requests can be removed ---

const FOUND: InformationRequest = {
  ...REQUEST,
  publiclyAvailable: true,
  publicSource: { title: "PWD Delhi Work Report (live)", url: "https://pwddelhi.gov.in/project-work-report" },
  basis: { quote: "The work order shall be issued...", sourceTitle: "CPWD Works Manual 2024", page: 12, url: "https://cpwd.gov.in/manual.pdf" },
};
const OTHER: InformationRequest = { ...REQUEST, id: "RQ-002", title: "Copy of the inspection report", category: "Inspection" };

function PublicInfo({ initial }: { initial: InformationRequest[] }) {
  const [requests, setRequests] = useState(initial);
  return (
    <PublicInfoStep
      requests={requests}
      isChecking={false}
      error=""
      onRecheck={() => {}}
      onRemove={(id) => setRequests((current) => current.filter((r) => r.id !== id))}
      onRestore={(request) => setRequests((current) => [...current, request])}
    />
  );
}

test("the public info step does not repeat the Act and manual passages", () => {
  render(<PublicInfo initial={[FOUND, OTHER]} />);

  expect(screen.queryByText(/why ask for this/i)).toBeNull();
  expect(screen.queryByText(/CPWD Works Manual 2024/)).toBeNull();
});

test("a request already found can be removed from the RTI, and put back", () => {
  render(<PublicInfo initial={[FOUND, OTHER]} />);

  fireEvent.click(screen.getByRole("button", { name: "Remove it from my RTI" }));

  expect(screen.queryByText(FOUND.title)).toBeNull();
  expect(screen.getByText(OTHER.title)).toBeTruthy();
  expect(screen.getByText(/removed from your rti: 1 request you already have/i)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(screen.getByText(FOUND.title)).toBeTruthy();
});

test("the last request cannot be removed", () => {
  render(<PublicInfo initial={[FOUND]} />);

  expect(screen.queryByRole("button", { name: /remove/i })).toBeNull();
  expect(screen.getByText(/it is the only one in your rti/i)).toBeTruthy();
});
