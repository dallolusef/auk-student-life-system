import { apiFetch } from "@/lib/api"
import { SESSION_EXPIRED_MESSAGE } from "@/lib/auth"
import { RequestApiError, isAbortError } from "@/lib/requests"

export const FOLLOW_UP_STATUSES = ["Pending", "Completed", "Cancelled"] as const

export type FollowUpStatus = (typeof FOLLOW_UP_STATUSES)[number]

export const FOLLOW_UP_DESCRIPTION_MAX_LENGTH = 4000
export const FOLLOW_UP_NOTE_MAX_LENGTH = 2000

export type FollowUpAssignee = {
  id: number
  username: string
  display_name: string
  role: "staff" | "student_employee"
}

export type FollowUp = {
  id: number
  request_id: number
  assigned_user_id: number
  assignee_display_name: string | null
  assignee_username: string | null
  assignee_role: "staff" | "student_employee" | null
  description: string
  due_date: string
  status: FollowUpStatus
  is_overdue: boolean
  is_due_today: boolean
  created_by_user_id: number
  created_at: string
  updated_at: string
  completed_at: string | null
  completed_by_user_id: number | null
  completion_note: string | null
}

const FOLLOW_UP_KEYS = [
  "id",
  "request_id",
  "assigned_user_id",
  "assignee_display_name",
  "assignee_username",
  "assignee_role",
  "description",
  "due_date",
  "status",
  "is_overdue",
  "is_due_today",
  "created_by_user_id",
  "created_at",
  "updated_at",
  "completed_at",
  "completed_by_user_id",
  "completion_note",
] as const

const ASSIGNEE_KEYS = ["id", "username", "display_name", "role"] as const

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function hasOnlyKeys(record: Record<string, unknown>, allowed: readonly string[]): boolean {
  const names = new Set<string>(allowed)
  return Object.keys(record).every((key) => names.has(key))
}

function isPositiveInt(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 1
}

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === "string"
}

export function isFollowUpStatus(value: string): value is FollowUpStatus {
  return (FOLLOW_UP_STATUSES as readonly string[]).includes(value)
}

/** Calendar date only. This does not construct a zoned instant. */
export function isCalendarDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false
  }
  const year = Number(value.slice(0, 4))
  const month = Number(value.slice(5, 7))
  const day = Number(value.slice(8, 10))
  if (month < 1 || month > 12 || day < 1) {
    return false
  }
  const utc = new Date(Date.UTC(year, month - 1, day))
  return (
    utc.getUTCFullYear() === year && utc.getUTCMonth() === month - 1 && utc.getUTCDate() === day
  )
}

/** Display a YYYY-MM-DD string without shifting it through the local timezone. */
export function formatDueDate(value: string): string {
  if (!isCalendarDate(value)) {
    return value
  }
  const months = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ]
  const month = months[Number(value.slice(5, 7)) - 1]
  return `${Number(value.slice(8, 10))} ${month} ${value.slice(0, 4)}`
}

export function parseFollowUp(value: unknown): FollowUp | null {
  if (!isRecord(value) || !hasOnlyKeys(value, FOLLOW_UP_KEYS)) {
    return null
  }
  if (
    !isPositiveInt(value.id) ||
    !isPositiveInt(value.request_id) ||
    !isPositiveInt(value.assigned_user_id) ||
    !isPositiveInt(value.created_by_user_id)
  ) {
    return null
  }
  if (
    !isNullableString(value.assignee_display_name) ||
    !isNullableString(value.assignee_username) ||
    !isNullableString(value.completion_note) ||
    !isNullableString(value.completed_at)
  ) {
    return null
  }
  if (value.assignee_role !== null && value.assignee_role !== "staff" && value.assignee_role !== "student_employee") {
    return null
  }
  if (typeof value.description !== "string" || value.description.trim().length === 0) {
    return null
  }
  if (typeof value.due_date !== "string" || !isCalendarDate(value.due_date)) {
    return null
  }
  if (typeof value.status !== "string" || !isFollowUpStatus(value.status)) {
    return null
  }
  if (typeof value.is_overdue !== "boolean" || typeof value.is_due_today !== "boolean") {
    return null
  }
  if (typeof value.created_at !== "string" || typeof value.updated_at !== "string") {
    return null
  }
  if (value.completed_by_user_id !== null && !isPositiveInt(value.completed_by_user_id)) {
    return null
  }
  return {
    id: value.id,
    request_id: value.request_id,
    assigned_user_id: value.assigned_user_id,
    assignee_display_name: value.assignee_display_name,
    assignee_username: value.assignee_username,
    assignee_role: value.assignee_role,
    description: value.description,
    due_date: value.due_date,
    status: value.status,
    is_overdue: value.is_overdue,
    is_due_today: value.is_due_today,
    created_by_user_id: value.created_by_user_id,
    created_at: value.created_at,
    updated_at: value.updated_at,
    completed_at: value.completed_at,
    completed_by_user_id: value.completed_by_user_id,
    completion_note: value.completion_note,
  }
}

export function parseFollowUpList(value: unknown): { items: FollowUp[]; total: number } | null {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    return null
  }
  if (typeof value.total !== "number" || !Number.isInteger(value.total) || value.total < 0) {
    return null
  }
  const items: FollowUp[] = []
  for (const item of value.items) {
    const followUp = parseFollowUp(item)
    if (!followUp) {
      return null
    }
    items.push(followUp)
  }
  if (items.length !== value.total) {
    return null
  }
  return { items, total: value.total }
}

export function parseAssignee(value: unknown): FollowUpAssignee | null {
  if (!isRecord(value) || !hasOnlyKeys(value, ASSIGNEE_KEYS)) {
    return null
  }
  if (!isPositiveInt(value.id)) {
    return null
  }
  if (typeof value.username !== "string" || value.username.length === 0) {
    return null
  }
  if (typeof value.display_name !== "string" || value.display_name.length === 0) {
    return null
  }
  if (value.role !== "staff" && value.role !== "student_employee") {
    return null
  }
  return {
    id: value.id,
    username: value.username,
    display_name: value.display_name,
    role: value.role,
  }
}

export function parseAssigneeList(value: unknown): { items: FollowUpAssignee[] } | null {
  if (!isRecord(value) || !Array.isArray(value.items) || Object.keys(value).some((key) => key !== "items")) {
    return null
  }
  const items: FollowUpAssignee[] = []
  for (const item of value.items) {
    const assignee = parseAssignee(item)
    if (!assignee) {
      return null
    }
    items.push(assignee)
  }
  return { items }
}

function detailMessage(body: unknown, fallback: string): string {
  if (!isRecord(body) || !("detail" in body)) {
    return fallback
  }
  const detail = body.detail
  if (typeof detail === "string" && detail.trim()) {
    return detail.trim()
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (isRecord(item) && typeof item.msg === "string" ? item.msg.trim() : ""))
      .filter((item) => item.length > 0)
    if (messages.length > 0) {
      return messages.join(" ")
    }
  }
  return fallback
}

async function fail(response: Response, fallback: string): Promise<never> {
  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    body = null
  }
  if (response.status === 401) {
    throw new RequestApiError(SESSION_EXPIRED_MESSAGE, 401)
  }
  throw new RequestApiError(detailMessage(body, fallback), response.status)
}

async function send(path: string, method: "GET" | "POST" | "PATCH", json?: unknown, signal?: AbortSignal): Promise<Response> {
  try {
    return await apiFetch(path, { method, json, signal })
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new RequestApiError(
      "The follow-up request could not be sent. Check that the API is running, then try again.",
      null,
    )
  }
}

export async function listRequestFollowUps(
  requestId: number,
  signal?: AbortSignal,
): Promise<{ items: FollowUp[]; total: number }> {
  const response = await send(`/api/requests/${requestId}/follow-ups`, "GET", undefined, signal)
  if (!response.ok) {
    return fail(response, `Follow-ups could not be loaded (HTTP ${response.status}).`)
  }
  const parsed = parseFollowUpList(await response.json())
  if (!parsed) {
    throw new RequestApiError("The follow-up list could not be read.", response.status)
  }
  return parsed
}

export async function listFollowUpAssignees(
  signal?: AbortSignal,
): Promise<{ items: FollowUpAssignee[] }> {
  const response = await send("/api/follow-ups/assignees", "GET", undefined, signal)
  if (!response.ok) {
    return fail(response, `Assignees could not be loaded (HTTP ${response.status}).`)
  }
  const parsed = parseAssigneeList(await response.json())
  if (!parsed) {
    throw new RequestApiError("The assignee list could not be read.", response.status)
  }
  return parsed
}

export async function createFollowUp(
  requestId: number,
  body: { assigned_user_id: number; description: string; due_date: string },
): Promise<FollowUp> {
  const response = await send(`/api/requests/${requestId}/follow-ups`, "POST", body)
  if (!response.ok) {
    return fail(response, `The follow-up could not be created (HTTP ${response.status}).`)
  }
  const parsed = parseFollowUp(await response.json())
  if (!parsed) {
    throw new RequestApiError("The follow-up response could not be read.", response.status)
  }
  return parsed
}

export async function updateFollowUp(
  followUpId: number,
  body: { assigned_user_id?: number; description?: string; due_date?: string },
): Promise<FollowUp> {
  const response = await send(`/api/follow-ups/${followUpId}`, "PATCH", body)
  if (!response.ok) {
    return fail(response, `The follow-up could not be saved (HTTP ${response.status}).`)
  }
  const parsed = parseFollowUp(await response.json())
  if (!parsed) {
    throw new RequestApiError("The follow-up response could not be read.", response.status)
  }
  return parsed
}

export async function completeFollowUp(followUpId: number, completionNote: string): Promise<FollowUp> {
  const response = await send(`/api/follow-ups/${followUpId}/complete`, "POST", {
    completion_note: completionNote,
  })
  if (!response.ok) {
    return fail(response, `The follow-up could not be completed (HTTP ${response.status}).`)
  }
  const parsed = parseFollowUp(await response.json())
  if (!parsed) {
    throw new RequestApiError("The follow-up response could not be read.", response.status)
  }
  return parsed
}

export async function cancelFollowUp(followUpId: number): Promise<FollowUp> {
  const response = await send(`/api/follow-ups/${followUpId}/cancel`, "POST", {})
  if (!response.ok) {
    return fail(response, `The follow-up could not be cancelled (HTTP ${response.status}).`)
  }
  const parsed = parseFollowUp(await response.json())
  if (!parsed) {
    throw new RequestApiError("The follow-up response could not be read.", response.status)
  }
  return parsed
}
