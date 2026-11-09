import { useEffect, useState } from "react"
import { Link, useLocation, useParams } from "react-router-dom"
import { ArrowLeftIcon, FileQuestionIcon } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Spinner } from "@/components/ui/spinner"
import {
  RequestApiError,
  formatRequestTimestamp,
  getRequest,
  isAbortError,
  parseRequestId,
  type StoredRequest,
} from "@/lib/requests"

type DetailView =
  | { status: "loading" }
  | { status: "ready"; request: StoredRequest }
  | { status: "not-found" }
  | { status: "error"; message: string }

export function RequestDetailPage() {
  const params = useParams()
  const location = useLocation()
  const id = parseRequestId(params.id)
  const backTo = listPathFromState(location.state)
  const [retry, setRetry] = useState(0)
  const [loaded, setLoaded] = useState<{
    id: number
    retry: number
    view: Exclude<DetailView, { status: "loading" }>
  } | null>(null)
  const view: DetailView =
    id == null
      ? { status: "not-found" }
      : loaded?.id === id && loaded.retry === retry
        ? loaded.view
        : { status: "loading" }

  useEffect(() => {
    if (id == null) {
      return
    }
    const controller = new AbortController()
    let active = true
    const requestId = id
    getRequest(requestId, controller.signal)
      .then((request) => {
        if (active) {
          setLoaded({ id: requestId, retry, view: { status: "ready", request } })
        }
      })
      .catch((error: unknown) => {
        if (!active || isAbortError(error)) {
          return
        }
        if (error instanceof RequestApiError && error.status === 404) {
          setLoaded({ id: requestId, retry, view: { status: "not-found" } })
          return
        }
        const message =
          error instanceof RequestApiError
            ? error.message
            : "This request could not be loaded. Check that the API is running, then try again."
        setLoaded({ id: requestId, retry, view: { status: "error", message } })
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [id, retry])

  return (
    <section className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <div>
        <Link
          to={backTo}
          className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeftIcon className="size-4" />
          Back to requests
        </Link>
      </div>

      {view.status === "loading" ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner aria-hidden="true" />
          <p>Loading request</p>
        </div>
      ) : null}

      {view.status === "not-found" ? (
        <Empty className="border bg-card">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FileQuestionIcon />
            </EmptyMedia>
            <EmptyTitle>
              <h1 className="font-heading text-lg font-medium tracking-tight">
                Request not found
              </h1>
            </EmptyTitle>
            <EmptyDescription>
              There is no request with this id in the local database.
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : null}

      {view.status === "error" ? (
        <div className="flex flex-col gap-4">
          <h1 className="font-heading text-2xl font-medium tracking-tight">
            Could not load this request
          </h1>
          <Alert variant="destructive">
            <AlertTitle>Request unavailable</AlertTitle>
            <AlertDescription>
              <p>{view.message}</p>
              <div className="mt-3">
                <Button type="button" variant="outline" onClick={() => setRetry((current) => current + 1)}>
                  Retry
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        </div>
      ) : null}

      {view.status === "ready" ? <RequestRecord request={view.request} /> : null}
    </section>
  )
}

function listPathFromState(state: unknown): string {
  if (!state || typeof state !== "object" || !("listSearch" in state)) {
    return "/requests"
  }
  const search = (state as { listSearch: unknown }).listSearch
  if (typeof search !== "string" || search === "") {
    return "/requests"
  }
  if (!search.startsWith("?") || /[\r\n\\]/.test(search)) {
    return "/requests"
  }
  return `/requests${search}`
}

function RequestRecord({ request }: { request: StoredRequest }) {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="font-heading text-2xl font-medium tracking-tight">
            Request {request.id}
          </h1>
          <Badge>{request.status}</Badge>
        </div>
        <p className="text-sm text-muted-foreground">{request.category}</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>
            <h2 className="text-base leading-snug font-medium">{request.subject}</h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm whitespace-pre-wrap">{request.description}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>
            <h2 className="text-base leading-snug font-medium">Details</h2>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-4 sm:grid-cols-2">
            <Field label="Request ID" value={String(request.id)} />
            <div className="flex flex-col gap-1">
              <dt className="text-sm text-muted-foreground">Status</dt>
              <dd>
                <Badge variant="outline">{request.status}</Badge>
              </dd>
            </div>
            <Field label="Category" value={request.category} />
            <Field label="Student name" value={request.student_name} />
            <Field label="Student ID" value={request.student_id} mono />
            <Field label="Student contact" value={request.student_contact} />
            <Timestamp label="Created" value={request.created_at} />
            <Timestamp label="Updated" value={request.updated_at} />
          </dl>
        </CardContent>
      </Card>
    </div>
  )
}

function Field({
  label,
  value,
  mono = false,
}: {
  label: string
  value: string
  mono?: boolean
}) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className={mono ? "font-mono text-sm break-all" : "text-sm break-words"}>
        {value}
      </dd>
    </div>
  )
}

function Timestamp({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="text-sm">
        <time dateTime={value}>{formatRequestTimestamp(value)}</time>
      </dd>
    </div>
  )
}
