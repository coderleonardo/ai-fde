import { createContext, useContext } from "react";
import type { Handler } from "./api";

export const SignedInContext = createContext<Handler | null>(null);

/** The handler who is signed in. Every page sits inside the signed-in app. */
export function useSignedIn(): Handler {
  const handler = useContext(SignedInContext);
  if (!handler)
    throw new Error("useSignedIn needs the signed-in app around it");
  return handler;
}
