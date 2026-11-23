import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it } from "vitest"

import { installFetch, renderApp } from "@/test/render-app"

describe("existing shell", () => {
  beforeEach(() => {
    installFetch()
  })

  it("shows the dashboard and a connected health indicator", async () => {
    renderApp("/")
    expect(screen.getByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument()
    expect(screen.getAllByText("Phase D1B").length).toBeGreaterThan(0)
    expect(await screen.findByText("Database ok")).toBeInTheDocument()
    expect(screen.getAllByText("Connected").length).toBeGreaterThan(0)
    expect(screen.getByText("sqlite")).toBeInTheDocument()
  })

  it("keeps placeholder and settings navigation working", async () => {
    const user = userEvent.setup()
    renderApp("/")
    await user.click(screen.getByRole("link", { name: "Requests" }))
    expect(
      await screen.findByRole("heading", { level: 1, name: "Requests" }),
    ).toBeInTheDocument()
    expect(screen.getByRole("searchbox", { name: "Search" })).toBeInTheDocument()

    await user.click(screen.getByRole("link", { name: "Create Request" }))
    expect(
      await screen.findByRole("heading", { level: 1, name: "Create Request" }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole("link", { name: "Reports" }))
    expect(
      await screen.findByRole("heading", { level: 1, name: "Reports" }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole("link", { name: "Settings" }))
    expect(
      await screen.findByRole("heading", { level: 1, name: "Settings" }),
    ).toBeInTheDocument()
    expect(screen.getByText(/Health request/)).toBeInTheDocument()

    await user.click(screen.getByRole("link", { name: "Dashboard" }))
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument()
  })
})