import { useCallback, useState } from "react";
import { accountsAvailable } from "./account/api";
import { useRtis } from "./account/useRtis";
import AccountMenu from "./components/account/AccountMenu";
import { GoogleButton } from "./components/account/GoogleButton";
import SignInDialog from "./components/account/SignInDialog";
import HomePage from "./components/home/HomePage";
import { SiteFooter, SiteHeader, type View } from "./components/layout/Layout";
import MyRtis from "./components/tracker/MyRtis";
import { storableReply, titleFrom, upsertRti, type SavedReply, type TrackedRti } from "./components/tracker/tracking";
import RtiDraftingWizard from "./components/rti-drafting-wizard";
import ResponseAnalysisWizard from "./components/response-analysis-wizard";
import ReviewPage from "./components/pio-review/ReviewPage";
import type { FiledCase, FollowUpContext, InformationRequest } from "./types";

function App() {
  const [view, setView] = useState<View>("home");
  const [followUp, setFollowUp] = useState<FollowUpContext | undefined>();
  // A problem tile's opening sentence, for a fresh application.
  const [starter, setStarter] = useState<string | undefined>();
  const [draftingKey, setDraftingKey] = useState(0);
  // The application drafted last, so its reply can be analysed against its own requests.
  const [filedCase, setFiledCase] = useState<FiledCase | undefined>();
  const [analysisKey, setAnalysisKey] = useState(0);
  // A reply analysed earlier, opened again from My RTIs.
  const [savedReply, setSavedReply] = useState<SavedReply | undefined>();
  const [reviewKey, setReviewKey] = useState(0);
  // "My RTIs": every application drafted in this browser, or in the account when signed in.
  const [{ rtis, account, saving, notice }, store] = useRtis();
  const changeRtis = store.update;
  const [signInOpen, setSignInOpen] = useState(false);
  const closeSignIn = useCallback(() => setSignInOpen(false), []);
  const canSignIn = accountsAvailable() && !account;

  function restartDrafting(nextFollowUp?: FollowUpContext, nextStarter?: string) {
    setFollowUp(nextFollowUp);
    setStarter(nextStarter);
    setDraftingKey((k) => k + 1);
    setView("drafting");
  }

  function handleStart(tileStarter?: string) {
    // A tile starts a new application; the plain button carries on with any draft in progress.
    if (tileStarter) restartDrafting(undefined, tileStarter);
    else openDrafting();
  }

  function openDrafting() {
    // Opening drafting directly never continues a follow-up. (An ordinary draft in progress is
    // kept: the wizard stays mounted while hidden.)
    if (followUp) restartDrafting();
    else setView("drafting");
  }

  // Work that finishes after its owner signed out must not land in the next person's list. (The
  // wizards call these from the render the work started in, so `account` is who started it.)
  const ownerLeft = () => Boolean(account) && store.getState().account?.email !== account?.email;

  function handleDraftReady(drafted: FiledCase) {
    if (ownerLeft()) return;
    setFiledCase(drafted);
    setSavedReply(undefined);
    // A new draft means a new reply to analyse: start that wizard afresh.
    setAnalysisKey((k) => k + 1);
    // Redrafting (say, in Hindi) updates the same entry: same case, or same wizard run offline.
    const key = drafted.caseId ?? `local-${draftingKey}`;
    changeRtis((current) =>
      upsertRti(current, {
        key,
        caseId: drafted.caseId,
        title: titleFrom(drafted.grievance ?? ""),
        createdAt: new Date().toISOString(),
        requests: drafted.requests,
        draftText: drafted.draftText ?? "",
      }),
    );
  }

  function analyseTracked(rti: TrackedRti) {
    // A reply to an RTI not drafted here has no draft of its own to check a reply against.
    setFiledCase(rti.draftText ? { caseId: rti.caseId, requests: rti.requests } : undefined);
    setSavedReply(undefined);
    setAnalysisKey((k) => k + 1);
    setView("analysis");
  }

  function openReply(rti: TrackedRti) {
    setFiledCase({ caseId: rti.caseId, requests: rti.requests });
    setSavedReply(rti.reply);
    setAnalysisKey((k) => k + 1);
    setView("analysis");
    window.scrollTo?.({ top: 0 });
  }

  // A finished analysis is kept with its RTI, or as an entry of its own for a reply to an RTI not
  // drafted here.
  function handleReplyAnalysed(caseId: string, requests: InformationRequest[], analysed: SavedReply) {
    if (ownerLeft()) return;
    const reply = storableReply(analysed);
    changeRtis((current) => {
      const tracked = current.find((rti) => rti.caseId === caseId);
      if (tracked) {
        const points = analysed.direct ? { requests } : {};
        return current.map((rti) => (rti === tracked ? { ...rti, ...points, reply } : rti));
      }
      return upsertRti(current, {
        key: caseId,
        caseId,
        title: analysed.direct
          ? `Reply from ${analysed.authority ?? "an RTI not drafted here"}`.slice(0, 200)
          : (requests[0]?.title.slice(0, 200) ?? "RTI application"),
        createdAt: new Date().toISOString(),
        requests,
        draftText: "",
        reply,
      });
    });
  }

  function handleAppealDrafted(caseId: string, appealText: string) {
    if (ownerLeft()) return;
    changeRtis((current) =>
      current.map((rti) => (rti.caseId === caseId && rti.reply ? { ...rti, reply: { ...rti.reply, appealText } } : rti)),
    );
  }

  async function signOut() {
    const done = await store.signOut();
    if (!done) {
      const leave = window.confirm(
        "Some changes are not saved to your account yet, because the server can't be reached. Sign out and lose them?",
      );
      if (!leave) return;
      await store.signOut(true);
    }
    // The next person at this computer starts with nothing of the last one's on screen.
    setFollowUp(undefined);
    setStarter(undefined);
    setFiledCase(undefined);
    setSavedReply(undefined);
    setDraftingKey((k) => k + 1);
    setAnalysisKey((k) => k + 1);
    setReviewKey((k) => k + 1);
    setView("home");
    window.scrollTo?.({ top: 0 });
  }

  function navigate(target: View) {
    if (target === "drafting") openDrafting();
    else setView(target);
    window.scrollTo?.({ top: 0 });
  }

  return (
    <div className="flex min-h-screen flex-col bg-paper font-sans text-ink">
      <SiteHeader
        view={view}
        rtiCount={rtis.length}
        onNavigate={navigate}
        account={
          account ? (
            <AccountMenu account={account} saving={saving} onOpenRtis={() => navigate("rtis")} onSignOut={signOut} />
          ) : (
            canSignIn && <GoogleButton compact onClick={() => setSignInOpen(true)} />
          )
        }
      />

      {view === "home" && (
        <HomePage onStart={handleStart} onAnalyse={() => setView("analysis")} onReview={() => navigate("review")} />
      )}

      {/* Kept mounted, like the wizards, so a pasted application survives a look elsewhere. */}
      <div hidden={view !== "review"}>
        <ReviewPage key={reviewKey} />
      </div>

      {view === "rtis" && (
        <MyRtis
          rtis={rtis}
          account={account}
          unsaved={saving === "waiting"}
          notice={notice}
          signInButton={canSignIn ? <GoogleButton onClick={() => setSignInOpen(true)} /> : undefined}
          onDismissNotice={store.dismissNotice}
          onUpdate={(rti) => changeRtis((current) => current.map((r) => (r.key === rti.key ? rti : r)))}
          onDelete={(key) => changeRtis((current) => current.filter((r) => r.key !== key))}
          onAnalyse={analyseTracked}
          onOpenReply={openReply}
          onStart={() => handleStart()}
        />
      )}

      {/* Both wizards stay mounted so switching views never loses a draft or an analysis. */}
      <div hidden={view !== "drafting"}>
        <RtiDraftingWizard
          key={draftingKey}
          followUp={followUp}
          starter={starter}
          onDraftReady={handleDraftReady}
          onAnalyseReply={() => setView("analysis")}
        />
      </div>
      <div hidden={view !== "analysis"}>
        <ResponseAnalysisWizard
          key={analysisKey}
          filedCase={filedCase}
          savedReply={savedReply}
          onFileFollowUp={(context) => restartDrafting(context)}
          onAnalysed={handleReplyAnalysed}
          onAppealDrafted={handleAppealDrafted}
        />
      </div>

      {/* The home page ends with its own footer, which says the same and credits its photos. */}
      {view !== "home" && <SiteFooter />}

      {signInOpen && canSignIn && (
        <SignInDialog rtiCount={rtis.length} onCredential={store.signIn} onClose={closeSignIn} />
      )}
    </div>
  );
}

export default App;
