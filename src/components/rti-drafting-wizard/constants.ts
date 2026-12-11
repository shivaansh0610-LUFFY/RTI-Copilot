export type StepId =
  | "describe"
  | "clarify"
  | "requests"
  | "public-info"
  | "check"
  | "applicant-details"
  | "draft";

// The "already public?" step, between Requests and the officer check: only marks a request
// public when it can point to a real source to check (app.services.public_info on the backend,
// or the same rule in its offline mock below) -- never a made-up citation, which is why an
// earlier version of this step was dropped. The officer check still runs on every request either
// way (it replaced the "quality review" that only vague requests got).
export const ALL_STEPS: { id: StepId; label: string }[] = [
  { id: "describe", label: "Describe" },
  { id: "clarify", label: "Clarify" },
  { id: "requests", label: "Requests" },
  { id: "public-info", label: "Public info" },
  { id: "check", label: "Officer check" },
  { id: "applicant-details", label: "Your details" },
  { id: "draft", label: "Draft" },
];

// Matches the mock clarify questions' default period options in mocks.ts and
// app/services/drafting/mock.py — keep all three in sync.
export const PERIOD_OPTIONS = [
  "Last 6 months",
  "Last 1 year",
  "Last 2 years",
  "More than 2 years",
];

// Matches RECORD_TYPES_SEPARATOR in app/services/drafting/mock.py: how a multi-select
// question's chosen options are joined into the single string answer.
export const MULTI_SELECT_SEPARATOR = "; ";

// Matches RECORD_TYPES_KEY in app/services/drafting/mock.py.
export const RECORD_TYPES_KEY = "recordTypes";

// Matches LOCATION_KEY in app/services/drafting/mock.py: asked, with no options, when the
// grievance names no road or place. The citizen types it.
export const LOCATION_KEY = "location";
