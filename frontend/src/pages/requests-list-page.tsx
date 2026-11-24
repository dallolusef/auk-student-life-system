import { useEffect, useState } from "react"
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom"
import { InboxIcon, SearchIcon } from "lucide-react"

import { useAuth } from "@/components/auth-state"
import { NotPermitted } from "@/components/not-permitted"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button, buttonVariants } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  REQUEST_CATEGORIES,
  REQUEST_PAGE_SIZE,
  REQUEST_STATUSES,
  RequestApiError,
  SEARCH_MAX_LENGTH,
  formatAssignee,
  formatRequestDate,
  hasAssignment,
  isAbortError,
  isRequestCategory,
  isRequestStatus,
  listRequests,
  parseRequestListParams,
  type RequestListParams,
  type RequestListResponse,
  type RoleRequest,
} from "@/lib/requests"
import { canCreateRequest, canSeeAssignee } from "@/lib/auth"
import { cn } from "@/lib/utils"

const ALL = "all"

const CATEGORY_ITEMS = [
  { label: "All categories", value: ALL },
  ...REQUEST_CATEGORIES.map((category) => ({ label: category, value: category })),
]

const STATUS_ITEMS = [
  { label: "All statuses", value: ALL },
  ...REQUEST_STATUSES.map((status) => ({ label: status, value: status })),
]

type ListView =
  | { status: "loading" }
  | { status: "ready"; data: RequestListResponse }
  | { status: "forbidden" }
  | { status: "error"; message: string }

export function RequestsListPage() {
  const { user } = useAuth()
  const role = user?.role ?? "staff"
  const showAssignee = canSeeAssignee(role)
  const showCreate = canCreateRequest(role)
  const [searchParams, setSearchParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const applied = parseRequestListParams(searchParams)
  const [searchText, setSearchText] = useState(applied.q)
  const [trackedQuery, setTrackedQuery] = useState(applied.q)
  const [retry, setRetry] = useState(0)
  const requestKey = `${applied.q}\n${applied.category}\n${applied.status}\n${applied.page}\n${retry}`
  const [loaded, setLoaded] = useState<{ key: string; view: Exclude<ListView, { status: "loading" }> } | null>(null)

  if (trackedQuery !== applied.q) {
    setTrackedQuery(applied.q)
    if (searchText.trim() !== applied.q) {
      setSearchText(applied.q)
    }
  }

  const view: ListView = loaded?.key === requestKey ? loaded.view : { status: "loading" }

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    listRequests(
      {
        q: applied.q || undefined,
        category: applied.category || undefined,
        status: applied.status || undefined,
        limit: REQUEST_PAGE_SIZE,
        offset: (applied.page - 1) * REQUEST_PAGE_SIZE,
      },
      controller.signal,
    )
      .then((data) => {
        if (active) {
          setLoaded({ key: requestKey, view: { status: "ready", data } })
        }
      })
      .catch((error: unknown) => {
        if (!active || isAbortError(error)) {
          return
        }
        if (error instanceof RequestApiError && error.status === 401) {
          return
        }
        if (error instanceof RequestApiError && error.status === 403) {
          setLoaded({ key: requestKey, view: { status: "forbidden" } })
          return
        }
        const message =
          error instanceof RequestApiError
            ? error.message
            : "The request list could not be loaded. Check that the API is running, then try again."
        setLoaded({ key: requestKey, view: { status: "error", message } })
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [applied.q, applied.category, applied.status, applied.page, requestKey, retry])

  function commit(next: RequestListParams) {
    if (
      next.q === applied.q &&
      next.category === applied.category &&
      next.status === applied.status &&
      next.page === applied.page
    ) {
      return
    }
    setSearchParams(pageQuery(next), { replace: false })
  }

  function onSearchChange(value: string) {
    const limited = value.slice(0, SEARCH_MAX_LENGTH)
    setSearchText(limited)
    commit({ ...applied, q: limited.trim(), page: 1 })
  }

  function clearFilters() {
    setSearchText("")
    commit({ q: "", category: "", status: "", page: 1 })
  }

  function openRequest(id: number) {
    navigate(`/requests/${id}`, { state: { listSearch: location.search } })
  }

  const filtersActive = applied.q !== "" || applied.category !== "" || applied.status !== ""
  const noResults =
    view.status === "ready" && view.data.total === 0 && filtersActive
  const emptyCollection =
    view.status === "ready" && view.data.total === 0 && !filtersActive

  return (
    <section className="mx-auto flex w-full max-w-6xl flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-2xl font-medium tracking-tight">
          {role === "student" ? "My requests" : "Requests"}
        </h1>
        <p className="max-w-2xl text-sm text-muted-foreground">
          {role === "student"
            ? "Requests the server has attached to your account, newest first. Open a row for its status and the activity you are allowed to see."
            : role === "student_employee"
              ? "The request queue, newest first. Open a row to assign it. Status changes and the staff note are not available here."
              : "Fictional requests stored on this machine, newest first. Open a row for the full record, including contact and description. Assign a request, change its status, or edit the staff note on that page."}
        </p>
      </div>

      <div className="grid gap-3 md:grid-cols-[minmax(0,1.4fr)_minmax(12rem,1fr)_minmax(12rem,1fr)]">
        <div className="flex min-w-0 flex-col gap-1.5">
          <label htmlFor="request-search" className="text-sm font-medium">
            Search
          </label>
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              id="request-search"
              type="search"
              name="q"
              value={searchText}
              maxLength={SEARCH_MAX_LENGTH}
              placeholder="Subject, student name, or student ID"
              autoComplete="off"
              className="pl-8"
              onChange={(event) => onSearchChange(event.target.value)}
            />
          </div>
        </div>
        <FilterSelect
          id="request-category"
          label="Category"
          value={applied.category || ALL}
          items={CATEGORY_ITEMS}
          onChange={(value) =>
            commit({
              ...applied,
              category: isRequestCategory(value) ? value : "",
              page: 1,
            })
          }
        />
        <FilterSelect
          id="request-status"
          label="Status"
          value={applied.status || ALL}
          items={STATUS_ITEMS}
          onChange={(value) =>
            commit({
              ...applied,
              status: isRequestStatus(value) ? value : "",
              page: 1,
            })
          }
        />
      </div>

      {filtersActive && !noResults ? (
        <div>
          <Button type="button" variant="outline" onClick={clearFilters}>
            Clear filters
          </Button>
        </div>
      ) : null}

      {view.status === "loading" ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner aria-hidden="true" />
          <p>Loading requests</p>
        </div>
      ) : null}

      {view.status === "forbidden" ? (
        <NotPermitted description="Your account cannot view this request list." />
      ) : null}

      {view.status === "error" ? (
        <Alert variant="destructive">
          <AlertTitle>Could not load requests</AlertTitle>
          <AlertDescription>
            <p>{view.message}</p>
            <div className="mt-3">
              <Button type="button" variant="outline" onClick={() => setRetry((current) => current + 1)}>
                Retry
              </Button>
            </div>
          </AlertDescription>
        </Alert>
      ) : null}

      {emptyCollection ? (
        <Empty className="border bg-card" data-testid="requests-empty">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <InboxIcon />
            </EmptyMedia>
            <EmptyTitle>No requests yet</EmptyTitle>
            <EmptyDescription>
              There are no fictional requests in this local database.
            </EmptyDescription>
          </EmptyHeader>
          {showCreate ? (
            <EmptyContent>
              <Link to="/requests/new" className={cn(buttonVariants())}>
                Create Request
              </Link>
            </EmptyContent>
          ) : null}
        </Empty>
      ) : null}

      {noResults ? (
        <Empty className="border bg-card" data-testid="requests-no-results">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <SearchIcon />
            </EmptyMedia>
            <EmptyTitle>No matching requests</EmptyTitle>
            <EmptyDescription>
              No requests match these filters.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button type="button" variant="outline" onClick={clearFilters}>
              Clear filters
            </Button>
          </EmptyContent>
        </Empty>
      ) : null}

      {view.status === "ready" && view.data.total > 0 ? (
        <>
          <div className="hidden md:block">
            <Card>
              <CardContent className="px-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Request ID</TableHead>
                      <TableHead>Subject</TableHead>
                      <TableHead>Student name</TableHead>
                      <TableHead>Category</TableHead>
                      <TableHead>Status</TableHead>
                      {showAssignee ? <TableHead>Assigned To</TableHead> : null}
                      <TableHead>Created</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {view.data.items.map((item) => (
                      <TableRow
                        key={item.id}
                        className="cursor-pointer"
                        onClick={(event) => {
                          const target = event.target
                          if (target instanceof Element && target.closest("a")) {
                            return
                          }
                          openRequest(item.id)
                        }}
                      >
                        <TableCell>{item.id}</TableCell>
                        <TableCell className="whitespace-normal font-medium">
                          <Link
                            to={`/requests/${item.id}`}
                            state={{ listSearch: location.search }}
                            className="rounded-sm hover:underline focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                          >
                            {item.subject}
                          </Link>
                        </TableCell>
                        <TableCell className="whitespace-normal">{item.student_name}</TableCell>
                        <TableCell className="whitespace-normal">{item.category}</TableCell>
                        <TableCell>
                          <Badge variant="outline">{item.status}</Badge>
                        </TableCell>
                        {showAssignee ? (
                          <TableCell className="whitespace-normal">
                            {hasAssignment(item) ? formatAssignee(item.assigned_to) : "Unassigned"}
                          </TableCell>
                        ) : null}
                        <TableCell>
                          <time dateTime={item.created_at}>{formatRequestDate(item.created_at)}</time>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          </div>
          <div className="flex flex-col gap-3 md:hidden">
            {view.data.items.map((item) => (
              <RequestCard
                key={item.id}
                item={item}
                listSearch={location.search}
                showAssignee={showAssignee}
              />
            ))}
          </div>
        </>
      ) : null}

      {view.status === "ready" ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-muted-foreground">{showingLine(view.data)}</p>
          <nav aria-label="Pagination" className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={applied.page <= 1}
              onClick={() => commit({ ...applied, page: applied.page - 1 })}
            >
              Previous
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={!hasNextPage(view.data)}
              onClick={() => commit({ ...applied, page: applied.page + 1 })}
            >
              Next
            </Button>
          </nav>
        </div>
      ) : null}
    </section>
  )
}

function pageQuery(params: RequestListParams): URLSearchParams {
  const search = new URLSearchParams()
  if (params.q) {
    search.set("q", params.q)
  }
  if (params.category) {
    search.set("category", params.category)
  }
  if (params.status) {
    search.set("status", params.status)
  }
  if (params.page > 1) {
    search.set("page", String(params.page))
  }
  return search
}

function showingLine(data: RequestListResponse): string {
  if (data.total === 0 || data.items.length === 0) {
    return `Showing 0 of ${data.total}`
  }
  const start = data.offset + 1
  const end = data.offset + data.items.length
  return `Showing ${start}–${end} of ${data.total}`
}

function hasNextPage(data: RequestListResponse): boolean {
  return data.offset + data.items.length < data.total
}

function FilterSelect({
  id,
  label,
  value,
  items,
  onChange,
}: {
  id: string
  label: string
  value: string
  items: { label: string; value: string }[]
  onChange: (value: string) => void
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <Select
        items={items}
        value={value}
        onValueChange={(next) => onChange(typeof next === "string" ? next : ALL)}
      >
        <SelectTrigger id={id} className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent alignItemWithTrigger={false}>
          <SelectGroup>
            {items.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </div>
  )
}

function RequestCard({
  item,
  listSearch,
  showAssignee,
}: {
  item: RoleRequest
  listSearch: string
  showAssignee: boolean
}) {
  return (
    <Link
      to={`/requests/${item.id}`}
      state={{ listSearch }}
      aria-label={item.subject}
      className="flex flex-col gap-3 rounded-xl bg-card p-4 text-sm ring-1 ring-foreground/10 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
    >
      <div className="flex items-start justify-between gap-3">
        <span className="font-medium">{item.subject}</span>
        <Badge variant="outline">{item.status}</Badge>
      </div>
      <dl className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-1">
          <dt className="text-muted-foreground">Request ID</dt>
          <dd>{item.id}</dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-muted-foreground">Created</dt>
          <dd>
            <time dateTime={item.created_at}>{formatRequestDate(item.created_at)}</time>
          </dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-muted-foreground">Student name</dt>
          <dd>{item.student_name}</dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-muted-foreground">Category</dt>
          <dd>{item.category}</dd>
        </div>
        {showAssignee ? (
          <div className="flex flex-col gap-1">
            <dt className="text-muted-foreground">Assigned To</dt>
            <dd>{hasAssignment(item) ? formatAssignee(item.assigned_to) : "Unassigned"}</dd>
          </div>
        ) : null}
      </dl>
    </Link>
  )
}
