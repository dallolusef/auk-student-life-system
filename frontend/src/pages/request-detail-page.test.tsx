import { screen, waitFor } from "@testing-library/react"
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
    installFetch((url) => {
      if (/\/api\/requests\/\d+/.test(url)) {
        return jsonResponse(stored())
      }
      return jsonResponse(listBody([stored()]))
    })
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
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument()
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
    installFetch(() => {
      if (failed) {
        return jsonResponse({ detail: "unavailable" }, 500)
      }
      return jsonResponse(stored())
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

function lastListParams(fetchMock: { mock: { calls: unknown[][] } }) {
  const calls = requestCalls(fetchMock).filter(
    (call) => !/\/api\/requests\/\d+/.test(String(call[0])),
  )
  const url = String(calls[calls.length - 1]?.[0] ?? "")
  return new URL(url, "http://test.local").searchParams
}
