import { Loader2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { googleClientId } from "../../account/api";
import { showGoogleButton } from "../../account/google";

// What signing in does, then Google's own button. Opening this is what loads Google's script.
export default function SignInDialog({
  rtiCount,
  onCredential,
  onClose,
}: {
  // How many RTIs this browser has, which signing in moves to the account.
  rtiCount: number;
  onCredential: (credential: string) => Promise<void>;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const buttonSlot = useRef<HTMLDivElement>(null);
  const [stage, setStage] = useState<"loading" | "ready" | "signing-in" | "no-google">("loading");
  const [error, setError] = useState("");

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    // showModal keeps the keyboard inside and closes on Escape; without it, it is just shown.
    if (element.showModal) element.showModal();
    else element.setAttribute("open", "");
    return () => element.close?.();
  }, []);

  const signIn = useCallback(
    (credential: string) => {
      setError("");
      setStage("signing-in");
      onCredential(credential)
        .then(onClose)
        .catch((failure: unknown) => {
          setStage("ready");
          setError(
            failure instanceof Error && failure.name === "Error"
              ? failure.message
              : "We couldn't reach the server. Please try again.",
          );
        });
    },
    [onCredential, onClose],
  );

  // Google keeps the callback it is first given, so it goes through a ref to the latest one.
  const latestSignIn = useRef(signIn);
  useEffect(() => {
    latestSignIn.current = signIn;
  }, [signIn]);

  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let open = true;
    if (!buttonSlot.current) return;
    showGoogleButton(buttonSlot.current, googleClientId(), (credential) => {
      if (open) latestSignIn.current(credential);
    })
      .then(() => open && setStage("ready"))
      .catch(() => open && setStage("no-google"));
    return () => {
      open = false;
    };
  }, [attempt]);

  function retry() {
    setStage("loading");
    setAttempt((n) => n + 1);
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="sign-in-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === dialog.current) onClose(); // the backdrop
      }}
      className="m-auto w-[calc(100%-32px)] max-w-[460px] rounded-xl border border-edge bg-card p-0 text-ink shadow-[0_30px_80px_rgba(28,25,23,0.35)] backdrop:bg-ink/45"
    >
      <div className="relative px-6 pb-7 pt-7 sm:px-8">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-3 top-3 grid h-10 w-10 place-items-center rounded-full text-muted hover:bg-ink/5"
        >
          <X size={18} />
        </button>
        <p className="font-mono text-xs font-semibold uppercase tracking-[0.12em] text-brown">Optional</p>
        <h2 id="sign-in-title" className="mt-2 pr-8 font-title text-[34px] font-bold uppercase leading-[0.95] text-ink">
          Keep your <span className="text-ink-blue">RTI work</span>
        </h2>
        <p className="mt-3 text-[15px] leading-relaxed text-ink-2">
          Sign in and your drafts, filing dates, registration numbers, reply findings and appeals stay in your
          account, on any phone or laptop.
        </p>
        {rtiCount > 0 && (
          <p className="mt-3 rounded-md border border-[#9fd5ae] bg-leaf-wash px-3.5 py-2.5 text-[14px] text-leaf">
            The {rtiCount === 1 ? "RTI" : `${rtiCount} RTIs`} in this browser will be added to your account.
          </p>
        )}

        <div className="mt-6 flex min-h-[44px] flex-col items-center justify-center gap-3">
          {/* Invisible rather than not displayed while it loads, so Google can measure its button. */}
          <div ref={buttonSlot} className={"[color-scheme:light] " + (stage === "ready" ? "" : "invisible absolute")} />
          {stage === "loading" && <Busy text="Opening Google's sign-in…" />}
          {stage === "signing-in" && <Busy text="Signing you in. If the server was asleep, this takes about a minute…" />}
          {stage === "no-google" && (
            <div className="flex flex-col items-center gap-3 text-center">
              <p className="text-[14px] text-stamp">
                Google&apos;s sign-in could not be loaded. Check your connection, or an ad blocker, and try again.
              </p>
              <button
                type="button"
                onClick={retry}
                className="inline-flex min-h-11 items-center rounded-md border border-ink px-5 text-[15px] font-medium hover:bg-ink/5"
              >
                Try again
              </button>
            </div>
          )}
        </div>
        {error && (
          <p role="alert" className="mt-3 text-center text-[14px] font-medium text-stamp">
            {error}
          </p>
        )}

        <p className="mt-6 border-t border-rule pt-4 text-[13px] leading-relaxed text-muted">
          We keep your name and email from Google, and your RTI work: nothing else from your Google account, and never
          your password. RTI Copilot never files or sends anything for you. Everything also works without signing in.{" "}
          <a href="/privacy.html" target="_blank" rel="noreferrer" className="underline underline-offset-2">
            Privacy
          </a>
        </p>
      </div>
    </dialog>
  );
}

function Busy({ text }: { text: string }) {
  return (
    <p role="status" className="flex items-center gap-2.5 text-center text-[14px] text-ink-3">
      <Loader2 size={16} className="shrink-0 animate-spin" />
      {text}
    </p>
  );
}
