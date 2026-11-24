import { fireEvent, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it } from "vitest"

import { REQUEST_CATEGORIES } from "@/lib/requests"
import {
  installFetch,
  jsonResponse,
  renderApp,
  requestCalls,
} from "@/test/render-app"

const storedRequest = {
  id: 7,
  student_name: "Fictional Student",
  student_id: "00012345",
  student_contact: "fictional.student@example.test",
  category: "General Student Life Inquiries",
  subject: "Question about a campus club fair",
  description: "First line.\n\nSecond line.",
  status: "New",
  assigned_to: null,
  assignee_display_name: null,
  owner_user_id: null,
  clarification_note: null,
  created_at: "2026-11-09T10:12:01.313455Z",
  updated_at: "2026-11-09T10:12:01.313455Z",
}

function textbox(name: string) {
  return screen.getByRole("textbox", { name })
}

async function chooseCategory(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("combobox", { name: "Category" }))
  await user.click(
    await screen.findByRole("option", { name: "General Student Life Inquiries" }),
  )
}

async function fillValid(user: ReturnType<typeof userEvent.setup>) {
  await user.type(textbox("Student name"), "Fictional Student")
  await user.type(textbox("Student ID"), "  00012345  ")
  await user.type(textbox("Student contact"), "fictional.student@example.test")
  await chooseCategory(user)
  await user.type(textbox("Subject"), "Question about a campus club fair")
  fireEvent.change(textbox("Description"), {
    target: { value: "  First line.\n\nSecond line.  " },
  })
}

describe("Create Request page", () => {
  beforeEach(() => {
    installFetch()
  })

  it("renders the form sections and a usable stacked layout", () => {
    renderApp("/requests/new")
    expect(
      screen.getByRole("heading", { level: 1, name: "Create Request" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Student Information" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Request Details" }),
    ).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Submit" })).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Request Guidelines" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Required fields" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Privacy and demo data" }),
    ).toBeInTheDocument()
    const layout = screen.getByTestId("create-request-layout")
    expect(layout.className).toContain("grid")
    expect(layout.className).toContain("lg:grid-cols-3")
    expect(screen.getByRole("link", { name: "Create Request" })).toHaveAttribute(
      "href",
      "/requests/new",
    )
  })

  it("lists all six categories", async () => {
    const user = userEvent.setup()
    renderApp("/requests/new")
    await user.click(screen.getByRole("combobox", { name: "Category" }))
    const options = await screen.findAllByRole("option")
    expect(options.map((option) => option.textContent)).toEqual([
      ...REQUEST_CATEGORIES,
    ])
  })

  it("rejects empty required fields without calling the API", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch()
    renderApp("/requests/new")
    await user.click(screen.getByRole("button", { name: "Submit request" }))
    expect(screen.getByText("Student name is required.")).toBeInTheDocument()
    expect(screen.getByText("Student ID is required.")).toBeInTheDocument()
    expect(screen.getByText("Student contact is required.")).toBeInTheDocument()
    expect(screen.getByText("Select a category.")).toBeInTheDocument()
    expect(screen.getByText("Subject is required.")).toBeInTheDocument()
    expect(screen.getByText("Description is required.")).toBeInTheDocument()
    expect(textbox("Student name")).toHaveAttribute("aria-invalid", "true")
    expect(textbox("Student name")).toHaveAttribute("aria-describedby")
    expect(requestCalls(fetchMock)).toHaveLength(0)
  })

  it("rejects whitespace-only values and keeps them in the form", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch()
    renderApp("/requests/new")
    await user.type(textbox("Student name"), "   ")
    await user.type(textbox("Student ID"), "   ")
    await user.type(textbox("Student contact"), "   ")
    await user.type(textbox("Subject"), "   ")
    fireEvent.change(textbox("Description"), {
      target: { value: "   " },
    })
    await user.click(screen.getByRole("button", { name: "Submit request" }))
    expect(screen.getByText("Student name cannot be only spaces.")).toBeInTheDocument()
    expect(screen.getByText("Student ID cannot be only spaces.")).toBeInTheDocument()
    expect(screen.getByText("Description cannot be only spaces.")).toBeInTheDocument()
    expect(textbox("Student name")).toHaveValue("   ")
    expect(requestCalls(fetchMock)).toHaveLength(0)
  })

  it("enforces maximum lengths and keeps the oversized value", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch()
    renderApp("/requests/new")
    const tooLong = "a".repeat(201)
    fireEvent.change(textbox("Student name"), {
      target: { value: tooLong },
    })
    await user.click(screen.getByRole("button", { name: "Submit request" }))
    expect(
      screen.getByText("Student name must be 200 characters or fewer."),
    ).toBeInTheDocument()
    expect(textbox("Student name")).toHaveValue(tooLong)
    expect(requestCalls(fetchMock)).toHaveLength(0)
  })

  it("submits exactly six fields and shows the returned id and New status", async () => {
    const user = userEvent.setup()
    const fetchMock = installFetch(() => jsonResponse(storedRequest, 201))
    renderApp("/requests/new")
    await fillValid(user)
    await user.click(screen.getByRole("button", { name: "Submit request" }))

    expect(await screen.findByText("Request submitted")).toBeInTheDocument()
    expect(screen.getByText("7")).toBeInTheDocument()
    expect(screen.getByText("New")).toBeInTheDocument()
    expect(textbox("Student name")).toHaveValue("Fictional Student")
    expect(textbox("Student ID")).toHaveValue("  00012345  ")

    const posts = requestCalls(fetchMock)
    expect(posts).toHaveLength(1)
    const init = posts[0]?.[1] as RequestInit
    expect(init.method).toBe("POST")
    const body = JSON.parse(String(init.body)) as Record<string, unknown>
    expect(Object.keys(body).sort()).toEqual([
      "category",
      "description",
      "student_contact",
      "student_id",
      "student_name",
      "subject",
    ])
    expect(body).toEqual({
      student_name: "Fictional Student",
      student_id: "00012345",
      student_contact: "fictional.student@example.test",
      category: "General Student Life Inquiries",
      subject: "Question about a campus club fair",
      description: "First line.\n\nSecond line.",
    })

    await user.click(screen.getByRole("button", { name: "Create another request" }))
    expect(screen.queryByText("Request submitted")).not.toBeInTheDocument()
    expect(textbox("Student name")).toHaveValue("")
    expect(textbox("Student ID")).toHaveValue("")
    expect(textbox("Description")).toHaveValue("")
  })

  it("keeps entered data when the server returns 422", async () => {
    const user = userEvent.setup()
    installFetch(() =>
      jsonResponse(
        {
          detail: [
            {
              type: "value_error",
              loc: ["body", "student_id"],
              msg: "student_id must be a string so leading zeros are preserved",
            },
          ],
        },
        422,
      ),
    )
    renderApp("/requests/new")
    await fillValid(user)
    await user.click(screen.getByRole("button", { name: "Submit request" }))
    expect(await screen.findByText(/highlighted fields/)).toBeInTheDocument()
    expect(
      screen.getByText("student_id must be a string so leading zeros are preserved"),
    ).toBeInTheDocument()
    expect(textbox("Student ID")).toHaveAttribute("aria-invalid", "true")
    expect(textbox("Student name")).toHaveValue("Fictional Student")
    expect(textbox("Student ID")).toHaveValue("  00012345  ")
    expect(screen.queryByText("Request submitted")).not.toBeInTheDocument()
  })

  it("keeps entered data when the network request fails", async () => {
    const user = userEvent.setup()
    installFetch(() => Promise.reject(new TypeError("Failed to fetch")))
    renderApp("/requests/new")
    await fillValid(user)
    await user.click(screen.getByRole("button", { name: "Submit request" }))
    expect(await screen.findByText(/could not be sent/)).toBeInTheDocument()
    expect(textbox("Subject")).toHaveValue("Question about a campus club fair")
    expect(screen.queryByText("Request submitted")).not.toBeInTheDocument()
  })

  it("prevents a second submission while the first is in flight", async () => {
    const user = userEvent.setup()
    let release: (response: Response) => void = () => {}
    const fetchMock = installFetch(
      () =>
        new Promise((resolve) => {
          release = resolve
        }),
    )
    renderApp("/requests/new")
    await fillValid(user)
    const form = screen.getByRole("button", { name: "Submit request" }).closest("form")
    expect(form).not.toBeNull()
    fireEvent.submit(form!)
    expect(await screen.findByRole("button", { name: "Submitting" })).toBeDisabled()
    expect(requestCalls(fetchMock)).toHaveLength(1)
    fireEvent.submit(form!)
    expect(requestCalls(fetchMock)).toHaveLength(1)
    release(jsonResponse(storedRequest, 201))
    expect(await screen.findByText("Request submitted")).toBeInTheDocument()
    expect(requestCalls(fetchMock)).toHaveLength(1)
  })
})
