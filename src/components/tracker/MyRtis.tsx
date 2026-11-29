import { Check, CloudOff, Copy, FileSearch, FileText, Info, Trash2, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import type { Account } from "../../account/api";
import { PageContainer, PageHeader } from "../layout/Layout";
import { deadlineStatus, formatDate, type TrackedRti } from "./tracking";

// The columns of the register on a wide screen: No., application, filed on, registration no.,
// deadline, actions. Narrower than that, each entry is a block instead.
const COLUMNS = "xl:grid-cols-[56px_minmax(0,1.4fr)_160px_minmax(0,1.15fr)_minmax(0,1.3fr)_204px]";

const SMALL_BUTTON =
  "inline-flex min-h-10 items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-3.5 text-sm transition-colors";

// My RTIs as a ruled register, with each deadline as a date stamp.
export default function MyRtis({
  rtis,
  account,
  unsaved = false,
  notice,
  signInButton,
  onDismissNotice,
  onUpdate,
  onDelete,
  onAnalyse,
  onOpenReply,
  onStart,
}: {
  rtis: TrackedRti[];
  // Who is signed in; the list is then kept in their account.
  account?: Account;
  // Signed in, but the latest changes could not be sent to the account yet.
  unsaved?: boolean;
  notice?: string;
  // Present when signed out and signing in is possible.
  signInButton?: ReactNode;
  onDismissNotice?: () => void;
  onUpdate: (rti: TrackedRti) => void;
  onDelete: (key: string) => void;
  onAnalyse: (rti: TrackedRti) => void;
  onOpenReply: (rti: TrackedRti) => void;
  onStart: () => void;
}) {
  return (
    <PageContainer>
      <PageHeader
        eyebrow={
          account ? (
            <span className={"flex items-center gap-2 " + (unsaved ? "text-[#8a4b08]" : "text-leaf")}>
              {unsaved ? <CloudOff size={15} /> : <Check size={15} strokeWidth={2.6} />}
              {unsaved ? "Latest changes not saved yet" : "Saved to your account"}
            </span>
          ) : (
            "Saved in this browser only"
          )
        }
        title="My RTIs"
        accent="RTIs"
        intro={
          account
            ? `Signed in as ${account.email}. Sign in on any phone or laptop and this same list is there, with every date, registration number and reply.`
            : "After you file, add the date and registration number to see when the reply is due and until when you can appeal."
        }
      />

      {notice && (
        <p
          role="status"
          className="flex items-center gap-3 rounded-lg border border-[#9fd5ae] bg-leaf-wash py-2 pl-4 pr-2 text-[14.5px] text-[#14532d]"
        >
          <Info size={18} className="shrink-0" />
          <span className="flex-1 py-1">{notice}</span>
          <button
            type="button"
            onClick={onDismissNotice}
            aria-label="Dismiss"
            className="grid h-9 w-9 shrink-0 place-items-center rounded-full hover:bg-ink/5"
          >
            <X size={16} />
          </button>
        </p>
      )}

      {signInButton && (
        <section
          aria-labelledby="sign-in-invite"
          className="flex flex-col items-start gap-5 rounded-[10px] border border-[#c9d3ee] bg-[#f3f6fd] px-6 py-6 sm:px-8 lg:flex-row lg:items-center lg:justify-between lg:gap-8"
        >
          <div>
            <h2 id="sign-in-invite" className="font-title text-[28px] font-bold uppercase leading-[0.95] text-ink-blue sm:text-[32px]">
              Keep your RTIs on every device
            </h2>
            <p className="mt-2 max-w-[44em] text-[15px] leading-relaxed text-ink-2">
              Sign in with Google and this list is saved to your account: open it on your phone or any laptop.
              Everything else works the same without signing in.
            </p>
            <p className="mt-2 max-w-[44em] text-[13px] leading-relaxed text-muted">
              We keep your name and email, and this list. RTI Copilot never files or sends anything for you.
            </p>
          </div>
          {signInButton}
        </section>
      )}

      {rtis.length === 0 ? (
        <div className="paper-sheet flex flex-col items-start gap-4 px-6 py-8 sm:px-8">
          <p className="font-serif text-[17px] text-ink-2">No applications yet. Each one you draft appears here.</p>
          <button
            type="button"
            onClick={onStart}
            className="inline-flex min-h-11 items-center rounded-md bg-ink-blue px-5 text-[15px] font-semibold text-white hover:bg-ink-blue-deep"
          >
            Start my RTI
          </button>
        </div>
      ) : (
        <div className="border border-[#cdbf9f] bg-card shadow-[0_2px_0_#ece3d1,0_20px_40px_rgba(28,25,23,0.08)]">
          <div aria-hidden="true" className={"hidden border-b-2 border-ink xl:grid " + COLUMNS}>
            {["No.", "Application", "Filed on", "Registration no.", "Deadline", ""].map((heading, index) => (
              <span key={index} className={"paper-label px-3.5 py-3 text-brown " + (index === 1 ? "px-5" : "")}>
                {heading}
              </span>
            ))}
          </div>
          <ol aria-label="Your applications">
            {rtis.map((rti, index) => (
              <RtiRow
                key={rti.key}
                // The oldest is No. 1, so a number stays with its application as new ones arrive.
                n={rtis.length - index}
                rti={rti}
                onUpdate={onUpdate}
                onDelete={() => onDelete(rti.key)}
                onAnalyse={() => onAnalyse(rti)}
                onOpenReply={() => onOpenReply(rti)}
                inAccount={Boolean(account)}
              />
            ))}
          </ol>
        </div>
      )}
      <p className="font-hand text-[19px] text-brown">
        {account
          ? unsaved
            ? "The server can't be reached. Your changes are kept in this browser and sent as soon as it can."
            : "Saved to your account: it shows on every device where you sign in."
          : signInButton
            ? "This list lives only in this browser until you sign in."
            : "This list lives only in this browser."}
      </p>
    </PageContainer>
  );
}

function RtiRow({
  n,
  rti,
  onUpdate,
  onDelete,
  onAnalyse,
  onOpenReply,
  inAccount,
}: {
  n: number;
  rti: TrackedRti;
  onUpdate: (rti: TrackedRti) => void;
  onDelete: () => void;
  onAnalyse: () => void;
  onOpenReply: () => void;
  inAccount: boolean;
}) {
  const [copied, setCopied] = useState(false);
  const status = deadlineStatus(rti.filedOn);
  const points = rti.requests.length;
  const today = new Date().toISOString().slice(0, 10);

  function copyDraft() {
    navigator.clipboard
      ?.writeText(rti.draftText)
      .then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      })
      .catch(() => setCopied(false));
  }

  return (
    <li className={"grid gap-4 border-b border-edge px-5 py-5 last:border-b-0 xl:gap-0 xl:p-0 " + COLUMNS}>
      <span className="hidden border-r-2 border-stamp/35 px-3.5 py-5 font-title text-[28px] font-bold leading-none text-ink-blue xl:block">
        {n}
      </span>
      <div className="min-w-0 xl:px-5 xl:py-5">
        <p className="font-title text-xl font-bold leading-none text-ink-blue xl:hidden">No. {n}</p>
        <h2 className="mt-1.5 font-serif text-[16.5px] font-semibold leading-snug text-ink xl:mt-0">{rti.title}</h2>
        <p className="mt-1 text-[13px] text-muted">
          {rti.draftText ? "Drafted" : "Added"} {formatDate(new Date(rti.createdAt))} · {points}{" "}
          {rti.draftText ? "request" : "point"}
          {points === 1 ? "" : "s"}
        </p>
      </div>

      {/* Side by side in a block; two columns of the register on a wide screen. */}
      <div className="grid max-w-xl grid-cols-[150px_minmax(0,1fr)] gap-3 xl:contents">
        <label className="flex flex-col gap-1 xl:px-3.5 xl:py-5">
          <span className="text-xs font-medium text-ink-3 xl:sr-only">Filed on</span>
          <input
            type="date"
            max={today}
            value={rti.filedOn ?? ""}
            onChange={(e) => onUpdate({ ...rti, filedOn: e.target.value || undefined })}
            className="paper-field min-h-10 w-full px-2 text-sm"
          />
        </label>
        <label className="flex min-w-0 flex-col gap-1 xl:px-3.5 xl:py-5">
          <span className="text-xs font-medium text-ink-3 xl:sr-only">Registration no.</span>
          <input
            type="text"
            maxLength={60}
            value={rti.registrationNo ?? ""}
            placeholder="From the portal's acknowledgement"
            onChange={(e) => onUpdate({ ...rti, registrationNo: e.target.value || undefined })}
            className="paper-field min-h-10 w-full px-2.5 font-mono text-[13px]"
          />
        </label>
      </div>

      <div className="xl:px-3.5 xl:py-5">
        {rti.reply ? (
          <ReplyNote analysedAt={rti.reply.analysedAt} hasAppeal={Boolean(rti.reply.appealText)} />
        ) : (
          <>
            <DeadlineStamp status={status} />
            <DeadlineNote status={status} />
          </>
        )}
      </div>

      <div className="flex flex-wrap gap-2 xl:flex-col xl:items-stretch xl:px-4 xl:py-5">
        {rti.reply ? (
          <button type="button" onClick={onOpenReply} className={SMALL_BUTTON + " bg-ink-blue font-semibold text-white hover:bg-ink-blue-deep"}>
            <FileText size={15} />
            Open the findings
          </button>
        ) : (
          <button type="button" onClick={onAnalyse} className={SMALL_BUTTON + " bg-ink-blue font-semibold text-white hover:bg-ink-blue-deep"}>
            <FileSearch size={15} />
            Analyse the reply
          </button>
        )}
        <div className="flex gap-2">
          {rti.draftText && (
            <button
              type="button"
              onClick={copyDraft}
              className={SMALL_BUTTON + " flex-1 border border-ink font-medium text-ink hover:bg-ink/5"}
            >
              {copied ? <Check size={15} /> : <Copy size={15} />}
              {copied ? "Copied" : "Copy draft"}
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              if (window.confirm(`Delete this ${inAccount ? "from your account, on every device" : "application from this browser"}?`)) onDelete();
            }}
            aria-label={`Delete "${rti.title}"`}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md text-faint hover:bg-ink/5 hover:text-stamp"
          >
            <Trash2 size={16} />
          </button>
        </div>
        {rti.reply && rti.draftText && (
          <button
            type="button"
            onClick={onAnalyse}
            className="min-h-9 text-[13px] font-medium text-ink-blue underline underline-offset-2 hover:text-ink-blue-deep"
          >
            Analyse another reply
          </button>
        )}
      </div>
    </li>
  );
}

const shortDate = (date: Date) => date.toLocaleDateString("en-IN", { day: "numeric", month: "short" });

// The deadline as a date stamp. It repeats the sentence under it, so screen readers skip it.
function DeadlineStamp({ status }: { status: ReturnType<typeof deadlineStatus> }) {
  const [text, colour] =
    status.kind === "not-filed"
      ? ["Not filed", "text-muted"]
      : status.kind === "waiting"
        ? [`Reply due ${shortDate(status.replyDue)}`, "text-ink-blue"]
        : status.kind === "appeal-window"
          ? ["Reply overdue", "text-stamp"]
          : ["Appeal window closed", "text-brown"];
  return (
    <span aria-hidden="true" className={"date-stamp " + colour}>
      {text}
    </span>
  );
}

// A reply has come and been analysed: the reply deadline no longer matters, the appeal one does.
function ReplyNote({ analysedAt, hasAppeal }: { analysedAt: string; hasAppeal: boolean }) {
  return (
    <>
      <span aria-hidden="true" className="date-stamp text-leaf">
        {hasAppeal ? "Appeal drafted" : "Reply analysed"}
      </span>
      <p className="mt-2.5 text-[13.5px] leading-relaxed text-ink-2">
        {hasAppeal ? "Reply analysed and first appeal drafted." : `Reply analysed on ${formatDate(new Date(analysedAt))}.`}{" "}
        A first appeal can be filed within 30 days of getting the reply.
      </p>
    </>
  );
}

function DeadlineNote({ status }: { status: ReturnType<typeof deadlineStatus> }) {
  const base = "mt-2.5 text-[13.5px] leading-relaxed text-ink-2";
  if (status.kind === "not-filed") {
    return <p className={base}>Not filed yet. Add the date once you file it.</p>;
  }
  if (status.kind === "waiting") {
    return (
      <p className={base}>
        Reply due by {formatDate(status.replyDue)}
        {status.daysLeft === 0 ? " (today)" : ` (${status.daysLeft} day${status.daysLeft === 1 ? "" : "s"} left)`}.
      </p>
    );
  }
  if (status.kind === "appeal-window") {
    return (
      <p className={base}>
        The reply was due by {formatDate(status.replyDue)}. No reply yet? You can file a first appeal
        until {formatDate(status.appealUntil)} ({status.daysLeft} day{status.daysLeft === 1 ? "" : "s"}{" "}
        left).
      </p>
    );
  }
  return (
    <p className={base}>
      The usual first-appeal window closed on {formatDate(status.appealUntil)}. An appeal can still
      be filed late with reasons for the delay.
    </p>
  );
}
