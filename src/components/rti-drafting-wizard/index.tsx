import { ArrowRight, CornerDownRight, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import type {
  ApplicantDetails,
  ClarifyQuestion,
  DraftLanguage,
  DraftResult,
  FiledCase,
  FollowUpContext,
  InformationRequest,
  PreflightResult,
} from "../../types";
import { ALL_STEPS, LOCATION_KEY, type StepId } from "./constants";
import { inspectionRequest, suggestsInspection, type InspectionKind } from "./inspection";
import { locationLine, withLocationLine, type IssueLocation } from "./location";
import {
  checkPublicInfo,
  createCase,
  createCustomRequest,
  decomposeGrievance,
  DEFAULT_AUTHORITY,
  generateDraft,
  getClarifyQuestions,
  runPreflight,
  suggestRequestTitle,
} from "./mocks";
import { qualityOf } from "./preflight";
import {
  ApplicantDetailsStep,
  ClarifyStep,
  DescribeStep,
  DraftStep,
  OfficerCheckStep,
  PublicInfoStep,
  RequestsStep,
} from "./steps";
import {
  PageContainer,
  PageHeader,
  StepCard,
  StepCardActions,
  StepCardBody,
  StepProgress,
} from "../layout/Layout";
import { PrimaryButton, SecondaryButton } from "./ui";

// A follow-up starts at the Requests step: the grievance and clarification are
// already known from the original application.
// The RTI Online portal's limit on the application text (backend: PORTAL_CHAR_LIMIT).
const PORTAL_CHAR_LIMIT = 3000;

export default function RtiDraftingWizard({
  followUp,
  starter,
  onDraftReady,
  onAnalyseReply,
}: {
  followUp?: FollowUpContext;
  // The opening words of the description, from a problem tile on the home page.
  starter?: string;
  // Told the case and requests each time a draft is made, for the reply analysis later.
  onDraftReady?: (filed: FiledCase) => void;
  onAnalyseReply?: () => void;
}) {
  const [step, setStep] = useState<StepId>(followUp ? "requests" : "describe");

  const [grievance, setGrievance] = useState(
    followUp
      ? `Follow-up to an earlier RTI application to ${followUp.originalAuthority}. The reply did not fully answer ${followUp.requests.length} of the requests.`
      : (starter ?? ""),
  );
  const [grievanceError, setGrievanceError] = useState("");
  // The photos never leave this browser. The location reaches the backend only as the
  // "Location:" line kept in `grievance`.
  const [photos, setPhotos] = useState<File[]>([]);
  const [issueLocation, setIssueLocation] = useState<IssueLocation | undefined>();

  const [clarifyQuestions, setClarifyQuestions] = useState<ClarifyQuestion[]>([]);
  const [clarificationAnswers, setClarificationAnswers] = useState<Record<string, string>>(
    followUp ? { period: followUp.requests[0]?.period ?? "Last 1 year", knowsAuthority: "yes" } : {},
  );
  const [clarifyError, setClarifyError] = useState("");

  const [requests, setRequests] = useState<InformationRequest[]>(followUp?.requests ?? []);
  const [requestsError, setRequestsError] = useState("");
  const [publicInfoError, setPublicInfoError] = useState("");
  // The officer check of `requests`, and whether their wording changed since.
  const [preflight, setPreflight] = useState<PreflightResult | undefined>();
  const [preflightStale, setPreflightStale] = useState(false);
  const [preflightError, setPreflightError] = useState("");
  const [applicantDetails, setApplicantDetails] = useState<ApplicantDetails>({
    name: "",
    relation: "son",
    relativeName: "",
    address: "",
    phone: "",
    mobile: "",
  });
  const [applicantError, setApplicantError] = useState("");
  const [draft, setDraft] = useState<DraftResult | undefined>();
  const [draftError, setDraftError] = useState("");
  const [language, setLanguage] = useState<DraftLanguage>("en");
  const [caseId, setCaseId] = useState<string | undefined>();

  const [isLoading, setIsLoading] = useState(false);

  const stepNumber = ALL_STEPS.findIndex((s) => s.id === step) + 1;

  // A new step starts at its top; on a phone the Continue button is far down the previous one.
  useEffect(() => {
    window.scrollTo?.({ top: 0 });
  }, [step]);
  const stepLabel = ALL_STEPS.find((s) => s.id === step)?.label ?? "";

  function handleLocationChange(location: IssueLocation | undefined) {
    setIssueLocation(location);
    // A function update, so words typed while the street name loads are not overwritten.
    setGrievance((text) => withLocationLine(text, location && locationLine(location)));
  }

  function handleDescribeContinue() {
    // A location alone is not a description of the problem.
    if (withLocationLine(grievance, undefined).trim().length < 10) {
      setGrievanceError("Please describe your issue in at least 10 characters.");
      return;
    }
    setGrievanceError("");
    setIsLoading(true);
    createCase(grievance)
      .then((newCaseId) =>
        getClarifyQuestions(newCaseId, grievance).then((result) => {
          setCaseId(newCaseId);
          // Anything the grievance already stated is pre-filled, not asked again.
          const mergedAnswers = { ...clarificationAnswers, ...result.answers };
          setClarificationAnswers(mergedAnswers);
          setClarifyQuestions(result.questions);

          if (result.questions.length === 0) {
            // Nothing left to ask — skip straight to generating requests.
            return decomposeGrievance(newCaseId, mergedAnswers).then((decomposed) => {
              setRequests((prev) => [...decomposed, ...prev.filter((r) => r.source !== "generated")]);
              setStep("requests");
            });
          }
          setStep("clarify");
        }),
      )
      .catch(() => {
        setGrievanceError("We couldn't reach the server. Please try again.");
      })
      .finally(() => setIsLoading(false));
  }

  function handleClarifyContinue() {
    if (clarifyQuestions.some((question) => !clarificationAnswers[question.key]?.trim())) {
      setClarifyError("Please answer every question before continuing.");
      return;
    }
    setClarifyError("");
    setIsLoading(true);
    decomposeGrievance(caseId, clarificationAnswers)
      .then((result) => {
        // Re-decomposing replaces only system-generated requests; the citizen's
        // own and follow-up requests are kept.
        setRequests((prev) => [...result, ...prev.filter((r) => r.source !== "generated")]);
        setStep("requests");
      })
      .catch(() => {
        setClarifyError("We couldn't reach the server. Please try again.");
      })
      .finally(() => setIsLoading(false));
  }

  function handleAddRequest(title: string, category: string) {
    return createCustomRequest(
      title,
      category,
      requests[0]?.authority ?? followUp?.originalAuthority,
      clarificationAnswers.period ?? "Last 1 year",
    ).then((request) => {
      setRequests((prev) => [...prev, request]);
      setRequestsError("");
    });
  }

  function handleRemoveRequest(id: string) {
    setRequests((prev) => prev.filter((r) => r.id !== id));
  }

  function handleRestoreRequest(request: InformationRequest) {
    setRequests((prev) => (prev.some((r) => r.id === request.id) ? prev : [...prev, request]));
  }

  // A clearer wording for a request the citizen typed. Any failure just means none.
  function suggestTitle(title: string): Promise<string | undefined> {
    return ensureCase()
      .then((id) => suggestRequestTitle(id, title, clarificationAnswers[LOCATION_KEY] ?? ""))
      .catch(() => undefined);
  }

  function handleAddInspection(kind: InspectionKind) {
    setRequests((prev) => {
      const added = inspectionRequest(
        kind,
        prev[0]?.authority ?? followUp?.originalAuthority ?? DEFAULT_AUTHORITY,
        clarificationAnswers.period ?? "Last 1 year",
      );
      return prev.some((r) => r.id === added.id) ? prev : [...prev, added];
    });
    setRequestsError("");
  }

  // A follow-up starts without a case on the server; it gets one here, so its officer check
  // and draft use the backend too. Without a backend this stays undefined.
  function ensureCase(): Promise<string | undefined> {
    if (caseId) return Promise.resolve(caseId);
    return createCase(grievance).then((newCaseId) => {
      setCaseId(newCaseId);
      return newCaseId;
    });
  }

  function checkPublicInfoForRequests(
    toCheck: InformationRequest[],
    checkCaseId: Promise<string | undefined>,
  ) {
    setPublicInfoError("");
    setIsLoading(true);
    return checkCaseId
      .then((id) => checkPublicInfo(toCheck, id))
      .then((checked) => {
        setRequests(checked);
      })
      .catch(() => {
        setPublicInfoError("We couldn't check what's already public. Try again, or continue anyway.");
      })
      .finally(() => setIsLoading(false));
  }

  function checkRequests(toCheck: InformationRequest[], checkCaseId: Promise<string | undefined>) {
    setPreflightError("");
    setIsLoading(true);
    return checkCaseId
      .then((id) => runPreflight(toCheck, id))
      .then((result) => {
        setPreflight(result);
        setPreflightStale(false);
      })
      .catch(() => {
        setPreflight(undefined);
        setPreflightError("We couldn't run the officer check. Try again, or continue to the draft.");
      })
      .finally(() => setIsLoading(false));
  }

  // The PIO review's improved version replaces the draft (and the copy kept in My RTIs).
  function useImprovedDraft(text: string) {
    if (!draft) return;
    const overLimit = text.length > PORTAL_CHAR_LIMIT;
    setDraft({
      ...draft,
      draftText: text,
      charCount: text.length,
      overLimit,
      warning: overLimit ? draft.warning : undefined,
    });
    onDraftReady?.({ caseId, requests, grievance, draftText: text });
  }

  // Every server call ends in .finally, so a failed one can never leave the spinner (and the
  // disabled Back and Continue buttons) on for good.
  function requestDraft(toDraft: InformationRequest[], draftLanguage: DraftLanguage) {
    setDraftError("");
    setIsLoading(true);
    generateDraft(toDraft, caseId, draftLanguage)
      .then((result) => {
        setDraft(result);
        setLanguage(draftLanguage);
        setStep("draft");
        onDraftReady?.({ caseId, requests: toDraft, grievance, draftText: result.draftText });
      })
      .catch(() => {
        setDraftError("We couldn't create the draft. Please try again.");
      })
      .finally(() => setIsLoading(false));
  }

  function handleRequestsContinue() {
    if (requests.length === 0) {
      setRequestsError("Add at least one request to continue.");
      return;
    }
    setRequestsError("");
    // The public-info step opens either way: with the findings, or with a "try again".
    checkPublicInfoForRequests(requests, ensureCase()).then(() => setStep("public-info"));
  }

  function handlePublicInfoContinue() {
    checkRequests(requests, ensureCase()).then(() => setStep("check"));
  }

  function handleCheckContinue() {
    if (requests.some((r) => !r.title.trim())) {
      setDraftError("Every request needs some wording. Write it, or go back and remove it.");
      return;
    }
    setDraftError("");
    setStep("applicant-details");
  }

  function handleApplicantDetailsContinue() {
    if (!applicantDetails.name.trim() || !applicantDetails.relativeName.trim() || !applicantDetails.address.trim()) {
      setApplicantError("Please fill in your name, relative's name and address to continue.");
      return;
    }
    setApplicantError("");
    requestDraft(
      requests.map((r) => ({ ...r, title: r.title.trim() })),
      language,
    );
  }

  function updateRequestTitle(id: string, title: string) {
    setRequests((prev) =>
      prev.map((r) => (r.id === id ? { ...r, title, quality: qualityOf(title) } : r)),
    );
    setPreflightStale(true);
    setDraftError("");
  }

  function goBack() {
    setDraftError("");
    if (step === "clarify") setStep("describe");
    else if (step === "requests") setStep("clarify");
    else if (step === "public-info") setStep("requests");
    else if (step === "check") setStep("public-info");
    else if (step === "applicant-details") setStep("check");
    else if (step === "draft") setStep("applicant-details");
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow={`Step ${stepNumber} of ${ALL_STEPS.length} · ${stepLabel}`}
        title={followUp ? "Draft your follow-up RTI" : "Draft your RTI application"}
        accent="RTI"
        intro="Turn your complaint into an application that asks for the exact records PWD must keep."
      />

      <StepProgress steps={ALL_STEPS} currentId={step} />

      {followUp && (
        <div className="flex max-w-3xl items-start gap-2.5 rounded-lg border border-[#f2b8b0] bg-[#fff7f5] p-4">
          <CornerDownRight size={16} className="mt-0.5 shrink-0 text-stamp" />
          <p className="text-[14px] text-ink-2">
            Follow-up RTI to {followUp.originalAuthority}. {followUp.requests.length} unanswered
            request{followUp.requests.length === 1 ? " was" : "s were"} carried over from the
            response analysis.
          </p>
        </div>
      )}

      <StepCard wide={step === "describe" || step === "public-info" || step === "check" || step === "draft"}>
        <StepCardBody>
          {step === "describe" && (
            <DescribeStep
              grievance={grievance}
              onChange={setGrievance}
              error={grievanceError}
              photos={photos}
              onPhotosChange={setPhotos}
              location={issueLocation}
              onLocationChange={handleLocationChange}
            />
          )}

          {step === "clarify" && (
            <ClarifyStep
              questions={clarifyQuestions}
              answers={clarificationAnswers}
              onSelect={(key, value) =>
                setClarificationAnswers((prev) => ({ ...prev, [key]: value }))
              }
              error={clarifyError}
            />
          )}

          {step === "requests" && (
            <RequestsStep
              requests={requests}
              isFollowUp={Boolean(followUp)}
              suggestInspection={suggestsInspection(grievance)}
              onAdd={handleAddRequest}
              onSuggest={suggestTitle}
              onAddInspection={handleAddInspection}
              onRemove={handleRemoveRequest}
              error={requestsError}
            />
          )}

          {step === "public-info" && (
            <PublicInfoStep
              requests={requests}
              isChecking={isLoading}
              error={publicInfoError}
              onRecheck={() => checkPublicInfoForRequests(requests, ensureCase())}
              onRemove={handleRemoveRequest}
              onRestore={handleRestoreRequest}
            />
          )}

          {step === "check" && (
            <OfficerCheckStep
              requests={requests}
              result={preflight}
              isStale={preflightStale}
              isChecking={isLoading}
              error={preflightError}
              onTitleChange={updateRequestTitle}
              onRecheck={() => checkRequests(requests, ensureCase())}
            />
          )}

          {step === "applicant-details" && (
            <ApplicantDetailsStep
              details={applicantDetails}
              onChange={setApplicantDetails}
              error={applicantError}
            />
          )}

          {step === "draft" && draft && (
            <DraftStep
              draft={draft}
              requests={requests}
              photos={photos}
              applicant={applicantDetails}
              language={language}
              onLanguageChange={(next) => requestDraft(requests, next)}
              isUpdating={isLoading}
              onUseText={useImprovedDraft}
            />
          )}

          {draftError && <p className="mt-3 text-[13.5px] font-medium text-stamp">{draftError}</p>}
        </StepCardBody>

        <StepCardActions>
          <SecondaryButton onClick={goBack} disabled={step === "describe" || isLoading}>
            Back
          </SecondaryButton>

          {step === "describe" && (
            <PrimaryButton onClick={handleDescribeContinue} disabled={isLoading}>
              {isLoading && <Loader2 size={14} className="animate-spin" />}
              Continue
            </PrimaryButton>
          )}
          {step === "clarify" && (
            <PrimaryButton onClick={handleClarifyContinue} disabled={isLoading}>
              {isLoading && <Loader2 size={14} className="animate-spin" />}
              Continue
            </PrimaryButton>
          )}
          {step === "requests" && (
            <PrimaryButton onClick={handleRequestsContinue} disabled={isLoading}>
              {isLoading && <Loader2 size={14} className="animate-spin" />}
              Continue
            </PrimaryButton>
          )}
          {step === "public-info" && (
            <PrimaryButton onClick={handlePublicInfoContinue} disabled={isLoading}>
              {isLoading && <Loader2 size={14} className="animate-spin" />}
              Continue
            </PrimaryButton>
          )}
          {step === "check" && (
            <PrimaryButton onClick={handleCheckContinue} disabled={isLoading}>
              {isLoading && <Loader2 size={14} className="animate-spin" />}
              Continue
            </PrimaryButton>
          )}
          {step === "applicant-details" && (
            <PrimaryButton onClick={handleApplicantDetailsContinue} disabled={isLoading}>
              {isLoading && <Loader2 size={14} className="animate-spin" />}
              Continue
            </PrimaryButton>
          )}
          {step === "draft" &&
            (onAnalyseReply ? (
              <PrimaryButton onClick={onAnalyseReply} disabled={isLoading}>
                Got the reply? Analyse it
                <ArrowRight size={14} />
              </PrimaryButton>
            ) : (
              <PrimaryButton disabled>Done</PrimaryButton>
            ))}
        </StepCardActions>
      </StepCard>
    </PageContainer>
  );
}
