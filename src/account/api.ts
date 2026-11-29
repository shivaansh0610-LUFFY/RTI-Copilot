import { apiFetch } from "../apiFetch";
import type { TrackedRti } from "../components/tracker/tracking";

// Signing in needs the backend and a Google client id (public, not a secret). Without either the
// site has no sign-in button and works as it always did.
export function googleClientId(): string {
  return (import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "").trim();
}

export function accountsAvailable(): boolean {
  return Boolean(import.meta.env.VITE_API_URL && googleClientId());
}

export interface Account {
  name: string;
  email: string;
}

export interface SyncResult {
  rtis: TrackedRti[];
  rejected: string[]; // keys the account could not hold
}

// The server no longer accepts this browser's session (it ended, or lasted its 30 days).
export class SessionEnded extends Error {}

export interface AccountApi {
  signIn(credential: string): Promise<{ token: string; account: Account }>;
  sync(token: string, upserts: TrackedRti[], deletes: string[]): Promise<SyncResult>;
  signOut(token: string): Promise<void>;
}

function post(path: string, body: unknown, token?: string): Promise<Response> {
  return apiFetch(`${import.meta.env.VITE_API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(body),
  });
}

export const accountApi: AccountApi = {
  async signIn(credential) {
    const response = await post("/auth/google", { credential });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(typeof body?.detail === "string" ? body.detail : "Signing in failed. Please try again.");
    }
    return response.json();
  },
  async sync(token, upserts, deletes) {
    const response = await post("/account/rtis/sync", { upserts, deletes }, token);
    if (response.status === 401) throw new SessionEnded();
    if (!response.ok) throw new Error(`POST /account/rtis/sync failed with status ${response.status}`);
    return response.json();
  },
  async signOut(token) {
    await post("/auth/sign-out", {}, token);
  },
};
