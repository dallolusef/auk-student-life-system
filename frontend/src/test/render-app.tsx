import { render } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { vi } from "vitest"

import App from "@/App"
import { setAuthPreload } from "@/components/auth-state"
import { TooltipProvider } from "@/components/ui/tooltip"
import type { AuthUser } from "@/lib/auth"

export const healthBody = {
  status: "ok",
  app_name: "AUK Student Life Request & Follow-Up System",
  version: "0.1.0",
  database: { status: "ok", dialect: "sqlite", detail: null },
  timestamp: "2026-11-09T10:12:08.438612Z",
}

export const staffSession: AuthUser = {
  id: 1,
  username: "hessa.demo",
  display_name: "Hessa Demo",
  role: "staff",
  csrf_token: "csrf-test-token",
  staff_label: "Hessa",
}

export const employeeSession: AuthUser = {
  id: 8,
  username: "samira.employee.demo",
  display_name: "Samira Employee Demo",
  role: "student_employee",
  csrf_token: "csrf-employee-token",
}

export const studentSession: AuthUser = {
  id: 9,
  username: "layla.student.demo",
  display_name: "Layla Student Demo",
  role: "student",
  csrf_token: "csrf-student-token",
  student_id: "DEMO-2026-001",
  student_email: "layla.demo@example.com",
}

export type InstallFetchOptions = {
  /**
   * Session placed in memory before render.
   * Default is the staff account. `null` starts signed out.
   * `"restore"` leaves the session unset so the app calls GET /api/auth/me.
   */
  session?: AuthUser | null | "restore"
  /** When true, /api/auth/* is passed to the test handler instead of the default session. */
  delegateAuth?: boolean
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

export function installFetch(
  handler: (url: string, init?: RequestInit) => Promise<Response> | Response = () =>
    jsonResponse({ detail: "not found" }, 404),
  options: InstallFetchOptions = {},
) {
  const session = options.session === undefined ? staffSession : options.session
  if (session === "restore") {
    setAuthPreload(undefined)
  } else {
    setAuthPreload(session)
  }
  const meUser = session === "restore" || session === null ? null : session

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.href
          : input.url
    if (!options.delegateAuth && url.includes("/api/health")) {
      return jsonResponse(healthBody)
    }
    if (!options.delegateAuth && url.includes("/api/auth/me")) {
      if (!meUser) {
        return jsonResponse({ detail: "Not authenticated." }, 401)
      }
      return jsonResponse(meUser)
    }
    return handler(url, init)
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

export function requestCalls(fetchMock: { mock: { calls: unknown[][] } }) {
  return fetchMock.mock.calls.filter((call) => String(call[0]).includes("/api/requests"))
}

export function renderApp(
  entry: string | { pathname: string; search?: string; state?: unknown } = "/",
) {
  return render(
    <TooltipProvider>
      <MemoryRouter initialEntries={[entry]}>
        <App />
      </MemoryRouter>
    </TooltipProvider>,
  )
}

export function headerRecord(init?: RequestInit): Record<string, string> {
  const headers = init?.headers
  if (!headers) {
    return {}
  }
  if (headers instanceof Headers) {
    return Object.fromEntries(headers.entries())
  }
  if (Array.isArray(headers)) {
    return Object.fromEntries(headers)
  }
  return headers
}
