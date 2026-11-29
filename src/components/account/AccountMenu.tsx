import { Check, ChevronDown, CloudOff, ListChecks, Loader2, LogOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Account } from "../../account/api";
import type { RtiState } from "../../account/store";

// Who is signed in, whether the list is saved, and signing out.
export default function AccountMenu({
  account,
  saving,
  onOpenRtis,
  onSignOut,
}: {
  account: Account;
  saving: RtiState["saving"];
  onOpenRtis: () => void;
  onSignOut: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      toggle.current?.focus();
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function signOut() {
    setLeaving(true);
    onSignOut().finally(() => setLeaving(false));
  }

  return (
    <div ref={root} className="relative shrink-0">
      <button
        ref={toggle}
        type="button"
        onClick={() => setOpen((shown) => !shown)}
        aria-expanded={open}
        aria-label={`Your account: ${account.name}`}
        className="flex min-h-9 items-center gap-1.5 rounded-full p-0.5 text-[14.5px] font-medium text-ink hover:bg-ink/5 sm:min-h-10 xl:pr-2.5"
      >
        <Avatar name={account.name} className="h-8 w-8 text-sm" />
        <span className="hidden max-w-[9em] truncate xl:inline">{account.name.split(" ")[0]}</span>
        <ChevronDown size={15} className="hidden text-muted xl:block" />
      </button>

      {open && (
        <div className="absolute right-0 top-[calc(100%+8px)] z-10 w-[min(300px,calc(100vw-24px))] rounded-[10px] border border-edge bg-white p-2 shadow-[0_18px_40px_rgba(28,25,23,0.16)]">
          <div className="flex items-center gap-3 border-b border-rule px-2.5 pb-3.5 pt-2.5">
            <Avatar name={account.name} className="h-10 w-10 text-[17px]" />
            <div className="min-w-0">
              <p className="truncate text-[15px] font-semibold text-ink">{account.name}</p>
              <p className="truncate text-[13px] text-muted">{account.email}</p>
            </div>
          </div>
          <SaveStatus saving={saving} />
          <button
            type="button"
            onClick={() => {
              setOpen(false);
              onOpenRtis();
            }}
            className={MENU_ITEM}
          >
            <ListChecks size={17} className="text-ink-3" />
            My RTIs
          </button>
          <button type="button" onClick={signOut} disabled={leaving} className={MENU_ITEM}>
            {leaving ? <Loader2 size={17} className="animate-spin text-ink-3" /> : <LogOut size={17} className="text-ink-3" />}
            {leaving ? "Saving, then signing out…" : "Sign out"}
          </button>
        </div>
      )}
    </div>
  );
}

const MENU_ITEM =
  "flex min-h-11 w-full items-center gap-2.5 rounded-md px-2.5 text-left text-[14.5px] font-medium text-ink-2 hover:bg-ink/5";

function Avatar({ name, className }: { name: string; className: string }) {
  return (
    <span
      aria-hidden="true"
      className={"grid shrink-0 place-items-center rounded-full bg-[#7b4ba8] font-semibold text-white " + className}
    >
      {Array.from(name)[0]?.toUpperCase()}
    </span>
  );
}

function SaveStatus({ saving }: { saving: RtiState["saving"] }) {
  const line = "flex items-center gap-2 px-2.5 py-2.5 text-[13px] ";
  if (saving === "saving") {
    return (
      <p className={line + "text-muted"}>
        <Loader2 size={15} className="animate-spin" />
        Saving to your account…
      </p>
    );
  }
  if (saving === "waiting") {
    return (
      <p className={line + "text-[#8a4b08]"}>
        <CloudOff size={15} className="shrink-0" />
        Can&apos;t reach the server. Kept in this browser; trying again soon.
      </p>
    );
  }
  return (
    <p className={line + "text-leaf"}>
      <Check size={15} strokeWidth={2.6} />
      My RTIs saved to your account
    </p>
  );
}
