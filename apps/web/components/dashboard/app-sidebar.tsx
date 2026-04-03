"use client";

import { HugeiconsIcon } from "@hugeicons/react";
import {
  Activity02Icon,
  AiVoiceIcon,
  AlarmClockIcon,
  Alert02Icon,
  ArrowReloadHorizontalIcon,
  CheckmarkCircle02Icon,
} from "@hugeicons/core-free-icons";

import {
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import type { SessionSummary } from "@/lib/types";

type AppSidebarProps = {
  sessions: SessionSummary[];
  queueCount: number;
  selectedSessionId: string | null;
  connectionState: "LIVE" | "OFFLINE";
  onSelectSession: (sessionId: string) => void | Promise<void>;
  onRefresh: () => void | Promise<void>;
};

export function AppSidebar({
  sessions,
  queueCount,
  selectedSessionId,
  connectionState,
  onSelectSession,
  onRefresh,
}: AppSidebarProps) {
  return (
    <aside className="hidden rounded-[2rem] border border-sidebar-border/80 bg-card/90 shadow-sm backdrop-blur md:flex md:flex-col">
      <div className="px-3 py-4">
        <div className="space-y-4 rounded-[1.5rem] border border-sidebar-border/80 bg-sidebar-accent/55 p-4">
          <div className="flex items-center justify-between">
            <Badge
              variant="outline"
              className="h-10 rounded-full border-sidebar-border bg-transparent px-4 text-base font-semibold"
            >
              <HugeiconsIcon icon={AiVoiceIcon} data-icon="inline-start" strokeWidth={1.8} />
              voist
            </Badge>
            <Badge
              variant={connectionState === "LIVE" ? "default" : "outline"}
              className={
                connectionState === "LIVE"
                  ? "h-10 rounded-full border-emerald-200 bg-emerald-50 px-4 text-base font-semibold text-emerald-700 hover:bg-emerald-50"
                  : "h-10 rounded-full border-red-200 bg-red-50 px-4 text-base font-semibold text-red-700 hover:bg-red-50"
              }
            >
              <HugeiconsIcon icon={Activity02Icon} data-icon="inline-start" strokeWidth={1.8} />
              {connectionState === "LIVE" ? "Live" : "Offline"}
            </Badge>
          </div>
          <div className="space-y-1">
            <p className="text-lg font-semibold tracking-tight text-sidebar-foreground">Session rail</p>
            <p className="text-sm leading-6 text-sidebar-foreground/70">
              Fast access to live sessions, state drift, and queue pressure.
            </p>
          </div>
          <div className="grid gap-2 sm:grid-cols-3">
            <div className="rounded-[1.25rem] border border-sidebar-border/80 bg-background/75 px-3 py-3">
              <p className="text-sm font-medium text-sidebar-foreground/70">Signal</p>
              <p className="mt-1 text-lg font-semibold text-sidebar-foreground">
                {connectionState === "LIVE" ? "Live" : "Offline"}
              </p>
            </div>
            <div className="rounded-[1.25rem] border border-sidebar-border/80 bg-background/75 px-3 py-3">
              <p className="text-sm font-medium text-sidebar-foreground/70">Sessions</p>
              <p className="mt-1 text-lg font-semibold text-sidebar-foreground">{sessions.length}</p>
            </div>
            <div className="rounded-[1.25rem] border border-sidebar-border/80 bg-background/75 px-3 py-3">
              <p className="text-sm font-medium text-sidebar-foreground/70">Queue</p>
              <p className="mt-1 text-lg font-semibold text-sidebar-foreground">{queueCount}</p>
            </div>
          </div>
          {connectionState === "OFFLINE" ? (
            <div className="flex items-start gap-3 rounded-[1.25rem] border border-sidebar-border/80 bg-background/65 p-3 text-sm leading-6 text-sidebar-foreground/70">
              <HugeiconsIcon icon={Alert02Icon} strokeWidth={1.8} />
              <p>Live stream is unavailable. Session monitoring will resume when the backend socket reconnects.</p>
            </div>
          ) : null}
          <Button
            variant="outline"
            size="sm"
            className="w-full justify-start rounded-full"
            onClick={onRefresh}
          >
            <HugeiconsIcon icon={ArrowReloadHorizontalIcon} data-icon="inline-start" strokeWidth={1.8} />
            Refresh sessions
          </Button>
        </div>
      </div>

      <div className="flex flex-col px-3 pb-4">
        <div className="mb-3 px-1 text-sm font-medium text-sidebar-foreground/75">Active sessions</div>
        <ScrollArea className="h-[16rem] pr-1">
          {sessions.length === 0 ? (
            <Empty className="border border-dashed border-sidebar-border/70 bg-sidebar-accent/20 p-8">
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <HugeiconsIcon icon={AlarmClockIcon} strokeWidth={1.8} />
                </EmptyMedia>
                <EmptyTitle>No live sessions</EmptyTitle>
                <EmptyDescription>
                  Active calls will appear here when the stream opens.
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            <SidebarMenu>
              {sessions.map((session) => {
                const deltaPositive = session.latest_emotion_delta >= 0;
                return (
                  <SidebarMenuItem key={session.id}>
                    <SidebarMenuButton
                      isActive={session.id === selectedSessionId}
                      tooltip={session.id}
                      onClick={() => onSelectSession(session.id)}
                    >
                      <HugeiconsIcon
                        icon={deltaPositive ? CheckmarkCircle02Icon : Activity02Icon}
                        strokeWidth={1.8}
                      />
                      <span>{session.id.slice(0, 8)}</span>
                    </SidebarMenuButton>
                    <SidebarMenuBadge className={deltaPositive ? "text-chart-2" : "text-destructive"}>
                      {deltaPositive ? "+" : ""}
                      {session.latest_emotion_delta}
                    </SidebarMenuBadge>
                  </SidebarMenuItem>
                );
              })}
            </SidebarMenu>
          )}
        </ScrollArea>
      </div>
    </aside>
  );
}
