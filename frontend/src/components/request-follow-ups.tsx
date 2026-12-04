import { useEffect, useRef, useState } from "react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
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
import type { UserRole } from "@/lib/auth"
import {
  FOLLOW_UP_DESCRIPTION_MAX_LENGTH,
  FOLLOW_UP_NOTE_MAX_LENGTH,
  cancelFollowUp,
  completeFollowUp,
  createFollowUp,
  formatDueDate,
  isCalendarDate,
  listFollowUpAssignees,
  listRequestFollowUps,
  updateFollowUp,
  type FollowUp,
  type FollowUpAssignee,
} from "@/lib/followups"
import { RequestApiError, formatRequestTimestamp, isAbortError } from "@/lib/requests"

type OperationalRole = Extract<UserRole, "staff" | "student_employee">

type Loaded = {
  requestId: number
  userId: number | null
  reload: number
  items: FollowUp[]
  assignees: FollowUpAssignee[]
  listError: string | null
  assigneeError: string | null
}

export function RequestFollowUps({
  requestId,
  role,
  userId,
  onChanged,
}: {
  requestId: number
  role: OperationalRole
  userId: number | null
  onChanged: () => void
}) {
  const [reload, setReload] = useState(0)
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [description, setDescription] = useState("")
  const [dueDate, setDueDate] = useState("")
  const [assigneeId, setAssigneeId] = useState("")
  const [createError, setCreateError] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editDescription, setEditDescription] = useState("")
  const [editDueDate, setEditDueDate] = useState("")
  const [editAssigneeId, setEditAssigneeId] = useState("")
  const [editError, setEditError] = useState<string | null>(null)
  const [noteById, setNoteById] = useState<Record<number, string>>({})
  const [actionError, setActionError] = useState<{ id: number; text: string } | null>(null)
  const [confirmId, setConfirmId] = useState<number | null>(null)
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const locks = useRef(new Set<string>())

  const ready =
    loaded?.requestId === requestId && loaded.userId === userId && loaded.reload === reload
      ? loaded
      : null

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const seenUser = userId
    const seenRequest = requestId
    const seenReload = reload
    const listPromise = listRequestFollowUps(seenRequest, controller.signal)
    const assigneePromise =
      role === "staff" ? listFollowUpAssignees(controller.signal) : Promise.resolve({ items: [] })
    Promise.allSettled([listPromise, assigneePromise]).then(([listResult, assigneeResult]) => {
      if (!active) {
        return
      }
      const listError =
        listResult.status === "rejected" ? messageFrom(listResult.reason, "list") : null
      if (listError === "expired") {
        return
      }
      const assigneeError =
        assigneeResult.status === "rejected" ? messageFrom(assigneeResult.reason, "assignees") : null
      if (assigneeError === "expired") {
        return
      }
      setLoaded({
        requestId: seenRequest,
        userId: seenUser,
        reload: seenReload,
        items: listResult.status === "fulfilled" ? listResult.value.items : [],
        assignees: assigneeResult.status === "fulfilled" ? assigneeResult.value.items : [],
        listError,
        assigneeError,
      })
    })
    return () => {
      active = false
      controller.abort()
    }
  }, [requestId, role, userId, reload])

  function tryLock(key: string): boolean {
    if (locks.current.has(key)) {
      return false
    }
    locks.current.add(key)
    setBusyKey(key)
    return true
  }

  function unlock(key: string) {
    locks.current.delete(key)
    setBusyKey((current) => (current === key ? null : current))
  }

  async function refreshAfterConflict() {
    setReload((current) => current + 1)
    onChanged()
  }

  async function submitCreate() {
    if (!tryLock("create")) {
      return
    }
    const problem = validateCreate(description, dueDate, assigneeId)
    if (problem) {
      setCreateError(problem)
      unlock("create")
      return
    }
    setCreateError(null)
    try {
      await createFollowUp(requestId, {
        assigned_user_id: Number(assigneeId),
        description: description.trim(),
        due_date: dueDate,
      })
      setDescription("")
      setDueDate("")
      setAssigneeId("")
      setReload((current) => current + 1)
      onChanged()
    } catch (error: unknown) {
      if (isConflict(error)) {
        setCreateError(error.message)
        await refreshAfterConflict()
      } else if (!isExpired(error)) {
        setCreateError(messageFrom(error, "save"))
      }
    } finally {
      unlock("create")
    }
  }

  function beginEdit(item: FollowUp) {
    setEditingId(item.id)
    setEditDescription(item.description)
    setEditDueDate(item.due_date)
    setEditAssigneeId(String(item.assigned_user_id))
    setEditError(null)
  }

  async function submitEdit(item: FollowUp) {
    const key = `edit-${item.id}`
    if (!tryLock(key)) {
      return
    }
    const problem = validateCreate(editDescription, editDueDate, editAssigneeId)
    if (problem) {
      setEditError(problem)
      unlock(key)
      return
    }
    setEditError(null)
    try {
      await updateFollowUp(item.id, {
        description: editDescription.trim(),
        due_date: editDueDate,
        assigned_user_id: Number(editAssigneeId),
      })
      setEditingId(null)
      setReload((current) => current + 1)
      onChanged()
    } catch (error: unknown) {
      if (isConflict(error)) {
        setEditError(error.message)
        await refreshAfterConflict()
      } else if (!isExpired(error)) {
        setEditError(messageFrom(error, "save"))
      }
    } finally {
      unlock(key)
    }
  }

  async function submitComplete(item: FollowUp) {
    const key = `complete-${item.id}`
    if (!tryLock(key)) {
      return
    }
    const note = noteById[item.id] ?? ""
    const problem = validateNote(note)
    if (problem) {
      setActionError({ id: item.id, text: problem })
      unlock(key)
      return
    }
    setActionError(null)
    try {
      await completeFollowUp(item.id, note.trim())
      setNoteById((current) => ({ ...current, [item.id]: "" }))
      setReload((current) => current + 1)
      onChanged()
    } catch (error: unknown) {
      if (isConflict(error)) {
        setActionError({ id: item.id, text: error.message })
        await refreshAfterConflict()
      } else if (!isExpired(error)) {
        setActionError({ id: item.id, text: messageFrom(error, "save") })
      }
    } finally {
      unlock(key)
    }
  }

  async function submitCancel(item: FollowUp) {
    const key = `cancel-${item.id}`
    if (!tryLock(key)) {
      return
    }
    setActionError(null)
    try {
      await cancelFollowUp(item.id)
      setConfirmId(null)
      setReload((current) => current + 1)
      onChanged()
    } catch (error: unknown) {
      if (isConflict(error)) {
        setActionError({ id: item.id, text: error.message })
        setConfirmId(null)
        await refreshAfterConflict()
      } else if (!isExpired(error)) {
        setActionError({ id: item.id, text: messageFrom(error, "save") })
      }
    } finally {
      unlock(key)
    }
  }

  const loading = ready == null
  const items = ready?.items ?? []
  const assignees = ready?.assignees ?? []
  const assigneeItems = assignees.map((person) => ({
    label: `${person.display_name} (${person.role === "staff" ? "Staff" : "Student employee"})`,
    value: String(person.id),
  }))

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 id="follow-ups-heading" className="text-base leading-snug font-medium">
            Follow-ups
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex flex-col gap-6" aria-labelledby="follow-ups-heading">
          {loading ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Spinner aria-hidden="true" />
              <p>Loading follow-ups</p>
            </div>
          ) : null}

          {ready?.listError ? (
            <Alert variant="destructive">
              <AlertTitle>Follow-ups unavailable</AlertTitle>
              <AlertDescription>
                <p>{ready.listError}</p>
                <div className="mt-3">
                  <Button type="button" variant="outline" onClick={() => setReload((current) => current + 1)}>
                    Retry follow-ups
                  </Button>
                </div>
              </AlertDescription>
            </Alert>
          ) : null}

          {ready && !ready.listError && items.length === 0 ? (
            <p className="text-sm text-muted-foreground">No follow-ups yet.</p>
          ) : null}

          {ready && !ready.listError
            ? items.map((item) => (
                <FollowUpCard
                  key={item.id}
                  item={item}
                  role={role}
                  assignees={assigneeItems}
                  editing={editingId === item.id}
                  editDescription={editDescription}
                  editDueDate={editDueDate}
                  editAssigneeId={editAssigneeId}
                  editError={editingId === item.id ? editError : null}
                  note={noteById[item.id] ?? ""}
                  actionError={actionError?.id === item.id ? actionError.text : null}
                  confirming={confirmId === item.id}
                  busyKey={busyKey}
                  onBeginEdit={() => beginEdit(item)}
                  onEditDescription={setEditDescription}
                  onEditDueDate={setEditDueDate}
                  onEditAssignee={setEditAssigneeId}
                  onSaveEdit={() => {
                    void submitEdit(item)
                  }}
                  onNote={(value) => {
                    setNoteById((current) => ({ ...current, [item.id]: value }))
                    setActionError(null)
                  }}
                  onComplete={() => {
                    void submitComplete(item)
                  }}
                  onAskCancel={() => setConfirmId(item.id)}
                  onKeep={() => setConfirmId(null)}
                  onConfirmCancel={() => {
                    void submitCancel(item)
                  }}
                />
              ))
            : null}

          {role === "staff" && ready && !ready.listError ? (
            <form
              className="flex flex-col gap-3 border-t pt-4"
              aria-busy={busyKey === "create"}
              onSubmit={(event) => {
                event.preventDefault()
                void submitCreate()
              }}
            >
              <h3 className="text-sm font-medium">Add a follow-up</h3>
              {ready.assigneeError ? (
                <Alert variant="destructive">
                  <AlertTitle>Assignees unavailable</AlertTitle>
                  <AlertDescription>
                    <p>{ready.assigneeError}</p>
                    <div className="mt-3">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setReload((current) => current + 1)}
                      >
                        Retry follow-ups
                      </Button>
                    </div>
                  </AlertDescription>
                </Alert>
              ) : (
                <>
                  <label className="flex flex-col gap-1.5 text-sm font-medium" htmlFor="follow-up-description">
                    Follow-up description
                    <Textarea
                      id="follow-up-description"
                      value={description}
                      rows={3}
                      disabled={busyKey === "create"}
                      maxLength={FOLLOW_UP_DESCRIPTION_MAX_LENGTH}
                      onChange={(event) => {
                        setDescription(event.target.value)
                        setCreateError(null)
                      }}
                    />
                  </label>
                  <p className="text-sm text-muted-foreground">
                    {description.trim().length} / {FOLLOW_UP_DESCRIPTION_MAX_LENGTH}. A past date is allowed.
                  </p>
                  <label className="flex flex-col gap-1.5 text-sm font-medium" htmlFor="follow-up-due-date">
                    Due date
                    <Input
                      id="follow-up-due-date"
                      type="date"
                      value={dueDate}
                      disabled={busyKey === "create"}
                      onChange={(event) => {
                        setDueDate(event.target.value)
                        setCreateError(null)
                      }}
                    />
                  </label>
                  <AssigneeField
                    id="follow-up-assignee"
                    label="Follow-up assignee"
                    value={assigneeId}
                    items={assigneeItems}
                    disabled={busyKey === "create" || assigneeItems.length === 0}
                    onChange={(value) => {
                      setAssigneeId(value)
                      setCreateError(null)
                    }}
                  />
                  <div>
                    <Button type="submit" disabled={busyKey === "create" || assigneeItems.length === 0}>
                      {busyKey === "create" ? "Adding follow-up…" : "Add follow-up"}
                    </Button>
                  </div>
                  {createError ? (
                    <p role="alert" className="text-sm text-destructive">
                      {createError}
                    </p>
                  ) : null}
                </>
              )}
            </form>
          ) : null}
        </div>
      </CardContent>
    </Card>
  )
}

function FollowUpCard({
  item,
  role,
  assignees,
  editing,
  editDescription,
  editDueDate,
  editAssigneeId,
  editError,
  note,
  actionError,
  confirming,
  busyKey,
  onBeginEdit,
  onEditDescription,
  onEditDueDate,
  onEditAssignee,
  onSaveEdit,
  onNote,
  onComplete,
  onAskCancel,
  onKeep,
  onConfirmCancel,
}: {
  item: FollowUp
  role: OperationalRole
  assignees: { label: string; value: string }[]
  editing: boolean
  editDescription: string
  editDueDate: string
  editAssigneeId: string
  editError: string | null
  note: string
  actionError: string | null
  confirming: boolean
  busyKey: string | null
  onBeginEdit: () => void
  onEditDescription: (value: string) => void
  onEditDueDate: (value: string) => void
  onEditAssignee: (value: string) => void
  onSaveEdit: () => void
  onNote: (value: string) => void
  onComplete: () => void
  onAskCancel: () => void
  onKeep: () => void
  onConfirmCancel: () => void
}) {
  const pending = item.status === "Pending"
  const staff = role === "staff"
  const editKey = `edit-${item.id}`
  const completeKey = `complete-${item.id}`
  const cancelKey = `cancel-${item.id}`
  return (
    <article className="flex flex-col gap-3 rounded-lg border p-3" aria-label={`Follow-up ${item.id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-medium">Follow-up {item.id}</h3>
        <Badge variant="outline">{item.status}</Badge>
        {item.is_overdue ? <Badge variant="destructive">Overdue</Badge> : null}
        {item.is_due_today ? <Badge>Due today</Badge> : null}
      </div>
      {editing ? (
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault()
            onSaveEdit()
          }}
        >
          <label className="flex flex-col gap-1.5 text-sm font-medium" htmlFor={`edit-description-${item.id}`}>
            Follow-up description
            <Textarea
              id={`edit-description-${item.id}`}
              value={editDescription}
              rows={3}
              disabled={busyKey === editKey}
              onChange={(event) => onEditDescription(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium" htmlFor={`edit-due-${item.id}`}>
            Due date
            <Input
              id={`edit-due-${item.id}`}
              type="date"
              value={editDueDate}
              disabled={busyKey === editKey}
              onChange={(event) => onEditDueDate(event.target.value)}
            />
          </label>
          <AssigneeField
            id={`edit-assignee-${item.id}`}
            label="Follow-up assignee"
            value={editAssigneeId}
            items={assignees}
            disabled={busyKey === editKey}
            onChange={onEditAssignee}
          />
          <Button type="submit" disabled={busyKey === editKey}>
            {busyKey === editKey ? "Saving follow-up…" : "Save follow-up"}
          </Button>
          {editError ? (
            <p role="alert" className="text-sm text-destructive">
              {editError}
            </p>
          ) : null}
        </form>
      ) : (
        <dl className="grid gap-2 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <dt className="text-sm text-muted-foreground">Description</dt>
            <dd className="text-sm whitespace-pre-wrap">{item.description}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Assignee</dt>
            <dd className="text-sm">{item.assignee_display_name ?? "Unknown assignee"}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Due date</dt>
            <dd className="text-sm">{formatDueDate(item.due_date)}</dd>
          </div>
          {item.completion_note ? (
            <div className="sm:col-span-2">
              <dt className="text-sm text-muted-foreground">Completion note</dt>
              <dd className="text-sm whitespace-pre-wrap">{item.completion_note}</dd>
            </div>
          ) : null}
          {item.completed_at ? (
            <div>
              <dt className="text-sm text-muted-foreground">Completed</dt>
              <dd className="text-sm">
                <time dateTime={item.completed_at}>{formatRequestTimestamp(item.completed_at)}</time>
              </dd>
            </div>
          ) : null}
        </dl>
      )}

      {pending && !editing && staff ? (
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" onClick={onBeginEdit} disabled={busyKey !== null}>
            Edit follow-up
          </Button>
          {confirming ? (
            <div className="flex flex-wrap items-center gap-2" role="group" aria-label={`Confirm cancel follow-up ${item.id}`}>
              <p className="text-sm">Cancel this follow-up?</p>
              <Button type="button" variant="destructive" disabled={busyKey === cancelKey} onClick={onConfirmCancel}>
                {busyKey === cancelKey ? "Cancelling follow-up…" : "Confirm cancel"}
              </Button>
              <Button type="button" variant="outline" onClick={onKeep} disabled={busyKey === cancelKey}>
                Keep follow-up
              </Button>
            </div>
          ) : (
            <Button type="button" variant="outline" onClick={onAskCancel} disabled={busyKey !== null}>
              Cancel follow-up
            </Button>
          )}
        </div>
      ) : null}

      {pending ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            onComplete()
          }}
        >
          <label className="flex flex-col gap-1.5 text-sm font-medium" htmlFor={`complete-note-${item.id}`}>
            Completion note
            <Textarea
              id={`complete-note-${item.id}`}
              value={note}
              rows={2}
              disabled={busyKey === completeKey}
              onChange={(event) => onNote(event.target.value)}
            />
          </label>
          <p className="text-sm text-muted-foreground">
            {note.trim().length} / {FOLLOW_UP_NOTE_MAX_LENGTH}
          </p>
          <div>
            <Button type="submit" disabled={busyKey === completeKey}>
              {busyKey === completeKey ? "Completing follow-up…" : "Complete follow-up"}
            </Button>
          </div>
        </form>
      ) : null}

      {actionError ? (
        <p role="alert" className="text-sm text-destructive">
          {actionError}
        </p>
      ) : null}
    </article>
  )
}

function AssigneeField({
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
        value={value === "" ? null : value}
        disabled={disabled}
        onValueChange={(next) => {
          if (typeof next === "string") {
            onChange(next)
          }
        }}
      >
        <SelectTrigger id={id} className="w-full" disabled={disabled}>
          <SelectValue placeholder="Choose an assignee" />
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

function validateCreate(description: string, dueDate: string, assigneeId: string): string | null {
  if (description.trim().length === 0) {
    return "Follow-up description is required."
  }
  if (description.trim().length > FOLLOW_UP_DESCRIPTION_MAX_LENGTH) {
    return `Follow-up description must be ${FOLLOW_UP_DESCRIPTION_MAX_LENGTH} characters or fewer.`
  }
  if (!isCalendarDate(dueDate)) {
    return "Due date must be a valid calendar date."
  }
  if (!/^\d+$/.test(assigneeId) || Number(assigneeId) < 1) {
    return "Follow-up assignee is required."
  }
  return null
}

function validateNote(note: string): string | null {
  if (note.trim().length === 0) {
    return "Completion note is required."
  }
  if (note.trim().length > FOLLOW_UP_NOTE_MAX_LENGTH) {
    return `Completion note must be ${FOLLOW_UP_NOTE_MAX_LENGTH} characters or fewer.`
  }
  return null
}

function isExpired(error: unknown): boolean {
  return error instanceof RequestApiError && error.status === 401
}

function isConflict(error: unknown): error is RequestApiError {
  return error instanceof RequestApiError && (error.status === 409 || error.status === 404)
}

function messageFrom(error: unknown, kind: "list" | "assignees" | "save"): string | "expired" {
  if (isAbortError(error)) {
    return "expired"
  }
  if (error instanceof RequestApiError) {
    if (error.status === 401) {
      return "expired"
    }
    if (error.message.trim()) {
      return error.message
    }
  }
  if (kind === "list") {
    return "Follow-ups could not be loaded. Check that the API is running, then try again."
  }
  if (kind === "assignees") {
    return "Assignees could not be loaded. Check that the API is running, then try again."
  }
  return "The follow-up could not be saved. Check that the API is running, then try again."
}
