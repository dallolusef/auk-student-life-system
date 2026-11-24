import { useCallback, useEffect, useState, type ReactNode } from "react"
import { useLocation, useNavigate } from "react-router-dom"

import {
  AuthContext,
  readInitialAuth,
  useAuth,
  type AuthContextValue,
  type AuthStatus,
} from "@/components/auth-state"

import { bindApiSession, bumpApiEpoch } from "@/lib/api"
import {
  fetchCurrentUser,
  loginRequest,
  logoutRequest,
  SESSION_EXPIRED_MESSAGE,
} from "@/lib/auth"
import { isAbortError } from "@/lib/requests"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const location = useLocation()
  const initial = useState(readInitialAuth)[0]
  const [status, setStatus] = useState<AuthStatus>(initial.status)
  const [user, setUser] = useState(initial.user)
  const [sessionMessage, setSessionMessage] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  const handleUnauthorized = useCallback(() => {
    bumpApiEpoch()
    setUser(null)
    setStatus("anonymous")
    setSessionMessage(SESSION_EXPIRED_MESSAGE)
    if (location.pathname === "/login") {
      return
    }
    navigate("/login", {
      replace: true,
      state: { from: `${location.pathname}${location.search}` },
    })
  }, [location.pathname, location.search, navigate])

  // Bind before children render. A child effect that fetches would otherwise
  // run before a parent effect and miss the CSRF token.
  bindApiSession({
    csrfToken: user?.csrf_token ?? null,
    role: user?.role ?? null,
    onUnauthorized: handleUnauthorized,
  })

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    fetchCurrentUser(controller.signal)
      .then((next) => {
        if (!active) {
          return
        }
        setLoadError(null)
        if (next) {
          setUser((current) => {
            if (!current || current.id !== next.id || current.csrf_token !== next.csrf_token) {
              bumpApiEpoch()
            }
            return next
          })
          setStatus("authenticated")
          return
        }
        setUser(null)
        setStatus("anonymous")
      })
      .catch((error: unknown) => {
        if (!active || isAbortError(error)) {
          return
        }
        const message =
          error instanceof Error
            ? error.message
            : "Your session could not be checked. Check that the API is running, then try again."
        setLoadError(message)
        setStatus((current) => (current === "authenticated" ? current : "error"))
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [attempt])

  const login = useCallback(async (username: string, password: string) => {
    const next = await loginRequest(username, password)
    bumpApiEpoch()
    setUser(next)
    setStatus("authenticated")
    setSessionMessage(null)
    setLoadError(null)
    return next
  }, [])

  const logout = useCallback(async () => {
    await logoutRequest()
    bumpApiEpoch()
    setUser(null)
    setStatus("anonymous")
    setSessionMessage(null)
    navigate("/login", { replace: true })
  }, [navigate])

  const value: AuthContextValue = {
    status,
    user,
    sessionMessage,
    loadError,
    clearSessionMessage: () => setSessionMessage(null),
    retrySession: () => {
      setStatus("loading")
      setLoadError(null)
      setAttempt((current) => current + 1)
    },
    login,
    logout,
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function AuthGate({ children }: { children: ReactNode }) {
  const { status, loadError, retrySession } = useAuth()
  if (status === "loading") {
    return (
      <div className="flex min-h-svh items-center justify-center bg-background p-6">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner aria-hidden="true" />
          <p>Checking your session</p>
        </div>
      </div>
    )
  }
  if (status === "error") {
    return (
      <div className="flex min-h-svh items-center justify-center bg-background p-6">
        <div className="flex max-w-md flex-col gap-4">
          <h1 className="font-heading text-2xl font-medium tracking-tight">
            Session unavailable
          </h1>
          <p className="text-sm text-muted-foreground">{loadError}</p>
          <Button type="button" variant="outline" onClick={retrySession}>
            Retry
          </Button>
        </div>
      </div>
    )
  }
  return children
}
