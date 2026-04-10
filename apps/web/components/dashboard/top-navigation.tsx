"use client"

import Link from "next/link"
import Image from "next/image"
import type { Route } from "next"
import { usePathname } from "next/navigation"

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
  { href: "/review", label: "Review" },
  { href: "/exports", label: "Exports" },
] as const

export function TopNavigation() {
  const pathname = usePathname()

  return (
    <div className="sticky top-0 z-40 border-b border-border/60 bg-background/85 backdrop-blur">
      <div className="mx-auto flex w-full max-w-[1600px] items-center justify-between gap-4 px-4 py-4 md:px-6">
        <div className="inline-flex items-center justify-center min-w-[7.5rem]">
          <Image
            src="/voist-logo.svg"
            alt="voist"
            width={92}
            height={33}
            className="h-8 w-auto"
            priority
          />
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
                    <Link href={item.href as Route}>{item.label}</Link>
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
