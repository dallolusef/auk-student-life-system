import { apiBaseUrl } from "@/lib/api"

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

export type StoredRequest = RequestCreatePayload & {
  id: number
  status: string
  created_at: string
  updated_at: string
}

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
  items: StoredRequest[]
  total: number
  limit: number
  offset: number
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

function isStoredRequest(value: unknown): value is StoredRequest {
  if (!value || typeof value !== "object") {
    return false
  }
  const record = value as Record<string, unknown>
  return (
    typeof record.id === "number" &&
    Number.isInteger(record.id) &&
    typeof record.status === "string" &&
    typeof record.student_name === "string" &&
    typeof record.student_id === "string" &&
    typeof record.student_contact === "string" &&
    typeof record.category === "string" &&
    typeof record.subject === "string" &&
    typeof record.description === "string" &&
    typeof record.created_at === "string" &&
    typeof record.updated_at === "string"
  )
}

export async function createRequest(
  payload: RequestCreatePayload,
): Promise<StoredRequest> {
  const body: RequestCreatePayload = {
    student_name: payload.student_name,
    student_id: payload.student_id,
    student_contact: payload.student_contact,
    category: payload.category,
    subject: payload.subject,
    description: payload.description,
  }

  let response: Response
  try {
    response = await fetch(`${apiBaseUrl()}/api/requests`, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    })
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
  if (!isStoredRequest(parsed)) {
    throw new RequestSubmissionError(
      "The server response was missing the request id. Your entries are still in the form.",
      response.status,
    )
  }
  return parsed
}

function isRequestListResponse(value: unknown): value is RequestListResponse {
  if (!value || typeof value !== "object") {
    return false
  }
  const record = value as Record<string, unknown>
  return (
    Array.isArray(record.items) &&
    record.items.every(isStoredRequest) &&
    typeof record.total === "number" &&
    Number.isInteger(record.total) &&
    typeof record.limit === "number" &&
    Number.isInteger(record.limit) &&
    typeof record.offset === "number" &&
    Number.isInteger(record.offset)
  )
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
    response = await fetch(
      `${apiBaseUrl()}/api/requests${queryString ? `?${queryString}` : ""}`,
      {
        method: "GET",
        headers: { Accept: "application/json" },
        signal,
      },
    )
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new RequestApiError(
      "The request list could not be loaded. Check that the API is running, then try again.",
      null,
    )
  }

  if (!response.ok) {
    throw new RequestApiError(
      `The request list could not be loaded (HTTP ${response.status}).`,
      response.status,
    )
  }

  const parsed = await readJson(response)
  if (!isRequestListResponse(parsed)) {
    throw new RequestApiError(
      "The request list response could not be read.",
      response.status,
    )
  }
  return parsed
}

export async function getRequest(
  id: number,
  signal?: AbortSignal,
): Promise<StoredRequest> {
  if (!Number.isInteger(id) || id < 1) {
    throw new RequestApiError("Request not found", 404)
  }

  let response: Response
  try {
    response = await fetch(`${apiBaseUrl()}/api/requests/${id}`, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal,
    })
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
  if (!response.ok) {
    throw new RequestApiError(
      `This request could not be loaded (HTTP ${response.status}).`,
      response.status,
    )
  }

  const parsed = await readJson(response)
  if (!isStoredRequest(parsed)) {
    throw new RequestApiError("The request response could not be read.", response.status)
  }
  return parsed
}
