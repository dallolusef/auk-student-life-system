import { Link } from "react-router-dom"
import { ShieldIcon } from "lucide-react"

import { buttonVariants } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"

export function NotPermitted({
  title = "Not permitted",
  description = "Your account cannot open this page.",
  heading = "h1",
}: {
  title?: string
  description?: string
  heading?: "h1" | "p"
}) {
  const TitleTag = heading
  return (
    <Empty className="border bg-card">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <ShieldIcon />
        </EmptyMedia>
        <EmptyTitle>
          <TitleTag className="font-heading text-lg font-medium tracking-tight">{title}</TitleTag>
        </EmptyTitle>
        <EmptyDescription>{description}</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Link to="/" className={buttonVariants({ variant: "outline" })}>
          Back to dashboard
        </Link>
      </EmptyContent>
    </Empty>
  )
}
