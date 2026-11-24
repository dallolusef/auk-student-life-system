import { apiFetch, ApiError } from "@/lib/api"

export const USER_ROLES = ["staff", "student_employee", "student"] as const

export type UserRole = (typeof USER_ROLES)[number]

/**
 * Signed-in account from login or GET /api/auth/me.
 * `staff_label` is present only for staff.
 * `student_id` and `student_email` are present only for students, and are
 * null when that account has no registered identity. They are not added for
 * other roles.
 */
export type AuthUser = {
  id: number
  username: string
  display_name: string
  role: UserRole
  csrf_token: string
  staff_label?: string
  student_id?: string | null
  student_email?: string | null
}

export function studentHasIdentity(
  user: AuthUser | null,
): user is AuthUser & { student_id: string; student_email: string } {
  return (
    user?.role === "student" &&
    typeof user.student_id === "string" &&
    user.student_id.length > 0 &&
    typeof user.student_email === "string" &&
    user.student_email.length > 0
  )
}

export const SESSION_EXPIRED_MESSAGE = "Your session has expired. Sign in again."

export const LOGIN_FAILURE_MESSAGE = "Invalid username or password."

export const LOGIN_NETWORK_MESSAGE =
  "The sign-in request could not be sent. Check that the API is running, then try again."

const USERNAME_MAX = 32
const PASSWORD_MAX = 256

export function isUserRole(value: string): value is UserRole {
  return (USER_ROLES as readonly string[]).includes(value)
}

export function roleLabel(role: UserRole): string {
  if (role === "staff") {
    return "Staff"
  }
  if (role === "student_employee") {
    return "Student employee"
  }
  return "Student"
}

export function canCreateRequest(role: UserRole): boolean {
  return role === "staff" || role === "student"
}

export function canAssignRequest(role: UserRole): boolean {
  return role === "staff" || role === "student_employee"
}

export function canChangeStatus(role: UserRole): boolean {
  return role === "staff"
}

export function canEditNote(role: UserRole): boolean {
  return role === "staff"
}

export function canSeeAssignee(role: UserRole): boolean {
  return role === "staff" || role === "student_employee"
}

export function canSeeActivityActor(role: UserRole): boolean {
  return role === "staff" || role === "student_employee"
}

export function homePath(): string {
  return "/"
}

/** True when this role may open the path. Query strings are ignored. */
export function canAccessPath(role: UserRole, path: string): boolean {
  const pathname = path.split("?")[0] ?? path
  if (pathname === "/requests/new") {
    return canCreateRequest(role)
  }
  if (pathname === "/reports" || pathname.startsWith("/reports/")) {
    return role === "staff"
  }
  return true
}

/** In-app path only. Rejects protocol-relative and external targets. */
export function safeReturnPath(value: unknown, role: UserRole): string | null {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//")) {
    return null
  }
  if (value.includes("\\") || /[\r\n]/.test(value)) {
    return null
  }
  const pathname = value.split("?")[0] ?? value
  if (pathname === "/login") {
    return null
  }
  if (!canAccessPath(role, value)) {
    return null
  }
  return value
}

export function parseAuthUser(value: unknown): AuthUser | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return null
  }
  const record = value as Record<string, unknown>
  if (
    typeof record.id !== "number" ||
    !Number.isInteger(record.id) ||
    record.id < 1 ||
    typeof record.username !== "string" ||
    record.username.length === 0 ||
    typeof record.display_name !== "string" ||
    record.display_name.length === 0 ||
    typeof record.role !== "string" ||
    !isUserRole(record.role) ||
    typeof record.csrf_token !== "string" ||
    record.csrf_token.length === 0
  ) {
    return null
  }
  if ("student_id" in record || "student_email" in record) {
    if (record.role !== "student") {
      return null
    }
  }
  if (record.role === "staff") {
    if (!("staff_label" in record) || typeof record.staff_label !== "string" || record.staff_label.length === 0) {
      return null
    }
    return {
      id: record.id,
      username: record.username,
      display_name: record.display_name,
      role: record.role,
      csrf_token: record.csrf_token,
      staff_label: record.staff_label,
    }
  }
  if ("staff_label" in record) {
    return null
  }
  if (record.role === "student") {
    if (!("student_id" in record) || !("student_email" in record)) {
      return null
    }
    if (!(record.student_id === null || typeof record.student_id === "string")) {
      return null
    }
    if (!(record.student_email === null || typeof record.student_email === "string")) {
      return null
    }
    return {
      id: record.id,
      username: record.username,
      display_name: record.display_name,
      role: record.role,
      csrf_token: record.csrf_token,
      student_id: record.student_id,
      student_email: record.student_email,
    }
  }
  return {
    id: record.id,
    username: record.username,
    display_name: record.display_name,
    role: record.role,
    csrf_token: record.csrf_token,
  }
}

export type LoginField = "username" | "password"

export type LoginFieldErrors = Partial<Record<LoginField, string>>

export function validateLogin(username: string, password: string): LoginFieldErrors {
  const errors: LoginFieldErrors = {}
  const trimmedUsername = username.trim()
  if (!trimmedUsername) {
    errors.username =
      username.length > 0 ? "Username cannot be only spaces." : "Username is required."
  } else if (trimmedUsername.length > USERNAME_MAX) {
    errors.username = `Username must be ${USERNAME_MAX} characters or fewer.`
  }
  if (!password) {
    errors.password = "Password is required."
  } else if (password.length > PASSWORD_MAX) {
    errors.password = `Password must be ${PASSWORD_MAX} characters or fewer.`
  }
  return errors
}

async function readDetail(response: Response): Promise<unknown> {
  try {
    const body: unknown = await response.json()
    if (body && typeof body === "object" && "detail" in body) {
      return (body as { detail: unknown }).detail
    }
  } catch {
    return undefined
  }
  return undefined
}

export async function loginRequest(username: string, password: string): Promise<AuthUser> {
  let response: Response
  try {
    response = await apiFetch("/api/auth/login", {
      method: "POST",
      json: { username: username.trim(), password },
      anonymous: true,
      csrf: false,
    })
  } catch {
    throw new ApiError(LOGIN_NETWORK_MESSAGE, null)
  }
  if (response.status === 401) {
    throw new ApiError(LOGIN_FAILURE_MESSAGE, 401)
  }
  if (!response.ok) {
    const detail = await readDetail(response)
    const message =
      typeof detail === "string" && detail.trim()
        ? detail.trim()
        : `Sign-in failed (HTTP ${response.status}).`
    throw new ApiError(message, response.status)
  }
  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new ApiError("The sign-in response could not be read.", response.status)
  }
  const user = parseAuthUser(body)
  if (!user) {
    throw new ApiError("The sign-in response could not be read.", response.status)
  }
  return user
}

export async function logoutRequest(): Promise<void> {
  let response: Response
  try {
    response = await apiFetch("/api/auth/logout", {
      method: "POST",
      anonymous: true,
    })
  } catch {
    throw new ApiError(
      "Sign-out could not be sent. Check that the API is running, then try again.",
      null,
    )
  }
  if (response.status === 401 || response.status === 204) {
    return
  }
  if (!response.ok) {
    throw new ApiError(`Sign-out failed (HTTP ${response.status}).`, response.status)
  }
}

export async function fetchCurrentUser(signal?: AbortSignal): Promise<AuthUser | null> {
  let response: Response
  try {
    response = await apiFetch("/api/auth/me", { method: "GET", signal, anonymous: true })
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw error
    }
    throw new ApiError(
      "Your session could not be checked. Check that the API is running, then try again.",
      null,
    )
  }
  if (response.status === 401) {
    return null
  }
  if (!response.ok) {
    throw new ApiError(`Your session could not be checked (HTTP ${response.status}).`, response.status)
  }
  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new ApiError("The session response could not be read.", response.status)
  }
  const user = parseAuthUser(body)
  if (!user) {
    throw new ApiError("The session response could not be read.", response.status)
  }
  return user
}
