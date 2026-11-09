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
  const response = await fetch(healthUrl(), {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  })
  if (!response.ok) {
    throw new Error(`The API responded with HTTP ${response.status}.`)
  }
  const body: unknown = await response.json()
  if (!isHealthResponse(body)) {
    throw new Error("The API response was not a health payload.")
  }
  return body
}
