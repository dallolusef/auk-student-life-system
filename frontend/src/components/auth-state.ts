import { createContext, useContext } from "react"

import type { AuthUser } from "@/lib/auth"

export type AuthStatus = "loading" | "anonymous" | "authenticated" | "error"

export type AuthContextValue = {
  status: AuthStatus
  user: AuthUser | null
  sessionMessage: string | null
  loadError: string | null
  clearSessionMessage: () => void
  retrySession: () => void
  login: (username: string, password: string) => Promise<AuthUser>
  logout: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) {
    throw new Error("useAuth must be used within AuthProvider")
  }
  return value
}

type AuthPreload =
  | { kind: "unset" }
  | { kind: "ready"; user: AuthUser | null }

let authPreload: AuthPreload = { kind: "unset" }

/** Test-only session seed. `undefined` waits for GET /api/auth/me. Production never calls this. */
export function setAuthPreload(user: AuthUser | null | undefined): void {
  authPreload = user === undefined ? { kind: "unset" } : { kind: "ready", user }
}

export function readInitialAuth(): { status: AuthStatus; user: AuthUser | null } {
  if (authPreload.kind === "unset") {
    return { status: "loading", user: null }
  }
  if (authPreload.user) {
    return { status: "authenticated", user: authPreload.user }
  }
  return { status: "anonymous", user: null }
}
