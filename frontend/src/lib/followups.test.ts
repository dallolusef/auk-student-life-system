import { describe, expect, it } from "vitest"

import {
  formatDueDate,
  isCalendarDate,
  parseAssigneeList,
  parseFollowUp,
  parseFollowUpList,
} from "@/lib/followups"

const followUp = {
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
  created_at: "2026-11-09T10:12:01.313455Z",
  updated_at: "2026-11-09T10:12:01.313455Z",
  completed_at: null,
  completed_by_user_id: null,
  completion_note: null,
}

describe("follow-up response parsing", () => {
  it("keeps a date-only due date and the server overdue flags", () => {
    const parsed = parseFollowUp(followUp)
    expect(parsed?.due_date).toBe("2026-07-15")
    expect(parsed?.is_overdue).toBe(true)
    expect(parsed?.is_due_today).toBe(false)
    expect(formatDueDate("2026-07-15")).toBe("15 Jul 2026")
    expect(isCalendarDate("2020-01-01")).toBe(true)
    expect(isCalendarDate("2026-02-31")).toBe(false)
    expect(isCalendarDate("2026-07-15T00:00:00Z")).toBe(false)
  })

  it("rejects unknown statuses, extra fields, and a shifted datetime", () => {
    expect(parseFollowUp({ ...followUp, status: "overdue" })).toBeNull()
    expect(parseFollowUp({ ...followUp, password_hash: "secret" })).toBeNull()
    expect(parseFollowUp({ ...followUp, due_date: "2026-07-15T00:00:00.000Z" })).toBeNull()
    expect(parseFollowUp({ ...followUp, is_overdue: "true" })).toBeNull()
    expect(parseFollowUpList({ items: [followUp], total: 1 })?.items).toHaveLength(1)
    expect(parseFollowUpList({ items: [followUp], total: 2 })).toBeNull()
  })

  it("accepts only assignee directory fields", () => {
    const assignee = {
      id: 8,
      username: "samira.employee.demo",
      display_name: "Samira Employee Demo",
      role: "student_employee",
    }
    expect(parseAssigneeList({ items: [assignee] })?.items).toEqual([assignee])
    expect(parseAssigneeList({ items: [{ ...assignee, password_hash: "no" }] })).toBeNull()
    expect(parseAssigneeList({ items: [assignee], total: 1 })).toBeNull()
  })
})
