import { fireEvent, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { bindApiSession } from "@/lib/api"
import { loginRequest } from "@/lib/auth"
import {
  employeeSession,
  headerRecord,
  healthBody,
  installFetch,
  jsonResponse,
  renderApp,
  staffSession,
  studentSession,
} from "@/test/render-app"

const createdAt = "2026-11-09T10:12:01.313455Z"

function staffRequest(overrides: Record<string, unknown> = {}) {
  return {
    id: 7,
    student_name: "Fictional Student 01",
    student_id: "00012345",
    student_contact: "fictional.student@example.test",
    category: "General Student Life Inquiries",
    subject: "Question about a campus club fair",
    description: "Line one stays.",
    status: "New",
    assigned_to: null,
    assignee_display_name: null,
    owner_user_id: null,
    clarification_note: null,
    created_at: createdAt,
    updated_at: createdAt,
    ...overrides,
  }
}

function listBody(items: unknown[]) {
  return { items, total: items.length, limit: 20, offset: 0 }
}

describe("authentication", () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it("signs in and shows the staff home", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url, init) => {
      if (url.includes("/api/auth/login")) {
        expect(init?.method).toBe("POST")
        expect(init?.credentials).toBe("include")
        expect(headerRecord(init)["X-CSRF-Token"]).toBeUndefined()
        expect(JSON.parse(String(init?.body))).toEqual({
          username: "hessa.demo",
          password: "fictional-password",
        })
        return jsonResponse(staffSession)
      }
      return jsonResponse({ detail: "Not authenticated." }, 401)
    }, { session: null })

    renderApp("/login")
    expect(screen.getByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument()
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password")
    expect(screen.queryByText(/fictional-password/)).not.toBeInTheDocument()
    expect(screen.queryByText(/hessa\.demo/)).not.toBeInTheDocument()

    await user.type(screen.getByLabelText("Username"), "hessa.demo")
    await user.type(screen.getByLabelText("Password"), "fictional-password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))

    expect(await screen.findByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument()
    expect(screen.getAllByText("Hessa Demo").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Staff").length).toBeGreaterThan(0)
    expect(fetchMock.mock.calls.some((call) => String(call[0]).includes("/api/auth/login"))).toBe(true)
  })

  it("shows a generic error for invalid credentials", async () => {
    const user = userEvent.setup()
    installFetch(
      (url) => {
        if (url.includes("/api/auth/login")) {
          return jsonResponse({ detail: "Invalid username or password." }, 401)
        }
        return jsonResponse({ detail: "no" }, 404)
      },
      { session: null },
    )
    renderApp("/login")
    await user.type(screen.getByLabelText("Username"), "hessa.demo")
    await user.type(screen.getByLabelText("Password"), "wrong-fictional-password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(await screen.findByText("Invalid username or password.")).toBeInTheDocument()
    expect(screen.getByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Dashboard" })).not.toBeInTheDocument()
  })

  it("shows a network error when sign-in cannot be sent", async () => {
    const user = userEvent.setup()
    installFetch(
      (url) => {
        if (url.includes("/api/auth/login")) {
          return Promise.reject(new TypeError("Failed to fetch"))
        }
        return jsonResponse({ detail: "no" }, 404)
      },
      { session: null },
    )
    renderApp("/login")
    await user.type(screen.getByLabelText("Username"), "hessa.demo")
    await user.type(screen.getByLabelText("Password"), "fictional-password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(await screen.findByText(/could not be sent/)).toBeInTheDocument()
    expect(screen.getByLabelText("Password")).toHaveValue("fictional-password")
  })

  it("requires a username and password before calling the API", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch(() => jsonResponse(staffSession), { session: null })
    renderApp("/login")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(screen.getByText("Username is required.")).toBeInTheDocument()
    expect(screen.getByText("Password is required.")).toBeInTheDocument()
    expect(fetchMock.mock.calls.some((call) => String(call[0]).includes("/api/auth/login"))).toBe(false)
  })

  it("restores the session from GET /api/auth/me before showing the app", async () => {
    let releaseMe: (response: Response) => void = () => {}
    const fetchMock = installFetch(
      (url) => {
        if (url.includes("/api/auth/me")) {
          return new Promise((resolve) => {
            releaseMe = resolve
          })
        }
        if (url.includes("/api/health")) {
          return jsonResponse(healthBody)
        }
        return jsonResponse(listBody([]))
      },
      { session: "restore", delegateAuth: true },
    )
    renderApp("/requests")
    expect(screen.getByText("Checking your session")).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Requests" })).not.toBeInTheDocument()
    const meCall = fetchMock.mock.calls.find((call) => String(call[0]).includes("/api/auth/me"))
    expect(meCall).toBeTruthy()
    if (!meCall) {
      throw new Error("expected GET /api/auth/me")
    }
    const meInit = meCall[1] as RequestInit
    expect(meInit.credentials).toBe("include")
    expect(headerRecord(meInit)["X-CSRF-Token"]).toBeUndefined()

    releaseMe(jsonResponse(staffSession))
    expect(await screen.findByRole("heading", { level: 1, name: "Requests" })).toBeInTheDocument()
    expect(screen.getAllByText("Hessa Demo").length).toBeGreaterThan(0)
  })

  it("logs out through the API with the CSRF header and clears the session", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url, init) => {
      if (url.includes("/api/auth/logout")) {
        expect(init?.method).toBe("POST")
        expect(init?.credentials).toBe("include")
        expect(headerRecord(init)["X-CSRF-Token"]).toBe(staffSession.csrf_token)
        return new Response(null, { status: 204 })
      }
      return jsonResponse(listBody([]))
    })
    renderApp("/")
    expect(await screen.findByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Log out" }))
    expect(await screen.findByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument()
    expect(screen.queryByText("Hessa Demo")).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some((call) => String(call[0]).includes("/api/auth/logout"))).toBe(true)
  })

  it("sends an anonymous visitor to the login page and returns them after sign-in", async () => {
    const user = userEvent.setup()
    installFetch((url) => {
      if (url.includes("/api/auth/login")) {
        return jsonResponse(staffSession)
      }
      return jsonResponse(listBody([staffRequest()]))
    }, { session: null })
    renderApp("/requests")
    expect(await screen.findByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Requests" })).not.toBeInTheDocument()
    await user.type(screen.getByLabelText("Username"), "hessa.demo")
    await user.type(screen.getByLabelText("Password"), "fictional-password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(await screen.findByRole("heading", { level: 1, name: "Requests" })).toBeInTheDocument()
  })

  it("treats a mid-session 401 as an expired session", async () => {
    const user = userEvent.setup()
    let expired = false
    installFetch((url) => {
      if (url.includes("/api/requests") && expired) {
        return jsonResponse({ detail: "Not authenticated." }, 401)
      }
      if (url.includes("/api/requests")) {
        return jsonResponse(listBody([staffRequest({ subject: "Open queue row" })]))
      }
      return jsonResponse({ detail: "no" }, 404)
    })
    renderApp("/requests")
    expect((await screen.findAllByText("Open queue row")).length).toBeGreaterThan(0)
    expired = true
    await user.type(screen.getByRole("searchbox", { name: "Search" }), "x")
    expect(await screen.findByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument()
    expect(screen.getByText("Your session has expired. Sign in again.")).toBeInTheDocument()
    expect(screen.queryByText("Open queue row")).not.toBeInTheDocument()
  })

  it("does not store the session or password in web storage", async () => {
    const user = userEvent.setup()
    const setItem = vi.spyOn(Storage.prototype, "setItem")
    installFetch((url) => {
      if (url.includes("/api/auth/login")) {
        return jsonResponse(staffSession)
      }
      return jsonResponse(listBody([]))
    }, { session: null })
    renderApp("/login")
    await user.type(screen.getByLabelText("Username"), "hessa.demo")
    await user.type(screen.getByLabelText("Password"), "fictional-password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(await screen.findByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument()
    expect(setItem).not.toHaveBeenCalled()
    expect(window.localStorage.length).toBe(0)
    expect(window.sessionStorage.length).toBe(0)
    const stored = `${window.localStorage}${window.sessionStorage}`
    expect(stored).not.toContain(staffSession.csrf_token)
    expect(stored).not.toContain("fictional-password")
  })

  it("does not treat a failed login as an expired session", async () => {
    const onUnauthorized = vi.fn()
    bindApiSession({ csrfToken: "old-token", role: "staff", onUnauthorized })
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ detail: "Invalid username or password." }, 401)),
    )
    await expect(loginRequest("hessa.demo", "fictional-password")).rejects.toMatchObject({
      status: 401,
      message: "Invalid username or password.",
    })
    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})

describe("role portals", () => {
  it("shows staff navigation and management controls", async () => {
    installFetch((url) => {
      if (url.includes("/api/follow-ups/assignees")) {
        return jsonResponse({ items: [] })
      }
      if (url.includes("/follow-ups")) {
        return jsonResponse({ items: [], total: 0 })
      }
      if (url.includes("/activity")) {
        return jsonResponse({
          items: [
            {
              id: 1,
              request_id: 7,
              event_type: "created",
              previous_value: null,
              new_value: "New",
              actor: "demo-system",
              actor_type: "system",
              actor_user_id: null,
              created_at: createdAt,
            },
          ],
          total: 1,
        })
      }
      if (/\/api\/requests\/\d+/.test(url)) {
        return jsonResponse(staffRequest({ clarification_note: "Staff only note" }))
      }
      return jsonResponse(listBody([staffRequest()]))
    })
    const home = renderApp("/")
    expect(screen.getByRole("link", { name: "Requests" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Create Request" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Reports" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument()
    expect(screen.getAllByText("Phase D1B").length).toBeGreaterThan(0)
    home.unmount()

    renderApp("/requests/7")
    expect(await screen.findByRole("heading", { level: 1, name: "Request 7" })).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Assigned To" })).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Request Status" })).toBeInTheDocument()
    expect(screen.getByRole("textbox", { name: "Internal Clarification Note" })).toHaveValue(
      "Staff only note",
    )
    expect(await screen.findByText("Recorded by demo system")).toBeInTheDocument()
  })

  it("hides create, status, and the note from a student employee", async () => {
    const user = userEvent.setup()
    installFetch(
      (url) => {
        if (url.includes("/follow-ups")) {
          return jsonResponse({ items: [], total: 0 })
        }
        if (url.includes("/activity")) {
          return jsonResponse({
            items: [
              {
                id: 2,
                request_id: 7,
                event_type: "assignment_changed",
                previous_value: null,
                new_value: "Hessa",
                actor: "samira.employee.demo",
                actor_type: "user",
                created_at: createdAt,
              },
            ],
            total: 1,
          })
        }
        if (/\/api\/requests\/\d+/.test(url)) {
          return jsonResponse({
            id: 7,
            student_name: "Fictional Student 01",
            student_id: "00012345",
            student_contact: "fictional.student@example.test",
            category: "General Student Life Inquiries",
            subject: "Queue subject",
            description: "Employee can read this description.",
            status: "In Progress",
            assigned_to: "Hessa",
            assignee_display_name: "Hessa Demo",
            owner_user_id: null,
            created_at: createdAt,
            updated_at: createdAt,
          })
        }
        return jsonResponse(
          listBody([
            {
              id: 7,
              student_name: "Fictional Student 01",
              student_id: "00012345",
              student_contact: "fictional.student@example.test",
              category: "General Student Life Inquiries",
              subject: "Queue subject",
              description: "Employee can read this description.",
              status: "In Progress",
              assigned_to: "Hessa",
              assignee_display_name: "Hessa Demo",
              owner_user_id: null,
              created_at: createdAt,
              updated_at: createdAt,
            },
          ]),
        )
      },
      { session: employeeSession },
    )
    const home = renderApp("/")
    expect(await screen.findByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Requests" })).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Create Request" })).not.toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Reports" })).not.toBeInTheDocument()
    expect(screen.getAllByText("Samira Employee Demo").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Student employee").length).toBeGreaterThan(0)
    home.unmount()

    const blocked = renderApp("/requests/new")
    expect(await screen.findByRole("heading", { level: 1, name: "Not permitted" })).toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Student name" })).not.toBeInTheDocument()
    blocked.unmount()

    renderApp("/requests/7")
    expect(await screen.findByRole("heading", { level: 1, name: "Request 7" })).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Assigned To" })).toBeInTheDocument()
    expect(screen.queryByRole("combobox", { name: "Request Status" })).not.toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Internal Clarification Note" })).not.toBeInTheDocument()
    expect(screen.queryByText(/staff note/i)).not.toBeInTheDocument()
    expect(screen.getByText("Hessa Demo")).toBeInTheDocument()
    expect(await screen.findByText("Recorded by samira.employee.demo")).toBeInTheDocument()
    expect(screen.queryByText("actor_user_id")).not.toBeInTheDocument()

    await user.click(screen.getByRole("link", { name: "Requests" }))
    expect(await screen.findByRole("columnheader", { name: "Assigned To" })).toBeInTheDocument()
  })

  it("limits a student to their own requests, with no queue or management", async () => {
    installFetch(
      (url, init) => {
        if (url.includes("/api/requests") && init?.method === "POST") {
          return jsonResponse(
            {
              id: 11,
              student_name: "Fictional Student",
              student_id: "00012345",
              student_contact: "fictional.student@example.test",
              category: "General Student Life Inquiries",
              subject: "My fictional question",
              description: "Owned by the session.",
              status: "New",
              created_at: createdAt,
              updated_at: createdAt,
            },
            201,
          )
        }
        if (url.includes("/activity")) {
          return jsonResponse({
            items: [
              {
                id: 3,
                request_id: 7,
                event_type: "status_changed",
                previous_value: "New",
                new_value: "Pending",
                created_at: createdAt,
              },
            ],
            total: 1,
          })
        }
        if (/\/api\/requests\/\d+/.test(url)) {
          return jsonResponse({
            id: 7,
            student_name: "Layla Demo",
            student_id: "00099999",
            student_contact: "layla.demo@example.test",
            category: "Other Requests",
            subject: "My own request",
            description: "The student can read this.",
            status: "Pending",
            created_at: createdAt,
            updated_at: createdAt,
          })
        }
        return jsonResponse(
          listBody([
            {
              id: 7,
              student_name: "Layla Demo",
              student_id: "00099999",
              student_contact: "layla.demo@example.test",
              category: "Other Requests",
              subject: "My own request",
              description: "The student can read this.",
              status: "Pending",
              created_at: createdAt,
              updated_at: createdAt,
            },
          ]),
        )
      },
      { session: studentSession },
    )
    const home = renderApp("/")
    expect(await screen.findByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument()
    expect(screen.getAllByText("Layla Student Demo").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Student").length).toBeGreaterThan(0)
    expect(screen.getByRole("link", { name: "My requests" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Create Request" })).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Requests" })).not.toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Reports" })).not.toBeInTheDocument()
    home.unmount()

    const reports = renderApp("/reports")
    expect(await screen.findByRole("heading", { level: 1, name: "Not permitted" })).toBeInTheDocument()
    expect(screen.queryByText("Reports is not available yet")).not.toBeInTheDocument()
    reports.unmount()

    const list = renderApp("/requests")
    expect(await screen.findByRole("heading", { level: 1, name: "My requests" })).toBeInTheDocument()
    expect(screen.queryByRole("columnheader", { name: "Assigned To" })).not.toBeInTheDocument()
    expect(screen.getAllByText("My own request").length).toBeGreaterThan(0)
    list.unmount()

    renderApp("/requests/7")
    expect(await screen.findByRole("heading", { level: 1, name: "Request 7" })).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Request Management" })).not.toBeInTheDocument()
    expect(screen.queryByText("Assigned To")).not.toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Internal Clarification Note" })).not.toBeInTheDocument()
    expect(screen.queryByText(/Recorded by/)).not.toBeInTheDocument()
    expect(await screen.findByText("Status changed from New to Pending")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Back to my requests" })).toBeInTheDocument()
  })

  it("shows not permitted for HTTP 403 and not found for HTTP 404", async () => {
    installFetch((url) => {
      if (url.endsWith("/api/requests/8")) {
        return jsonResponse({ detail: "Forbidden." }, 403)
      }
      if (url.endsWith("/api/requests/9")) {
        return jsonResponse({ detail: "Request not found" }, 404)
      }
      if (url.includes("/api/requests")) {
        return jsonResponse({ detail: "Forbidden." }, 403)
      }
      return jsonResponse({ detail: "no" }, 404)
    })
    const forbidden = renderApp("/requests/8")
    expect(await screen.findByRole("heading", { level: 1, name: "Not permitted" })).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Request not found" })).not.toBeInTheDocument()
    forbidden.unmount()

    const missing = renderApp("/requests/9")
    expect(await screen.findByRole("heading", { level: 1, name: "Request not found" })).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Not permitted" })).not.toBeInTheDocument()
    missing.unmount()

    renderApp("/requests")
    expect(await screen.findByRole("heading", { level: 1, name: "Not permitted" })).toBeInTheDocument()
  })

  it("shows a student's registered identity as read-only and omits it from create", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url, init) => {
      if (url.includes("/api/requests") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>
        expect(Object.keys(body).sort()).toEqual(["category", "description", "subject"])
        expect(body).not.toHaveProperty("student_name")
        expect(body).not.toHaveProperty("student_id")
        expect(body).not.toHaveProperty("student_contact")
        return jsonResponse(
          {
            id: 4,
            student_name: "Layla Student Demo",
            student_id: "DEMO-2026-001",
            student_contact: "layla.demo@example.com",
            category: "General Student Life Inquiries",
            subject: "My fictional question",
            description: "Owned by the session.",
            status: "New",
            created_at: createdAt,
            updated_at: createdAt,
          },
          201,
        )
      }
      return jsonResponse({ detail: "no" }, 404)
    }, { session: studentSession })
    renderApp("/requests/new")
    const name = await screen.findByLabelText("Student name")
    expect(name).toHaveValue("Layla Student Demo")
    expect(name).toHaveAttribute("readonly")
    expect(screen.getByLabelText("Student ID")).toHaveValue("DEMO-2026-001")
    expect(screen.getByLabelText("Student ID")).toHaveAttribute("readonly")
    expect(screen.getByLabelText("Student email")).toHaveValue("layla.demo@example.com")
    expect(screen.getAllByText("From your signed-in account.").length).toBeGreaterThan(0)
    await user.click(screen.getByRole("combobox", { name: "Category" }))
    await user.click(await screen.findByRole("option", { name: "General Student Life Inquiries" }))
    await user.type(screen.getByRole("textbox", { name: "Subject" }), "My fictional question")
    fireEvent.change(screen.getByRole("textbox", { name: "Description" }), {
      target: { value: "Owned by the session." },
    })
    await user.click(screen.getByRole("button", { name: "Submit request" }))
    expect(await screen.findByText("Request submitted")).toBeInTheDocument()
    expect(fetchMock.mock.calls.some((call) => String(call[0]).includes("/api/requests"))).toBe(true)
  })

  it("disables student create when the account has no registered identity", async () => {
    installFetch(() => jsonResponse({ detail: "no" }, 404), {
      session: { ...studentSession, student_id: null, student_email: null },
    })
    renderApp("/requests/new")
    expect(await screen.findByText(/no registered student identity/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Submit request" })).toBeDisabled()
  })

  it("restores student identity from /api/auth/me and clears it on logout", async () => {
    const user = userEvent.setup()
    let releaseMe: (response: Response) => void = () => {}
    installFetch(
      (url, init) => {
        if (url.includes("/api/auth/me")) {
          return new Promise((resolve) => {
            releaseMe = resolve
          })
        }
        if (url.includes("/api/auth/logout")) {
          expect(init?.method).toBe("POST")
          expect(headerRecord(init)["X-CSRF-Token"]).toBe(studentSession.csrf_token)
          return new Response(null, { status: 204 })
        }
        if (url.includes("/api/health")) {
          return jsonResponse(healthBody)
        }
        return jsonResponse({ detail: "no" }, 404)
      },
      { session: "restore", delegateAuth: true },
    )
    renderApp("/requests/new")
    expect(screen.getByText("Checking your session")).toBeInTheDocument()
    releaseMe(jsonResponse(studentSession))
    expect(await screen.findByLabelText("Student ID")).toHaveValue("DEMO-2026-001")
    expect(screen.getByLabelText("Student email")).toHaveValue("layla.demo@example.com")
    await user.click(screen.getByRole("button", { name: "Log out" }))
    expect(await screen.findByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument()
    expect(screen.queryByText("layla.demo@example.com")).not.toBeInTheDocument()
    expect(screen.queryByText("DEMO-2026-001")).not.toBeInTheDocument()
  })
})
