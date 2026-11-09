import { render } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { vi } from "vitest"

import App from "@/App"
import { TooltipProvider } from "@/components/ui/tooltip"

export const healthBody = {
  status: "ok",
  app_name: "AUK Student Life Request & Follow-Up System",
  version: "0.1.0",
  database: { status: "ok", dialect: "sqlite", detail: null },
  timestamp: "2026-11-09T10:12:08.438612Z",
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
) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.href
          : input.url
    if (url.includes("/api/health")) {
      return jsonResponse(healthBody)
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
