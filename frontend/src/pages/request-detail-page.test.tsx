import { fireEvent, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it } from "vitest"

import { formatRequestTimestamp, type StoredRequest } from "@/lib/requests"
import {
  installFetch,
  jsonResponse,
  renderApp,
  requestCalls,
} from "@/test/render-app"

const createdAt = "2026-11-09T10:12:01.313455Z"
const updatedAt = "2026-11-09T11:15:00.000000Z"

function stored(overrides: Partial<StoredRequest> = {}): StoredRequest {
  return {
    id: 7,
    student_name: "Fictional Student 01",
    student_id: "00012345",
    student_contact: "fictional.student@example.test",
    category: "General Student Life Inquiries",
    subject: "Question about a campus club fair",
    description: "Line one stays.\n\nLine two stays.",
    status: "New",
    assigned_to: null,
    assignee_display_name: null,
    owner_user_id: null,
    clarification_note: null,
    created_at: createdAt,
    updated_at: updatedAt,
    ...overrides,
  }
}

function listBody(items: StoredRequest[]) {
  return { items, total: items.length, limit: 20, offset: 0 }
}

describe("Request detail", () => {
  beforeEach(() => {
    installFetch((url) => detailResponse(url))
  })

  it("renders every stored field as read-only", async () => {
    renderApp("/requests/7")
    expect(
      await screen.findByRole("heading", { level: 1, name: "Request 7" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { level: 2, name: "Question about a campus club fair" }),
    ).toBeInTheDocument()
    expect(screen.getByText("Fictional Student 01")).toBeInTheDocument()
    expect(screen.getByText("00012345")).toBeInTheDocument()
    expect(screen.getByText("fictional.student@example.test")).toBeInTheDocument()
    expect(screen.getAllByText("General Student Life Inquiries").length).toBeGreaterThan(0)
    expect(screen.getAllByText("New").length).toBeGreaterThan(0)
    expect(screen.getByText(formatRequestTimestamp(createdAt))).toBeInTheDocument()
    expect(screen.getByText(formatRequestTimestamp(updatedAt))).toBeInTheDocument()
    const description = screen.getByText(/Line one stays/)
    expect(description).toHaveClass("whitespace-pre-wrap")
    expect(description.textContent).toContain("Line one stays.\n\nLine two stays.")
    expect(screen.queryByRole("textbox", { name: "Subject" })).not.toBeInTheDocument()
    expect(
      screen.getByRole("textbox", { name: "Internal Clarification Note" }),
    ).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Back to requests" })).toHaveAttribute(
      "href",
      "/requests",
    )
  })

  it("shows a not-found state for an unknown id", async () => {
    installFetch(() => jsonResponse({ detail: "Request not found" }, 404))
    renderApp("/requests/99")
    expect(
      await screen.findByRole("heading", { level: 1, name: "Request not found" }),
    ).toBeInTheDocument()
    expect(screen.queryByText("fictional.student@example.test")).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument()
  })

  it("treats a non-numeric id as not found without calling the API", async () => {
    const fetchMock = installFetch(() => jsonResponse(stored()))
    renderApp("/requests/abc")
    expect(
      await screen.findByRole("heading", { level: 1, name: "Request not found" }),
    ).toBeInTheDocument()
    expect(requestCalls(fetchMock)).toHaveLength(0)
  })

  it("returns to the filtered list from the back link", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url) => {
      if (url.includes("/activity")) {
        return jsonResponse({ items: [], total: 0 })
      }
      if (/\/api\/requests\/\d+/.test(url)) {
        return jsonResponse(stored())
      }
      return jsonResponse(listBody([stored({ subject: "Listed subject" })]))
    })
    renderApp({
      pathname: "/requests/7",
      state: { listSearch: "?q=fair&page=2" },
    })
    const back = screen.getByRole("link", { name: "Back to requests" })
    expect(back).toHaveAttribute("href", "/requests?q=fair&page=2")
    await user.click(back)
    expect(
      await screen.findByRole("heading", { level: 1, name: "Requests" }),
    ).toBeInTheDocument()
    await waitFor(() => {
      const params = lastListParams(fetchMock)
      expect(params.get("q")).toBe("fair")
      expect(params.get("offset")).toBe("20")
    })
    expect((await screen.findAllByText("Listed subject")).length).toBeGreaterThan(0)
  })

  it("retries a failed detail request", async () => {
    const user = userEvent.setup()
    let failed = true
    installFetch((url) => {
      if (failed) {
        return jsonResponse({ detail: "unavailable" }, 500)
      }
      return detailResponse(url)
    })
    renderApp("/requests/7")
    expect(
      await screen.findByRole("heading", { level: 1, name: "Could not load this request" }),
    ).toBeInTheDocument()
    failed = false
    await user.click(screen.getByRole("button", { name: "Retry" }))
    expect(
      await screen.findByRole("heading", { level: 1, name: "Request 7" }),
    ).toBeInTheDocument()
  })
})

const ASSIGNEE_OPTIONS = [
  "Unassigned",
  "Hessa",
  "Fay",
  "Zainah Zakarneh",
  "Anas",
  "Mohammed",
  "Nouriah",
]

const STATUS_OPTIONS = [
  "New",
  "Pending",
  "In Progress",
  "Awaiting Student Response",
  "Resolved",
]

describe("Request management", () => {
  beforeEach(() => {
    installFetch((url) => detailResponse(url))
  })

  it("offers Unassigned, the six employees, and the five statuses", async () => {
    const user = userEvent.setup()
    renderApp("/requests/7")
    await screen.findByRole("heading", { level: 1, name: "Request 7" })
    await user.click(screen.getByRole("combobox", { name: "Assigned To" }))
    expect(await screen.findByRole("option", { name: "Unassigned" })).toBeInTheDocument()
    for (const name of ASSIGNEE_OPTIONS) {
      expect(screen.getByRole("option", { name })).toBeInTheDocument()
    }
    await user.keyboard("{Escape}")
    await user.click(screen.getByRole("combobox", { name: "Request Status" }))
    for (const status of STATUS_OPTIONS) {
      expect(await screen.findByRole("option", { name: status })).toBeInTheDocument()
    }
  })

  it("loads an existing assignment, status, and note", async () => {
    installFetch((url) =>
      detailResponse(
        url,
        stored({
          assigned_to: "Zainah Zakarneh",
          status: "Pending",
          clarification_note: "Staff note",
        }),
      ),
    )
    renderApp("/requests/7")
    expect(await screen.findByRole("combobox", { name: "Assigned To" })).toHaveTextContent(
      "Zainah Zakarneh",
    )
    expect(screen.getByRole("combobox", { name: "Request Status" })).toHaveTextContent("Pending")
    expect(screen.getByRole("textbox", { name: "Internal Clarification Note" })).toHaveValue(
      "Staff note",
    )
    expect(screen.getByText("10 / 2000")).toBeInTheDocument()
    expect(
      screen.getByText(/Students and student employees do not receive this note/),
    ).toBeInTheDocument()
  })

  it("assigns a New request and shows In Progress from the response", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url, init) => {
      if (isPatch(init) && url.includes("/assignment")) {
        return jsonResponse(
          stored({
            assigned_to: "Hessa",
            status: "In Progress",
            updated_at: "2026-11-09T12:00:00.000000Z",
          }),
        )
      }
      return detailResponse(url)
    })
    renderApp("/requests/7")
    await screen.findByRole("heading", { level: 1, name: "Request 7" })
    await user.click(screen.getByRole("combobox", { name: "Assigned To" }))
    await user.click(await screen.findByRole("option", { name: "Hessa" }))
    await user.click(screen.getByRole("button", { name: "Save assignment" }))
    expect(await screen.findByText("Assigned to Hessa.")).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Assigned To" })).toHaveTextContent("Hessa")
    expect(screen.getByRole("combobox", { name: "Request Status" })).toHaveTextContent(
      "In Progress",
    )
    expect(screen.getAllByText("In Progress").length).toBeGreaterThan(0)
    expect(patchBodies(fetchMock, "/assignment")).toEqual([{ assigned_to: "Hessa" }])
    expect(detailGetCount(fetchMock)).toBe(1)
    expect(activityGetCount(fetchMock)).toBe(2)
  })

  it("reassigns without changing status or an unsaved note", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url, init) => {
      if (isPatch(init) && url.includes("/assignment")) {
        return jsonResponse(
          stored({
            assigned_to: "Nouriah",
            status: "In Progress",
            clarification_note: "Saved on server",
          }),
        )
      }
      return detailResponse(
        url,
        stored({
          assigned_to: "Hessa",
          status: "In Progress",
          clarification_note: "Saved on server",
        }),
      )
    })
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Internal Clarification Note" })
    expect(note).toHaveValue("Saved on server")
    await user.clear(note)
    await user.type(note, "Draft that must stay")
    await user.click(screen.getByRole("combobox", { name: "Assigned To" }))
    await user.click(await screen.findByRole("option", { name: "Nouriah" }))
    await user.click(screen.getByRole("button", { name: "Save assignment" }))
    expect(await screen.findByText("Reassigned to Nouriah.")).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Request Status" })).toHaveTextContent(
      "In Progress",
    )
    expect(note).toHaveValue("Draft that must stay")
    expect(patchBodies(fetchMock, "/assignment")).toEqual([{ assigned_to: "Nouriah" }])
  })

  it("clears an assignment and keeps the status", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url, init) => {
      if (isPatch(init) && url.includes("/assignment")) {
        return jsonResponse(stored({ assigned_to: null, status: "Pending" }))
      }
      return detailResponse(url, stored({ assigned_to: "Fay", status: "Pending" }))
    })
    renderApp("/requests/7")
    await screen.findByRole("combobox", { name: "Assigned To" })
    await user.click(screen.getByRole("combobox", { name: "Assigned To" }))
    await user.click(await screen.findByRole("option", { name: "Unassigned" }))
    await user.click(screen.getByRole("button", { name: "Save assignment" }))
    expect(await screen.findByText("Assignment cleared.")).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Request Status" })).toHaveTextContent("Pending")
    expect(patchBodies(fetchMock, "/assignment")).toEqual([{ assigned_to: null }])
  })

  it("updates status and keeps an unsaved note", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch((url, init) => {
      if (isPatch(init) && url.includes("/status")) {
        return jsonResponse(stored({ status: "Resolved", clarification_note: null }))
      }
      return detailResponse(url)
    })
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Internal Clarification Note" })
    await user.type(note, "Unsaved draft")
    await user.click(screen.getByRole("combobox", { name: "Request Status" }))
    await user.click(await screen.findByRole("option", { name: "Resolved" }))
    await user.click(screen.getByRole("button", { name: "Save status" }))
    expect(await screen.findByText("Status updated to Resolved.")).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Request Status" })).toHaveTextContent("Resolved")
    expect(note).toHaveValue("Unsaved draft")
    expect(patchBodies(fetchMock, "/status")).toEqual([{ status: "Resolved" }])
    expect(detailGetCount(fetchMock)).toBe(1)
    expect(activityGetCount(fetchMock)).toBe(2)
  })

  it("saves an optional note and clears it to null", async () => {
    const user = userEvent.setup()
    let noteValue: string | null = null
    const fetchMock = installFetch((url, init) => {
      if (isPatch(init) && url.includes("/note")) {
        const body = JSON.parse(String(init?.body)) as { clarification_note: string | null }
        noteValue = body.clarification_note
        return jsonResponse(stored({ clarification_note: noteValue }))
      }
      return detailResponse(url, stored({ clarification_note: noteValue }))
    })
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Internal Clarification Note" })
    await user.type(note, "  Fictional staff note  ")
    await user.click(screen.getByRole("button", { name: "Save note" }))
    expect(await screen.findByText("Note saved.")).toBeInTheDocument()
    expect(note).toHaveValue("Fictional staff note")
    expect(patchBodies(fetchMock, "/note")).toEqual([
      { clarification_note: "Fictional staff note" },
    ])

    await user.click(screen.getByRole("button", { name: "Clear note" }))
    expect(await screen.findByText("Note cleared.")).toBeInTheDocument()
    expect(note).toHaveValue("")
    expect(patchBodies(fetchMock, "/note")[1]).toEqual({ clarification_note: null })
  })

  it("blocks a note longer than 2000 characters", async () => {
    const fetchMock = installFetch((url) => detailResponse(url))
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Internal Clarification Note" })
    expect(screen.getByText("0 / 2000")).toBeInTheDocument()
    fireEvent.change(note, { target: { value: "b".repeat(2000) } })
    expect(screen.getByText("2000 / 2000")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Save note" })).toBeEnabled()
    fireEvent.change(note, { target: { value: "c".repeat(2001) } })
    expect(screen.getByText("2001 / 2000")).toBeInTheDocument()
    const save = screen.getByRole("button", { name: "Save note" })
    expect(save).toBeDisabled()
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Internal clarification note must be 2000 characters or fewer.",
    )
    const form = save.closest("form")
    expect(form).not.toBeNull()
    fireEvent.submit(form as HTMLFormElement)
    expect(patchBodies(fetchMock, "/note")).toEqual([])
    expect(note).toHaveValue("c".repeat(2001))
  })

  it("renders activity history without note text or a person named demo-system", async () => {
    const events = [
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
      {
        id: 2,
        request_id: 7,
        event_type: "assignment_changed",
        previous_value: null,
        new_value: "Hessa",
        actor: "demo-system",
        actor_type: "system",
        actor_user_id: null,
        created_at: "2026-11-09T10:20:00.000000Z",
      },
      {
        id: 3,
        request_id: 7,
        event_type: "assignment_changed",
        previous_value: "Hessa",
        new_value: "Nouriah",
        actor: "demo-system",
        actor_type: "system",
        actor_user_id: null,
        created_at: "2026-11-09T10:30:00.000000Z",
      },
      {
        id: 4,
        request_id: 7,
        event_type: "assignment_changed",
        previous_value: "Fay",
        new_value: null,
        actor: "demo-system",
        actor_type: "system",
        actor_user_id: null,
        created_at: "2026-11-09T10:40:00.000000Z",
      },
      {
        id: 5,
        request_id: 7,
        event_type: "status_changed",
        previous_value: "New",
        new_value: "In Progress",
        actor: "demo-system",
        actor_type: "system",
        actor_user_id: null,
        created_at: "2026-11-09T10:50:00.000000Z",
      },
    ]
    installFetch((url) => {
      if (url.includes("/activity")) {
        return jsonResponse({ items: events, total: events.length })
      }
      return detailResponse(
        url,
        stored({ clarification_note: "Note text must stay out of activity" }),
      )
    })
    renderApp("/requests/7")
    const list = await screen.findByRole("list", { name: "Activity history" })
    const items = within(list).getAllByRole("listitem")
    expect(items.map((item) => item.textContent?.replace(/\s+/g, " "))).toEqual([
      expect.stringContaining("Request created"),
      expect.stringContaining("Assigned to Hessa"),
      expect.stringContaining("Reassigned from Hessa to Nouriah"),
      expect.stringContaining("Unassigned (was Fay)"),
      expect.stringContaining("Status changed from New to In Progress"),
    ])
    expect(items[0]).toHaveTextContent("New value: New")
    expect(items[0]).toHaveTextContent(formatRequestTimestamp(createdAt))
    expect(items[0]).not.toHaveTextContent("Previous value")
    expect(items[2]).toHaveTextContent("Previous value: Hessa")
    expect(items[2]).toHaveTextContent("New value: Nouriah")
    expect(items[3]).toHaveTextContent("Previous value: Fay")
    expect(items[3]).not.toHaveTextContent("New value")
    expect(items[4]).toHaveTextContent("Previous value: New")
    expect(items[4]).toHaveTextContent("New value: In Progress")
    expect(within(list).getAllByText("Recorded by demo system")).toHaveLength(5)
    expect(within(list).queryByText("demo-system")).not.toBeInTheDocument()
    expect(within(list).queryByText("Note text must stay out of activity")).not.toBeInTheDocument()
    expect(screen.queryByText("demo-system")).not.toBeInTheDocument()
    expect(screen.getByRole("textbox", { name: "Internal Clarification Note" })).toHaveValue(
      "Note text must stay out of activity",
    )
  })

  it("shows an empty activity list", async () => {
    renderApp("/requests/7")
    expect(await screen.findByText("No activity recorded for this request.")).toBeInTheDocument()
  })

  it("retries a failed activity load", async () => {
    const user = userEvent.setup()
    let failed = true
    installFetch((url) => {
      if (url.includes("/activity")) {
        if (failed) {
          return jsonResponse({ detail: "unavailable" }, 500)
        }
        return jsonResponse({ items: [], total: 0 })
      }
      return detailResponse(url)
    })
    renderApp("/requests/7")
    expect(await screen.findByText("Activity unavailable")).toBeInTheDocument()
    expect(screen.getByText(/Activity could not be loaded \(HTTP 500\)/)).toBeInTheDocument()
    failed = false
    await user.click(screen.getByRole("button", { name: "Retry activity" }))
    expect(await screen.findByText("No activity recorded for this request.")).toBeInTheDocument()
  })

  it("keeps the note when the server rejects it", async () => {
    const user = userEvent.setup()
    installFetch((url, init) => {
      if (isPatch(init) && url.includes("/note")) {
        return jsonResponse(
          {
            detail: [
              {
                type: "value_error",
                loc: ["body", "clarification_note"],
                msg: "Value error, clarification_note must be at most 2000 characters",
              },
            ],
          },
          422,
        )
      }
      return detailResponse(url)
    })
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Internal Clarification Note" })
    await user.type(note, "Keep this draft")
    await user.click(screen.getByRole("button", { name: "Save note" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Internal clarification note must be 2000 characters or fewer.",
    )
    expect(note).toHaveValue("Keep this draft")
  })

  it("keeps the note when the network fails", async () => {
    const user = userEvent.setup()
    installFetch((url, init) => {
      if (isPatch(init) && url.includes("/note")) {
        return Promise.reject(new TypeError("Failed to fetch"))
      }
      return detailResponse(url)
    })
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Internal Clarification Note" })
    await user.type(note, "Keep this draft")
    await user.click(screen.getByRole("button", { name: "Save note" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be sent")
    expect(note).toHaveValue("Keep this draft")
  })

  it("keeps the note when assignment returns 404", async () => {
    const user = userEvent.setup()
    installFetch((url, init) => {
      if (isPatch(init) && url.includes("/assignment")) {
        return jsonResponse({ detail: "Request not found" }, 404)
      }
      return detailResponse(url, stored({ clarification_note: "Still here" }))
    })
    renderApp("/requests/7")
    const note = await screen.findByRole("textbox", { name: "Internal Clarification Note" })
    await user.type(note, " plus more")
    await user.click(screen.getByRole("combobox", { name: "Assigned To" }))
    await user.click(await screen.findByRole("option", { name: "Hessa" }))
    await user.click(screen.getByRole("button", { name: "Save assignment" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Request not found")
    expect(note).toHaveValue("Still here plus more")
    expect(screen.getByRole("combobox", { name: "Assigned To" })).toHaveTextContent("Hessa")
  })

  it("does not send a second assignment while the first is pending", async () => {
    const user = userEvent.setup()
    let patchCount = 0
    let release: (response: Response) => void = () => {}
    installFetch((url, init) => {
      if (isPatch(init) && url.includes("/assignment")) {
        patchCount += 1
        return new Promise((resolve) => {
          release = resolve
        })
      }
      return detailResponse(url)
    })
    renderApp("/requests/7")
    await screen.findByRole("heading", { level: 1, name: "Request 7" })
    await user.click(screen.getByRole("combobox", { name: "Assigned To" }))
    await user.click(await screen.findByRole("option", { name: "Anas" }))
    await user.click(screen.getByRole("button", { name: "Save assignment" }))
    const pending = await screen.findByRole("button", { name: "Saving assignment…" })
    expect(pending).toBeDisabled()
    expect(screen.getByRole("combobox", { name: "Assigned To" })).toBeDisabled()
    fireEvent.click(pending)
    expect(patchCount).toBe(1)
    release(jsonResponse(stored({ assigned_to: "Anas", status: "In Progress" })))
    expect(await screen.findByText("Assigned to Anas.")).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Request Status" })).toHaveTextContent(
      "In Progress",
    )
  })
})

function isPatch(init?: RequestInit): boolean {
  return (init?.method ?? "").toUpperCase() === "PATCH"
}

function patchBodies(
  fetchMock: { mock: { calls: unknown[][] } },
  action: string,
): unknown[] {
  return requestCalls(fetchMock)
    .filter((call) => {
      const init = call[1] as RequestInit | undefined
      return String(call[0]).includes(action) && isPatch(init)
    })
    .map((call) => JSON.parse(String((call[1] as RequestInit).body)))
}

function detailGetCount(fetchMock: { mock: { calls: unknown[][] } }): number {
  return requestCalls(fetchMock).filter((call) => {
    const init = call[1] as RequestInit | undefined
    const method = (init?.method ?? "GET").toUpperCase()
    return method === "GET" && /\/api\/requests\/\d+$/.test(String(call[0]))
  }).length
}

function activityGetCount(fetchMock: { mock: { calls: unknown[][] } }): number {
  return requestCalls(fetchMock).filter((call) => String(call[0]).includes("/activity")).length
}

function detailResponse(url: string, record = stored()) {
  if (url.includes("/api/follow-ups/assignees")) {
    return jsonResponse({ items: [] })
  }
  if (url.includes("/activity") || url.includes("/follow-ups")) {
    return jsonResponse({ items: [], total: 0 })
  }
  if (/\/api\/requests\/\d+/.test(url)) {
    return jsonResponse(record)
  }
  return jsonResponse(listBody([record]))
}

function lastListParams(fetchMock: { mock: { calls: unknown[][] } }) {
  const calls = requestCalls(fetchMock).filter(
    (call) => !/\/api\/requests\/\d+/.test(String(call[0])),
  )
  const url = String(calls[calls.length - 1]?.[0] ?? "")
  return new URL(url, "http://test.local").searchParams
}
