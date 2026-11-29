import { apiFetch } from "../../apiFetch";
import type {
  AppealItem,
  ClassificationResult,
  InformationRequest,
  ResponseAnalysis,
  ResponsePassage,
} from "../../types";

// Unset means "run on the built-in mock data without the backend".
const API_URL: string | undefined = import.meta.env.VITE_API_URL;

// The real analysis needs the backend and a case whose requests it has stored.
export function canAnalyseForReal(caseId: string | undefined): caseId is string {
  return Boolean(API_URL && caseId);
}

// The backend's own explanation ({"detail": "..."}), so the citizen sees why, e.g. "a scanned reply".
async function failure(response: Response): Promise<Error> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") return new Error(body.detail);
  } catch {
    // not JSON
  }
  return new Error(`The server answered with status ${response.status}. Please try again.`);
}

// With a backend, a reply can be analysed without drafting here: it gets a case of its own.
export function canAnalyseWithoutDraft(): boolean {
  return Boolean(API_URL);
}

// POST /cases: a case for a reply to an RTI not drafted here. What is known of that RTI (the
// questions, if pasted) is its grievance text, so an appeal drafted later has the real context.
export async function startReplyCase(questions = ""): Promise<string> {
  const asked = questions.trim();
  const grievanceText = asked
    ? `An RTI application not drafted on RTI Copilot. It asked:\n${asked}`.slice(0, 5000)
    : "An RTI application not drafted on RTI Copilot. Its questions are not known; the findings are the points of the PIO's reply.";
  const response = await apiFetch(`${API_URL}/cases`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ grievanceText }),
  });
  if (!response.ok) throw await failure(response);
  const { caseId } = (await response.json()) as { caseId: string };
  return caseId;
}

// POST /cases/:id/response (multipart upload): passages and one finding per stored request.
// For a case with no requests, `questions` (pasted by the citizen) become them; without
// questions the server reads the points from the reply itself and returns them as `requests`.
export async function analyseResponse(caseId: string, file: File, questions?: string): Promise<ResponseAnalysis> {
  const form = new FormData();
  form.append("file", file);
  if (questions?.trim()) form.append("questions", questions.trim());
  const response = await apiFetch(`${API_URL}/cases/${caseId}/response`, { method: "POST", body: form });
  if (!response.ok) throw await failure(response);
  return response.json();
}

// POST /extract-text (multipart, not case-scoped): the text of an uploaded file (a PDF or
// .txt) -- the citizen's own original RTI application, filed elsewhere -- one paragraph per
// line, the same shape the "What did you ask?" box already expects pasted text in.
export async function extractText(file: File): Promise<string> {
  const form = new FormData();
  form.append("file", file);
  const response = await apiFetch(`${API_URL}/extract-text`, { method: "POST", body: form });
  if (!response.ok) throw await failure(response);
  const { text } = (await response.json()) as { text: string };
  return text;
}

// POST /cases/:id/appeal: a Section 19(1) first appeal for the requests not properly answered.
// For a reply to an RTI not drafted here: who sent it (the appeal goes to that office's
// appellate authority, not PWD's), and whether the items are points read from the reply.
export interface AppealFor {
  authority?: string;
  fromReply?: boolean;
}

export async function draftAppeal(caseId: string, items: AppealItem[], appealFor?: AppealFor): Promise<string> {
  const response = await apiFetch(`${API_URL}/cases/${caseId}/appeal`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items, ...appealFor }),
  });
  if (!response.ok) throw await failure(response);
  const { appealText } = (await response.json()) as { appealText: string };
  return appealText;
}

// Demo mode (no backend, or no drafted case): the calls below return fixed sample data.

const MOCK_PASSAGES: ResponsePassage[] = [
  {
    id: "P-1",
    page: 1,
    paragraph: 1,
    text: "Work Order No. WO/2023/458 dated 12-Jan-2023 was issued for resurfacing of the road at 5th Cross.",
  },
  {
    id: "P-2",
    page: 1,
    paragraph: 3,
    text: "The resurfacing project referenced above has been completed and closed as of March 2023.",
  },
  {
    id: "P-3",
    page: 2,
    paragraph: 1,
    text: "Routine maintenance inspections for all ward roads are scheduled quarterly as per the standard operating procedure.",
  },
  {
    id: "P-4",
    page: 2,
    paragraph: 2,
    text: "Please refer to Annexure B (contractor agreement) enclosed with this response for further details.",
  },
  {
    id: "P-5",
    page: 3,
    paragraph: 1,
    text: "[scan quality insufficient — passage largely illegible]",
  },
  {
    id: "P-6",
    page: 3,
    paragraph: 2,
    text: "An additional processing fee of Rs. 500 is payable before the requested photocopies can be issued.",
  },
];

// Replace with: POST /cases/:id/response (multipart upload)
export async function ingestResponse(
  _file: File,
): Promise<{ pages: number; passages: ResponsePassage[]; ocrUsed: boolean }> {
  return new Promise((resolve) => {
    setTimeout(() => {
      resolve({ pages: 3, passages: MOCK_PASSAGES, ocrUsed: true });
    }, 1500);
  });
}

// Replace with: POST /cases/:id/align
export async function alignRequests(
  requests: InformationRequest[],
  passages: ResponsePassage[],
): Promise<Record<string, ResponsePassage[]>> {
  const byId = (id: string) => passages.find((p) => p.id === id);
  const alignment: Record<string, ResponsePassage[]> = {};
  const mapping: Record<string, string[]> = {
    "RQ-001": ["P-1"],
    "RQ-002": ["P-2"],
    "RQ-003": [],
    "RQ-004": ["P-4"],
    "RQ-005": ["P-6"],
    "RQ-006": ["P-5"],
  };
  for (const request of requests) {
    const passageIds = mapping[request.id] ?? [];
    alignment[request.id] = passageIds
      .map(byId)
      .filter((p): p is ResponsePassage => Boolean(p));
  }
  return alignment;
}

// Replace with: POST /cases/:id/classify
export async function classifyResponse(
  request: InformationRequest,
  matched: ResponsePassage[],
): Promise<ClassificationResult> {
  switch (request.id) {
    case "RQ-001":
      return {
        requestId: request.id,
        label: "RESPONSIVE",
        explanation: "The response directly provides the work order copy that was requested.",
        evidence: matched,
      };
    case "RQ-002":
      return {
        requestId: request.id,
        label: "PARTIALLY_RESPONSIVE",
        explanation:
          "The response confirms the project was completed but does not include the expenditure breakdown that was requested.",
        evidence: matched,
      };
    case "RQ-004":
      return {
        requestId: request.id,
        label: "ATTACHMENT_REFERENCED",
        explanation:
          "The response refers to an enclosed attachment (Annexure B) rather than answering inline.",
        evidence: matched,
      };
    case "RQ-005":
      return {
        requestId: request.id,
        label: "FEE_DEMANDED",
        explanation:
          "The authority has asked for an additional fee before releasing the requested copies.",
        evidence: matched,
      };
    case "RQ-006":
      return {
        requestId: request.id,
        label: "INSUFFICIENT_EVIDENCE",
        explanation: "The matched passage is too degraded to determine whether it addresses this request.",
        evidence: matched,
        abstentionReason: "OCR quality on this passage is too poor to confirm relevance.",
      };
    default:
      return {
        requestId: request.id,
        label: "NO_RECORD_STATED",
        explanation:
          "No passage in the response addresses this request; the authority appears not to have stated a record for it.",
        evidence: matched,
      };
  }
}
