import { describe, expect, it, vi } from "vitest"

import { bindApiSession } from "@/lib/api"
import {
  CLARIFICATION_NOTE_MAX_LENGTH,
  EMPTY_REQUEST_FORM,
  FIELD_LIMITS,
  REQUEST_ASSIGNEES,
  SEARCH_MAX_LENGTH,
  activityActorLabel,
  describeActivityEvent,
  fieldErrorsFromDetail,
  formatAssignee,
  createRequest,
  getActivity,
  getRequest,
  hasAssignment,
  isStaffRequest,
  listRequests,
  managementErrorMessage,
  parseActivityEvent,
  parseRequestId,
  parseRequestListParams,
  parseRoleRequest,
  toCreatePayload,
  updateAssignment,
  updateNote,
  updateStatus,
  validateRequestForm,
  type RequestFormValues,
} from "@/lib/requests"

const valid: RequestFormValues = {
  student_name: " Fictional Student ",
  student_id: " 00012345 ",
  student_contact: " fictional.student@example.test ",
  category: "General Student Life Inquiries",
  subject: " Question about a campus club fair ",
  description: " First line.\n\nSecond line. ",
}

describe("validateRequestForm", () => {
  it("rejects empty required fields", () => {
    const errors = validateRequestForm(EMPTY_REQUEST_FORM)
    expect(errors.student_name).toBe("Student name is required.")
    expect(errors.student_id).toBe("Student ID is required.")
    expect(errors.student_contact).toBe("Student contact is required.")
    expect(errors.category).toBe("Select a category.")
    expect(errors.subject).toBe("Subject is required.")
    expect(errors.description).toBe("Description is required.")
  })

  it("rejects whitespace-only values", () => {
    const errors = validateRequestForm({
      student_name: "   ",
      student_id: "\t",
      student_contact: " \n ",
      category: "   ",
      subject: "  ",
      description: "   ",
    })
    expect(errors.student_name).toBe("Student name cannot be only spaces.")
    expect(errors.student_id).toBe("Student ID cannot be only spaces.")
    expect(errors.student_contact).toBe("Student contact cannot be only spaces.")
    expect(errors.category).toBe("Category cannot be only spaces.")
    expect(errors.subject).toBe("Subject cannot be only spaces.")
    expect(errors.description).toBe("Description cannot be only spaces.")
  })

  it("enforces maximum lengths after trimming", () => {
    const errors = validateRequestForm({
      ...valid,
      student_name: ` ${"a".repeat(FIELD_LIMITS.student_name + 1)} `,
      student_id: "1".repeat(FIELD_LIMITS.student_id + 1),
      student_contact: "c".repeat(FIELD_LIMITS.student_contact + 1),
      subject: "s".repeat(FIELD_LIMITS.subject + 1),
      description: "d".repeat(FIELD_LIMITS.description + 1),
    })
    expect(errors.student_name).toMatch(/200/)
    expect(errors.student_id).toMatch(/32/)
    expect(errors.student_contact).toMatch(/254/)
    expect(errors.subject).toMatch(/200/)
    expect(errors.description).toMatch(/4000/)
  })

  it("accepts a trimmed value at the maximum length", () => {
    expect(
      validateRequestForm({
        ...valid,
        student_name: "n".repeat(FIELD_LIMITS.student_name),
        description: "d".repeat(FIELD_LIMITS.description),
      }),
    ).toEqual({})
  })
})

describe("toCreatePayload", () => {
  it("sends only the six accepted fields and keeps internal spacing", () => {
    const payload = toCreatePayload(valid)
    expect(Object.keys(payload).sort()).toEqual([
      "category",
      "description",
      "student_contact",
      "student_id",
      "student_name",
      "subject",
    ])
    expect(payload).toEqual({
      student_name: "Fictional Student",
      student_id: "00012345",
      student_contact: "fictional.student@example.test",
      category: "General Student Life Inquiries",
      subject: "Question about a campus club fair",
      description: "First line.\n\nSecond line.",
    })
  })
})

describe("parseRequestListParams", () => {
  it("reads filters and a page, and drops malformed values", () => {
    expect(
      parseRequestListParams(
        new URLSearchParams(
          "q=%20%20fair%20&category=Student+Employment&status=Pending&page=3",
        ),
      ),
    ).toEqual({
      q: "fair",
      category: "Student Employment",
      status: "Pending",
      page: 3,
    })

    const malformed = parseRequestListParams(
      new URLSearchParams({
        q: "x".repeat(SEARCH_MAX_LENGTH + 1),
        category: "Housing",
        status: "Closed",
        page: "-2",
      }),
    )
    expect(malformed).toEqual({ q: "", category: "", status: "", page: 1 })
    expect(parseRequestId("12")).toBe(12)
    expect(parseRequestId("abc")).toBeNull()
    expect(parseRequestId("0")).toBeNull()
  })
})

describe("fieldErrorsFromDetail", () => {
  it("maps a FastAPI 422 location onto the matching field", () => {
    const parsed = fieldErrorsFromDetail([
      {
        type: "string_too_long",
        loc: ["body", "student_name"],
        msg: "String should have at most 200 characters",
      },
    ])
    expect(parsed.fieldErrors.student_name).toMatch(/200/)
    expect(parsed.summary).toMatch(/highlighted fields/)
  })
})

const apiRequest = {
  id: 4,
  student_name: "Fictional Student",
  student_id: "00012345",
  student_contact: "fictional.student@example.test",
  category: "General Student Life Inquiries",
  subject: "Question about a campus club fair",
  description: "Fictional description.",
  status: "New",
  assigned_to: null,
  assignee_display_name: null,
  owner_user_id: null,
  clarification_note: null,
  created_at: "2026-11-09T10:12:01.313455Z",
  updated_at: "2026-11-09T10:12:01.313455Z",
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

describe("request management client", () => {
  it("keeps one assignee list and describes activity without naming a person", () => {
    expect([...REQUEST_ASSIGNEES]).toEqual([
      "Hessa",
      "Fay",
      "Zainah Zakarneh",
      "Anas",
      "Mohammed",
      "Nouriah",
    ])
    expect(formatAssignee(null)).toBe("Unassigned")
    expect(formatAssignee("Fay")).toBe("Fay")
    expect(
      describeActivityEvent({
        event_type: "created",
        previous_value: null,
        new_value: "New",
      }),
    ).toBe("Request created")
    expect(
      describeActivityEvent({
        event_type: "assignment_changed",
        previous_value: null,
        new_value: "Hessa",
      }),
    ).toBe("Assigned to Hessa")
    expect(
      describeActivityEvent({
        event_type: "assignment_changed",
        previous_value: "Hessa",
        new_value: "Nouriah",
      }),
    ).toBe("Reassigned from Hessa to Nouriah")
    expect(
      describeActivityEvent({
        event_type: "assignment_changed",
        previous_value: "Fay",
        new_value: null,
      }),
    ).toBe("Unassigned (was Fay)")
    expect(
      describeActivityEvent({
        event_type: "status_changed",
        previous_value: "New",
        new_value: "In Progress",
      }),
    ).toBe("Status changed from New to In Progress")
    expect(activityActorLabel("demo-system")).toBe("Recorded by demo system")
    expect(activityActorLabel("demo-system")).not.toBe("demo-system")
    expect(activityActorLabel("Hessa")).toBeNull()
  })

  it("maps management 422 details to readable messages", () => {
    expect(
      managementErrorMessage(
        [{ type: "enum", loc: ["body", "assigned_to"], msg: "Input should be 'Hessa'" }],
        "assigned_to",
      ),
    ).toBe("Choose Unassigned or one of the listed employees.")
    expect(
      managementErrorMessage(
        [{ type: "literal_error", loc: ["body", "status"], msg: "Input should be 'New'" }],
        "status",
      ),
    ).toBe("Choose one of the five request statuses.")
    expect(
      managementErrorMessage(
        [
          {
            type: "value_error",
            loc: ["body", "clarification_note"],
            msg: "Value error, clarification_note must be at most 2000 characters",
          },
        ],
        "clarification_note",
      ),
    ).toBe("Internal clarification note must be 2000 characters or fewer.")
    expect(managementErrorMessage("Request not found", "assigned_to")).toBe("Request not found")
  })

  it("patches assignment, status, and note, and rejects an over-long note locally", async () => {
    bindApiSession({
      csrfToken: "csrf-test-token",
      role: "staff",
      onUnauthorized: () => {},
    })
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as Record<string, unknown>
      if ("assigned_to" in body) {
        return json({
          ...apiRequest,
          assigned_to: body.assigned_to,
          status: body.assigned_to == null ? "Pending" : "In Progress",
        })
      }
      if ("status" in body) {
        return json({ ...apiRequest, status: body.status })
      }
      return json({ ...apiRequest, clarification_note: body.clarification_note })
    })
    vi.stubGlobal("fetch", fetchMock)

    const assigned = await updateAssignment(4, "Hessa")
    if (!hasAssignment(assigned)) {
      throw new Error("expected assignment fields")
    }
    expect(assigned.assigned_to).toBe("Hessa")
    expect(assigned.status).toBe("In Progress")
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/requests/4/assignment",
      expect.objectContaining({
        method: "PATCH",
        credentials: "include",
        headers: expect.objectContaining({ "X-CSRF-Token": "csrf-test-token" }),
        body: JSON.stringify({ assigned_to: "Hessa" }),
      }),
    )

    const cleared = await updateAssignment(4, null)
    if (!hasAssignment(cleared)) {
      throw new Error("expected assignment fields")
    }
    expect(cleared.assigned_to).toBeNull()
    expect(JSON.parse(String(fetchMock.mock.calls[1]?.[1]?.body))).toEqual({ assigned_to: null })

    const status = await updateStatus(4, "Resolved")
    expect(status.status).toBe("Resolved")
    expect(JSON.parse(String(fetchMock.mock.calls[2]?.[1]?.body))).toEqual({ status: "Resolved" })

    const noted = await updateNote(4, "  Fictional staff note  ")
    if (!isStaffRequest(noted)) {
      throw new Error("expected a staff request")
    }
    expect(noted.clarification_note).toBe("Fictional staff note")
    expect(JSON.parse(String(fetchMock.mock.calls[3]?.[1]?.body))).toEqual({
      clarification_note: "Fictional staff note",
    })

    const blank = await updateNote(4, "   ")
    if (!isStaffRequest(blank)) {
      throw new Error("expected a staff request")
    }
    expect(blank.clarification_note).toBeNull()
    expect(JSON.parse(String(fetchMock.mock.calls[4]?.[1]?.body))).toEqual({
      clarification_note: null,
    })

    const callsBefore = fetchMock.mock.calls.length
    await expect(updateNote(4, "n".repeat(CLARIFICATION_NOTE_MAX_LENGTH + 1))).rejects.toThrow(
      /2000/,
    )
    expect(fetchMock.mock.calls.length).toBe(callsBefore)
  })

  it("maps network failures, 404, and an unreadable activity payload", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch")
      }),
    )
    await expect(updateStatus(4, "Pending")).rejects.toMatchObject({
      message: expect.stringMatching(/could not be sent/),
      status: null,
    })

    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json({ detail: "Request not found" }, 404)),
    )
    await expect(updateAssignment(4, "Fay")).rejects.toMatchObject({
      message: "Request not found",
      status: 404,
    })

    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json({ ...apiRequest })),
    )
    await expect(getActivity(4)).rejects.toThrow(/activity response could not be read/)

    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json({ id: 4, status: "New" })),
    )
    await expect(getRequest(4)).rejects.toThrow(/could not be read/)

    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json({
          items: [
            {
              id: 1,
              request_id: 4,
              event_type: "created",
              previous_value: null,
              new_value: "New",
              actor: "demo-system",
              actor_type: "system",
              actor_user_id: null,
              created_at: apiRequest.created_at,
            },
          ],
          total: 1,
        }),
      ),
    )
    await expect(getActivity(4)).resolves.toMatchObject({ total: 1 })
  })

  it("sends the CSRF header on every mutation and omits it on GET", async () => {
    bindApiSession({
      csrfToken: "csrf-test-token",
      role: "staff",
      onUnauthorized: () => {},
    })
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const method = (init?.method ?? "GET").toUpperCase()
      if (method === "GET") {
        const url = String(_input)
        if (url.includes("/activity")) {
          return json({ items: [], total: 0 })
        }
        if (/\/api\/requests\/\d+$/.test(url)) {
          return json(apiRequest)
        }
        return json({ items: [apiRequest], total: 1, limit: 20, offset: 0 })
      }
      return json({
        ...apiRequest,
        clarification_note: "Note",
        assigned_to: "Fay",
        status: "Pending",
      })
    })
    vi.stubGlobal("fetch", fetchMock)

    await listRequests()
    await getRequest(4)
    await getActivity(4)
    await updateAssignment(4, "Fay")
    await updateStatus(4, "Pending")
    await updateNote(4, "Note")
    await createRequest({
      student_name: "Fictional Student",
      student_id: "00012345",
      student_contact: "fictional.student@example.test",
      category: "General Student Life Inquiries",
      subject: "Question about a campus club fair",
      description: "Fictional description.",
    })

    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(7)
    for (const call of fetchMock.mock.calls) {
      const init = call[1] as RequestInit
      const method = (init.method ?? "GET").toUpperCase()
      const headers = init.headers as Record<string, string>
      expect(init.credentials).toBe("include")
      if (method === "GET") {
        expect(headers["X-CSRF-Token"]).toBeUndefined()
      } else {
        expect(headers["X-CSRF-Token"]).toBe("csrf-test-token")
      }
    }
  })

  it("clears the session hook on an authenticated 401", async () => {
    const onUnauthorized = vi.fn()
    bindApiSession({ csrfToken: "csrf-test-token", role: "staff", onUnauthorized })
    vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "Not authenticated." }, 401)))
    await expect(getRequest(4)).rejects.toMatchObject({ status: 401 })
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })
})

const requestCore = {
  id: 4,
  student_name: "Fictional Student",
  student_id: "00012345",
  student_contact: "fictional.student@example.test",
  category: "General Student Life Inquiries",
  subject: "Question about a campus club fair",
  description: "Fictional description.",
  status: "New",
  created_at: "2026-11-09T10:12:01.313455Z",
  updated_at: "2026-11-09T10:12:01.313455Z",
}

describe("role-specific response shapes", () => {
  it("accepts each role's request schema and does not invent missing fields", () => {
    const staff = {
      ...requestCore,
      assigned_to: "Hessa",
      assignee_display_name: "Hessa Demo",
      owner_user_id: null,
      clarification_note: "Staff note",
    }
    const employee = {
      ...requestCore,
      assigned_to: "Hessa",
      assignee_display_name: "Hessa Demo",
      owner_user_id: 2,
    }
    const student = { ...requestCore }

    expect(parseRoleRequest(staff, "staff")).toEqual(staff)
    expect(parseRoleRequest(employee, "student_employee")).toEqual(employee)
    expect(parseRoleRequest(student, "student")).toEqual(student)
    expect(parseRoleRequest(employee, "student_employee")).not.toHaveProperty("clarification_note")
    expect(parseRoleRequest(student, "student")).not.toHaveProperty("assigned_to")
    expect(parseRoleRequest(student, "student")).not.toHaveProperty("assignee_display_name")
    expect(parseRoleRequest(student, "student")).not.toHaveProperty("owner_user_id")
    expect(parseRoleRequest(student, "student")).not.toHaveProperty("clarification_note")

    expect(parseRoleRequest({ ...requestCore, assigned_to: null, clarification_note: null }, "staff")).toBeNull()
    expect(parseRoleRequest({ ...employee, clarification_note: null }, "student_employee")).toBeNull()
    expect(parseRoleRequest({ ...student, assigned_to: "Hessa" }, "student")).toBeNull()
  })

  it("accepts each role's activity schema and does not invent actor fields", () => {
    const base = {
      id: 1,
      request_id: 4,
      previous_value: null,
      new_value: "New",
      created_at: requestCore.created_at,
    }
    const staff = {
      ...base,
      event_type: "created",
      actor: "demo-system",
      actor_type: "system",
      actor_user_id: null,
    }
    const employee = {
      ...base,
      event_type: "assignment_changed",
      previous_value: null,
      new_value: "Hessa",
      actor: "samira.employee.demo",
      actor_type: "user",
    }
    const student = {
      ...base,
      event_type: "status_changed",
      previous_value: "New",
      new_value: "In Progress",
    }

    expect(parseActivityEvent(staff, "staff")).toEqual(staff)
    expect(parseActivityEvent(employee, "student_employee")).toEqual(employee)
    expect(parseActivityEvent(employee, "student_employee")).not.toHaveProperty("actor_user_id")
    expect(parseActivityEvent(student, "student")).toEqual(student)
    expect(parseActivityEvent(student, "student")).not.toHaveProperty("actor")
    expect(parseActivityEvent(student, "student")).not.toHaveProperty("actor_type")
    expect(parseActivityEvent(student, "student")).not.toHaveProperty("actor_user_id")

    expect(parseActivityEvent({ ...employee, actor_user_id: 8 }, "student_employee")).toBeNull()
    expect(parseActivityEvent(employee, "staff")).toBeNull()
    expect(parseActivityEvent({ ...student, actor: "demo-system" }, "student")).toBeNull()
    expect(
      parseActivityEvent(
        { ...student, event_type: "assignment_changed", new_value: "Hessa" },
        "student",
      ),
    ).toBeNull()
  })

  it("describes follow-up events without copying their text and rejects them for students", () => {
    const secret = "Fictional follow-up body that must stay out of activity"
    const note = "Fictional completion note that must stay out of activity"
    const base = {
      id: 9,
      request_id: 4,
      previous_value: null,
      new_value: "Pending",
      created_at: requestCore.created_at,
      actor: "hessa.demo",
      actor_type: "user" as const,
      actor_user_id: 1,
      followup_id: 3,
    }
    const created = { ...base, event_type: "followup_created" as const }
    const edited = {
      ...base,
      id: 10,
      event_type: "followup_edited" as const,
      new_value: "assigned_user_id,description",
    }
    const completed = {
      ...base,
      id: 11,
      event_type: "followup_completed" as const,
      previous_value: "Pending",
      new_value: "Completed",
    }
    const cancelled = {
      ...base,
      id: 12,
      event_type: "followup_cancelled" as const,
      previous_value: "Pending",
      new_value: "Cancelled",
    }

    expect(parseActivityEvent(created, "staff")).toEqual(created)
    expect(parseActivityEvent(edited, "staff")).toEqual(edited)
    expect(parseActivityEvent(completed, "staff")).toEqual(completed)
    expect(parseActivityEvent(cancelled, "staff")).toEqual(cancelled)
    const withoutId = { ...created }
    delete (withoutId as { followup_id?: number }).followup_id
    expect(parseActivityEvent(withoutId, "staff")).toEqual(withoutId)
    expect(parseActivityEvent(withoutId, "staff")).not.toHaveProperty("followup_id")
    expect(parseActivityEvent({ ...created, followup_id: null }, "staff")).toEqual(withoutId)

    const employee = { ...completed }
    delete (employee as { actor_user_id?: number }).actor_user_id
    expect(parseActivityEvent(employee, "student_employee")).toEqual(employee)
    expect(parseActivityEvent(completed, "student_employee")).toBeNull()

    for (const event of [created, edited, completed, cancelled]) {
      expect(parseActivityEvent(event, "student")).toBeNull()
      expect(describeActivityEvent(event)).not.toContain(secret)
      expect(describeActivityEvent(event)).not.toContain(note)
    }
    expect(describeActivityEvent(created)).toBe("Follow-up #3 created")
    expect(describeActivityEvent(edited)).toBe("Follow-up #3 edited")
    expect(describeActivityEvent(completed)).toBe("Follow-up #3 completed")
    expect(describeActivityEvent(cancelled)).toBe("Follow-up #3 cancelled")
    expect(describeActivityEvent(withoutId)).toBe("Follow-up created")
  })
})
