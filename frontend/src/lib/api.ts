export type HealthResponse = {
  status: string
  app_name: string
  version: string
  database: {
    status: string
    dialect: string
    detail?: string | null
  }
  timestamp: string
}

export class ApiError extends Error {
  readonly status: number | null

  constructor(message: string, status: number | null) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

type UnauthorizedHandler = () => void

/**
 * CSRF token and viewer role live in module memory so request helpers can
 * attach them without reading browser storage. AuthProvider writes this
 * during render and clears it on logout. Nothing here is persisted.
 */
let csrfToken: string | null = null
let viewerRole: string | null = null
let onUnauthorized: UnauthorizedHandler | null = null
let sessionEpoch = 0

export function bindApiSession(binding: {
  csrfToken: string | null
  role: string | null
  onUnauthorized: UnauthorizedHandler | null
}): void {
  csrfToken = binding.csrfToken
  viewerRole = binding.role
  onUnauthorized = binding.onUnauthorized
}

export function currentCsrfToken(): string | null {
  return csrfToken
}

export function currentViewerRole(): string | null {
  return viewerRole
}

/** Ignore 401 responses that were sent under a session that has since changed. */
export function bumpApiEpoch(): void {
  sessionEpoch += 1
}

export function apiBaseUrl(): string {
  return (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/$/, "")
}

export function apiBaseLabel(): string {
  const configured = apiBaseUrl()
  if (!configured) {
    return "Same origin (Vite dev server proxies /api to the backend)"
  }
  return configured
}

export function healthUrl(): string {
  return `${apiBaseUrl()}/api/health`
}

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"])

export type ApiFetchOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"
  json?: unknown
  signal?: AbortSignal
  /**
   * Public calls (health, login, the initial session check, logout) must not
   * treat HTTP 401 as an expired signed-in session.
   */
  anonymous?: boolean
  /** Login must not send a CSRF header. Other unsafe methods send one when a token is in memory. */
  csrf?: boolean
}

export async function apiFetch(path: string, options: ApiFetchOptions = {}): Promise<Response> {
  const method = options.method ?? "GET"
  const headers: Record<string, string> = { Accept: "application/json" }
  let body: string | undefined
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json"
    body = JSON.stringify(options.json)
  }
  const sendCsrf = options.csrf !== false && UNSAFE_METHODS.has(method) && csrfToken != null
  if (sendCsrf && csrfToken != null) {
    headers["X-CSRF-Token"] = csrfToken
  }

  const sentEpoch = sessionEpoch
  let response: Response
  try {
    response = await fetch(`${apiBaseUrl()}${path}`, {
      method,
      headers,
      body,
      credentials: "include",
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw error
    }
    throw error
  }

  if (response.status === 401 && !options.anonymous && sentEpoch === sessionEpoch) {
    onUnauthorized?.()
  }
  return response
}

function isHealthResponse(value: unknown): value is HealthResponse {
  if (!value || typeof value !== "object") {
    return false
  }
  const record = value as Record<string, unknown>
  const database = record.database
  if (!database || typeof database !== "object") {
    return false
  }
  const db = database as Record<string, unknown>
  return (
    typeof record.status === "string" &&
    typeof record.app_name === "string" &&
    typeof record.version === "string" &&
    typeof record.timestamp === "string" &&
    typeof db.status === "string" &&
    typeof db.dialect === "string"
  )
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  let response: Response
  try {
    response = await apiFetch("/api/health", { method: "GET", signal, anonymous: true })
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw error
    }
    throw new Error("The API could not be reached.")
  }
  if (!response.ok) {
    throw new Error(`The API responded with HTTP ${response.status}.`)
  }
  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new Error("The API response was not a health payload.")
  }
  if (!isHealthResponse(body)) {
    throw new Error("The API response was not a health payload.")
  }
  return body
}
