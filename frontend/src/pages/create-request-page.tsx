import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react"
import {
  CircleAlertIcon,
  CircleCheckIcon,
  FileTextIcon,
  ListChecksIcon,
  PlusIcon,
  SendIcon,
  ShieldIcon,
  UserRoundIcon,
} from "lucide-react"

import { useAuth } from "@/components/auth-state"
import { studentHasIdentity } from "@/lib/auth"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import {
  EMPTY_REQUEST_FORM,
  FIELD_LABELS,
  FIELD_LIMITS,
  REQUEST_CATEGORIES,
  RequestSubmissionError,
  createRequest,
  toCreatePayload,
  toStudentCreatePayload,
  validateRequestForm,
  type FieldErrors,
  type RequestField,
  type RequestFormValues,
  type RoleRequest,
} from "@/lib/requests"

const CATEGORY_ITEMS = REQUEST_CATEGORIES.map((category) => ({
  label: category,
  value: category,
}))

const TEXT_FIELDS = [
  "student_name",
  "student_id",
  "student_contact",
  "subject",
] as const

type TextFieldName = (typeof TEXT_FIELDS)[number]

export function CreateRequestPage() {
  const { user } = useAuth()
  const role = user?.role
  const identityLocked = role === "student"
  const registeredIdentity = studentHasIdentity(user) ? user : null
  const missingIdentity = identityLocked && registeredIdentity === null
  const [values, setValues] = useState<RequestFormValues>(EMPTY_REQUEST_FORM)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<RoleRequest | null>(null)
  const submitLock = useRef(false)
  const successRef = useRef<HTMLDivElement>(null)
  const locked = submitting || result !== null

  useEffect(() => {
    if (!result) {
      return
    }
    successRef.current?.focus()
  }, [result])

  function updateField(field: RequestField, value: string) {
    setValues((current) => ({ ...current, [field]: value }))
    setFormError(null)
    setErrors((current) => {
      if (!current[field]) {
        return current
      }
      const next = { ...current }
      delete next[field]
      return next
    })
  }

  function focusField(field: RequestField) {
    const element = document.getElementById(fieldId(field))
    element?.focus()
  }

  function resetForm() {
    setValues(EMPTY_REQUEST_FORM)
    setErrors({})
    setFormError(null)
    setResult(null)
    window.setTimeout(() => {
      focusField("student_name")
    }, 0)
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitLock.current || result) {
      return
    }

    if (missingIdentity) {
      setFormError("Your account has no registered student identity. Contact Student Life.")
      return
    }

    const nextErrors = identityLocked
      ? validateRequestDetails(values)
      : validateRequestForm(values)
    setErrors(nextErrors)
    const firstInvalid = (Object.keys(nextErrors) as RequestField[])[0]
    if (firstInvalid) {
      setFormError("Fix the highlighted fields before submitting.")
      focusField(firstInvalid)
      return
    }

    submitLock.current = true
    setSubmitting(true)
    setFormError(null)
    try {
      const created = await createRequest(
        identityLocked ? toStudentCreatePayload(values) : toCreatePayload(values),
      )
      setResult(created)
    } catch (error: unknown) {
      if (error instanceof RequestSubmissionError && error.status === 401) {
        return
      }
      if (error instanceof RequestSubmissionError) {
        setErrors(error.fieldErrors)
        setFormError(error.message)
        const first = (Object.keys(error.fieldErrors) as RequestField[])[0]
        if (first) {
          focusField(first)
        }
      } else {
        setFormError(
          "The request could not be sent. Check that the API is running, then try again. Your entries are still in the form.",
        )
      }
    } finally {
      submitLock.current = false
      setSubmitting(false)
    }
  }

  return (
    <section className="mx-auto flex w-full max-w-6xl flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-2xl font-medium tracking-tight">
          Create Request
        </h1>
        <p className="max-w-2xl text-sm text-muted-foreground">
          {role === "student"
            ? "Submit one fictional inquiry. The server attaches it to your account and saves it as New. This page does not assign it."
            : "Record one fictional student inquiry as unowned intake. The request is saved with status New. This page does not assign it. Open Requests to see what has been saved."}
        </p>
      </div>

      <div
        className="grid items-start gap-6 lg:grid-cols-3"
        data-testid="create-request-layout"
      >
        <form
          className="flex flex-col gap-6 lg:col-span-2"
          noValidate
          onSubmit={onSubmit}
          aria-busy={submitting}
        >
          {result ? (
            <div ref={successRef} tabIndex={-1} className="flex flex-col gap-3 outline-none">
              <Alert>
                <CircleCheckIcon />
                <AlertTitle>Request submitted</AlertTitle>
                <AlertDescription>
                  <p>
                    The request was saved. The form still shows what you
                    entered until you create another request.
                  </p>
                  <dl className="mt-3 grid gap-3 sm:grid-cols-2">
                    <div className="flex flex-col gap-1">
                      <dt className="text-muted-foreground">Request ID</dt>
                      <dd className="font-medium text-foreground">{result.id}</dd>
                    </div>
                    <div className="flex flex-col gap-1">
                      <dt className="text-muted-foreground">Status</dt>
                      <dd className="font-medium text-foreground">{result.status}</dd>
                    </div>
                  </dl>
                </AlertDescription>
              </Alert>
              <div>
                <Button type="button" variant="outline" onClick={resetForm}>
                  <PlusIcon data-icon="inline-start" />
                  Create another request
                </Button>
              </div>
            </div>
          ) : null}

          {formError ? (
            <Alert variant="destructive">
              <CircleAlertIcon />
              <AlertTitle>Request not submitted</AlertTitle>
              <AlertDescription>{formError}</AlertDescription>
            </Alert>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle>
                <h2 className="flex items-center gap-2 text-base leading-snug font-medium">
                  <UserRoundIcon className="size-4" />
                  Student Information
                </h2>
              </CardTitle>
              <CardDescription>
                {identityLocked
                  ? "These values come from your signed-in account and cannot be edited here."
                  : "Fictional identity and a contact string. Student ID is stored as text, including leading zeros."}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {identityLocked ? (
                <FieldGroup>
                  {missingIdentity ? (
                    <Alert variant="destructive">
                      <CircleAlertIcon />
                      <AlertTitle>Identity unavailable</AlertTitle>
                      <AlertDescription>
                        Your account has no registered student identity. Contact Student Life.
                      </AlertDescription>
                    </Alert>
                  ) : null}
                  <ReadOnlyIdentity
                    id="request-student-name"
                    label="Student name"
                    value={user?.display_name ?? ""}
                  />
                  <ReadOnlyIdentity
                    id="request-student-id"
                    label="Student ID"
                    value={registeredIdentity?.student_id ?? ""}
                  />
                  <ReadOnlyIdentity
                    id="request-student-email"
                    label="Student email"
                    value={registeredIdentity?.student_email ?? ""}
                  />
                </FieldGroup>
              ) : (
                <FieldGroup>
                  <TextControl
                    field="student_name"
                    value={values.student_name}
                    error={errors.student_name}
                    disabled={locked}
                    autoComplete="name"
                    onChange={(value) => updateField("student_name", value)}
                  />
                  <TextControl
                    field="student_id"
                    value={values.student_id}
                    error={errors.student_id}
                    disabled={locked}
                    autoComplete="off"
                    spellCheck={false}
                    onChange={(value) => updateField("student_id", value)}
                  />
                  <TextControl
                    field="student_contact"
                    value={values.student_contact}
                    error={errors.student_contact}
                    disabled={locked}
                    autoComplete="off"
                    onChange={(value) => updateField("student_contact", value)}
                  />
                </FieldGroup>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>
                <h2 className="flex items-center gap-2 text-base leading-snug font-medium">
                  <FileTextIcon className="size-4" />
                  Request Details
                </h2>
              </CardTitle>
              <CardDescription>
                Choose one category, then describe the inquiry. Internal
                spaces and line breaks in the description are kept.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <FieldGroup>
                <CategoryControl
                  value={values.category}
                  error={errors.category}
                  disabled={locked}
                  onChange={(value) => updateField("category", value)}
                />
                <TextControl
                  field="subject"
                  value={values.subject}
                  error={errors.subject}
                  disabled={locked}
                  onChange={(value) => updateField("subject", value)}
                />
                <DescriptionControl
                  value={values.description}
                  error={errors.description}
                  disabled={locked}
                  onChange={(value) => updateField("description", value)}
                />
              </FieldGroup>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>
                <h2 className="text-base leading-snug font-medium">Submit</h2>
              </CardTitle>
              <CardDescription>
                Fields marked with an asterisk are required. A failed submit
                keeps what you typed.
              </CardDescription>
            </CardHeader>
            <CardFooter className="justify-end">
              <Button type="submit" disabled={locked || missingIdentity}>
                {submitting ? (
                  <Spinner data-icon="inline-start" aria-hidden="true" />
                ) : (
                  <SendIcon data-icon="inline-start" />
                )}
                {submitting ? "Submitting" : "Submit request"}
              </Button>
            </CardFooter>
          </Card>
        </form>

        <aside className="flex flex-col gap-4">
          <SideCard
            icon={<ListChecksIcon className="size-4" />}
            title="Request Guidelines"
          >
            <ul className="flex list-disc flex-col gap-2 pl-4 text-sm text-muted-foreground">
              <li>Use fictional names, identifiers, and contacts only.</li>
              <li>Pick the category that best matches the inquiry.</li>
              <li>Subject is a short title. Description is the full question.</li>
              <li>New requests stay New. This page cannot assign them.</li>
            </ul>
          </SideCard>
          <SideCard
            icon={<CircleAlertIcon className="size-4" />}
            title="Required fields"
          >
            <ul className="flex list-disc flex-col gap-2 pl-4 text-sm text-muted-foreground">
              <li>Every field on the form is required.</li>
              <li>Spaces alone are not accepted.</li>
              <li>Student ID keeps leading zeros because it is text.</li>
              <li>Name and subject: 200 characters. Student ID: 32. Contact: 254. Description: 4000.</li>
            </ul>
          </SideCard>
          <SideCard
            icon={<ShieldIcon className="size-4" />}
            title="Privacy and demo data"
          >
            <p className="text-sm text-muted-foreground">
              This prototype stores submissions in the local database for the
              demo. Do not enter real student information. Nothing here is a
              university record. The server decides who owns the new row.
            </p>
          </SideCard>
        </aside>
      </div>
    </section>
  )
}

function validateRequestDetails(values: RequestFormValues): FieldErrors {
  const errors = validateRequestForm({
    ...values,
    student_name: "Registered Student",
    student_id: "DEMO-2026-001",
    student_contact: "registered.student@example.com",
  })
  delete errors.student_name
  delete errors.student_id
  delete errors.student_contact
  return errors
}

function ReadOnlyIdentity({ id, label, value }: { id: string; label: string; value: string }) {
  const hintId = `${id}-hint`
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input id={id} name={id} value={value} readOnly aria-readonly="true" aria-describedby={hintId} />
      <FieldDescription id={hintId}>From your signed-in account.</FieldDescription>
    </Field>
  )
}

function fieldId(field: RequestField): string {
  return `request-${field.replaceAll("_", "-")}`
}

function TextControl({
  field,
  value,
  error,
  disabled,
  onChange,
  autoComplete,
  spellCheck,
}: {
  field: TextFieldName
  value: string
  error?: string
  disabled: boolean
  onChange: (value: string) => void
  autoComplete?: string
  spellCheck?: boolean
}) {
  const limit = FIELD_LIMITS[field]
  return (
    <LabeledField
      field={field}
      error={error}
      hint={`Required. Maximum ${limit} characters. ${value.trim().length} / ${limit}.`}
    >
      {(describedBy) => (
        <Input
          id={fieldId(field)}
          name={field}
          value={value}
          disabled={disabled}
          autoComplete={autoComplete}
          spellCheck={spellCheck}
          aria-required="true"
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </LabeledField>
  )
}

function DescriptionControl({
  value,
  error,
  disabled,
  onChange,
}: {
  value: string
  error?: string
  disabled: boolean
  onChange: (value: string) => void
}) {
  const limit = FIELD_LIMITS.description
  return (
    <LabeledField
      field="description"
      error={error}
      hint={`Required. Maximum ${limit} characters. ${value.trim().length} / ${limit}.`}
    >
      {(describedBy) => (
        <Textarea
          id={fieldId("description")}
          name="description"
          value={value}
          disabled={disabled}
          rows={6}
          aria-required="true"
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </LabeledField>
  )
}

function CategoryControl({
  value,
  error,
  disabled,
  onChange,
}: {
  value: string
  error?: string
  disabled: boolean
  onChange: (value: string) => void
}) {
  return (
    <LabeledField
      field="category"
      error={error}
      hint="Required. Choose one of the six student-life categories."
    >
      {(describedBy) => (
        <Select
          items={CATEGORY_ITEMS}
          value={value || null}
          disabled={disabled}
          onValueChange={(next) => onChange(typeof next === "string" ? next : "")}
        >
          <SelectTrigger
            id={fieldId("category")}
            className="w-full"
            aria-required="true"
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
          >
            <SelectValue placeholder="Select a category" />
          </SelectTrigger>
          <SelectContent alignItemWithTrigger={false}>
            <SelectGroup>
              {REQUEST_CATEGORIES.map((category) => (
                <SelectItem key={category} value={category}>
                  {category}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      )}
    </LabeledField>
  )
}

function LabeledField({
  field,
  error,
  hint,
  children,
}: {
  field: RequestField
  error?: string
  hint: string
  children: (describedBy: string) => ReactNode
}) {
  const id = fieldId(field)
  const hintId = `${id}-hint`
  const errorId = `${id}-error`
  const describedBy = error ? `${hintId} ${errorId}` : hintId
  return (
    <Field data-invalid={error ? true : undefined}>
      <FieldLabel htmlFor={id}>
        {FIELD_LABELS[field]}
        <span className="text-destructive" aria-hidden="true">
          *
        </span>
      </FieldLabel>
      {children(describedBy)}
      <FieldDescription id={hintId}>{hint}</FieldDescription>
      {error ? <FieldError id={errorId}>{error}</FieldError> : null}
    </Field>
  )
}

function SideCard({
  icon,
  title,
  children,
}: {
  icon: ReactNode
  title: string
  children: ReactNode
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="flex items-center gap-2 text-base leading-snug font-medium">
            {icon}
            {title}
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  )
}
