import { act, fireEvent, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it } from "vitest"

import {
  employeeSession,
  headerRecord,
  installFetch,
  jsonResponse,
  renderApp,
  staffSession,
  studentSession,
} from "@/test/render-app"

const createdAt = "2026-11-09T10:12:01.313455Z"

function requestRecord(role: "staff" | "student_employee" | "student") {
  const core = {
    id: 7,
    student_name: "Fictional Student 01",
    student_id: "00012345",
    student_contact: "fictional.student@example.test",
    category: "General Student Life Inquiries",
    subject: "Question about a campus club fair",
    description: "The request description stays.",
    status: "New",
    created_at: createdAt,
    updated_at: createdAt,
  }
  if (role === "student") {
    return core
  }
  return {
    ...core,
    assigned_to: "Hessa",
    assignee_display_name: "Hessa Demo",
    owner_user_id: null,
    ...(role === "staff" ? { clarification_note: "Staff note stays" } : {}),
  }
}

function followUp(overrides: Record<string, unknown> = {}) {
  return {
    id: 3,
    request_id: 7,
    assigned_user_id: 8,
    assignee_display_name: "Samira Employee Demo",
    assignee_username: "samira.employee.demo",
    assignee_role: "student_employee",
    description: "Call the fictional club",
    due_date: "2026-07-15",
    status: "Pending",
    is_overdue: true,
    is_due_today: false,
    created_by_user_id: 1,
    created_at: createdAt,
    updated_at: createdAt,
    completed_at: null,
    completed_by_user_id: null,
    completion_note: null,
    ...overrides,
  }
}

const assignees = {
  items: [
    { id: 1, username: "hessa.demo", display_name: "Hessa Demo", role: "staff" },
    {
      id: 8,
      username: "samira.employee.demo",
      display_name: "Samira Employee Demo",
      role: "student_employee",
    },
  ],
}

function urls(fetchMock: { mock: { calls: unknown[][] } }) {
  return fetchMock.mock.calls.map((call) => String(call[0]))
}

function bodies(fetchMock: { mock: { calls: unknown[][] } }, fragment: string) {
  return fetchMock.mock.calls
    .filter((call) => String(call[0]).includes(fragment))
    .map((call) => {
      const init = call[1] as RequestInit | undefined
      return init?.body ? JSON.parse(String(init.body)) : null
    })
}

describe("Request follow-ups", () => {
  beforeEach(() => {
    installFetch((url) => pageResponse(url))
  })

  it("lets staff view, create, edit, reassign, complete, and cancel follow-ups", async () => {
    const user = userEvent.setup()
    const rows = [followUp(), followUp({ id: 4, description: "Second fictional follow-up", due_date: "2026-08-01", is_overdue: false })]
    let activityLoads = 0
    const fetchMock = installFetch((url, init) => {
      if (url.includes("/activity")) {
        activityLoads += 1
        return jsonResponse({ items: [], total: 0 })
      }
      if (url.includes("/api/follow-ups/assignees")) {
        return jsonResponse(assignees)
      }
      if (url.includes("/follow-ups") && (init?.method ?? "GET") === "GET") {
        return jsonResponse({ items: rows, total: rows.length })
      }
      if (url.endsWith("/follow-ups") && init?.method === "POST") {
        const body = JSON.parse(String(init.body))
        rows.push(
          followUp({
            id: 9,
            description: body.description,
            due_date: body.due_date,
            assigned_user_id: body.assigned_user_id,
            assignee_display_name: "Hessa Demo",
            is_overdue: false,
          }),
        )
        return jsonResponse(rows[rows.length - 1], 201)
      }
      if (url.endsWith("/api/follow-ups/3") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body))
        rows[0] = followUp({ ...rows[0], ...body, assignee_display_name: "Hessa Demo" })
        return jsonResponse(rows[0])
      }
      if (url.endsWith("/complete") && init?.method === "POST") {
        rows[0] = followUp({
          ...rows[0],
          status: "Completed",
          is_overdue: false,
          completion_note: JSON.parse(String(init.body)).completion_note,
          completed_at: "2026-11-10T08:00:00.000000Z",
          completed_by_user_id: 1,
        })
        return jsonResponse(rows[0])
      }
      if (url.includes("/cancel") && init?.method === "POST") {
        const target = rows.find((item) => String(item.id) === url.match(/follow-ups\/(\d+)/)?.[1]) ?? rows[1]
        const cancelled = followUp({ ...target, status: "Cancelled", is_overdue: false, is_due_today: false })
        const index = rows.findIndex((item) => item.id === target.id)
        if (index >= 0) {
          rows[index] = cancelled
        }
        return jsonResponse(cancelled)
      }
      return pageResponse(url)
    })
    renderApp("/requests/7")
    expect(await screen.findByRole("heading", { name: "Follow-ups" })).toBeInTheDocument()
    expect(await screen.findByText("Call the fictional club")).toBeInTheDocument()
    expect(screen.getByText("Second fictional follow-up")).toBeInTheDocument()
    expect(screen.getByText("15 Jul 2026")).toBeInTheDocument()
    expect(screen.getByText("Overdue")).toBeInTheDocument()
    expect(
      headerRecord(
        fetchMock.mock.calls.find((call) => String(call[0]).includes("/assignees"))?.[1] as RequestInit,
      )["X-CSRF-Token"],
    ).toBeUndefined()

    await user.click(screen.getByRole("combobox", { name: "Follow-up assignee" }))
    await user.click(await screen.findByRole("option", { name: "Hessa Demo (Staff)" }))
    fireEvent.change(screen.getByRole("textbox", { name: "Follow-up description" }), {
      target: { value: "  A third fictional follow-up  " },
    })
    fireEvent.change(screen.getByLabelText("Due date"), { target: { value: "2020-01-01" } })
    const beforeActivity = activityLoads
    await user.click(screen.getByRole("button", { name: "Add follow-up" }))
    expect(await screen.findByText("A third fictional follow-up")).toBeInTheDocument()
    expect(bodies(fetchMock, "/api/requests/7/follow-ups").filter(Boolean).at(-1)).toEqual({
      assigned_user_id: 1,
      description: "A third fictional follow-up",
      due_date: "2020-01-01",
    })
    await waitFor(() => expect(activityLoads).toBeGreaterThan(beforeActivity))
    expect(screen.getByRole("textbox", { name: "Internal Clarification Note" })).toHaveValue(
      "Staff note stays",
    )

    const card = screen.getByRole("article", { name: "Follow-up 3" })
    await user.click(within(card).getByRole("button", { name: "Edit follow-up" }))
    fireEvent.change(within(card).getByRole("textbox", { name: "Follow-up description" }), {
      target: { value: "Updated fictional follow-up" },
    })
    await user.click(within(card).getByRole("combobox", { name: "Follow-up assignee" }))
    await user.click(await screen.findByRole("option", { name: "Hessa Demo (Staff)" }))
    await user.click(within(card).getByRole("button", { name: "Save follow-up" }))
    await waitFor(() => {
      expect(screen.getByRole("article", { name: "Follow-up 3" })).toHaveTextContent(
        "Updated fictional follow-up",
      )
    })

    const updated = screen.getByRole("article", { name: "Follow-up 3" })
    fireEvent.change(within(updated).getByRole("textbox", { name: "Completion note" }), {
      target: { value: "  Fictional completion note  " },
    })
    await user.click(within(updated).getByRole("button", { name: "Complete follow-up" }))
    expect(await screen.findByText("Fictional completion note")).toBeInTheDocument()
    const finished = screen.getByRole("article", { name: "Follow-up 3" })
    expect(within(finished).queryByRole("button", { name: "Edit follow-up" })).not.toBeInTheDocument()
    expect(within(finished).queryByRole("button", { name: "Complete follow-up" })).not.toBeInTheDocument()

    const second = screen.getByRole("article", { name: "Follow-up 4" })
    await user.click(within(second).getByRole("button", { name: "Cancel follow-up" }))
    await user.click(screen.getByRole("button", { name: "Confirm cancel" }))
    await waitFor(() => {
      expect(screen.getByRole("article", { name: "Follow-up 4" })).toHaveTextContent("Cancelled")
    })
    expect(
      within(screen.getByRole("article", { name: "Follow-up 4" })).queryByRole("button", {
        name: "Complete follow-up",
      }),
    ).not.toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Request Status" })).toHaveTextContent("New")
  })

  it("shows a student employee only their follow-ups and a complete action", async () => {
    const user = userEvent.setup()
    let current = followUp()
    const fetchMock = installFetch(
      (url, init) => {
        if (url.endsWith("/complete")) {
          current = followUp({
            status: "Completed",
            is_overdue: false,
            completion_note: "Employee fictional note",
            completed_at: "2026-11-10T08:00:00.000000Z",
            completed_by_user_id: 8,
          })
          return jsonResponse(current)
        }
        if (url.includes("/follow-ups") && (init?.method ?? "GET") === "GET") {
          return jsonResponse({ items: [current], total: 1 })
        }
        return pageResponse(url, "student_employee")
      },
      { session: employeeSession },
    )
    renderApp("/requests/7")
    expect(await screen.findByText("Call the fictional club")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Add follow-up" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Edit follow-up" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Cancel follow-up" })).not.toBeInTheDocument()
    expect(screen.queryByRole("combobox", { name: "Follow-up assignee" })).not.toBeInTheDocument()
    expect(urls(fetchMock).some((url) => url.includes("/assignees"))).toBe(false)
    fireEvent.change(screen.getByRole("textbox", { name: "Completion note" }), {
      target: { value: "Employee fictional note" },
    })
    await user.click(screen.getByRole("button", { name: "Complete follow-up" }))
    expect(await screen.findByText("Employee fictional note")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Complete follow-up" })).not.toBeInTheDocument()
  })

  it("does not render follow-ups or call the API for a student", async () => {
    const fetchMock = installFetch((url) => pageResponse(url, "student"), { session: studentSession })
    renderApp("/requests/7")
    expect(await screen.findByRole("heading", { level: 1, name: "Request 7" })).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Follow-ups" })).not.toBeInTheDocument()
    expect(screen.queryByText("Call the fictional club")).not.toBeInTheDocument()
    expect(urls(fetchMock).some((url) => url.includes("follow-up"))).toBe(false)
  })

  it("keeps an empty list, a load failure, and a retry inside the section", async () => {
    const user = userEvent.setup()
    let failed = true
    installFetch((url) => {
      if (url.includes("/follow-ups") && failed) {
        return jsonResponse({ detail: "unavailable" }, 500)
      }
      return pageResponse(url)
    })
    renderApp("/requests/7")
    expect(await screen.findByText("Follow-ups unavailable")).toBeInTheDocument()
    expect(screen.getByRole("heading", { level: 1, name: "Request 7" })).toBeInTheDocument()
    failed = false
    await user.click(screen.getByRole("button", { name: "Retry follow-ups" }))
    expect(await screen.findByText("No follow-ups yet.")).toBeInTheDocument()
  })

  it("requires a description, date, and assignee, and allows a past date", async () => {
    const user = userEvent.setup()
    const created = [
      followUp({
        description: "Past fictional follow-up",
        due_date: "2020-01-01",
        is_overdue: true,
        is_due_today: false,
      }),
    ]
    let saved = false
    const fetchMock = installFetch((url, init) => {
      if (url.endsWith("/follow-ups") && init?.method === "POST") {
        saved = true
        return jsonResponse(created[0], 201)
      }
      if (/\/api\/requests\/\d+\/follow-ups/.test(url)) {
        return jsonResponse({ items: saved ? created : [], total: saved ? 1 : 0 })
      }
      return pageResponse(url)
    })
    renderApp("/requests/7")
    await screen.findByRole("button", { name: "Add follow-up" })
    await user.click(screen.getByRole("button", { name: "Add follow-up" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Follow-up description is required.")
    expect(bodies(fetchMock, "/follow-ups").filter((body) => body && "description" in body)).toEqual([])

    fireEvent.change(screen.getByRole("textbox", { name: "Follow-up description" }), {
      target: { value: "x".repeat(4001) },
    })
    fireEvent.change(screen.getByLabelText("Due date"), { target: { value: "2020-01-01" } })
    await user.click(screen.getByRole("combobox", { name: "Follow-up assignee" }))
    await user.click(await screen.findByRole("option", { name: "Samira Employee Demo (Student employee)" }))
    await user.click(screen.getByRole("button", { name: "Add follow-up" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("4000 characters or fewer")

    fireEvent.change(screen.getByRole("textbox", { name: "Follow-up description" }), {
      target: { value: "Past fictional follow-up" },
    })
    await user.click(screen.getByRole("button", { name: "Add follow-up" }))
    expect(await screen.findByText("Past fictional follow-up")).toBeInTheDocument()
    expect(screen.getByText("1 Jan 2020")).toBeInTheDocument()
    expect(screen.getByText("Overdue")).toBeInTheDocument()
  })

  it("blocks a second submit and keeps the draft when saving fails", async () => {
    const user = userEvent.setup()
    let release: (response: Response) => void = () => {}
    let posts = 0
    const fetchMock = installFetch((url, init) => {
      if (url.endsWith("/follow-ups") && init?.method === "POST") {
        posts += 1
        return new Promise((resolve) => {
          release = resolve
        })
      }
      return pageResponse(url)
    })
    renderApp("/requests/7")
    await screen.findByRole("button", { name: "Add follow-up" })
    fireEvent.change(screen.getByRole("textbox", { name: "Follow-up description" }), {
      target: { value: "Draft follow-up" },
    })
    fireEvent.change(screen.getByLabelText("Due date"), { target: { value: "2027-03-01" } })
    await user.click(screen.getByRole("combobox", { name: "Follow-up assignee" }))
    await user.click(await screen.findByRole("option", { name: "Hessa Demo (Staff)" }))
    await user.click(screen.getByRole("button", { name: "Add follow-up" }))
    const pending = await screen.findByRole("button", { name: "Adding follow-up…" })
    expect(pending).toBeDisabled()
    fireEvent.click(pending)
    expect(posts).toBe(1)
    release(jsonResponse({ detail: "unavailable" }, 500))
    expect(await screen.findByRole("alert")).toHaveTextContent("unavailable")
    expect(screen.getByRole("textbox", { name: "Follow-up description" })).toHaveValue("Draft follow-up")
    expect(screen.getByLabelText("Due date")).toHaveValue("2027-03-01")
    expect(headerRecord(fetchMock.mock.calls.find((call) => {
      const init = call[1] as RequestInit | undefined
      return init?.method === "POST" && String(call[0]).includes("/follow-ups")
    })?.[1] as RequestInit)["X-CSRF-Token"]).toBe(staffSession.csrf_token)
  })

  it("refreshes after a 409 without sending the mutation again", async () => {
    const user = userEvent.setup()
    let completeCalls = 0
    let listed = followUp()
    installFetch((url, init) => {
      if (url.endsWith("/complete") && init?.method === "POST") {
        completeCalls += 1
        listed = followUp({
          assigned_user_id: 1,
          assignee_display_name: "Hessa Demo",
          assignee_role: "staff",
        })
        return jsonResponse({ detail: "Follow-up is no longer pending." }, 409)
      }
      if (/\/api\/requests\/\d+\/follow-ups/.test(url) && (init?.method ?? "GET") === "GET") {
        return jsonResponse({ items: [listed], total: 1 })
      }
      return pageResponse(url)
    })
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Completion note" })
    fireEvent.change(note, { target: { value: "Keep this note" } })
    await user.click(screen.getByRole("button", { name: "Complete follow-up" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Follow-up is no longer pending.")
    expect(completeCalls).toBe(1)
    expect(screen.getByRole("textbox", { name: "Completion note" })).toHaveValue("Keep this note")
    await waitFor(() => {
      expect(
        within(screen.getByRole("article", { name: "Follow-up 3" })).getByText("Hessa Demo"),
      ).toBeInTheDocument()
    })
    expect(
      within(screen.getByRole("article", { name: "Follow-up 3" })).queryByText("Samira Employee Demo"),
    ).not.toBeInTheDocument()
  })

  it("ignores a follow-up response that arrives after navigation", async () => {
    const gate: { release: ((response: Response) => void) | null } = { release: null }
    const fetchMock = installFetch((url) => {
      if (url.includes("/api/requests/7/follow-ups")) {
        return new Promise<Response>((resolve) => {
          gate.release = resolve
        })
      }
      if (url.includes("/api/requests/8/follow-ups")) {
        return jsonResponse({
          items: [followUp({ id: 6, request_id: 8, description: "Request eight follow-up", is_overdue: false })],
          total: 1,
        })
      }
      if (url.includes("/api/requests/8")) {
        return jsonResponse({ ...requestRecord("staff"), id: 8, subject: "Second fictional request" })
      }
      return pageResponse(url)
    })
    const first = renderApp("/requests/7")
    await screen.findByRole("heading", { level: 1, name: "Request 7" })
    first.unmount()
    renderApp("/requests/8")
    expect(await screen.findByText("Request eight follow-up")).toBeInTheDocument()
    gate.release?.(
      jsonResponse({
        items: [followUp({ description: "Stale request seven follow-up" })],
        total: 1,
      }),
    )
    await waitFor(() => {
      expect(urls(fetchMock).some((url) => url.includes("/api/requests/8/follow-ups"))).toBe(true)
    })
    expect(screen.queryByText("Stale request seven follow-up")).not.toBeInTheDocument()
  })

  it("renders follow-up activity without the description or the note", async () => {
    const secret = "Fictional follow-up body that must stay out of activity"
    installFetch((url) => {
      if (url.includes("/activity")) {
        return jsonResponse({
          items: [
            {
              id: 9,
              request_id: 7,
              event_type: "followup_edited",
              previous_value: null,
              new_value: secret,
              created_at: createdAt,
              actor: "hessa.demo",
              actor_type: "user",
              actor_user_id: 1,
              followup_id: 3,
            },
          ],
          total: 1,
        })
      }
      return pageResponse(url)
    })
    renderApp("/requests/7")
    const list = await screen.findByRole("list", { name: "Activity history" })
    expect(within(list).getByText("Follow-up #3 edited")).toBeInTheDocument()
    expect(list).not.toHaveTextContent(secret)
    expect(list).not.toHaveTextContent("New value")
  })

  it("ignores a follow-up response that arrives after sign-out", async () => {
    const user = userEvent.setup()
    const gate: { release: ((response: Response) => void) | null } = { release: null }
    installFetch((url, init) => {
      if (url.includes("/api/auth/logout")) {
        return new Response(null, { status: 204 })
      }
      if (url.includes("/api/requests/7/follow-ups") && (init?.method ?? "GET") === "GET") {
        return new Promise<Response>((resolve) => {
          gate.release = resolve
        })
      }
      return pageResponse(url)
    })
    renderApp("/requests/7")
    await screen.findByRole("heading", { level: 1, name: "Request 7" })
    await user.click(screen.getByRole("button", { name: "Log out" }))
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument()
    await act(async () => {
      gate.release?.(
        jsonResponse({
          items: [followUp({ description: "Stale follow-up after sign-out" })],
          total: 1,
        }),
      )
    })
    expect(screen.queryByText("Stale follow-up after sign-out")).not.toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Follow-ups" })).not.toBeInTheDocument()
  })
})

function pageResponse(url: string, role: "staff" | "student_employee" | "student" = "staff") {
  if (url.includes("/activity")) {
    return jsonResponse({ items: [], total: 0 })
  }
  if (url.includes("/api/follow-ups/assignees")) {
    return jsonResponse(assignees)
  }
  if (url.includes("/follow-ups")) {
    return jsonResponse({ items: [], total: 0 })
  }
  if (/\/api\/requests\/\d+/.test(url)) {
    return jsonResponse(requestRecord(role))
  }
  return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 })
}
