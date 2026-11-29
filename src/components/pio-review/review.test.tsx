import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { AppliedFix, DraftReview } from "../../types";
import { applyFix, FixRefused, reviewDraft, ReviewUnavailable } from "./api";
import PioReview from "./PioReview";
import ReviewPage from "./ReviewPage";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  reviewDraft: vi.fn(),
  applyFix: vi.fn(),
}));
const reviewMock = vi.mocked(reviewDraft);
const fixMock = vi.mocked(applyFix);

const DRAFT = "To the PIO\n1. Why was the road not repaired?\nName: [Your name]";
const IMPROVED =
  "I hereby request information under Section 6(1) of the Right to Information Act, 2005.\n1. Copy of the inspection report for the road.";

const REVIEW: DraftReview = {
  score: 6,
  outOf: 10,
  verdict: "fix",
  aiUsed: true,
  checks: [
    {
      id: "ASKS_FOR_RECORDS",
      label: "Asks for records, not explanations or complaints",
      passed: false,
      section: "Section 2(f)",
      why: "The Act gives access to records the office holds.",
      fix: "Ask for the record that would show the answer.",
      notes: [{ point: 1, officerSays: "The RTI Act gives access to records, not answers to 'why' questions." }],
    },
    {
      id: "PERIOD",
      label: "Gives a time period",
      passed: false,
      section: "Section 6(1)",
      why: "Without a period the PIO can say the records are too many.",
      fix: "Add the period you mean.",
      notes: [],
    },
    { id: "PORTAL_LIMIT", label: "Fits the online portal (3,000 characters)", passed: true, notes: [] },
  ],
  improved: { text: IMPROVED, score: 9, fixed: ["ASKS_FOR_RECORDS"] },
};

beforeEach(() => {
  reviewMock.mockReset();
  fixMock.mockReset();
});

test("the review shows the score, what the officer could say, and the fix", async () => {
  reviewMock.mockResolvedValue(REVIEW);
  render(<PioReview text={DRAFT} />);

  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));

  expect(await screen.findByLabelText("Score 6 out of 10")).toBeTruthy();
  expect(reviewMock).toHaveBeenCalledWith(DRAFT);
  expect(screen.getByText("Fix a few things before you file.")).toBeTruthy();
  expect(screen.getByText(/not a chance of getting a reply/)).toBeTruthy();
  const problems = screen.getByRole("list", { name: "Problems found" });
  expect(within(problems).getByText(/Point 1, the officer could reply/)).toBeTruthy();
  expect(within(problems).getByText("(Section 2(f))")).toBeTruthy();
  expect(screen.getByText("1 check passed")).toBeTruthy();
});

test("what the AI officer noticed is listed apart from the score", async () => {
  reviewMock.mockResolvedValue({
    ...REVIEW,
    aiNotes: [
      { point: 1, checkId: "SPECIFIC", officerSays: "The request does not make clear which records are sought." },
      // Two problems of the same kind on one point (too vague, and no place): both are listed.
      { point: 1, checkId: "SPECIFIC", officerSays: "The road or place this request is about cannot be identified." },
    ],
  });
  render(<PioReview text={DRAFT} />);
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));

  expect(await screen.findByText(/The AI officer also noticed \(not part of the score\)/)).toBeTruthy();
  expect(screen.getByText(/Point 1: .The request does not make clear/)).toBeTruthy();
  expect(screen.getByText(/Point 1: .The road or place/)).toBeTruthy();
  expect(screen.getByLabelText("Score 6 out of 10")).toBeTruthy();
});

test("the improved version shows its changes, what is still to do, and can be used", async () => {
  reviewMock.mockResolvedValue(REVIEW);
  const onUse = vi.fn();
  render(<PioReview text={DRAFT} onUse={onUse} />);
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));

  expect(await screen.findByText("Improved version: 9/10")).toBeTruthy();
  // The citizen must add the period themselves: it is never invented.
  expect(screen.getByText(/Still for you to fix.*gives a time period/)).toBeTruthy();
  const shown = screen.getByTestId("improved-text");
  const added = [...shown.querySelectorAll("ins")].map((node) => node.textContent).join(" ");
  const removed = [...shown.querySelectorAll("del")].map((node) => node.textContent).join(" ");
  expect(added).toContain("Section 6(1)");
  expect(added).toContain("1. Copy of the inspection report for the road.");
  expect(removed).toContain("1. Why was the road not repaired?");

  fireEvent.click(screen.getByRole("button", { name: "Clean text" }));
  expect(screen.getByTestId("improved-text").textContent).toBe(IMPROVED);

  fireEvent.click(screen.getByRole("button", { name: /use this version/i }));
  expect(onUse).toHaveBeenCalledWith(IMPROVED);
});

test("a review belongs to its text: change the text and it asks to check again", async () => {
  reviewMock.mockResolvedValue(REVIEW);
  const { rerender } = render(<PioReview text={DRAFT} />);
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  await screen.findByLabelText("Score 6 out of 10");

  rerender(<PioReview text={DRAFT + " more"} />);

  expect(screen.queryByLabelText("Score 6 out of 10")).toBeNull();
  expect(screen.getByText(/The text changed since the last review/)).toBeTruthy();
});

test("a review run with the rules only says so", async () => {
  reviewMock.mockResolvedValue({ ...REVIEW, aiUsed: false, improved: undefined });
  render(<PioReview text={DRAFT} />);
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));

  expect(await screen.findByText(/The AI wasn't available this time/)).toBeTruthy();
  expect(screen.queryByText(/Improved version/)).toBeNull();
});

test("errors are explained, and the button comes back", async () => {
  reviewMock.mockRejectedValueOnce(new ReviewUnavailable("no server"));
  render(<PioReview text={DRAFT} />);
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  expect(await screen.findByText(/needs the RTI Copilot server/)).toBeTruthy();

  reviewMock.mockRejectedValueOnce(new Error("500"));
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  expect(await screen.findByText(/couldn't run the PIO review/)).toBeTruthy();
  expect((screen.getByRole("button", { name: /check like a pio/i }) as HTMLButtonElement).disabled).toBe(false);
});

test("on the paste page, the improved version replaces the pasted text", async () => {
  reviewMock.mockResolvedValue(REVIEW);
  render(<ReviewPage />);
  const box = screen.getByLabelText("Your application") as HTMLTextAreaElement;
  expect((screen.getByRole("button", { name: /check like a pio/i }) as HTMLButtonElement).disabled).toBe(true);

  fireEvent.change(box, { target: { value: DRAFT } });
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  fireEvent.click(await screen.findByRole("button", { name: /use this version/i }));

  expect(box.value).toBe(IMPROVED);
  expect(screen.getByText(/Using the improved version/)).toBeTruthy();
});

// --- Apply fix ------------------------------------------------------------------------------------

const TRANSFER_LINE = "If any of the requested information is held by another public authority, please transfer it.";

const FIXABLE: DraftReview = {
  ...REVIEW,
  improved: undefined,
  checks: [
    { ...REVIEW.checks[0], fixKind: "ai" },
    { ...REVIEW.checks[1], fixKind: "detail" },
    {
      id: "TRANSFER",
      label: "Asks for transfer if another office holds the records",
      passed: false,
      section: "Section 6(3)",
      why: "Without it, a reply of 'not our department' is easy.",
      fix: "End with the transfer line.",
      notes: [],
      fixKind: "instant",
    },
    REVIEW.checks[2],
  ],
};

function fixed(text: string, checkId: string, extra: Partial<AppliedFix> = {}): AppliedFix {
  return {
    text,
    kind: "instant",
    summary: "the transfer line was added after your requests.",
    changes: [{ after: TRANSFER_LINE }],
    review: {
      ...FIXABLE,
      score: FIXABLE.score + 1,
      aiUsed: false,
      checks: FIXABLE.checks.map((check) => (check.id === checkId ? { ...check, passed: true, fixKind: undefined } : check)),
    },
    ...extra,
  };
}

async function reviewOnPastePage() {
  reviewMock.mockResolvedValue(FIXABLE);
  render(<ReviewPage />);
  const box = screen.getByLabelText("Your application") as HTMLTextAreaElement;
  fireEvent.change(box, { target: { value: DRAFT } });
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  await screen.findByLabelText("Score 6 out of 10");
  return box;
}

function problem(label: RegExp) {
  return screen.getAllByRole("listitem").find((item) => label.test(item.textContent ?? ""))!;
}

test("an instant fix changes the letter, shows the new score at once, and can be undone", async () => {
  const box = await reviewOnPastePage();
  const withTransfer = `${DRAFT}\n${TRANSFER_LINE}`;
  fixMock.mockResolvedValue(fixed(withTransfer, "TRANSFER"));

  fireEvent.click(within(problem(/Asks for transfer/)).getByRole("button", { name: "Apply fix" }));

  expect(await screen.findByLabelText("Score 7 out of 10")).toBeTruthy();
  expect(fixMock).toHaveBeenCalledWith(DRAFT, "TRANSFER", {});
  expect(box.value).toBe(withTransfer);
  expect(screen.getByText(/Fixed: the transfer line was added/)).toBeTruthy();
  expect(screen.getByText(/6\/10 → 7\/10 after your fix: checked again automatically/)).toBeTruthy();
  expect(reviewMock).toHaveBeenCalledTimes(1); // no second AI review

  fireEvent.click(screen.getByRole("button", { name: "Undo" }));

  expect(box.value).toBe(DRAFT);
  expect(screen.getByLabelText("Score 6 out of 10")).toBeTruthy();
  expect(screen.queryByText(/Fixed:/)).toBeNull();
});

test("the period fix waits for a period to be picked", async () => {
  await reviewOnPastePage();
  const period = within(problem(/Gives a time period/));
  const apply = period.getByRole("button", { name: "Apply fix" }) as HTMLButtonElement;
  expect(apply.disabled).toBe(true);

  fireEvent.click(period.getByRole("button", { name: "Last 1 year" }));
  fixMock.mockResolvedValue(fixed(`${DRAFT}\nPeriod of information: the last 1 year.`, "PERIOD", { kind: "detail" }));
  fireEvent.click(apply);

  expect(await screen.findByLabelText("Score 7 out of 10")).toBeTruthy();
  expect(fixMock).toHaveBeenCalledWith(DRAFT, "PERIOD", { detail: "LAST_1_YEAR" });
});

test("an AI fix is shown before it is applied, and another wording can be asked for", async () => {
  const box = await reviewOnPastePage();
  const reworded = "1. Copy of the inspection report for the road.";
  const proposal = fixed(DRAFT.replace("1. Why was the road not repaired?", reworded), "ASKS_FOR_RECORDS", {
    kind: "ai",
    summary: "Point 1 was reworded to ask for records.",
    changes: [{ before: "1. Why was the road not repaired?", after: reworded }],
  });
  fixMock.mockResolvedValue(proposal);

  fireEvent.click(within(problem(/Asks for records/)).getByRole("button", { name: "Suggest a fix" }));

  const shown = await screen.findByTestId("fix-wording");
  expect(shown.querySelector("del")?.textContent).toBe("1. Why was the road not repaired?");
  expect(shown.querySelector("ins")?.textContent).toBe(reworded);
  expect(box.value).toBe(DRAFT); // nothing applied yet

  fireEvent.click(screen.getByRole("button", { name: /try another wording/i }));
  await screen.findByTestId("fix-wording");
  expect(fixMock).toHaveBeenLastCalledWith(DRAFT, "ASKS_FOR_RECORDS", { avoid: [reworded] });

  fireEvent.click(within(problem(/Asks for records/)).getByRole("button", { name: "Apply fix" }));

  expect(box.value).toBe(proposal.text);
  expect(fixMock).toHaveBeenCalledTimes(2); // applying a shown wording needs no call
  expect(await screen.findByText(/Fixed: Point 1 was reworded/)).toBeTruthy();
});

test("a refused fix says why", async () => {
  await reviewOnPastePage();
  fixMock.mockRejectedValue(new FixRefused("The AI couldn't suggest a fix right now. Try again in a minute."));

  fireEvent.click(within(problem(/Asks for records/)).getByRole("button", { name: "Suggest a fix" }));

  expect(await screen.findByText(/couldn't suggest a fix right now/)).toBeTruthy();
});

test("without a way to change the text, no fix buttons are shown", async () => {
  reviewMock.mockResolvedValue(FIXABLE);
  render(<PioReview text={DRAFT} />);
  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  await screen.findByLabelText("Score 6 out of 10");

  expect(screen.queryByRole("button", { name: /apply fix|suggest a fix/i })).toBeNull();
});

test("when there is no other wording, the one shown can still be applied", async () => {
  const box = await reviewOnPastePage();
  const reworded = "1. Copy of the inspection report for the road.";
  const proposal = fixed(DRAFT.replace("1. Why was the road not repaired?", reworded), "ASKS_FOR_RECORDS", {
    changes: [{ before: "1. Why was the road not repaired?", after: reworded }],
  });
  fixMock.mockResolvedValueOnce(proposal);
  fireEvent.click(within(problem(/Asks for records/)).getByRole("button", { name: "Suggest a fix" }));
  await screen.findByTestId("fix-wording");

  fixMock.mockRejectedValueOnce(new FixRefused("The AI has no other wording right now."));
  fireEvent.click(screen.getByRole("button", { name: /try another wording/i }));
  expect((await screen.findByRole("alert")).textContent).toMatch(/no other wording/);
  expect(screen.getByTestId("fix-wording").querySelector("ins")?.textContent).toBe(reworded);

  fireEvent.click(within(problem(/Asks for records/)).getByRole("button", { name: "Apply fix" }));
  expect(box.value).toBe(proposal.text);
});

// An answer that comes when the test says so.
function later() {
  let answer!: (fix: AppliedFix) => void;
  fixMock.mockReturnValue(new Promise((resolve) => (answer = resolve)));
  return (fix: AppliedFix) => act(async () => answer(fix));
}

test("a fix that comes back after the letter was edited does not undo the edit", async () => {
  const box = await reviewOnPastePage();
  const answer = later();
  fireEvent.click(within(problem(/Asks for transfer/)).getByRole("button", { name: "Apply fix" }));
  fireEvent.change(box, { target: { value: `${DRAFT}\n3. Copy of the tender.` } });

  await answer(fixed(`${DRAFT}\n${TRANSFER_LINE}`, "TRANSFER"));

  expect(box.value).toBe(`${DRAFT}\n3. Copy of the tender.`);
  expect(screen.queryByText(/Fixed:/)).toBeNull();
  expect(screen.getByText(/The text changed since the last review/)).toBeTruthy();
});

test("only one fix is made at a time", async () => {
  await reviewOnPastePage();
  const answer = later();
  const suggest = () => within(problem(/Asks for records/)).getByRole("button", { name: "Suggest a fix" }) as HTMLButtonElement;

  fireEvent.click(within(problem(/Asks for transfer/)).getByRole("button", { name: "Apply fix" }));
  expect(suggest().disabled).toBe(true);

  await answer(fixed(`${DRAFT}\n${TRANSFER_LINE}`, "TRANSFER"));
  expect(suggest().disabled).toBe(false);
});

test("a refused fix is forgotten once the letter changes", async () => {
  await reviewOnPastePage();
  fixMock.mockRejectedValueOnce(new FixRefused("The AI couldn't suggest a fix right now."));
  fireEvent.click(within(problem(/Asks for records/)).getByRole("button", { name: "Suggest a fix" }));
  await screen.findByRole("alert");

  fixMock.mockResolvedValue(fixed(`${DRAFT}\n${TRANSFER_LINE}`, "TRANSFER"));
  fireEvent.click(within(problem(/Asks for transfer/)).getByRole("button", { name: "Apply fix" }));
  await screen.findByLabelText("Score 7 out of 10");
  expect(screen.queryByRole("alert")).toBeNull();
});
