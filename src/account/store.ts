import { loadRtis, saveRtis, type TrackedRti } from "../components/tracker/tracking";
import { SessionEnded, type Account, type AccountApi } from "./api";

// My RTIs, wherever it lives: in this browser when signed out, in the account when signed in.
//
// Signed in, every change is kept in this browser first and sent to the account a moment later,
// so a sleeping server or a lost connection never loses work: what has not been sent yet is
// remembered (`changed`, `deleted`) and goes with the next sync, even after the page is reopened.
// Signing out removes the account's list from this browser, for shared computers.

const ACCOUNT_KEY = "rti-copilot:account";
const SYNC_DELAY_MS = 800; // after the last change, so typing sends one request
const RETRY_MS = 30_000;
const SIGN_OUT_WAIT_MS = 8_000;

interface SignedIn {
  token: string;
  account: Account;
  rtis: TrackedRti[];
  changed: string[]; // keys to send
  deleted: string[]; // keys to delete from the account
}

export interface RtiState {
  rtis: TrackedRti[];
  account?: Account;
  // Of the account's list: everything sent, being sent, or waiting for the server.
  saving: "saved" | "saving" | "waiting";
  notice?: string;
}

export interface RtiStore {
  getState(): RtiState;
  subscribe(listener: () => void): () => void;
  start(): () => void;
  update(change: (current: TrackedRti[]) => TrackedRti[]): void;
  signIn(credential: string): Promise<void>;
  // False when changes are still unsent and would be lost; `force` signs out anyway.
  signOut(force?: boolean): Promise<boolean>;
  dismissNotice(): void;
}

export function createRtiStore(api: AccountApi): RtiStore {
  let signedIn = loadSignedIn();
  let state: RtiState = signedIn
    ? { rtis: signedIn.rtis, account: signedIn.account, saving: hasUnsent(signedIn) ? "saving" : "saved" }
    : { rtis: loadRtis(), saving: "saved" };
  const listeners = new Set<() => void>();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let running: Promise<void> | undefined;
  let importing = 0; // RTIs this browser had before signing in, until they are in the account

  function set(next: Partial<RtiState>) {
    state = { ...state, ...next };
    listeners.forEach((listener) => listener());
  }

  function keep(next: SignedIn) {
    signedIn = next;
    saveSignedIn(next);
  }

  function schedule(delay: number) {
    clearTimeout(timer);
    timer = setTimeout(() => void sync(), delay);
  }

  // One sync at a time; a change made meanwhile is sent by the next one.
  function sync(): Promise<void> {
    clearTimeout(timer);
    running ??= syncOnce().finally(() => {
      running = undefined;
    });
    return running;
  }

  async function syncOnce() {
    if (!signedIn) return;
    const { token } = signedIn;
    const sent = signedIn.rtis.filter((rti) => signedIn?.changed.includes(rti.key)).map(withUpdatedAt);
    const sentDeletes = signedIn.deleted;
    set({ saving: "saving" });
    try {
      const { rtis: saved, rejected } = await api.sync(token, sent, sentDeletes);
      if (signedIn?.token !== token) return; // signed out meanwhile
      const now = signedIn;
      // Still to send: what changed again while this was on its way, and what was not accepted.
      const changed = now.changed.filter((key) => {
        const before = sent.find((rti) => rti.key === key);
        const current = now.rtis.find((rti) => rti.key === key);
        return current && (!before || withUpdatedAt(current).updatedAt !== before.updatedAt || rejected.includes(key));
      });
      const deleted = now.deleted.filter((key) => !sentDeletes.includes(key));
      const mine = now.rtis.filter((rti) => changed.includes(rti.key));
      const theirs = saved.filter((rti) => !changed.includes(rti.key) && !deleted.includes(rti.key));
      const rtis = [...mine, ...theirs].sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt));
      keep({ ...now, rtis, changed, deleted });
      const again = changed.some((key) => !rejected.includes(key)) || deleted.length > 0;
      set({ rtis, saving: again ? "saving" : "saved", notice: noticeAfter(rejected.length) });
      if (again) schedule(SYNC_DELAY_MS);
    } catch (error) {
      if (signedIn?.token !== token) return;
      if (error instanceof SessionEnded) expire();
      else {
        set({ saving: "waiting" });
        schedule(RETRY_MS);
      }
    }
  }

  function noticeAfter(rejected: number): string | undefined {
    const imported = importing;
    importing = 0;
    if (rejected > 0) {
      return `${rejected === 1 ? "1 RTI is" : `${rejected} RTIs are`} too large for your account, or it is full. ${
        rejected === 1 ? "It stays" : "They stay"
      } in this browser until you sign out.`;
    }
    if (imported > 0) {
      return `The ${imported === 1 ? "RTI" : `${imported} RTIs`} you had in this browser ${
        imported === 1 ? "was" : "were"
      } added to your account.`;
    }
    return state.notice;
  }

  // The session ended on the server. What had not been sent yet is kept in this browser, and
  // joins the account at the next sign-in.
  function expire() {
    if (!signedIn) return;
    const { rtis, changed } = signedIn;
    saveRtis([...rtis.filter((rti) => changed.includes(rti.key)), ...loadRtis()]);
    forget();
    set({
      rtis: loadRtis(),
      account: undefined,
      saving: "saved",
      notice: "Your sign-in has ended. Sign in again to see the RTIs in your account.",
    });
  }

  function forget() {
    clearTimeout(timer);
    signedIn = undefined;
    importing = 0;
    clearSignedIn();
  }

  return {
    getState: () => state,

    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },

    start() {
      void sync();
      const onStorage = (event: StorageEvent) => {
        // Another tab changed the list, or signed in or out: show the same here.
        if (event.key !== ACCOUNT_KEY && event.key !== "rti-copilot:my-rtis" && event.key !== null) return;
        signedIn = loadSignedIn();
        set(
          signedIn
            ? { rtis: signedIn.rtis, account: signedIn.account }
            : { rtis: loadRtis(), account: undefined, saving: "saved", notice: undefined },
        );
      };
      const onOnline = () => void sync();
      const onHidden = () => {
        if (document.visibilityState === "hidden" && signedIn && hasUnsent(signedIn)) void sync();
      };
      window.addEventListener("storage", onStorage);
      window.addEventListener("online", onOnline);
      document.addEventListener("visibilitychange", onHidden);
      return () => {
        clearTimeout(timer);
        window.removeEventListener("storage", onStorage);
        window.removeEventListener("online", onOnline);
        document.removeEventListener("visibilitychange", onHidden);
      };
    },

    update(change) {
      const before = new Map(state.rtis.map((rti) => [rti.key, rti]));
      const updatedAt = new Date().toISOString();
      const touched = new Set<string>();
      const rtis = change(state.rtis).map((rti) => {
        if (before.get(rti.key) === rti) return rti;
        touched.add(rti.key);
        return { ...rti, updatedAt };
      });
      const keys = new Set(rtis.map((rti) => rti.key));
      const removed = [...before.keys()].filter((key) => !keys.has(key));
      if (touched.size === 0 && removed.length === 0) return;
      if (!signedIn) {
        saveRtis(rtis);
        set({ rtis });
        return;
      }
      keep({
        ...signedIn,
        rtis,
        changed: [...new Set([...signedIn.changed, ...touched])].filter((key) => keys.has(key)),
        deleted: [...new Set([...signedIn.deleted, ...removed])].filter((key) => !keys.has(key)),
      });
      set({ rtis, saving: "saving" });
      schedule(SYNC_DELAY_MS);
    },

    async signIn(credential) {
      const { token, account } = await api.signIn(credential);
      if (signedIn) return;
      const { rtis } = state; // this browser's list
      importing = rtis.length;
      keep({ token, account, rtis, changed: rtis.map((rti) => rti.key), deleted: [] });
      saveRtis([]); // they are the account's now, and leave this browser at sign-out
      set({ rtis, account, saving: "saving", notice: undefined });
      void sync();
    },

    async signOut(force = false) {
      if (!signedIn) return true;
      if (!force && (hasUnsent(signedIn) || running)) {
        const attempt = async () => {
          if (running) await running;
          if (signedIn && hasUnsent(signedIn)) await sync();
        };
        await Promise.race([attempt(), new Promise((resolve) => setTimeout(resolve, SIGN_OUT_WAIT_MS))]);
        if (signedIn && hasUnsent(signedIn)) return false;
      }
      const token = signedIn?.token;
      forget();
      set({ rtis: loadRtis(), account: undefined, saving: "saved", notice: undefined });
      if (token) api.signOut(token).catch(() => {}); // this browser has already forgotten it
      return true;
    },

    dismissNotice: () => set({ notice: undefined }),
  };
}

function hasUnsent({ changed, deleted }: SignedIn): boolean {
  return changed.length > 0 || deleted.length > 0;
}

function withUpdatedAt(rti: TrackedRti): TrackedRti & { updatedAt: string } {
  return { ...rti, updatedAt: rti.updatedAt ?? rti.createdAt };
}

// Browser storage can be missing or refuse (see tracking.ts): then the sign-in lasts until the
// page is closed.
function loadSignedIn(): SignedIn | undefined {
  try {
    const raw = window.localStorage.getItem(ACCOUNT_KEY);
    const parsed = raw ? (JSON.parse(raw) as Partial<SignedIn>) : undefined;
    if (!parsed || typeof parsed.token !== "string" || typeof parsed.account?.email !== "string") return undefined;
    return {
      token: parsed.token,
      account: { email: parsed.account.email, name: parsed.account.name || parsed.account.email },
      rtis: Array.isArray(parsed.rtis) ? parsed.rtis : [],
      changed: Array.isArray(parsed.changed) ? parsed.changed : [],
      deleted: Array.isArray(parsed.deleted) ? parsed.deleted : [],
    };
  } catch {
    return undefined;
  }
}

function saveSignedIn(signedIn: SignedIn): void {
  try {
    window.localStorage.setItem(ACCOUNT_KEY, JSON.stringify(signedIn));
  } catch {
    // Not kept: works until the page is closed.
  }
}

function clearSignedIn(): void {
  try {
    window.localStorage.removeItem(ACCOUNT_KEY);
  } catch {
    // Nothing was kept.
  }
}
