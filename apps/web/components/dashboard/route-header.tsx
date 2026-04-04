import type { ReactNode } from "react"

import { Badge } from "@/components/ui/badge"
import { dashboardPillClassName } from "@/components/dashboard/pill-styles"

type RouteHeaderProps = {
  eyebrow: string
  title: string
  description: string
  actions?: ReactNode
}

export function RouteHeader({ eyebrow, title, description, actions }: RouteHeaderProps) {
  return (
    <header className="relative rounded-[2rem] border border-border/80 bg-card/90 px-6 py-5 shadow-sm backdrop-blur">
      <div className="absolute inset-x-0 top-0 h-40 bg-[radial-gradient(circle_at_top,_hsl(var(--primary)/0.10),_transparent_55%)]" />
      <div className="relative flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
        <div className="space-y-3">
          <Badge variant="outline" className={dashboardPillClassName()}>
            {eyebrow}
          </Badge>
          <div className="space-y-2">
            <h1 className="max-w-4xl text-3xl font-semibold tracking-tight text-foreground md:text-4xl">
              {title}
            </h1>
            <p className="max-w-3xl text-sm leading-6 text-muted-foreground">{description}</p>
          </div>
        </div>
        {actions ? <div className="w-full max-w-xl shrink-0 lg:w-auto">{actions}</div> : null}
      </div>
    </header>
  )
}
