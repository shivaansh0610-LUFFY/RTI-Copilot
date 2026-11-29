import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { loadRtis, saveRtis, type TrackedRti } from "../components/tracker/tracking";
import { SessionEnded, type AccountApi, type SyncResult } from "./api";
import { createRtiStore } from "./store";

const ACCOUNT = { name: "Asha Verma", email: "asha@example.com" };

const entry = (key: string, fields: Partial<TrackedRti> = {}): TrackedRti => ({
  key,
  title: `RTI ${key}`,
  createdAt: "2026-11-20T10:00:00.000Z",
  requests: [],
  draftText: "To the PIO",
  ...fields,
});

// The server, as one account's list that keeps the later change (backend/app/account_store.py).
function fakeServer() {
  const list = new Map<string, TrackedRti>();
  const state = { down: false, ended: false, reject: [] as string[] };
  const api = {
    signIn: vi.fn<AccountApi["signIn"]>(async () => ({ token: "token-1", account: ACCOUNT })),
    signOut: vi.fn<AccountApi["signOut"]>(async () => {}),
    sync: vi.fn<AccountApi["sync"]>(async (_token, upserts, deletes): Promise<SyncResult> => {
      if (state.ended) throw new SessionEnded();
      if (state.down) throw new TypeError("Failed to fetch");
      deletes.forEach((key) => list.delete(key));
      for (const rti of upserts) {
        const existing = list.get(rti.key);
        if (state.reject.includes(rti.key)) continue;
        if (!existing || existing.updatedAt! <= rti.updatedAt!) list.set(rti.key, rti);
      }
      return { rtis: [...list.values()], rejected: upserts.map((r) => r.key).filter((k) => state.reject.includes(k)) };
    }),
  };
  return { api, list, state };
}

const keys = (rtis: TrackedRti[]) => rtis.map((rti) => rti.key).sort();

beforeEach(() => {
  vi.useFakeTimers({ now: new Date("2026-11-29T10:00:00Z") });
  window.localStorage.clear();
});

afterEach(() => {
  vi.useRealTimers();
});

const settle = (ms = 1000) => vi.advanceTimersByTimeAsync(ms);

test("signed out, everything stays in this browser and nothing is sent", async () => {
  const server = fakeServer();
  const store = createRtiStore(server.api);
  store.start();
  store.update(() => [entry("a")]);
  await settle();

  expect(keys(loadRtis())).toEqual(["a"]);
  expect(server.api.sync).not.toHaveBeenCalled();
});

test("signing in moves this browser's RTIs to the account, says so, and shows what was there already", async () => {
  const server = fakeServer();
  server.list.set("phone", entry("phone", { updatedAt: "2026-11-01T00:00:00Z", createdAt: "2026-11-25T00:00:00Z" }));
  saveRtis([entry("a"), entry("b")]); // from before accounts: no updatedAt
  const store = createRtiStore(server.api);

  await store.signIn("credential");
  await settle();

  expect(store.getState().account).toEqual(ACCOUNT);
  expect(store.getState().rtis.map((rti) => rti.key)).toEqual(["phone", "a", "b"]); // newest first
  expect(store.getState().notice).toBe("The 2 RTIs you had in this browser were added to your account.");
  expect(store.getState().saving).toBe("saved");
  expect([...server.list.keys()].sort()).toEqual(["a", "b", "phone"]);
  expect(loadRtis()).toEqual([]);
});

test("a change is sent a moment after the last keystroke, once", async () => {
  const server = fakeServer();
  const store = createRtiStore(server.api);
  store.update(() => [entry("a")]);
  await store.signIn("credential");
  await settle();
  server.api.sync.mockClear();

  for (const registrationNo of ["R", "R1", "R12"]) {
    store.update((rtis) => rtis.map((rti) => ({ ...rti, registrationNo })));
    await settle(200);
  }
  await settle();

  expect(server.api.sync).toHaveBeenCalledTimes(1);
  expect(server.list.get("a")?.registrationNo).toBe("R12");
});

test("on another device the account's list is there, and deleting it there removes it here", async () => {
  const server = fakeServer();
  saveRtis([entry("a"), entry("b")]);
  const laptop = createRtiStore(server.api);
  await laptop.signIn("credential");
  await settle();
  const laptopStorage = window.localStorage.getItem("rti-copilot:account")!;

  window.localStorage.clear();
  const phone = createRtiStore(server.api);
  await phone.signIn("credential");
  await settle();
  expect(keys(phone.getState().rtis)).toEqual(["a", "b"]);
  phone.update((rtis) => rtis.filter((rti) => rti.key !== "a"));
  await settle();

  window.localStorage.setItem("rti-copilot:account", laptopStorage);
  const reopened = createRtiStore(server.api);
  expect(keys(reopened.getState().rtis)).toEqual(["a", "b"]); // shown at once, then refreshed
  reopened.start();
  await settle();
  expect(keys(reopened.getState().rtis)).toEqual(["b"]);
});

test("with the server down, changes are kept, survive a reload, and are sent when it is back", async () => {
  const server = fakeServer();
  const store = createRtiStore(server.api);
  await store.signIn("credential");
  await settle();
  server.state.down = true;
  store.update(() => [entry("a")]);
  await settle();
  expect(store.getState().saving).toBe("waiting");

  const stop = createRtiStore(server.api);
  expect(keys(stop.getState().rtis)).toEqual(["a"]);
  stop.start();
  await settle();
  expect(stop.getState().saving).toBe("waiting");
  server.state.down = false;
  await settle(31_000);
  expect(stop.getState().saving).toBe("saved");
  expect([...server.list.keys()]).toEqual(["a"]);
});

test("a change made while a sync is on its way is not lost", async () => {
  const server = fakeServer();
  const store = createRtiStore(server.api);
  await store.signIn("credential");
  await settle();
  const real = server.api.sync.getMockImplementation()!;
  server.api.sync.mockImplementationOnce(async (...args) => {
    const result = await real(...args);
    await new Promise((resolve) => setTimeout(resolve, 5000)); // a slow answer
    return result;
  });
  store.update(() => [entry("a", { registrationNo: "first" })]);
  await settle(1000);
  store.update((rtis) => [...rtis.map((rti) => ({ ...rti, registrationNo: "second" })), entry("b")]);
  await settle(10_000);

  expect(server.list.get("a")?.registrationNo).toBe("second");
  expect(server.list.has("b")).toBe(true);
  expect(store.getState().rtis.find((rti) => rti.key === "a")?.registrationNo).toBe("second");
  expect(store.getState().saving).toBe("saved");
});

test("an entry deleted while a sync is on its way does not come back", async () => {
  const server = fakeServer();
  saveRtis([entry("a")]);
  const store = createRtiStore(server.api);
  const real = server.api.sync.getMockImplementation()!;
  server.api.sync.mockImplementationOnce(async (...args) => {
    const result = await real(...args);
    await new Promise((resolve) => setTimeout(resolve, 5000));
    return result;
  });
  await store.signIn("credential");
  store.update(() => []);
  await settle(10_000);

  expect(store.getState().rtis).toEqual([]);
  expect(server.list.size).toBe(0);
});

test("signing out sends what is left and removes the account's list from this browser", async () => {
  const server = fakeServer();
  const store = createRtiStore(server.api);
  await store.signIn("credential");
  await settle();
  store.update(() => [entry("a")]);

  expect(await store.signOut()).toBe(true);

  expect([...server.list.keys()]).toEqual(["a"]);
  expect(server.api.signOut).toHaveBeenCalledWith("token-1");
  expect(store.getState()).toMatchObject({ rtis: [], account: undefined });
  expect(JSON.stringify({ ...window.localStorage })).not.toContain("RTI a");
  expect(window.localStorage.getItem("rti-copilot:account")).toBeNull();
});

test("signing out with unsent changes asks first", async () => {
  const server = fakeServer();
  const store = createRtiStore(server.api);
  await store.signIn("credential");
  await settle();
  server.state.down = true;
  store.update(() => [entry("a")]);

  expect(await store.signOut()).toBe(false);
  expect(keys(store.getState().rtis)).toEqual(["a"]); // still signed in, nothing lost
  expect(await store.signOut(true)).toBe(true);
  expect(store.getState().account).toBeUndefined();
});

test("an ended session signs out, keeping here only what the account does not have", async () => {
  const server = fakeServer();
  saveRtis([entry("sent")]);
  const store = createRtiStore(server.api);
  await store.signIn("credential");
  await settle();
  server.state.ended = true;
  store.update((rtis) => [...rtis, entry("unsent")]);
  await settle();

  expect(store.getState().account).toBeUndefined();
  expect(keys(store.getState().rtis)).toEqual(["unsent"]);
  expect(store.getState().notice).toMatch(/sign-in has ended/);

  server.state.ended = false;
  await store.signIn("credential");
  await settle();
  expect(keys(store.getState().rtis)).toEqual(["sent", "unsent"]);
});

test("an entry the account cannot hold stays here and is said, without trying for ever", async () => {
  const server = fakeServer();
  server.state.reject = ["huge"];
  saveRtis([entry("huge"), entry("fine")]);
  const store = createRtiStore(server.api);
  await store.signIn("credential");
  await settle();
  const calls = server.api.sync.mock.calls.length;
  await settle(120_000);

  expect(keys(store.getState().rtis)).toEqual(["fine", "huge"]);
  expect(store.getState().notice).toMatch(/1 RTI is too large/);
  expect(server.api.sync.mock.calls.length).toBe(calls);
});

test("a failed sign-in changes nothing", async () => {
  const server = fakeServer();
  server.api.signIn.mockRejectedValueOnce(new Error("Google sign-in could not be verified."));
  saveRtis([entry("a")]);
  const store = createRtiStore(server.api);

  await expect(store.signIn("credential")).rejects.toThrow("could not be verified");
  expect(store.getState().account).toBeUndefined();
  expect(keys(loadRtis())).toEqual(["a"]);
});

test("signing out in one tab signs out the others", async () => {
  const server = fakeServer();
  saveRtis([entry("a")]);
  const store = createRtiStore(server.api);
  store.start();
  await store.signIn("credential");
  await settle();

  window.localStorage.removeItem("rti-copilot:account"); // another tab signed out
  window.dispatchEvent(new StorageEvent("storage", { key: "rti-copilot:account" }));

  expect(store.getState()).toMatchObject({ rtis: [], account: undefined });
});
