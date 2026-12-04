import { useEffect, useRef, useState } from "react"
import { Link, useLocation, useParams } from "react-router-dom"
import { ArrowLeftIcon, FileQuestionIcon } from "lucide-react"

import { useAuth } from "@/components/auth-state"
import { NotPermitted } from "@/components/not-permitted"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import {
  CLARIFICATION_NOTE_MAX_LENGTH,
  REQUEST_ASSIGNEES,
  REQUEST_STATUSES,
  RequestApiError,
  UNASSIGNED_ASSIGNEE_VALUE,
  activityRecordedBy,
  describeActivityEvent,
  formatAssignee,
  formatRequestTimestamp,
  getActivity,
  getRequest,
  hasAssignment,
  isAbortError,
  isFollowUpActivityType,
  isRequestAssignee,
  isRequestStatus,
  isStaffRequest,
  noteExceedsLimit,
  parseRequestId,
  updateAssignment,
  updateNote,
  updateStatus,
  type ActivityResponse,
  type RequestAssignee,
  type RequestStatus,
  type RoleRequest,
} from "@/lib/requests"
import { canAssignRequest, canChangeStatus, canEditNote } from "@/lib/auth"
import { RequestFollowUps } from "@/components/request-follow-ups"

type DetailView =
  | { status: "loading" }
  | { status: "ready"; request: RoleRequest }
  | { status: "not-found" }
  | { status: "forbidden" }
  | { status: "error"; message: string }

export function RequestDetailPage() {
  const params = useParams()
  const location = useLocation()
  const { user } = useAuth()
  const id = parseRequestId(params.id)
  const backTo = listPathFromState(location.state)
  const [retry, setRetry] = useState(0)
  const [loaded, setLoaded] = useState<{
    id: number
    retry: number
    view: Exclude<DetailView, { status: "loading" }>
  } | null>(null)
  const view: DetailView =
    id == null
      ? { status: "not-found" }
      : loaded?.id === id && loaded.retry === retry
        ? loaded.view
        : { status: "loading" }

  useEffect(() => {
    if (id == null) {
      return
    }
    const controller = new AbortController()
    let active = true
    const requestId = id
    getRequest(requestId, controller.signal)
      .then((request) => {
        if (active) {
          setLoaded({ id: requestId, retry, view: { status: "ready", request } })
        }
      })
      .catch((error: unknown) => {
        if (!active || isAbortError(error)) {
          return
        }
        if (error instanceof RequestApiError && error.status === 401) {
          return
        }
        if (error instanceof RequestApiError && error.status === 404) {
          setLoaded({ id: requestId, retry, view: { status: "not-found" } })
          return
        }
        if (error instanceof RequestApiError && error.status === 403) {
          setLoaded({ id: requestId, retry, view: { status: "forbidden" } })
          return
        }
        const message =
          error instanceof RequestApiError
            ? error.message
            : "This request could not be loaded. Check that the API is running, then try again."
        setLoaded({ id: requestId, retry, view: { status: "error", message } })
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [id, retry])

  return (
    <section className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <div>
        <Link
          to={backTo}
          className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeftIcon className="size-4" />
          {user?.role === "student" ? "Back to my requests" : "Back to requests"}
        </Link>
      </div>

      {view.status === "loading" ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner aria-hidden="true" />
          <p>Loading request</p>
        </div>
      ) : null}

      {view.status === "forbidden" ? (
        <NotPermitted description="Your account cannot view this request." />
      ) : null}

      {view.status === "not-found" ? (
        <Empty className="border bg-card">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FileQuestionIcon />
            </EmptyMedia>
            <EmptyTitle>
              <h1 className="font-heading text-lg font-medium tracking-tight">
                Request not found
              </h1>
            </EmptyTitle>
            <EmptyDescription>
              There is no request with this id in the local database.
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : null}

      {view.status === "error" ? (
        <div className="flex flex-col gap-4">
          <h1 className="font-heading text-2xl font-medium tracking-tight">
            Could not load this request
          </h1>
          <Alert variant="destructive">
            <AlertTitle>Request unavailable</AlertTitle>
            <AlertDescription>
              <p>{view.message}</p>
              <div className="mt-3">
                <Button type="button" variant="outline" onClick={() => setRetry((current) => current + 1)}>
                  Retry
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        </div>
      ) : null}

      {view.status === "ready" ? (
        <RequestRecord key={view.request.id} request={view.request} />
      ) : null}
    </section>
  )
}

function listPathFromState(state: unknown): string {
  if (!state || typeof state !== "object" || !("listSearch" in state)) {
    return "/requests"
  }
  const search = (state as { listSearch: unknown }).listSearch
  if (typeof search !== "string" || search === "") {
    return "/requests"
  }
  if (!search.startsWith("?") || /[\r\n\\]/.test(search)) {
    return "/requests"
  }
  return `/requests${search}`
}

type Feedback = { tone: "success" | "error"; text: string } | null

type ActivityView =
  | { status: "loading" }
  | { status: "ready"; data: ActivityResponse }
  | { status: "error"; message: string }

const ASSIGNEE_ITEMS = [
  { label: "Unassigned", value: UNASSIGNED_ASSIGNEE_VALUE },
  ...REQUEST_ASSIGNEES.map((name) => ({ label: name, value: name })),
]

const STATUS_ITEMS = REQUEST_STATUSES.map((status) => ({
  label: status,
  value: status,
}))

function assigneeFromSelect(value: string): RequestAssignee | null {
  return isRequestAssignee(value) ? value : null
}

function assignmentSuccess(
  previous: RequestAssignee | null,
  next: RequestAssignee | null,
): string {
  if (next == null) {
    return "Assignment cleared."
  }
  if (previous != null && previous !== next) {
    return `Reassigned to ${next}.`
  }
  return `Assigned to ${next}.`
}

function messageFromUnknown(error: unknown): string {
  if (error instanceof RequestApiError) {
    return error.message
  }
  return "The change could not be sent. Check that the API is running, then try again."
}

function RequestRecord({ request: initialRequest }: { request: RoleRequest }) {
  const { user } = useAuth()
  const role = user?.role ?? "student"
  const allowAssign = canAssignRequest(role) && hasAssignment(initialRequest)
  const allowStatus = canChangeStatus(role) && isStaffRequest(initialRequest)
  const allowNote = canEditNote(role) && isStaffRequest(initialRequest)
  const [request, setRequest] = useState(initialRequest)
  const [assigneeValue, setAssigneeValue] = useState(
    hasAssignment(initialRequest) ? (initialRequest.assigned_to ?? UNASSIGNED_ASSIGNEE_VALUE) : UNASSIGNED_ASSIGNEE_VALUE,
  )
  const [statusValue, setStatusValue] = useState<RequestStatus>(initialRequest.status)
  const [note, setNote] = useState(
    isStaffRequest(initialRequest) ? (initialRequest.clarification_note ?? "") : "",
  )
  const [assignmentSaving, setAssignmentSaving] = useState(false)
  const [statusSaving, setStatusSaving] = useState(false)
  const [noteAction, setNoteAction] = useState<"save" | "clear" | null>(null)
  const [assignmentFeedback, setAssignmentFeedback] = useState<Feedback>(null)
  const [statusFeedback, setStatusFeedback] = useState<Feedback>(null)
  const [noteFeedback, setNoteFeedback] = useState<Feedback>(null)
  const [activityVersion, setActivityVersion] = useState(0)
  const assignmentLock = useRef(false)
  const statusLock = useRef(false)
  const noteLock = useRef(false)

  async function saveAssignment() {
    if (assignmentLock.current) {
      return
    }
    assignmentLock.current = true
    setAssignmentSaving(true)
    setAssignmentFeedback(null)
    const previousStatus = request.status
    const previousAssignee = hasAssignment(request) ? request.assigned_to : null
    try {
      const updated = await updateAssignment(request.id, assigneeFromSelect(assigneeValue))
      if (!hasAssignment(updated)) {
        setAssignmentFeedback({ tone: "error", text: "The server response could not be read." })
        return
      }
      setRequest(updated)
      setAssigneeValue(updated.assigned_to ?? UNASSIGNED_ASSIGNEE_VALUE)
      setStatusValue((current) => (current === previousStatus ? updated.status : current))
      setAssignmentFeedback({
        tone: "success",
        text: assignmentSuccess(previousAssignee, updated.assigned_to),
      })
      setActivityVersion((version) => version + 1)
    } catch (error: unknown) {
      setAssignmentFeedback({ tone: "error", text: messageFromUnknown(error) })
    } finally {
      assignmentLock.current = false
      setAssignmentSaving(false)
    }
  }

  async function saveStatus() {
    if (statusLock.current || !isRequestStatus(statusValue)) {
      return
    }
    statusLock.current = true
    setStatusSaving(true)
    setStatusFeedback(null)
    const previousAssignee = hasAssignment(request) ? request.assigned_to : null
    try {
      const updated = await updateStatus(request.id, statusValue)
      if (!isStaffRequest(updated)) {
        setStatusFeedback({ tone: "error", text: "The server response could not be read." })
        return
      }
      setRequest(updated)
      setStatusValue(updated.status)
      setAssigneeValue((current) =>
        assigneeFromSelect(current) === previousAssignee
          ? (updated.assigned_to ?? UNASSIGNED_ASSIGNEE_VALUE)
          : current,
      )
      setStatusFeedback({ tone: "success", text: `Status updated to ${updated.status}.` })
      setActivityVersion((version) => version + 1)
    } catch (error: unknown) {
      setStatusFeedback({ tone: "error", text: messageFromUnknown(error) })
    } finally {
      statusLock.current = false
      setStatusSaving(false)
    }
  }

  async function saveNote() {
    if (noteLock.current) {
      return
    }
    if (noteExceedsLimit(note)) {
      setNoteFeedback({
        tone: "error",
        text: "Internal clarification note must be 2000 characters or fewer.",
      })
      return
    }
    noteLock.current = true
    setNoteAction("save")
    setNoteFeedback(null)
    try {
      const updated = await updateNote(request.id, note)
      if (!isStaffRequest(updated)) {
        setNoteFeedback({ tone: "error", text: "The server response could not be read." })
        return
      }
      setRequest(updated)
      setNote(updated.clarification_note ?? "")
      setNoteFeedback({
        tone: "success",
        text: updated.clarification_note == null ? "Note cleared." : "Note saved.",
      })
      setActivityVersion((version) => version + 1)
    } catch (error: unknown) {
      setNoteFeedback({ tone: "error", text: messageFromUnknown(error) })
    } finally {
      noteLock.current = false
      setNoteAction(null)
    }
  }

  async function clearNote() {
    if (noteLock.current) {
      return
    }
    noteLock.current = true
    setNoteAction("clear")
    setNoteFeedback(null)
    try {
      const updated = await updateNote(request.id, null)
      if (!isStaffRequest(updated)) {
        setNoteFeedback({ tone: "error", text: "The server response could not be read." })
        return
      }
      setRequest(updated)
      setNote("")
      setNoteFeedback({ tone: "success", text: "Note cleared." })
      setActivityVersion((version) => version + 1)
    } catch (error: unknown) {
      setNoteFeedback({ tone: "error", text: messageFromUnknown(error) })
    } finally {
      noteLock.current = false
      setNoteAction(null)
    }
  }

  const noteOverLimit = noteExceedsLimit(note)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="font-heading text-2xl font-medium tracking-tight">
            Request {request.id}
          </h1>
          <Badge>{request.status}</Badge>
        </div>
        <p className="text-sm text-muted-foreground">{request.category}</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>
            <h2 className="text-base leading-snug font-medium">{request.subject}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm whitespace-pre-wrap">{request.description}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>
            <h2 className="text-base leading-snug font-medium">Details</h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-4 sm:grid-cols-2">
            <Field label="Request ID" value={String(request.id)} />
            <div className="flex flex-col gap-1">
              <dt className="text-sm text-muted-foreground">Status</dt>
              <dd>
                <Badge variant="outline">{request.status}</Badge>
              </dd>
            </div>
            <Field label="Category" value={request.category} />
            {hasAssignment(request) ? (
              <Field label="Assigned To" value={formatAssignee(request.assigned_to)} />
            ) : null}
            {hasAssignment(request) && request.assignee_display_name ? (
              <Field label="Assignee display name" value={request.assignee_display_name} />
            ) : null}
            <Field label="Student name" value={request.student_name} />
            <Field label="Student ID" value={request.student_id} mono />
            <Field label="Student contact" value={request.student_contact} />
            <Timestamp label="Created" value={request.created_at} />
            <Timestamp label="Updated" value={request.updated_at} />
          </dl>
        </CardContent>
      </Card>

      {allowAssign || allowStatus || allowNote ? (
      <Card>
        <CardHeader>
          <CardTitle>
            <h2
              id="request-management-heading"
              className="text-base leading-snug font-medium"
            >
              Request Management
            </h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-col gap-6" aria-labelledby="request-management-heading">
            <p className="text-sm text-muted-foreground">
              {allowStatus
                ? "Each change is saved on its own. Assigning an unassigned New request sets the status to In Progress."
                : "Save assignment on its own. Assigning an unassigned New request sets the status to In Progress."}
            </p>

            {allowAssign ? (
            <form
              className="flex flex-col gap-3"
              aria-busy={assignmentSaving}
              onSubmit={(event) => {
                event.preventDefault()
                void saveAssignment()
              }}
            >
              <ManagementSelect
                id="request-assignee"
                label="Assigned To"
                value={assigneeValue}
                items={ASSIGNEE_ITEMS}
                disabled={assignmentSaving}
                onChange={setAssigneeValue}
              />
              <div>
                <Button type="submit" disabled={assignmentSaving}>
                  {assignmentSaving ? "Saving assignment…" : "Save assignment"}
                </Button>
              </div>
              <FeedbackLine feedback={assignmentFeedback} />
            </form>
            ) : null}

            {allowStatus ? (
            <form
              className="flex flex-col gap-3"
              aria-busy={statusSaving}
              onSubmit={(event) => {
                event.preventDefault()
                void saveStatus()
              }}
            >
              <ManagementSelect
                id="request-status-update"
                label="Request Status"
                value={statusValue}
                items={STATUS_ITEMS}
                disabled={statusSaving}
                onChange={(next) => {
                  if (isRequestStatus(next)) {
                    setStatusValue(next)
                  }
                }}
              />
              <div>
                <Button type="submit" disabled={statusSaving}>
                  {statusSaving ? "Saving status…" : "Save status"}
                </Button>
              </div>
              <FeedbackLine feedback={statusFeedback} />
            </form>
            ) : null}

            {allowNote ? (
            <form
              className="flex flex-col gap-3"
              aria-busy={noteAction !== null}
              onSubmit={(event) => {
                event.preventDefault()
                void saveNote()
              }}
            >
              <div className="flex flex-col gap-1.5">
                <label htmlFor="request-note" className="text-sm font-medium">
                  Internal Clarification Note
                </label>
                <Textarea
                  id="request-note"
                  name="clarification_note"
                  value={note}
                  rows={5}
                  disabled={noteAction !== null}
                  autoComplete="off"
                  aria-invalid={noteOverLimit || noteFeedback?.tone === "error" ? true : undefined}
                  aria-describedby="request-note-help request-note-count"
                  onChange={(event) => {
                    setNote(event.target.value)
                    setNoteFeedback(null)
                  }}
                />
                <p id="request-note-help" className="text-sm text-muted-foreground">
                  Optional. Maximum 2000 characters. Staff only. Students and
                  student employees do not receive this note.
                </p>
                <p
                  id="request-note-count"
                  className={
                    noteOverLimit ? "text-sm text-destructive" : "text-sm text-muted-foreground"
                  }
                >
                  {note.length} / {CLARIFICATION_NOTE_MAX_LENGTH}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button type="submit" disabled={noteAction !== null || noteOverLimit}>
                  {noteAction === "save" ? "Saving note…" : "Save note"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={noteAction !== null}
                  onClick={() => {
                    void clearNote()
                  }}
                >
                  {noteAction === "clear" ? "Saving note…" : "Clear note"}
                </Button>
              </div>
              {noteOverLimit ? (
                <p role="alert" className="text-sm text-destructive">
                  Internal clarification note must be 2000 characters or fewer.
                </p>
              ) : (
                <FeedbackLine feedback={noteFeedback} />
              )}
            </form>
            ) : null}
          </div>
        </CardContent>
      </Card>
      ) : null}

      {role !== "student" ? (
        <RequestFollowUps
          requestId={request.id}
          role={role}
          userId={user?.id ?? null}
          onChanged={() => setActivityVersion((version) => version + 1)}
        />
      ) : null}

      <ActivityHistory requestId={request.id} version={activityVersion} />
    </div>
  )
}

function ManagementSelect({
  id,
  label,
  value,
  items,
  disabled,
  onChange,
}: {
  id: string
  label: string
  value: string
  items: { label: string; value: string }[]
  disabled: boolean
  onChange: (value: string) => void
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <Select
        items={items}
        value={value}
        disabled={disabled}
        onValueChange={(next) => {
          if (typeof next === "string") {
            onChange(next)
          }
        }}
      >
        <SelectTrigger id={id} className="w-full" disabled={disabled}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent alignItemWithTrigger={false}>
          <SelectGroup>
            {items.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </div>
  )
}

function FeedbackLine({ feedback }: { feedback: Feedback }) {
  if (!feedback) {
    return <p className="sr-only" aria-live="polite" />
  }
  const isError = feedback.tone === "error"
  return (
    <p
      role={isError ? "alert" : "status"}
      aria-live={isError ? "assertive" : "polite"}
      className={isError ? "text-sm text-destructive" : "text-sm text-muted-foreground"}
    >
      {feedback.text}
    </p>
  )
}

function ActivityHistory({ requestId, version }: { requestId: number; version: number }) {
  const [reload, setReload] = useState(0)
  const [loaded, setLoaded] = useState<{
    requestId: number
    version: number
    reload: number
    view: Exclude<ActivityView, { status: "loading" }>
  } | null>(null)
  const view: ActivityView =
    loaded?.requestId === requestId && loaded.version === version && loaded.reload === reload
      ? loaded.view
      : { status: "loading" }

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    getActivity(requestId, controller.signal)
      .then((data) => {
        if (active) {
          setLoaded({ requestId, version, reload, view: { status: "ready", data } })
        }
      })
      .catch((error: unknown) => {
        if (!active || isAbortError(error)) {
          return
        }
        if (error instanceof RequestApiError && error.status === 401) {
          return
        }
        const message =
          error instanceof RequestApiError
            ? error.message
            : "Activity could not be loaded. Check that the API is running, then try again."
        setLoaded({ requestId, version, reload, view: { status: "error", message } })
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [requestId, version, reload])

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 id="activity-history-heading" className="text-base leading-snug font-medium">
            Activity History
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div data-testid="activity-history" aria-labelledby="activity-history-heading">
          {view.status === "loading" ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Spinner aria-hidden="true" />
              <p>Loading activity</p>
            </div>
          ) : null}

          {view.status === "error" ? (
            <Alert variant="destructive">
              <AlertTitle>Activity unavailable</AlertTitle>
              <AlertDescription>
                <p>{view.message}</p>
                <div className="mt-3">
                  <Button type="button" variant="outline" onClick={() => setReload((current) => current + 1)}>
                    Retry activity
                  </Button>
                </div>
              </AlertDescription>
            </Alert>
          ) : null}

          {view.status === "ready" && view.data.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">No activity recorded for this request.</p>
          ) : null}

          {view.status === "ready" && view.data.items.length > 0 ? (
            <ol aria-label="Activity history" className="flex flex-col gap-4">
              {view.data.items.map((event) => {
                const actor = activityRecordedBy(event)
                const showValues = !isFollowUpActivityType(event.event_type)
                return (
                  <li key={event.id} className="flex flex-col gap-1 border-b pb-4 last:border-b-0">
                    <p className="text-sm font-medium">{describeActivityEvent(event)}</p>
                    {showValues && event.previous_value != null ? (
                      <p className="text-sm">
                        <span className="text-muted-foreground">Previous value: </span>
                        {event.previous_value}
                      </p>
                    ) : null}
                    {showValues && event.new_value != null ? (
                      <p className="text-sm">
                        <span className="text-muted-foreground">New value: </span>
                        {event.new_value}
                      </p>
                    ) : null}
                    <p className="text-sm text-muted-foreground">
                      <time dateTime={event.created_at}>{formatRequestTimestamp(event.created_at)}</time>
                    </p>
                    {actor ? <p className="text-xs text-muted-foreground">{actor}</p> : null}
                  </li>
                )
              })}
            </ol>
          ) : null}
        </div>
      </CardContent>
    </Card>
  )
}

function Field({
  label,
  value,
  mono = false,
}: {
  label: string
  value: string
  mono?: boolean
}) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className={mono ? "font-mono text-sm break-all" : "text-sm break-words"}>
        {value}
      </dd>
    </div>
  )
}

function Timestamp({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="text-sm">
        <time dateTime={value}>{formatRequestTimestamp(value)}</time>
      </dd>
    </div>
  )
}
