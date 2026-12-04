import { apiFetch, currentViewerRole } from "@/lib/api"
import { SESSION_EXPIRED_MESSAGE, type UserRole } from "@/lib/auth"

export const REQUEST_CATEGORIES = [
  "Clubs & Organizations",
  "Student Employment",
  "Allowances & Payments",
  "Student Activities & Events",
  "General Student Life Inquiries",
  "Other Requests",
] as const

export type RequestCategory = (typeof REQUEST_CATEGORIES)[number]

export const REQUEST_STATUSES = [
  "New",
  "Pending",
  "In Progress",
  "Awaiting Student Response",
  "Resolved",
] as const

export type RequestStatus = (typeof REQUEST_STATUSES)[number]

export const REQUEST_ASSIGNEES = [
  "Hessa",
  "Fay",
  "Zainah Zakarneh",
  "Anas",
  "Mohammed",
  "Nouriah",
] as const

export type RequestAssignee = (typeof REQUEST_ASSIGNEES)[number]

/** Select value for a null assignee. It is never sent to the API. */
export const UNASSIGNED_ASSIGNEE_VALUE = "unassigned"

export const CLARIFICATION_NOTE_MAX_LENGTH = 2000

/** Fixed activity label from the API. It names the demo process, not a person. */
export const DEMO_ACTIVITY_ACTOR = "demo-system"

export const ACTIVITY_EVENT_TYPES = [
  "created",
  "assignment_changed",
  "status_changed",
  "followup_created",
  "followup_edited",
  "followup_completed",
  "followup_cancelled",
] as const

export type ActivityEventType = (typeof ACTIVITY_EVENT_TYPES)[number]

export const SEARCH_MAX_LENGTH = 200
export const REQUEST_PAGE_SIZE = 20

export const REQUEST_FIELDS = [
  "student_name",
  "student_id",
  "student_contact",
  "category",
  "subject",
  "description",
] as const

export type RequestField = (typeof REQUEST_FIELDS)[number]

export const FIELD_LIMITS = {
  student_name: 200,
  student_id: 32,
  student_contact: 254,
  subject: 200,
  description: 4000,
} as const

export const FIELD_LABELS: Record<RequestField, string> = {
  student_name: "Student name",
  student_id: "Student ID",
  student_contact: "Student contact",
  category: "Category",
  subject: "Subject",
  description: "Description",
}

export type RequestFormValues = Record<RequestField, string>

export const EMPTY_REQUEST_FORM: RequestFormValues = {
  student_name: "",
  student_id: "",
  student_contact: "",
  category: "",
  subject: "",
  description: "",
}

export type FieldErrors = Partial<Record<RequestField, string>>

export type RequestCreatePayload = {
  student_name: string
  student_id: string
  student_contact: string
  category: RequestCategory
  subject: string
  description: string
}

/** A signed-in student sends only these fields. Identity comes from the account. */
export type StudentCreatePayload = {
  category: RequestCategory
  subject: string
  description: string
}

type RequestCore = RequestCreatePayload & {
  id: number
  status: RequestStatus
  created_at: string
  updated_at: string
}

type OperationalRequestFields = {
  assigned_to: RequestAssignee | null
  assignee_display_name: string | null
  owner_user_id: number | null
}

/** A student's own request. Assignee fields and the staff note are not part of this shape. */
export type StudentRequestRecord = RequestCore

/** Queue row for a student employee. `clarification_note` is not a field. */
export type StudentEmployeeRequestRecord = RequestCore & OperationalRequestFields

/** Full staff record, including the internal note. */
export type StaffRequestRecord = StudentEmployeeRequestRecord & {
  clarification_note: string | null
}

export type RoleRequest =
  | StaffRequestRecord
  | StudentEmployeeRequestRecord
  | StudentRequestRecord

/** Staff request shape used by the management screen. */
export type StoredRequest = StaffRequestRecord

type ActivityCore = {
  id: number
  request_id: number
  previous_value: string | null
  new_value: string | null
  created_at: string
}

/** Created and status events. Actor identity is not part of this shape. */
export type StudentActivityEvent = ActivityCore & {
  event_type: "created" | "status_changed"
}

/** Activity a student employee may see, including the actor username and not the account id. */
export type StudentEmployeeActivityEvent = ActivityCore & {
  event_type: ActivityEventType
  actor: string
  actor_type: "system" | "user"
  /** Present only on follow-up events. Omitted when the API leaves it null. */
  followup_id?: number
}

/** Full activity row, including the acting account id when there is one. */
export type StaffActivityEvent = StudentEmployeeActivityEvent & {
  actor_user_id: number | null
}

export type ActivityEvent =
  | StaffActivityEvent
  | StudentEmployeeActivityEvent
  | StudentActivityEvent

export type ActivityResponse = {
  items: ActivityEvent[]
  total: number
}

export type ManagementField = "assigned_to" | "status" | "clarification_note"

export type RequestListParams = {
  q: string
  category: RequestCategory | ""
  status: RequestStatus | ""
  page: number
}

export type RequestListQuery = {
  q?: string
  category?: RequestCategory
  status?: RequestStatus
  limit?: number
  offset?: number
}

export type RequestListResponse = {
  items: RoleRequest[]
  total: number
  limit: number
  offset: number
}

export function isStaffRequest(value: RoleRequest): value is StaffRequestRecord {
  return "clarification_note" in value
}

export function hasAssignment(
  value: RoleRequest,
): value is StaffRequestRecord | StudentEmployeeRequestRecord {
  return "assigned_to" in value
}

const FIELD_SET = new Set<string>(REQUEST_FIELDS)

function isRequestField(value: string): value is RequestField {
  return FIELD_SET.has(value)
}

export function isRequestCategory(value: string): value is RequestCategory {
  return (REQUEST_CATEGORIES as readonly string[]).includes(value)
}

export function isRequestStatus(value: string): value is RequestStatus {
  return (REQUEST_STATUSES as readonly string[]).includes(value)
}

export function isRequestAssignee(value: string): value is RequestAssignee {
  return (REQUEST_ASSIGNEES as readonly string[]).includes(value)
}

export function isActivityEventType(value: string): value is ActivityEventType {
  return (ACTIVITY_EVENT_TYPES as readonly string[]).includes(value)
}

export function isFollowUpActivityType(
  value: string,
): value is
  | "followup_created"
  | "followup_edited"
  | "followup_completed"
  | "followup_cancelled" {
  return (
    value === "followup_created" ||
    value === "followup_edited" ||
    value === "followup_completed" ||
    value === "followup_cancelled"
  )
}

export function formatAssignee(value: string | null | undefined): string {
  if (value == null || value.trim() === "") {
    return "Unassigned"
  }
  return value
}

export function noteExceedsLimit(value: string): boolean {
  return value.length > CLARIFICATION_NOTE_MAX_LENGTH
}

export function normalizeClarificationNote(value: string | null): string | null {
  if (value == null) {
    return null
  }
  const trimmed = value.trim()
  return trimmed.length === 0 ? null : trimmed
}

export function describeActivityEvent(event: {
  event_type: ActivityEventType
  previous_value?: string | null
  new_value?: string | null
  followup_id?: number
}): string {
  if (isFollowUpActivityType(event.event_type)) {
    const label =
      typeof event.followup_id === "number" ? `Follow-up #${event.followup_id}` : "Follow-up"
    if (event.event_type === "followup_created") {
      return `${label} created`
    }
    if (event.event_type === "followup_edited") {
      return `${label} edited`
    }
    if (event.event_type === "followup_completed") {
      return `${label} completed`
    }
    return `${label} cancelled`
  }
  if (event.event_type === "created") {
    return "Request created"
  }
  if (event.event_type === "assignment_changed") {
    const previous = event.previous_value
    const next = event.new_value
    if (previous && next) {
      return `Reassigned from ${previous} to ${next}`
    }
    if (next) {
      return `Assigned to ${next}`
    }
    if (previous) {
      return `Unassigned (was ${previous})`
    }
    return "Assignment updated"
  }
  if (event.event_type === "status_changed") {
    if (event.previous_value && event.new_value) {
      return `Status changed from ${event.previous_value} to ${event.new_value}`
    }
    if (event.new_value) {
      return `Status changed to ${event.new_value}`
    }
    return "Status changed"
  }
  return "Activity recorded"
}

export function activityActorLabel(actor: string): string | null {
  if (actor === DEMO_ACTIVITY_ACTOR) {
    return "Recorded by demo system"
  }
  return null
}

/** Label for an activity row. Student events have no actor, so this returns null. */
export function activityRecordedBy(event: ActivityEvent): string | null {
  if (!("actor" in event)) {
    return null
  }
  return activityActorLabel(event.actor) ?? `Recorded by ${event.actor}`
}

const MANAGEMENT_FALLBACK: Record<ManagementField, string> = {
  assigned_to: "Choose Unassigned or one of the listed employees.",
  status: "Choose one of the five request statuses.",
  clarification_note: "The note could not be saved. Use 2000 characters or fewer.",
}

export function managementErrorMessage(detail: unknown, field: ManagementField): string {
  if (typeof detail === "string" && detail.trim()) {
    return readableManagementDetail(detail.trim(), field)
  }
  if (!Array.isArray(detail)) {
    return MANAGEMENT_FALLBACK[field]
  }

  const messages: string[] = []
  let sawField = false
  for (const item of detail) {
    if (!item || typeof item !== "object") {
      continue
    }
    const record = item as Record<string, unknown>
    const loc = Array.isArray(record.loc) ? record.loc : []
    if (loc.includes(field)) {
      sawField = true
    }
    if (typeof record.msg === "string" && record.msg.trim()) {
      messages.push(record.msg.trim())
    }
    if (
      record.type === "string_too_long" &&
      (field === "clarification_note" || loc.includes("clarification_note"))
    ) {
      return "Internal clarification note must be 2000 characters or fewer."
    }
  }

  const combined = messages.join(" ")
  if (field === "clarification_note" && /2000|at most \d+ characters/i.test(combined)) {
    return "Internal clarification note must be 2000 characters or fewer."
  }
  if (field === "assigned_to" && (sawField || messages.length > 0)) {
    return MANAGEMENT_FALLBACK.assigned_to
  }
  if (field === "status" && (sawField || messages.length > 0)) {
    return MANAGEMENT_FALLBACK.status
  }
  if (field === "clarification_note" && messages.length > 0) {
    return messages.map((message) => message.replace(/^Value error,\s*/i, "")).join(" ")
  }
  return MANAGEMENT_FALLBACK[field]
}

function readableManagementDetail(detail: string, field: ManagementField): string {
  if (field === "clarification_note" && /2000|at most/i.test(detail)) {
    return "Internal clarification note must be 2000 characters or fewer."
  }
  return detail
}

export function validateRequestForm(values: RequestFormValues): FieldErrors {
  const errors: FieldErrors = {}

  for (const field of REQUEST_FIELDS) {
    const raw = values[field]
    const trimmed = raw.trim()
    if (!trimmed) {
      if (field === "category") {
        errors.category =
          raw.length > 0
            ? "Category cannot be only spaces."
            : "Select a category."
      } else if (raw.length > 0) {
        errors[field] = `${FIELD_LABELS[field]} cannot be only spaces.`
      } else {
        errors[field] = `${FIELD_LABELS[field]} is required.`
      }
      continue
    }

    if (field === "category") {
      if (!isRequestCategory(trimmed)) {
        errors.category = "Select a category."
      }
      continue
    }

    const limit = FIELD_LIMITS[field]
    if (trimmed.length > limit) {
      errors[field] = `${FIELD_LABELS[field]} must be ${limit} characters or fewer.`
    }
  }

  return errors
}

export function toStudentCreatePayload(values: RequestFormValues): StudentCreatePayload {
  const category = values.category.trim()
  if (!isRequestCategory(category)) {
    throw new Error("Select a category.")
  }
  return {
    category,
    subject: values.subject.trim(),
    description: values.description.trim(),
  }
}

export function toCreatePayload(values: RequestFormValues): RequestCreatePayload {
  const category = values.category.trim()
  if (!isRequestCategory(category)) {
    throw new Error("Select a category.")
  }
  return {
    student_name: values.student_name.trim(),
    student_id: values.student_id.trim(),
    student_contact: values.student_contact.trim(),
    category,
    subject: values.subject.trim(),
    description: values.description.trim(),
  }
}

const REQUEST_DATE = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
})

const REQUEST_TIMESTAMP = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "UTC",
})

export function formatRequestDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return REQUEST_DATE.format(date)
}

export function formatRequestTimestamp(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return `${REQUEST_TIMESTAMP.format(date)} UTC`
}

export function parseRequestListParams(search: URLSearchParams): RequestListParams {
  const trimmed = (search.get("q") ?? "").trim()
  const category = search.get("category") ?? ""
  const status = search.get("status") ?? ""
  return {
    q: trimmed.length > 0 && trimmed.length <= SEARCH_MAX_LENGTH ? trimmed : "",
    category: isRequestCategory(category) ? category : "",
    status: isRequestStatus(status) ? status : "",
    page: parsePage(search.get("page")),
  }
}

function parsePage(value: string | null): number {
  if (value == null || !/^\d+$/.test(value)) {
    return 1
  }
  const page = Number(value)
  if (!Number.isSafeInteger(page) || page < 1) {
    return 1
  }
  const offset = (page - 1) * REQUEST_PAGE_SIZE
  if (!Number.isSafeInteger(offset)) {
    return 1
  }
  return page
}

export function parseRequestId(value: string | undefined): number | null {
  if (!value || !/^\d+$/.test(value)) {
    return null
  }
  const id = Number(value)
  if (!Number.isSafeInteger(id) || id < 1) {
    return null
  }
  return id
}

export class RequestApiError extends Error {
  readonly status: number | null

  constructor(message: string, status: number | null) {
    super(message)
    this.name = "RequestApiError"
    this.status = status
  }
}

export function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError"
}

export class RequestSubmissionError extends Error {
  readonly status: number | null
  readonly fieldErrors: FieldErrors

  constructor(
    message: string,
    status: number | null,
    fieldErrors: FieldErrors = {},
  ) {
    super(message)
    this.name = "RequestSubmissionError"
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

function messageForIssue(
  field: RequestField,
  type: unknown,
  serverMessage: string,
): string {
  if (field === "category") {
    return "Select a category."
  }
  if (type === "missing" || type === "string_too_short") {
    return `${FIELD_LABELS[field]} is required.`
  }
  if (type === "string_too_long") {
    return `${FIELD_LABELS[field]} must be ${FIELD_LIMITS[field]} characters or fewer.`
  }
  return serverMessage
}

export function fieldErrorsFromDetail(detail: unknown): {
  fieldErrors: FieldErrors
  summary: string
} {
  if (typeof detail === "string" && detail.trim()) {
    return { fieldErrors: {}, summary: detail.trim() }
  }
  if (!Array.isArray(detail)) {
    return {
      fieldErrors: {},
      summary: "The server rejected this request. Your entries are still in the form.",
    }
  }

  const fieldErrors: FieldErrors = {}
  const messages: string[] = []
  for (const item of detail) {
    if (!item || typeof item !== "object") {
      continue
    }
    const record = item as Record<string, unknown>
    const serverMessage =
      typeof record.msg === "string" && record.msg.trim()
        ? record.msg.trim()
        : "This value was rejected."
    messages.push(serverMessage)
    if (!Array.isArray(record.loc)) {
      continue
    }
    const field = record.loc.find(
      (part): part is RequestField => typeof part === "string" && isRequestField(part),
    )
    if (!field || fieldErrors[field]) {
      continue
    }
    fieldErrors[field] = messageForIssue(field, record.type, serverMessage)
  }

  if (Object.keys(fieldErrors).length > 0) {
    return {
      fieldErrors,
      summary: "The server rejected this request. Check the highlighted fields.",
    }
  }
  if (messages.length > 0) {
    return { fieldErrors, summary: messages.join(" ") }
  }
  return {
    fieldErrors,
    summary: "The server rejected this request. Your entries are still in the form.",
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function isNullableAssignee(value: unknown): value is RequestAssignee | null {
  return value === null || (typeof value === "string" && isRequestAssignee(value))
}

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === "string"
}

function isNullableInteger(value: unknown): value is number | null {
  return value === null || (typeof value === "number" && Number.isInteger(value))
}

function viewerRole(): UserRole | null {
  const role = currentViewerRole()
  if (role === "staff" || role === "student_employee" || role === "student") {
    return role
  }
  return null
}

const REQUEST_CORE_KEYS = [
  "id",
  "student_name",
  "student_id",
  "student_contact",
  "category",
  "subject",
  "description",
  "status",
  "created_at",
  "updated_at",
] as const

const OPERATIONAL_KEYS = ["assigned_to", "assignee_display_name", "owner_user_id"] as const

const STUDENT_REQUEST_KEYS = new Set<string>(REQUEST_CORE_KEYS)
const EMPLOYEE_REQUEST_KEYS = new Set<string>([...REQUEST_CORE_KEYS, ...OPERATIONAL_KEYS])
const STAFF_REQUEST_KEYS = new Set<string>([...EMPLOYEE_REQUEST_KEYS, "clarification_note"])

function hasOnlyKeys(record: Record<string, unknown>, allowed: Set<string>): boolean {
  return Object.keys(record).every((key) => allowed.has(key))
}

function requestCoreFrom(record: Record<string, unknown>): RequestCore | null {
  if (typeof record.id !== "number" || !Number.isInteger(record.id) || record.id < 1) {
    return null
  }
  if (
    typeof record.student_name !== "string" ||
    typeof record.student_id !== "string" ||
    typeof record.student_contact !== "string" ||
    typeof record.subject !== "string" ||
    typeof record.description !== "string" ||
    typeof record.category !== "string" ||
    !isRequestCategory(record.category) ||
    typeof record.status !== "string" ||
    !isRequestStatus(record.status) ||
    typeof record.created_at !== "string" ||
    typeof record.updated_at !== "string"
  ) {
    return null
  }
  return {
    id: record.id,
    student_name: record.student_name,
    student_id: record.student_id,
    student_contact: record.student_contact,
    category: record.category,
    subject: record.subject,
    description: record.description,
    status: record.status,
    created_at: record.created_at,
    updated_at: record.updated_at,
  }
}

function operationalFrom(record: Record<string, unknown>): OperationalRequestFields | null {
  if (!("assigned_to" in record) || !isNullableAssignee(record.assigned_to)) {
    return null
  }
  if (!("assignee_display_name" in record) || !isNullableString(record.assignee_display_name)) {
    return null
  }
  if (!("owner_user_id" in record) || !isNullableInteger(record.owner_user_id)) {
    return null
  }
  return {
    assigned_to: record.assigned_to,
    assignee_display_name: record.assignee_display_name,
    owner_user_id: record.owner_user_id,
  }
}

function inferRequestRole(record: Record<string, unknown>): UserRole {
  if ("clarification_note" in record) {
    return "staff"
  }
  if (
    "assigned_to" in record ||
    "assignee_display_name" in record ||
    "owner_user_id" in record
  ) {
    return "student_employee"
  }
  return "student"
}

/**
 * Accept the JSON shape for `role` and copy only the fields that shape includes.
 * A missing staff or employee field is a rejection. It is not filled in.
 */
export function parseRoleRequest(value: unknown, role?: UserRole | null): RoleRequest | null {
  if (!isRecord(value)) {
    return null
  }
  const resolved = role ?? inferRequestRole(value)
  const core = requestCoreFrom(value)
  if (!core) {
    return null
  }
  if (resolved === "student") {
    if (!hasOnlyKeys(value, STUDENT_REQUEST_KEYS)) {
      return null
    }
    return core
  }
  const operational = operationalFrom(value)
  if (!operational) {
    return null
  }
  if (resolved === "student_employee") {
    if (!hasOnlyKeys(value, EMPLOYEE_REQUEST_KEYS)) {
      return null
    }
    return { ...core, ...operational }
  }
  if (!("clarification_note" in value) || !isNullableString(value.clarification_note)) {
    return null
  }
  if (!hasOnlyKeys(value, STAFF_REQUEST_KEYS)) {
    return null
  }
  return { ...core, ...operational, clarification_note: value.clarification_note }
}

const ACTIVITY_CORE_KEYS = [
  "id",
  "request_id",
  "event_type",
  "previous_value",
  "new_value",
  "created_at",
] as const

const EMPLOYEE_ACTIVITY_KEYS = new Set<string>([
  ...ACTIVITY_CORE_KEYS,
  "actor",
  "actor_type",
  "followup_id",
])
const STAFF_ACTIVITY_KEYS = new Set<string>([...EMPLOYEE_ACTIVITY_KEYS, "actor_user_id"])
const STUDENT_ACTIVITY_KEYS = new Set<string>(ACTIVITY_CORE_KEYS)

function activityCoreFrom(
  record: Record<string, unknown>,
): (ActivityCore & { event_type: ActivityEventType }) | null {
  if (typeof record.id !== "number" || !Number.isInteger(record.id)) {
    return null
  }
  if (typeof record.request_id !== "number" || !Number.isInteger(record.request_id)) {
    return null
  }
  if (typeof record.event_type !== "string" || !isActivityEventType(record.event_type)) {
    return null
  }
  if (!("previous_value" in record) || !isNullableString(record.previous_value)) {
    return null
  }
  if (!("new_value" in record) || !isNullableString(record.new_value)) {
    return null
  }
  if (typeof record.created_at !== "string") {
    return null
  }
  return {
    id: record.id,
    request_id: record.request_id,
    event_type: record.event_type,
    previous_value: record.previous_value,
    new_value: record.new_value,
    created_at: record.created_at,
  }
}

function inferActivityRole(record: Record<string, unknown>): UserRole {
  if ("actor_user_id" in record) {
    return "staff"
  }
  if ("actor" in record || "actor_type" in record) {
    return "student_employee"
  }
  return "student"
}

/** Accept one activity row for `role` without adding actor fields the payload omitted. */
export function parseActivityEvent(value: unknown, role?: UserRole | null): ActivityEvent | null {
  if (!isRecord(value)) {
    return null
  }
  const resolved = role ?? inferActivityRole(value)
  const core = activityCoreFrom(value)
  if (!core) {
    return null
  }
  const followupId = readFollowUpId(value)
  if (followupId === "invalid") {
    return null
  }
  if (resolved === "student") {
    if (core.event_type !== "created" && core.event_type !== "status_changed") {
      return null
    }
    if (followupId != null) {
      return null
    }
    if (!hasOnlyKeys(value, STUDENT_ACTIVITY_KEYS)) {
      return null
    }
    return {
      id: core.id,
      request_id: core.request_id,
      event_type: core.event_type,
      previous_value: core.previous_value,
      new_value: core.new_value,
      created_at: core.created_at,
    }
  }
  if (typeof value.actor !== "string" || value.actor.length === 0) {
    return null
  }
  if (value.actor_type !== "system" && value.actor_type !== "user") {
    return null
  }
  if (resolved === "student_employee") {
    if (!hasOnlyKeys(value, EMPLOYEE_ACTIVITY_KEYS)) {
      return null
    }
    return followupId == null
      ? {
          ...core,
          actor: value.actor,
          actor_type: value.actor_type,
        }
      : {
          ...core,
          actor: value.actor,
          actor_type: value.actor_type,
          followup_id: followupId,
        }
  }
  if (!("actor_user_id" in value) || !isNullableInteger(value.actor_user_id)) {
    return null
  }
  if (!hasOnlyKeys(value, STAFF_ACTIVITY_KEYS)) {
    return null
  }
  return followupId == null
    ? {
        ...core,
        actor: value.actor,
        actor_type: value.actor_type,
        actor_user_id: value.actor_user_id,
      }
    : {
        ...core,
        actor: value.actor,
        actor_type: value.actor_type,
        actor_user_id: value.actor_user_id,
        followup_id: followupId,
      }
}

/** Missing or null stays off the object. Any other non-id is invalid. */
function readFollowUpId(record: Record<string, unknown>): number | null | "invalid" {
  if (!("followup_id" in record) || record.followup_id == null) {
    return null
  }
  const value = record.followup_id
  if (typeof value === "number" && Number.isInteger(value) && value >= 1) {
    return value
  }
  return "invalid"
}

function parseActivityResponse(value: unknown, role: UserRole | null): ActivityResponse | null {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    return null
  }
  if (typeof value.total !== "number" || !Number.isInteger(value.total) || value.total < 0) {
    return null
  }
  const items: ActivityEvent[] = []
  for (const item of value.items) {
    const event = parseActivityEvent(item, role)
    if (!event) {
      return null
    }
    items.push(event)
  }
  if (items.length !== value.total) {
    return null
  }
  return { items, total: value.total }
}

function parseRequestList(value: unknown, role: UserRole | null): RequestListResponse | null {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    return null
  }
  if (
    typeof value.total !== "number" ||
    !Number.isInteger(value.total) ||
    typeof value.limit !== "number" ||
    !Number.isInteger(value.limit) ||
    typeof value.offset !== "number" ||
    !Number.isInteger(value.offset)
  ) {
    return null
  }
  const items: RoleRequest[] = []
  for (const item of value.items) {
    const request = parseRoleRequest(item, role)
    if (!request) {
      return null
    }
    items.push(request)
  }
  return { items, total: value.total, limit: value.limit, offset: value.offset }
}

export async function createRequest(
  payload: RequestCreatePayload | StudentCreatePayload,
): Promise<RoleRequest> {
  const body: RequestCreatePayload | StudentCreatePayload =
    "student_name" in payload
      ? {
          student_name: payload.student_name,
          student_id: payload.student_id,
          student_contact: payload.student_contact,
          category: payload.category,
          subject: payload.subject,
          description: payload.description,
        }
      : {
          category: payload.category,
          subject: payload.subject,
          description: payload.description,
        }

  let response: Response
  try {
    response = await apiFetch("/api/requests", { method: "POST", json: body })
  } catch {
    throw new RequestSubmissionError(
      "The request could not be sent. Check that the API is running, then try again. Your entries are still in the form.",
      null,
    )
  }

  if (response.status === 422) {
    let detail: unknown
    try {
      const parsed: unknown = await response.json()
      if (parsed && typeof parsed === "object" && "detail" in parsed) {
        detail = (parsed as { detail: unknown }).detail
      }
    } catch {
      detail = undefined
    }
    const parsed = fieldErrorsFromDetail(detail)
    throw new RequestSubmissionError(parsed.summary, 422, parsed.fieldErrors)
  }

  if (response.status === 409) {
    let detail = "Your account has no registered student identity. Contact Student Life."
    try {
      const parsed: unknown = await response.json()
      if (
        parsed &&
        typeof parsed === "object" &&
        "detail" in parsed &&
        typeof parsed.detail === "string" &&
        parsed.detail.trim()
      ) {
        detail = parsed.detail.trim()
      }
    } catch {
      detail = "Your account has no registered student identity. Contact Student Life."
    }
    throw new RequestSubmissionError(detail, 409)
  }
  if (response.status === 401) {
    throw new RequestSubmissionError(SESSION_EXPIRED_MESSAGE, 401)
  }
  if (response.status === 403) {
    throw new RequestSubmissionError(
      "You are not permitted to create a request. Your entries are still in the form.",
      403,
    )
  }
  if (!response.ok) {
    throw new RequestSubmissionError(
      `The server could not save this request (HTTP ${response.status}). Your entries are still in the form.`,
      response.status,
    )
  }

  let parsed: unknown
  try {
    parsed = await response.json()
  } catch {
    throw new RequestSubmissionError(
      "The server response could not be read. Your entries are still in the form.",
      response.status,
    )
  }
  const request = parseRoleRequest(parsed, viewerRole())
  if (!request) {
    throw new RequestSubmissionError(
      "The server response was missing the request id. Your entries are still in the form.",
      response.status,
    )
  }
  return request
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json()
  } catch {
    return undefined
  }
}

export async function listRequests(
  query: RequestListQuery = {},
  signal?: AbortSignal,
): Promise<RequestListResponse> {
  const params = new URLSearchParams()
  const q = query.q?.trim() ?? ""
  if (q.length > SEARCH_MAX_LENGTH) {
    throw new RequestApiError("Search text must be 200 characters or fewer.", null)
  }
  if (q) {
    params.set("q", q)
  }
  if (query.category) {
    params.set("category", query.category)
  }
  if (query.status) {
    params.set("status", query.status)
  }
  params.set("limit", String(query.limit ?? REQUEST_PAGE_SIZE))
  params.set("offset", String(query.offset ?? 0))

  let response: Response
  try {
    const queryString = params.toString()
    response = await apiFetch(`/api/requests${queryString ? `?${queryString}` : ""}`, {
      method: "GET",
      signal,
    })
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new RequestApiError(
      "The request list could not be loaded. Check that the API is running, then try again.",
      null,
    )
  }

  if (response.status === 401) {
    throw new RequestApiError(SESSION_EXPIRED_MESSAGE, 401)
  }
  if (response.status === 403) {
    throw new RequestApiError("You are not permitted to view these requests.", 403)
  }
  if (!response.ok) {
    throw new RequestApiError(
      `The request list could not be loaded (HTTP ${response.status}).`,
      response.status,
    )
  }

  const parsed = parseRequestList(await readJson(response), viewerRole())
  if (!parsed) {
    throw new RequestApiError(
      "The request list response could not be read.",
      response.status,
    )
  }
  return parsed
}

export async function getRequest(id: number, signal?: AbortSignal): Promise<RoleRequest> {
  if (!Number.isInteger(id) || id < 1) {
    throw new RequestApiError("Request not found", 404)
  }

  let response: Response
  try {
    response = await apiFetch(`/api/requests/${id}`, { method: "GET", signal })
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new RequestApiError(
      "This request could not be loaded. Check that the API is running, then try again.",
      null,
    )
  }

  if (response.status === 404) {
    throw new RequestApiError("Request not found", 404)
  }
  if (response.status === 401) {
    throw new RequestApiError(SESSION_EXPIRED_MESSAGE, 401)
  }
  if (response.status === 403) {
    throw new RequestApiError("You are not permitted to view this request.", 403)
  }
  if (!response.ok) {
    throw new RequestApiError(
      `This request could not be loaded (HTTP ${response.status}).`,
      response.status,
    )
  }

  const parsed = parseRoleRequest(await readJson(response), viewerRole())
  if (!parsed) {
    throw new RequestApiError("The request response could not be read.", response.status)
  }
  return parsed
}

function detailFromBody(body: unknown): unknown {
  if (body && typeof body === "object" && "detail" in body) {
    return (body as { detail: unknown }).detail
  }
  return undefined
}

async function patchRequest(
  id: number,
  action: "assignment" | "note" | "status",
  body: Record<string, unknown>,
  field: ManagementField,
): Promise<RoleRequest> {
  if (!Number.isInteger(id) || id < 1) {
    throw new RequestApiError("Request not found", 404)
  }

  let response: Response
  try {
    response = await apiFetch(`/api/requests/${id}/${action}`, { method: "PATCH", json: body })
  } catch {
    throw new RequestApiError(
      "The change could not be sent. Check that the API is running, then try again.",
      null,
    )
  }

  if (response.status === 404) {
    throw new RequestApiError("Request not found", 404)
  }
  if (response.status === 401) {
    throw new RequestApiError(SESSION_EXPIRED_MESSAGE, 401)
  }
  if (response.status === 403) {
    throw new RequestApiError("You are not permitted to make this change.", 403)
  }
  if (response.status === 422) {
    const detail = managementErrorMessage(detailFromBody(await readJson(response)), field)
    throw new RequestApiError(detail, 422)
  }
  if (!response.ok) {
    throw new RequestApiError(
      `The change could not be saved (HTTP ${response.status}).`,
      response.status,
    )
  }

  const parsed = parseRoleRequest(await readJson(response), viewerRole())
  if (!parsed) {
    throw new RequestApiError("The server response could not be read.", response.status)
  }
  return parsed
}

export async function updateAssignment(
  id: number,
  assignedTo: RequestAssignee | null,
): Promise<RoleRequest> {
  return patchRequest(id, "assignment", { assigned_to: assignedTo }, "assigned_to")
}

export async function updateStatus(id: number, status: RequestStatus): Promise<RoleRequest> {
  return patchRequest(id, "status", { status }, "status")
}

export async function updateNote(
  id: number,
  clarificationNote: string | null,
): Promise<RoleRequest> {
  if (clarificationNote != null && noteExceedsLimit(clarificationNote)) {
    throw new RequestApiError(
      "Internal clarification note must be 2000 characters or fewer.",
      null,
    )
  }
  return patchRequest(
    id,
    "note",
    { clarification_note: normalizeClarificationNote(clarificationNote) },
    "clarification_note",
  )
}

export async function getActivity(
  id: number,
  signal?: AbortSignal,
): Promise<ActivityResponse> {
  if (!Number.isInteger(id) || id < 1) {
    throw new RequestApiError("Request not found", 404)
  }

  let response: Response
  try {
    response = await apiFetch(`/api/requests/${id}/activity`, { method: "GET", signal })
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new RequestApiError(
      "Activity could not be loaded. Check that the API is running, then try again.",
      null,
    )
  }

  if (response.status === 404) {
    throw new RequestApiError("Request not found", 404)
  }
  if (response.status === 401) {
    throw new RequestApiError(SESSION_EXPIRED_MESSAGE, 401)
  }
  if (response.status === 403) {
    throw new RequestApiError("You are not permitted to view this activity.", 403)
  }
  if (!response.ok) {
    throw new RequestApiError(
      `Activity could not be loaded (HTTP ${response.status}).`,
      response.status,
    )
  }

  const parsed = parseActivityResponse(await readJson(response), viewerRole())
  if (!parsed) {
    throw new RequestApiError("The activity response could not be read.", response.status)
  }
  return parsed
}
