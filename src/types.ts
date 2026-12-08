export interface InformationRequest {
  id: string; // e.g. "RQ-001"
  category: string; // e.g. "Work order"
  title: string;
  authority: string;
  period: string;
  quality: "good" | "needs-detail";
  // "inspection": a Section 2(j) request to inspect the work or take samples, worded by the app.
  source?: "generated" | "custom" | "follow-up" | "inspection";
  context?: string; // why this is being asked, e.g. what an earlier reply left out
  publiclyAvailable?: boolean;
  publicSource?: PublicSource; // where the information was found, when publiclyAvailable
  basis?: Citation; // the official passage showing this record should exist
}

export interface Citation {
  sourceTitle: string;
  url: string;
  page: number; // page of the PDF file
  quote: string;
}

export interface PublicSource {
  title: string;
  url: string;
}

// A page on a gov.in / nic.in site that may hold the record (POST /web-search). Only a lead:
// nobody has checked the page, so it never marks a request public.
export interface WebLead {
  title: string;
  url: string;
  snippet: string;
}

export interface WebSearchResult {
  leads: WebLead[];
  searchedAt: string;
  fromCache: boolean;
}

export interface ClarifyQuestion {
  key: string;
  question: string;
  options: string[];
  // True when more than one option can be picked (e.g. "what records do you want"); the chosen
  // options are stored in the answer joined with "; ".
  multi?: boolean;
}

export interface ClarifyResult {
  // Extracted straight from the grievance, no need to ask (pre-filled into the answers).
  answers: Record<string, string>;
  // Only what's genuinely still missing. Can be empty if the grievance said everything needed.
  questions: ClarifyQuestion[];
}

export type DraftLanguage = "en" | "hi";

// The officer check (POST /cases/:id/preflight). Mirrors app/schemas/preflight.py.
export type PreflightCode =
  | "QUESTION_NOT_RECORD"
  | "CREATES_NEW_INFO"
  | "TOO_VAGUE"
  | "TOO_BROAD"
  | "PERSONAL_INFO"
  | "NO_PLACE";

export interface PreflightIssue {
  code: PreflightCode;
  officerSays: string; // what a reluctant PIO could reply
  why: string;
  section: string; // e.g. "Section 2(f)"
  fix: string;
}

export interface PreflightItem {
  requestId: string;
  issues: PreflightIssue[];
  suggestedTitle?: string; // a better title from the AI, only when there are issues
}

export interface PreflightResult {
  items: PreflightItem[];
  aiUsed: boolean; // false when only the fixed rules ran
}

// Collected after the officer check so the printed letter's "To the PIO"
// particulars arrive filled in rather than left blank for the citizen to write by hand. Only the
// PDF letter uses this -- the portal's own text box ("Copy draft") has its own such fields.
export interface ApplicantDetails {
  name: string;
  relation: "son" | "daughter" | "wife";
  relativeName: string; // father's/husband's name, matched to `relation`
  address: string;
  phone?: string;
  mobile?: string;
}

export interface DraftResult {
  draftText: string;
  charCount: number;
  overLimit: boolean;
  warning?: string;
  flaggedRequestIds: string[];
}

// Hand-off from the Response Analysis Wizard to the RTI Drafting Wizard when
// the authority did not fully answer the original application.
export interface FollowUpContext {
  originalAuthority: string;
  requests: InformationRequest[];
}

// Hand-off from the RTI Drafting Wizard to the Response Analysis Wizard: the case whose
// requests were just drafted. caseId is undefined when the app runs without a backend.
export interface FiledCase {
  caseId?: string;
  requests: InformationRequest[];
  // Set when the drafting wizard hands it over, for the "My RTIs" list.
  grievance?: string;
  draftText?: string;
}

export interface ResponseAnalysis {
  pages: number;
  ocrUsed: boolean;
  passages: ResponsePassage[];
  results: ClassificationResult[];
  // The reply in simple words, written by the AI in the same call (absent when it gave none).
  summary?: string;
  // Only for a reply to an RTI not drafted here: what the results are for (the pasted
  // questions, or the points read from the reply itself).
  requests?: InformationRequest[];
  // Only for such a reply: the office that sent it, as named on it.
  authority?: string;
  // The reply was longer than the AI reads at once, so only its first part was analysed.
  partial?: boolean;
}

export interface AppealItem {
  requestId: string;
  title: string;
  label: ClassificationLabel;
  explanation: string;
}

export interface ResponsePassage {
  id: string;
  page: number;
  paragraph: number;
  text: string;
}

export type ClassificationLabel =
  | "RESPONSIVE"
  | "PARTIALLY_RESPONSIVE"
  | "NON_RESPONSIVE"
  | "NO_RECORD_STATED"
  | "EXEMPTION_CLAIMED"
  | "TRANSFERRED"
  | "FEE_DEMANDED"
  | "ATTACHMENT_REFERENCED"
  | "INSUFFICIENT_EVIDENCE";

export interface ClassificationResult {
  requestId: string;
  label: ClassificationLabel;
  explanation: string;
  evidence: ResponsePassage[];
  abstentionReason?: string; // required when label === "INSUFFICIENT_EVIDENCE"
}

// PIO review of a whole application (POST /review-draft). Mirrors backend/app/schemas/review.py.
export interface ReviewPointNote {
  point: number;
  officerSays: string;
}

// How a failed check can be fixed with one button: at once, with one detail from the citizen,
// or with wording from the AI that the citizen sees before applying it.
export type FixKind = "instant" | "detail" | "ai";

export interface ReviewCheck {
  id: string;
  label: string;
  passed: boolean;
  why?: string;
  section?: string;
  fix?: string;
  notes: ReviewPointNote[];
  fixKind?: FixKind; // only when it failed and a button can fix it
}

// Something the AI, playing the officer, noticed about one point. Not part of the score.
export interface ReviewAiNote {
  point: number;
  checkId: string;
  officerSays: string;
}

export interface ImprovedDraft {
  text: string;
  score: number;
  fixed: string[];
}

export interface DraftReview {
  score: number;
  outOf: number;
  verdict: "ready" | "fix" | "weak";
  checks: ReviewCheck[]; // fixed rules only: they make the score
  aiNotes?: ReviewAiNote[];
  improved?: ImprovedDraft;
  aiUsed: boolean;
}

// One changed stretch of the letter: lines taken out, lines put in.
export interface FixChange {
  before?: string;
  after?: string;
}

// POST /review-draft/fix: the letter with one check fixed, and its review on the fixed rules.
export interface AppliedFix {
  text: string;
  kind: FixKind;
  summary: string;
  changes: FixChange[];
  review: DraftReview;
}
