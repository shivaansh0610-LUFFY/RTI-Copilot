import type { AppliedFix, DraftReview, FixChange } from "../../types";
import { apiFetch } from "../../apiFetch";

const API_URL: string | undefined = import.meta.env.VITE_API_URL;

export const REVIEW_LIMIT = 12000; // backend/app/schemas/review.py

export class ReviewUnavailable extends Error {}

// POST /review-draft. The checks run on the server, so the browser-only demo (no VITE_API_URL)
// cannot run them.
export async function reviewDraft(draftText: string): Promise<DraftReview> {
  if (!API_URL) throw new ReviewUnavailable("The PIO review needs the RTI Copilot server.");
  const response = await apiFetch(`${API_URL}/review-draft`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ draftText }),
  });
  if (!response.ok) throw new Error(`POST /review-draft failed with status ${response.status}`);
  return response.json();
}

// A fix the server would not make, with its reason for the citizen ("Pick the period...").
export class FixRefused extends Error {}

// POST /review-draft/fix: one failed check fixed. `detail` is the period's key or the place;
// `avoid` holds earlier AI wordings (see wording) the citizen asked to replace.
export async function applyFix(
  draftText: string,
  checkId: string,
  options: { detail?: string; avoid?: string[] } = {},
): Promise<AppliedFix> {
  if (!API_URL) throw new ReviewUnavailable("The PIO review needs the RTI Copilot server.");
  const response = await apiFetch(`${API_URL}/review-draft/fix`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ draftText, checkId, detail: options.detail, avoid: options.avoid ?? [] }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new FixRefused(typeof body?.detail === "string" ? body.detail : "We couldn't apply this fix. Please try again.");
  }
  return response.json();
}

// What a fix put in, as one text, the same way the server joins it (pio_fix.wording).
export function wording(changes: FixChange[]): string {
  return changes
    .map((change) => change.after)
    .filter(Boolean)
    .join("\n");
}
