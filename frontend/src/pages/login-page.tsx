import { useState, type FormEvent } from "react"
import { Navigate, useLocation } from "react-router-dom"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Spinner } from "@/components/ui/spinner"
import { useAuth } from "@/components/auth-state"
import { ApiError } from "@/lib/api"
import {
  homePath,
  LOGIN_NETWORK_MESSAGE,
  safeReturnPath,
  validateLogin,
  type LoginFieldErrors,
} from "@/lib/auth"

export function LoginPage() {
  const { user, login, sessionMessage } = useAuth()
  const location = useLocation()
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [errors, setErrors] = useState<LoginFieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (user) {
    const from = safeReturnPath(returnFrom(location.state), user.role)
    return <Navigate to={from ?? homePath()} replace />
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) {
      return
    }
    const nextErrors = validateLogin(username, password)
    setErrors(nextErrors)
    if (nextErrors.username || nextErrors.password) {
      setFormError("Enter your username and password.")
      return
    }
    setSubmitting(true)
    setFormError(null)
    try {
      await login(username, password)
    } catch (error: unknown) {
      if (error instanceof ApiError && error.status === null) {
        setFormError(error.message || LOGIN_NETWORK_MESSAGE)
      } else if (error instanceof ApiError) {
        setFormError(error.message)
      } else {
        setFormError(LOGIN_NETWORK_MESSAGE)
      }
    } finally {
      setSubmitting(false)
    }
  }

  const usernameErrorId = errors.username ? "login-username-error" : undefined
  const passwordErrorId = errors.password ? "login-password-error" : undefined

  return (
    <div className="flex min-h-svh items-center justify-center bg-background p-4">
      <div className="flex w-full max-w-md flex-col gap-6">
        <div className="flex items-center gap-3">
          <div className="flex size-10 items-center justify-center rounded-lg bg-primary text-sm font-medium text-primary-foreground">
            A
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">AUK Student Life</p>
            <p className="truncate text-xs text-muted-foreground">Local prototype</p>
          </div>
        </div>
        <Card>
          <CardHeader>
            <CardTitle>
              <h1 className="font-heading text-2xl font-medium tracking-tight">Sign in</h1>
            </CardTitle>
            <CardDescription>
              Use the local account created for this demo. The session stays in an
              HttpOnly cookie.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form className="flex flex-col gap-4" noValidate onSubmit={onSubmit} aria-busy={submitting}>
              {sessionMessage ? (
                <Alert>
                  <AlertTitle>Session ended</AlertTitle>
                  <AlertDescription>{sessionMessage}</AlertDescription>
                </Alert>
              ) : null}
              {formError ? (
                <Alert variant="destructive">
                  <AlertTitle>Sign-in failed</AlertTitle>
                  <AlertDescription>{formError}</AlertDescription>
                </Alert>
              ) : null}
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="login-username">Username</Label>
                <Input
                  id="login-username"
                  name="username"
                  value={username}
                  autoComplete="username"
                  spellCheck={false}
                  disabled={submitting}
                  aria-required="true"
                  aria-invalid={errors.username ? true : undefined}
                  aria-describedby={usernameErrorId}
                  onChange={(event) => {
                    setUsername(event.target.value)
                    setFormError(null)
                    setErrors((current) => ({ ...current, username: undefined }))
                  }}
                />
                {errors.username ? (
                  <p id="login-username-error" className="text-sm text-destructive">
                    {errors.username}
                  </p>
                ) : null}
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="login-password">Password</Label>
                <Input
                  id="login-password"
                  name="password"
                  type="password"
                  value={password}
                  autoComplete="current-password"
                  disabled={submitting}
                  aria-required="true"
                  aria-invalid={errors.password ? true : undefined}
                  aria-describedby={passwordErrorId}
                  onChange={(event) => {
                    setPassword(event.target.value)
                    setFormError(null)
                    setErrors((current) => ({ ...current, password: undefined }))
                  }}
                />
                {errors.password ? (
                  <p id="login-password-error" className="text-sm text-destructive">
                    {errors.password}
                  </p>
                ) : null}
              </div>
              <Button type="submit" disabled={submitting}>
                {submitting ? <Spinner data-icon="inline-start" aria-hidden="true" /> : null}
                {submitting ? "Signing in" : "Sign in"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function returnFrom(state: unknown): unknown {
  if (!state || typeof state !== "object" || !("from" in state)) {
    return undefined
  }
  return (state as { from: unknown }).from
}
