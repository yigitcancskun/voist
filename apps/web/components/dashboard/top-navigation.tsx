"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { HugeiconsIcon } from "@hugeicons/react"
import { AiVoiceIcon } from "@hugeicons/core-free-icons"

import {
  NavigationMenu,
  NavigationMenuItem,
  NavigationMenuLink,
  NavigationMenuList,
  navigationMenuTriggerStyle,
} from "@/components/ui/navigation-menu"
import { cn } from "@/lib/utils"

const NAV_ITEMS = [
  { href: "/rtc", label: "RTC" },
  { href: "/live-monitor", label: "Live Monitor" },
  { href: "/live-ops", label: "Live Ops" },
  { href: "/session-intelligence", label: "Session Intelligence" },
  { href: "/dpo-review", label: "DPO Review" },
] as const

export function TopNavigation() {
  const pathname = usePathname()

  return (
    <div className="sticky top-0 z-40 border-b border-border/60 bg-background/85 backdrop-blur">
      <div className="mx-auto flex w-full max-w-[1600px] items-center justify-between gap-4 px-4 py-4 md:px-6">
        <div className="inline-flex items-center gap-3 rounded-full border border-border/70 bg-card/85 px-4 py-2 shadow-sm">
          <HugeiconsIcon icon={AiVoiceIcon} strokeWidth={1.8} className="text-primary" />
          <span className="text-base font-semibold tracking-tight text-foreground">voist</span>
        </div>
        <NavigationMenu viewport={false}>
          <NavigationMenuList>
            {NAV_ITEMS.map((item) => {
              const active = pathname === item.href
              return (
                <NavigationMenuItem key={item.href}>
                  <NavigationMenuLink
                    asChild
                    className={cn(
                      navigationMenuTriggerStyle(),
                      active && "border-border bg-background text-foreground shadow-sm"
                    )}
                    data-active={active ? "" : undefined}
                  >
                    <Link href={item.href}>{item.label}</Link>
                  </NavigationMenuLink>
                </NavigationMenuItem>
              )
            })}
          </NavigationMenuList>
        </NavigationMenu>
      </div>
    </div>
  )
}
