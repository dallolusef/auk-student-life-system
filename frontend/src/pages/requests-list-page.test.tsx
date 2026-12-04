import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, useNavigate } from "react-router-dom"
import { beforeEach, describe, expect, it } from "vitest"

import App from "@/App"
import { TooltipProvider } from "@/components/ui/tooltip"
import type { StoredRequest } from "@/lib/requests"
import {
  installFetch,
  jsonResponse,
  renderApp,
  requestCalls,
} from "@/test/render-app"

function stored(overrides: Partial<StoredRequest> = {}): StoredRequest {
  return {
    id: 7,
    student_name: "Fictional Student 01",
    student_id: "00012345",
    student_contact: "fictional.student@example.test",
    category: "General Student Life Inquiries",
    subject: "Question about a campus club fair",
    description: "Full fictional description that must stay off the list.",
    status: "New",
    assigned_to: null,
    assignee_display_name: null,
    owner_user_id: null,
    clarification_note: null,
    created_at: "2026-11-09T10:12:01.313455Z",
    updated_at: "2026-11-09T11:15:00.000000Z",
    ...overrides,
  }
}

function listBody(
  items: StoredRequest[],
  total = items.length,
  limit = 20,
  offset = 0,
) {
  return { items, total, limit, offset }
}

function lastParams(fetchMock: { mock: { calls: unknown[][] } }) {
  const calls = requestCalls(fetchMock)
  const url = String(calls[calls.length - 1]?.[0] ?? "")
  return new URL(url, "http://test.local").searchParams
}

function listFrom(items: StoredRequest[], total = items.length) {
  return (url: string) => {
    const params = new URL(url, "http://test.local").searchParams
    const offset = Number(params.get("offset") ?? "0")
    const limit = Number(params.get("limit") ?? "20")
    return jsonResponse(
      listBody(items.slice(offset, offset + limit), total, limit, offset),
    )
  }
}

function HistoryButtons() {
  const navigate = useNavigate()
  return (
    <>
      <button type="button" onClick={() => navigate(-1)}>
        History back
      </button>
      <button type="button" onClick={() => navigate(1)}>
        History forward
      </button>
    </>
  )
}

function renderWithHistory(path: string) {
  return render(
    <TooltipProvider>
      <MemoryRouter initialEntries={[path]}>
        <HistoryButtons />
        <App />
      </MemoryRouter>
    </TooltipProvider>,
  )
}

describe("Requests list", () => {
  beforeEach(() => {
    installFetch(() => jsonResponse(listBody([stored()])))
  })

  it("renders the required columns and hides contact and description", async () => {
    renderApp("/requests")
    expect(
      await screen.findByRole("heading", { level: 1, name: "Requests" }),
    ).toBeInTheDocument()
    expect(
      screen.getAllByRole("columnheader").map((cell) => cell.textContent),
    ).toEqual([
      "Request ID",
      "Subject",
      "Student name",
      "Category",
      "Status",
      "Assigned To",
      "Created",
    ])
    expect(screen.getAllByText("Question about a campus club fair").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Fictional Student 01").length).toBeGreaterThan(0)
    expect(screen.getAllByText("General Student Life Inquiries").length).toBeGreaterThan(0)
    expect(screen.getAllByText("New").length).toBeGreaterThan(0)
    expect(screen.getAllByText("9 Nov 2026").length).toBeGreaterThan(0)
    expect(screen.queryByText("fictional.student@example.test")).not.toBeInTheDocument()
    expect(screen.queryByText(/must stay off the list/)).not.toBeInTheDocument()
    expect(screen.queryByText("00012345")).not.toBeInTheDocument()
  })

  it("shows a loading state until the list arrives", async () => {
    let resolveList: (response: Response) => void = () => {}
    installFetch(
      () =>
        new Promise((resolve) => {
          resolveList = resolve
        }),
    )
    renderApp("/requests")
    expect(screen.getByText("Loading requests")).toBeInTheDocument()
    resolveList(jsonResponse(listBody([stored()])))
    expect(
      (await screen.findAllByText("Question about a campus club fair")).length,
    ).toBeGreaterThan(0)
  })

  it("shows an empty state with a link to create a request", async () => {
    installFetch(() => jsonResponse(listBody([])))
    renderApp("/requests")
    const empty = await screen.findByTestId("requests-empty")
    expect(within(empty).getByText("No requests yet")).toBeInTheDocument()
    expect(within(empty).getByRole("link", { name: "Create Request" })).toHaveAttribute(
      "href",
      "/requests/new",
    )
  })

  it("shows no results and clears filters", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch(() => jsonResponse(listBody([])))
    renderApp("/requests?q=missing&category=Student%20Employment")
    const empty = await screen.findByTestId("requests-no-results")
    expect(within(empty).getByText("No matching requests")).toBeInTheDocument()
    await user.click(within(empty).getByRole("button", { name: "Clear filters" }))
    await waitFor(() => {
      const params = lastParams(fetchMock)
      expect(params.get("q")).toBeNull()
      expect(params.get("category")).toBeNull()
    })
    expect(screen.getByRole("searchbox", { name: "Search" })).toHaveValue("")
  })

  it("shows an error and retries", async () => {
    const user = userEvent.setup()
    let failed = true
    installFetch(() => {
      if (failed) {
        return jsonResponse({ detail: "unavailable" }, 503)
      }
      return jsonResponse(listBody([stored()]))
    })
    renderApp("/requests")
    expect(await screen.findByText("Could not load requests")).toBeInTheDocument()
    failed = false
    await user.click(screen.getByRole("button", { name: "Retry" }))
    expect(
      (await screen.findAllByText("Question about a campus club fair")).length,
    ).toBeGreaterThan(0)
  })

  it("sends search, category, and status query params", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch(() => jsonResponse(listBody([stored()])))
    renderApp("/requests")
    await screen.findByRole("searchbox", { name: "Search" })
    await user.type(screen.getByRole("searchbox", { name: "Search" }), "fair")
    await waitFor(() => {
      expect(lastParams(fetchMock).get("q")).toBe("fair")
    })

    await user.click(screen.getByRole("combobox", { name: "Category" }))
    await user.click(await screen.findByRole("option", { name: "Student Employment" }))
    await waitFor(() => {
      const params = lastParams(fetchMock)
      expect(params.get("q")).toBe("fair")
      expect(params.get("category")).toBe("Student Employment")
      expect(params.get("offset")).toBe("0")
    })

    await user.click(screen.getByRole("combobox", { name: "Status" }))
    await user.click(await screen.findByRole("option", { name: "Pending" }))
    await waitFor(() => {
      const params = lastParams(fetchMock)
      expect(params.get("q")).toBe("fair")
      expect(params.get("category")).toBe("Student Employment")
      expect(params.get("status")).toBe("Pending")
      expect(params.get("limit")).toBe("20")
      expect(params.get("offset")).toBe("0")
    })
  })

  it("resets to the first page when a filter changes", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch(listFrom([stored()], 1))
    renderApp("/requests?page=2")
    await waitFor(() => {
      expect(lastParams(fetchMock).get("offset")).toBe("20")
    })
    await user.type(screen.getByRole("searchbox", { name: "Search" }), "a")
    await waitFor(() => {
      const params = lastParams(fetchMock)
      expect(params.get("q")).toBe("a")
      expect(params.get("offset")).toBe("0")
    })
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled()
  })

  it("pages through results and disables the buttons at the bounds", async () => {
    const user = userEvent.setup()
    const items = Array.from({ length: 25 }, (_, index) =>
      stored({
        id: index + 1,
        subject: `Fictional subject ${String(index + 1).padStart(2, "0")}`,
        student_name: `Fictional Student ${String(index + 1).padStart(2, "0")}`,
      }),
    )
    installFetch(listFrom(items, items.length))
    renderApp("/requests")
    expect(await screen.findByText("Showing 1–20 of 25")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled()
    expect(screen.getAllByText("Fictional subject 01").length).toBeGreaterThan(0)
    expect(screen.queryByText("Fictional subject 21")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Next" }))
    expect(await screen.findByText("Showing 21–25 of 25")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Previous" })).toBeEnabled()
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled()
    expect(screen.getAllByText("Fictional subject 21").length).toBeGreaterThan(0)

    await user.click(screen.getByRole("button", { name: "Previous" }))
    expect(await screen.findByText("Showing 1–20 of 25")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled()
  })

  it("restores filters from the URL", async () => {
    const fetchMock = installFetch(() => jsonResponse(listBody([stored()])))
    renderApp(
      "/requests?q=fair&category=Student%20Employment&status=New&page=2",
    )
    await waitFor(() => {
      const params = lastParams(fetchMock)
      expect(params.get("q")).toBe("fair")
      expect(params.get("category")).toBe("Student Employment")
      expect(params.get("status")).toBe("New")
      expect(params.get("offset")).toBe("20")
    })
    expect(screen.getByRole("searchbox", { name: "Search" })).toHaveValue("fair")
    expect(screen.getByRole("combobox", { name: "Category" })).toHaveTextContent(
      "Student Employment",
    )
    expect(screen.getByRole("combobox", { name: "Status" })).toHaveTextContent("New")
  })

  it("ignores malformed URL params", async () => {
    const fetchMock = installFetch(() => jsonResponse(listBody([])))
    renderApp(
      `/requests?q=${encodeURIComponent("z".repeat(201))}&category=Housing&status=Closed&page=abc`,
    )
    await waitFor(() => {
      expect(requestCalls(fetchMock).length).toBeGreaterThan(0)
    })
    const params = lastParams(fetchMock)
    expect(params.get("q")).toBeNull()
    expect(params.get("category")).toBeNull()
    expect(params.get("status")).toBeNull()
    expect(params.get("offset")).toBe("0")
    expect(screen.getByRole("searchbox", { name: "Search" })).toHaveValue("")
    expect(screen.getByRole("combobox", { name: "Category" })).toHaveTextContent(
      "All categories",
    )
    expect(screen.getByRole("combobox", { name: "Status" })).toHaveTextContent(
      "All statuses",
    )
    expect(screen.getByRole("heading", { level: 1, name: "Requests" })).toBeInTheDocument()
  })

  it("updates the list when the browser moves back and forward", async () => {
    const user = userEvent.setup()
    installFetch((url) => {
      const category = new URL(url, "http://test.local").searchParams.get("category")
      if (category) {
        return jsonResponse(
          listBody([
            stored({
              id: 2,
              subject: "Club booth request",
              category: "Clubs & Organizations",
            }),
          ]),
        )
      }
      return jsonResponse(listBody([stored({ id: 1, subject: "Alpha subject" })]))
    })
    renderWithHistory("/requests")
    expect((await screen.findAllByText("Alpha subject")).length).toBeGreaterThan(0)

    await user.click(screen.getByRole("combobox", { name: "Category" }))
    await user.click(await screen.findByRole("option", { name: "Clubs & Organizations" }))
    expect((await screen.findAllByText("Club booth request")).length).toBeGreaterThan(0)
    await waitFor(() => {
      expect(screen.queryByText("Alpha subject")).not.toBeInTheDocument()
    })

    await user.click(screen.getByRole("button", { name: "History back" }))
    expect((await screen.findAllByText("Alpha subject")).length).toBeGreaterThan(0)
    expect(screen.queryByText("Club booth request")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "History forward" }))
    expect((await screen.findAllByText("Club booth request")).length).toBeGreaterThan(0)
    expect(screen.queryByText("Alpha subject")).not.toBeInTheDocument()
  })

  it("opens the request detail from a row", async () => {
    const user = userEvent.setup()
    installFetch((url) => {
      if (url.includes("/api/follow-ups/assignees")) {
        return jsonResponse({ items: [] })
      }
      if (url.includes("/activity") || url.includes("/follow-ups")) {
        return jsonResponse({ items: [], total: 0 })
      }
      if (/\/api\/requests\/\d+/.test(url)) {
        return jsonResponse(stored())
      }
      return jsonResponse(listBody([stored()]))
    })
    renderApp("/requests?q=fair")
    const link = (
      await screen.findAllByRole("link", { name: "Question about a campus club fair" })
    )[0]
    await user.click(link)
    expect(
      await screen.findByRole("heading", { level: 1, name: "Request 7" }),
    ).toBeInTheDocument()
    expect(screen.getByText(/must stay off the list/)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Back to requests" })).toHaveAttribute(
      "href",
      "/requests?q=fair",
    )
  })

  it("shows the assignee, or Unassigned when it is null", async () => {
    installFetch(() =>
      jsonResponse(
        listBody([
          stored({ id: 1, subject: "Assigned row", assigned_to: "Mohammed" }),
          stored({ id: 2, subject: "Open row", assigned_to: null }),
        ]),
      ),
    )
    renderApp("/requests")
    expect(await screen.findByRole("columnheader", { name: "Assigned To" })).toBeInTheDocument()
    expect(screen.getAllByText("Mohammed").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Unassigned").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Assigned row").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Open row").length).toBeGreaterThan(0)
    expect(screen.queryByText("fictional.student@example.test")).not.toBeInTheDocument()
  })
})
