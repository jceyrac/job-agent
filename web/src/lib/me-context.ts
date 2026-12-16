import { createContext, useContext } from "react";

export interface MeState {
  displayName: string;
  activeProfileId: string | null;
  webActionsEnabled: boolean;
  cvPrepareEnabled: boolean;
}

export const MeContext = createContext<MeState | null>(null);

export function useMe(): MeState {
  const ctx = useContext(MeContext);
  if (!ctx) throw new Error("useMe must be used within <MeContext.Provider>");
  return ctx;
}
