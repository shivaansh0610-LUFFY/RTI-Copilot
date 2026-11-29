import { useEffect, useState, useSyncExternalStore } from "react";
import { accountApi } from "./api";
import { createRtiStore, type RtiState, type RtiStore } from "./store";

// My RTIs and the account it may be kept in, for the app.
export function useRtis(): [RtiState, RtiStore] {
  const [store] = useState(() => createRtiStore(accountApi));
  useEffect(() => store.start(), [store]);
  return [useSyncExternalStore(store.subscribe, store.getState), store];
}
