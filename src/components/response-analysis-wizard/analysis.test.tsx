import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { FiledCase, ResponseAnalysis } from "../../types";
import ResponseAnalysisWizard from "./index";
import { analyseResponse, canAnalyseWithoutDraft, draftAppeal, startReplyCase } from "./mocks";

vi.mock("./mocks", async (original) => ({
  ...(await original<typeof import("./mocks")>()),
  // Tests run without a backend URL; pretend there is one.
  canAnalyseForReal: (caseId: string | undefined) => Boolean(caseId),
  canAnalyseWithoutDraft: vi.fn(() => false),
  analyseResponse: vi.fn(),
  draftAppeal: vi.fn(),
  startReplyCase: vi.fn(),
}));

const FILED: FiledCase = {
  caseId: "case-1",
  requests: [
    {
      id: "RQ-001",
      category: "Work order",
      title: "Copy of the work order for Ring Road",
      authority: "PWD",
      period: "Last 6 months",
      quality: "good",
    },
    {
      id: "RQ-002",
      category: "Measurement Book",
      title: "Copies of the Measurement Book entries for Ring Road",
      authority: "PWD",
      period: "Last 6 months",
      quality: "good",
    },
  ],
};

const FEE_PASSAGE = { id: "P-4", page: 1, paragraph: 4, text: "3. Deposit Rs. 46 for the MB copies." };
const ANALYSIS: ResponseAnalysis = {
  pages: 1,
  ocrUsed: false,
  passages: [FEE_PASSAGE],
  results: [
    {
      requestId: "RQ-001",
      label: "NON_RESPONSIVE",
      explanation: "The reply does not mention the work order.",
      evidence: [],
    },
    { requestId: "RQ-002", label: "FEE_DEMANDED", explanation: "Rs. 46 is asked.", evidence: [FEE_PASSAGE] },
  ],
};

// What the server returns for a reply checked against pasted or uploaded questions: the
// requests it made of them come back with the findings.
const DIRECT_ANALYSIS: ResponseAnalysis = { ...ANALYSIS, requests: FILED.requests, authority: "PWD" };
const QUESTIONS = "1. Copy of the work order for Ring Road\n2. Copies of the Measurement Book entries for Ring Road";

beforeEach(() => {
  vi.mocked(analyseResponse).mockReset();
  vi.mocked(draftAppeal).mockReset();
  vi.mocked(startReplyCase).mockReset().mockResolvedValue("reply-case");
  vi.mocked(canAnalyseWithoutDraft).mockReturnValue(false);
});

// The application the reply answers: required, even straight after drafting here.
function giveQuestions() {
  fireEvent.change(document.getElementById("reply-questions") as HTMLTextAreaElement, { target: { value: QUESTIONS } });
}

function upload() {
  const input = document.getElementById("response-file") as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File(["%PDF-"], "reply.pdf")] } });
  fireEvent.click(screen.getByRole("button", { name: /process response/i }));
}

function next() {
  fireEvent.click(screen.getByRole("button", { name: /continue/i }));
}

test("after drafting here, the reply is still checked against the application supplied with it", async () => {
  vi.mocked(canAnalyseWithoutDraft).mockReturnValue(true);
  vi.mocked(analyseResponse).mockResolvedValue(DIRECT_ANALYSIS);
  vi.mocked(draftAppeal).mockResolvedValue("To, The First Appellate Authority ... [registration number]");
  render(<ResponseAnalysisWizard filedCase={FILED} onFileFollowUp={() => {}} />);

  expect(screen.queryByText(/Sample data/)).toBeNull();
  // Both are asked for: the application box and its upload button are there.
  expect(document.getElementById("original-application-file")).toBeTruthy();
  expect(document.getElementById("reply-questions")).toBeTruthy();
  giveQuestions();
  upload();
  await screen.findByText(/Response processed/);
  // A case of its own, not the drafted one, with the questions given.
  expect(vi.mocked(startReplyCase)).toHaveBeenCalledWith(QUESTIONS);
  expect(vi.mocked(analyseResponse).mock.calls[0][0]).toBe("reply-case");
  expect(vi.mocked(analyseResponse).mock.calls[0][2]).toBe(QUESTIONS);

  next(); // align: the passage each finding cites
  expect(screen.getByText(/Deposit Rs. 46/)).toBeTruthy();
  next(); // classify
  expect(screen.getByText("The reply does not mention the work order.")).toBeTruthy();
  next(); // summary

  fireEvent.click(screen.getByRole("button", { name: /draft first appeal \(1\)/i }));
  await screen.findByText(/First Appellate Authority \.\.\./);
  expect(vi.mocked(draftAppeal).mock.calls[0][0]).toBe("reply-case");
  expect(vi.mocked(draftAppeal).mock.calls[0][1]).toEqual([
    {
      requestId: "RQ-001",
      title: "Copy of the work order for Ring Road",
      label: "NON_RESPONSIVE",
      explanation: "The reply does not mention the work order.",
    },
  ]);
});

test("shows the server's reason when the reply cannot be read", async () => {
  vi.mocked(canAnalyseWithoutDraft).mockReturnValue(true);
  vi.mocked(analyseResponse).mockRejectedValue(new Error("No text was found in this file. It may be a scanned paper reply."));
  render(<ResponseAnalysisWizard filedCase={FILED} onFileFollowUp={() => {}} />);

  giveQuestions();
  upload();

  expect(await screen.findByText(/may be a scanned paper reply/)).toBeTruthy();
  expect((screen.getByRole("button", { name: /retry/i }) as HTMLButtonElement).disabled).toBe(false);
});

test("without a drafted case it says it is showing sample data", () => {
  render(<ResponseAnalysisWizard onFileFollowUp={() => {}} />);

  expect(screen.getByText(/Sample data/)).toBeTruthy();
  expect(screen.queryByText(/simulate/i)).toBeNull();
});

test("each finding shows the quote of the reply it rests on, numbered by its request", async () => {
  vi.mocked(canAnalyseWithoutDraft).mockReturnValue(true);
  vi.mocked(analyseResponse).mockResolvedValue(DIRECT_ANALYSIS);
  render(<ResponseAnalysisWizard filedCase={FILED} onFileFollowUp={() => {}} />);
  giveQuestions();
  upload();
  await screen.findByText(/Response processed/);
  next();
  next(); // findings

  const quote = screen.getByText(/Deposit Rs. 46/);
  expect(quote.tagName).toBe("BLOCKQUOTE");
  // A fee asked for is a next step, not a refusal: grouped under the "Fee demanded" finding.
  const finding = quote.closest("li") as HTMLElement;
  expect(within(finding).getByText("Fee demanded")).toBeTruthy();
  expect(within(finding).getByText("2")).toBeTruthy();
  // The finding with no line behind it is still listed.
  expect(screen.getByText("The reply does not mention the work order.")).toBeTruthy();
});

test("a finished analysis and its appeal are handed over to be kept", async () => {
  vi.mocked(canAnalyseWithoutDraft).mockReturnValue(true);
  vi.mocked(analyseResponse).mockResolvedValue(DIRECT_ANALYSIS);
  vi.mocked(draftAppeal).mockResolvedValue("To, The First Appellate Authority ...");
  const onAnalysed = vi.fn();
  const onAppealDrafted = vi.fn();
  render(
    <ResponseAnalysisWizard filedCase={FILED} onFileFollowUp={() => {}} onAnalysed={onAnalysed} onAppealDrafted={onAppealDrafted} />,
  );
  giveQuestions();
  upload();
  await screen.findByText(/Response processed/);

  expect(onAnalysed).toHaveBeenCalledOnce();
  const [caseId, requests, reply] = onAnalysed.mock.calls[0];
  expect(caseId).toBe("reply-case");
  expect(requests).toEqual(FILED.requests);
  expect(reply).toMatchObject({ fileName: "reply.pdf", results: ANALYSIS.results, passages: ANALYSIS.passages, direct: true });

  next();
  next();
  next();
  fireEvent.click(screen.getByRole("button", { name: /draft first appeal/i }));
  await screen.findByText(/First Appellate Authority \.\.\./);
  expect(onAppealDrafted).toHaveBeenCalledWith("reply-case", "To, The First Appellate Authority ...");

  // Going back and forward keeps the appeal.
  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  next();
  expect(screen.getByText(/First Appellate Authority \.\.\./)).toBeTruthy();
});

test("sample data is never kept", () => {
  const onAnalysed = vi.fn();
  vi.useFakeTimers();
  try {
    render(<ResponseAnalysisWizard onFileFollowUp={() => {}} onAnalysed={onAnalysed} />);
    upload();
    vi.advanceTimersByTime(5000);
    expect(onAnalysed).not.toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
  }
});

test("a kept analysis opens at its findings, for its own requests", () => {
  render(
    <ResponseAnalysisWizard
      filedCase={FILED}
      savedReply={{ ...ANALYSIS, summary: "They want Rs. 46 first.", fileName: "reply.pdf", analysedAt: "2026-11-28T10:00:00Z" }}
      onFileFollowUp={() => {}}
    />,
  );

  expect(screen.getByText("They want Rs. 46 first.")).toBeTruthy();
  expect(screen.getByText("The reply does not mention the work order.")).toBeTruthy();
  next();
  expect(screen.getByText(/1 of 2 requests was not fully answered|1 of 2 requests were not fully/)).toBeTruthy();
});

test("a kept reply to an RTI not drafted here opens again, and its appeal goes to the office that sent it", async () => {
  vi.mocked(canAnalyseWithoutDraft).mockReturnValue(true);
  vi.mocked(draftAppeal).mockResolvedValue("An appeal");
  render(
    <ResponseAnalysisWizard
      filedCase={FILED}
      savedReply={{ ...ANALYSIS, direct: true, authority: "Delhi Jal Board", fileName: "reply.pdf", analysedAt: "2026-11-28T10:00:00Z" }}
      onFileFollowUp={() => {}}
    />,
  );
  next();
  fireEvent.click(screen.getByRole("button", { name: /draft first appeal/i }));
  await screen.findByText("An appeal");

  expect(vi.mocked(draftAppeal).mock.calls[0][0]).toBe("case-1");
  expect(vi.mocked(draftAppeal).mock.calls[0][2]).toEqual({ authority: "Delhi Jal Board", fromReply: false });
});
