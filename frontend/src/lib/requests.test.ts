import { describe, expect, it } from "vitest"

import {
  EMPTY_REQUEST_FORM,
  FIELD_LIMITS,
  SEARCH_MAX_LENGTH,
  fieldErrorsFromDetail,
  parseRequestId,
  parseRequestListParams,
  toCreatePayload,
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
