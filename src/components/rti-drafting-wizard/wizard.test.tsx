import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { DraftResult, FollowUpContext, InformationRequest } from "../../types";
import RtiDraftingWizard from "./index";
import { checkPublicInfo, generateDraft, runPreflight } from "./mocks";
import { reviewDraft } from "../pio-review/api";

vi.mock("./mocks", async (original) => ({
  ...(await original<typeof import("./mocks")>()),
  generateDraft: vi.fn(),
  runPreflight: vi.fn(),
  checkPublicInfo: vi.fn(),
}));

vi.mock("../pio-review/api", async (original) => ({
  ...(await original<typeof import("../pio-review/api")>()),
  reviewDraft: vi.fn(),
}));

const draftMock = vi.mocked(generateDraft);
const preflightMock = vi.mocked(runPreflight);
const publicInfoMock = vi.mocked(checkPublicInfo);
const { runPreflight: realPreflight, checkPublicInfo: realCheckPublicInfo } =
  await vi.importActual<typeof import("./mocks")>("./mocks");

const WORK_ORDER: InformationRequest = {
  id: "FU-RQ-001",
  category: "Work order",
  title: "Copy of the work order for the road repair",
  authority: "PWD",
  period: "Last 1 year",
  quality: "good",
};

// A follow-up starts at the Requests step, so these tests need no grievance or clarification.
const FOLLOW_UP: FollowUpContext = { originalAuthority: "PWD", requests: [WORK_ORDER] };

const VAGUE: InformationRequest = {
  ...WORK_ORDER,
  id: "FU-RQ-002",
  category: "Expenditure",
  title: "Details of amount spent",
  quality: "needs-detail",
};

const DRAFT: DraftResult = {
  draftText: "Under Section 6(1)...\n1. Copy of the work order for the road repair",
  charCount: 60,
  overLimit: false,
  flaggedRequestIds: [],
};

beforeEach(() => {
  draftMock.mockReset();
  preflightMock.mockReset();
  publicInfoMock.mockReset();
  // The built-in rules, as in the demo without a backend.
  preflightMock.mockImplementation(realPreflight);
  publicInfoMock.mockImplementation(realCheckPublicInfo);
});

function continueButton() {
  return screen.getByRole("button", { name: /^continue$/i }) as HTMLButtonElement;
}

// Requests -> public info -> officer check.
async function toOfficerCheck() {
  fireEvent.click(continueButton());
  await screen.findByText(/might already be published/);
  fireEvent.click(continueButton());
  await screen.findByText(/reluctant Public Information Officer/);
}

// "Your details", for the printed letter's particulars: fill in what is required and go on.
async function fillDetails() {
  fireEvent.change(await screen.findByLabelText("Your full name"), { target: { value: "Jane Citizen" } });
  fireEvent.change(screen.getByLabelText(/Father's name/), { target: { value: "John Citizen" } });
  fireEvent.change(screen.getByLabelText("Your address"), { target: { value: "123 Ring Road" } });
  fireEvent.click(continueButton());
}

// Officer check -> your details -> draft.
async function fromCheckToDraft() {
  fireEvent.click(continueButton());
  await fillDetails();
  await screen.findByText(/Under Section 6\(1\)/);
}

// Requests -> officer check -> your details -> draft.
async function toDraft() {
  await toOfficerCheck();
  await fromCheckToDraft();
}

test("a failed draft shows an error and gives the buttons back", async () => {
  draftMock.mockRejectedValue(new Error("POST /draft failed with status 500"));
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);
  await toOfficerCheck();

  fireEvent.click(continueButton());
  await fillDetails();

  expect(await screen.findByText(/couldn't create the draft/i)).toBeTruthy();
  expect(continueButton().disabled).toBe(false);
  expect((screen.getByRole("button", { name: /back/i }) as HTMLButtonElement).disabled).toBe(false);

  // Trying again works.
  draftMock.mockResolvedValue(DRAFT);
  fireEvent.click(continueButton());
  expect(await screen.findByText(/Under Section 6\(1\)/)).toBeTruthy();
  expect(screen.queryByText(/couldn't create the draft/i)).toBeNull();
});

test("requests pass the public-info check, the officer check and your details on the way to the draft", async () => {
  draftMock.mockResolvedValue(DRAFT);
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);
  expect(screen.getByText("Step 3 of 7 · Requests")).toBeTruthy();

  fireEvent.click(continueButton());
  expect(await screen.findByText("Step 4 of 7 · Public info")).toBeTruthy();
  expect(publicInfoMock).toHaveBeenCalledWith([WORK_ORDER], undefined);
  // The follow-up's work order isn't the mock's special-cased RQ-001, so nothing is public.
  expect(screen.getByText(/Nothing found already public/)).toBeTruthy();

  fireEvent.click(continueButton());
  expect(await screen.findByText("Step 5 of 7 · Officer check")).toBeTruthy();
  expect(preflightMock).toHaveBeenCalledWith([WORK_ORDER], undefined);
  expect(screen.getByText(/No easy excuses found/)).toBeTruthy();
  expect(screen.getByText("No easy excuse")).toBeTruthy();
  expect(screen.getByText(/Checked with fixed rules from the RTI Act\./)).toBeTruthy();

  fireEvent.click(continueButton());
  expect(await screen.findByText("Step 6 of 7 · Your details")).toBeTruthy();
  // The details are required: nothing is drafted without them.
  fireEvent.click(continueButton());
  expect(screen.getByText(/Please fill in your name/)).toBeTruthy();
  expect(draftMock).not.toHaveBeenCalled();

  await fillDetails();
  await screen.findByText(/Under Section 6\(1\)/);
  expect(draftMock).toHaveBeenCalledWith([WORK_ORDER], undefined, "en");
  expect(screen.getByText(/The PIO must reply by/)).toBeTruthy();

  // Back from the draft goes to your details, then the check, then public info, not past them.
  fireEvent.click(screen.getByRole("button", { name: /back/i }));
  expect(screen.getByText("Step 6 of 7 · Your details")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /back/i }));
  expect(screen.getByText("Step 5 of 7 · Officer check")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /back/i }));
  expect(screen.getByText("Step 4 of 7 · Public info")).toBeTruthy();
});

test("a request already found public shows its source, but stays in the application", async () => {
  draftMock.mockResolvedValue(DRAFT);
  const PUBLIC_WORK_ORDER: InformationRequest = { ...WORK_ORDER, id: "RQ-001" };
  render(<RtiDraftingWizard followUp={{ originalAuthority: "PWD", requests: [PUBLIC_WORK_ORDER] }} />);

  fireEvent.click(continueButton());
  expect(await screen.findByText(/1 of 1 request may already be public/)).toBeTruthy();
  expect(screen.getByText("Already public")).toBeTruthy();
  const link = screen.getByRole("link", { name: /Central Public Procurement Portal/ });
  expect(link.getAttribute("href")).toBe("https://eprocure.gov.in/cppp/");

  // Nothing here removes the request: it still reaches the draft, now carrying the source found.
  fireEvent.click(continueButton());
  await screen.findByText(/reluctant Public Information Officer/);
  fireEvent.click(continueButton());
  await fillDetails();
  await screen.findByText(/Under Section 6\(1\)/);
  expect(draftMock.mock.calls[0][0]).toMatchObject([
    {
      id: "RQ-001",
      publiclyAvailable: true,
      publicSource: { url: "https://eprocure.gov.in/cppp/" },
    },
  ]);
});

test("a failed public-info check can be retried, and never blocks the officer check", async () => {
  draftMock.mockResolvedValue(DRAFT);
  publicInfoMock.mockRejectedValueOnce(new Error("POST /public-info-check failed with status 500"));
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);

  fireEvent.click(continueButton());
  expect(await screen.findByText(/couldn't check what's already public/)).toBeTruthy();
  expect(continueButton().disabled).toBe(false);

  publicInfoMock.mockResolvedValueOnce([WORK_ORDER]);
  fireEvent.click(screen.getByRole("button", { name: /try again/i }));
  await screen.findByText(/Nothing found already public/);
  expect(screen.queryByText(/couldn't check what's already public/)).toBeNull();

  fireEvent.click(continueButton());
  await screen.findByText(/reluctant Public Information Officer/);
});

test("switching to Hindi asks for the draft again in Hindi", async () => {
  draftMock.mockResolvedValue(DRAFT);
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);
  await toDraft();

  draftMock.mockResolvedValue({ ...DRAFT, draftText: "धारा 6(1) के अंतर्गत..." });
  fireEvent.click(screen.getByRole("button", { name: "हिंदी" }));

  await screen.findByText(/धारा 6\(1\)/);
  expect(draftMock).toHaveBeenLastCalledWith(FOLLOW_UP.requests, undefined, "hi");
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "हिंदी" }).getAttribute("aria-pressed")).toBe("true"),
  );
});

test("a vague request shows the officer's excuse, and fixing the wording clears it", async () => {
  draftMock.mockResolvedValue(DRAFT);
  render(<RtiDraftingWizard followUp={{ originalAuthority: "PWD", requests: [WORK_ORDER, VAGUE] }} />);
  await toOfficerCheck();

  expect(screen.getByText("The officer could use an excuse on 1 of 2 requests.")).toBeTruthy();
  expect(screen.getByText(/does not make clear which records are sought/)).toBeTruthy();
  expect(screen.getByText("(Section 6(1))")).toBeTruthy();

  const better = "Copies of the bills paid for the repair of this road";
  fireEvent.change(screen.getByLabelText("Wording of request 2"), { target: { value: better } });
  expect(screen.getByText(/You changed the wording/)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: /check again/i }));
  await screen.findByText(/No easy excuses found/);
  expect(screen.queryByText(/You changed the wording/)).toBeNull();

  await fromCheckToDraft();
  const drafted = draftMock.mock.calls[0][0];
  expect(drafted[1]).toMatchObject({ title: better, quality: "good" });
});

test("the AI's suggested wording can be used in one click", async () => {
  draftMock.mockResolvedValue(DRAFT);
  const suggestion = "Copies of the bills and measurement book entries for the repair of this road";
  preflightMock.mockImplementation(async (requests) => {
    const result = await realPreflight(requests, undefined);
    return {
      aiUsed: true,
      items: result.items.map((item) =>
        item.requestId === VAGUE.id ? { ...item, suggestedTitle: suggestion } : item,
      ),
    };
  });
  render(<RtiDraftingWizard followUp={{ originalAuthority: "PWD", requests: [VAGUE] }} />);
  await toOfficerCheck();

  expect(screen.getByText(/and by AI/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /use this wording/i }));

  expect((screen.getByLabelText("Wording of request 1") as HTMLTextAreaElement).value).toBe(suggestion);
  expect(screen.getByText("Using the suggested wording")).toBeTruthy();

  await fromCheckToDraft();
  expect(draftMock.mock.calls[0][0][0].title).toBe(suggestion);
});

test("a failed check can be retried, and never blocks the draft", async () => {
  draftMock.mockResolvedValue(DRAFT);
  preflightMock.mockRejectedValueOnce(new Error("POST /preflight failed with status 500"));
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);

  fireEvent.click(continueButton());
  await screen.findByText(/might already be published/);
  fireEvent.click(continueButton());
  expect(await screen.findByText(/couldn't run the officer check/)).toBeTruthy();
  expect(continueButton().disabled).toBe(false);

  fireEvent.click(screen.getByRole("button", { name: /try again/i }));
  await screen.findByText(/No easy excuses found/);
  expect(screen.queryByText(/couldn't run the officer check/)).toBeNull();

  preflightMock.mockRejectedValueOnce(new Error("down again"));
  fireEvent.click(screen.getByRole("button", { name: /back/i }));
  fireEvent.click(continueButton());
  await screen.findByText(/couldn't run the officer check/);
  await fromCheckToDraft();
});

test("an emptied request cannot be drafted", async () => {
  render(<RtiDraftingWizard followUp={{ originalAuthority: "PWD", requests: [VAGUE] }} />);
  await toOfficerCheck();

  fireEvent.change(screen.getByLabelText("Wording of request 1"), { target: { value: "   " } });
  fireEvent.click(continueButton());

  expect(screen.getByText(/Every request needs some wording/)).toBeTruthy();
  expect(draftMock).not.toHaveBeenCalled();
});

test("inspection and samples are added as Section 2(j) requests and reach the draft", async () => {
  draftMock.mockResolvedValue(DRAFT);
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);
  // A follow-up's own description is not about quality, so the offer is not marked suggested.
  expect(screen.queryByText("Suggested for your complaint")).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: /ask to inspect the work/i }));
  fireEvent.click(screen.getByRole("button", { name: /ask for certified samples/i }));

  expect(screen.getByText("Inspection added")).toBeTruthy();
  expect(screen.getByText("Samples added")).toBeTruthy();
  expect(screen.getAllByText("Section 2(j)")).toHaveLength(2);
  expect(screen.getByText(/under Section 2\(j\)\(i\) of the RTI Act/)).toBeTruthy();

  // Removing one brings its button back.
  fireEvent.click(screen.getByRole("button", { name: /Remove "Certified samples/ }));
  expect(screen.getByRole("button", { name: /ask for certified samples/i })).toBeTruthy();

  await toOfficerCheck();
  expect(screen.getAllByText("No easy excuse")).toHaveLength(2);

  await fromCheckToDraft();
  const drafted = draftMock.mock.calls[0][0];
  expect(drafted.map((r) => r.id)).toEqual(["FU-RQ-001", "RQ-INSPECT"]);
  expect(drafted[1]).toMatchObject({ source: "inspection", authority: "PWD", period: "Last 1 year" });
});

test("the 'what happens next' guide explains fees and lab tests", () => {
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);
  const offer = screen.getByRole("region", { name: /go beyond papers/i });

  fireEvent.click(within(offer).getByText("What happens next?"));

  expect(within(offer).getByText(/any fee with its calculation \(Section 7\(3\)\)/)).toBeTruthy();
  expect(within(offer).getByText(/accredited \(NABL\) laboratory/)).toBeTruthy();
});

test("the PIO review's improved version replaces the draft and is kept in My RTIs", async () => {
  draftMock.mockResolvedValue(DRAFT);
  const improved = "I hereby request information under Section 6(1) of the RTI Act, 2005.\n1. Copy of the work order";
  vi.mocked(reviewDraft).mockResolvedValue({
    score: 7,
    outOf: 10,
    verdict: "fix",
    aiUsed: true,
    checks: [{ id: "TRANSFER", label: "Asks for transfer", passed: false, why: "w", fix: "f", notes: [] }],
    improved: { text: improved, score: 8, fixed: ["TRANSFER"] },
  });
  const onDraftReady = vi.fn();
  render(<RtiDraftingWizard followUp={FOLLOW_UP} onDraftReady={onDraftReady} />);
  await toDraft();

  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  fireEvent.click(await screen.findByRole("button", { name: /use this version/i }));

  expect(vi.mocked(reviewDraft)).toHaveBeenCalledWith(DRAFT.draftText);
  // The letter now shows the improved text in place of the first draft.
  expect(screen.getByText(/I hereby request information under Section 6\(1\)/)).toBeTruthy();
  expect(screen.queryByText(/work order for the road repair/)).toBeNull();
  expect(screen.getByText(new RegExp(`^${improved.length} / 3,000 characters`))).toBeTruthy();
  expect(onDraftReady).toHaveBeenLastCalledWith(expect.objectContaining({ draftText: improved }));
});

test("the PIO review's score is stamped on the sheet, and comes off when the text changes", async () => {
  draftMock.mockResolvedValue(DRAFT);
  vi.mocked(reviewDraft).mockResolvedValue({
    score: 7,
    outOf: 10,
    verdict: "fix",
    aiUsed: true,
    checks: [{ id: "TRANSFER", label: "Asks for transfer", passed: false, why: "w", fix: "f", notes: [] }],
    improved: { text: "I hereby request information.\n1. Copy of the work order", score: 8, fixed: ["TRANSFER"] },
  });
  render(<RtiDraftingWizard followUp={FOLLOW_UP} />);
  await toDraft();
  const sheet = screen.getByText("Your application").closest(".paper-sheet") as HTMLElement;
  expect(within(sheet).queryByText("PIO SCORE")).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: /check like a pio/i }));
  await waitFor(() => expect(within(sheet).getByText("7/10")).toBeTruthy());
  expect(within(sheet).getByText("PIO SCORE")).toBeTruthy();

  // The improved version is new text that has not been checked yet.
  fireEvent.click(screen.getByRole("button", { name: /use this version/i }));
  expect(within(sheet).queryByText("7/10")).toBeNull();
});
