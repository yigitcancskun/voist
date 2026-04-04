"use client";

import { HugeiconsIcon } from "@hugeicons/react";
import {
  Activity02Icon,
  AiVoiceIcon,
  AlarmClockIcon,
  Alert02Icon,
  ArrowReloadHorizontalIcon,
  BubbleChatAddIcon,
  CheckmarkCircle02Icon,
} from "@hugeicons/core-free-icons";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SectionHelp } from "@/components/dashboard/section-help";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import {
  dashboardPillClassName,
  dashboardStatusPillClassName,
} from "@/components/dashboard/pill-styles";
import type { SessionSummary } from "@/lib/types";

type AppSidebarProps = {
  sessions: SessionSummary[];
  queueCount: number;
  selectedSessionId: string | null;
  connectionState: "LIVE" | "OFFLINE";
  onSelectSession: (sessionId: string) => void | Promise<void>;
  onRefresh: () => void | Promise<void>;
  onNewSession: () => void | Promise<void>;
};

export function AppSidebar({
  sessions,
  queueCount,
  selectedSessionId,
  connectionState,
  onSelectSession,
  onRefresh,
  onNewSession,
}: AppSidebarProps) {
  return (
    <aside className="hidden min-h-[calc(100svh-7rem)] rounded-[2rem] border border-sidebar-border/80 bg-card/90 shadow-sm backdrop-blur md:flex md:flex-col">
      <div className="px-3 py-4">
        <div className="space-y-4 rounded-[1.5rem] border border-sidebar-border/80 bg-sidebar-accent/55 p-4">
          <div className="flex items-center justify-between">
            <Badge
              variant="outline"
              className={dashboardPillClassName("border-sidebar-border bg-transparent")}
            >
              <HugeiconsIcon icon={AiVoiceIcon} data-icon="inline-start" strokeWidth={1.8} />
              voist
            </Badge>
            <Badge
              variant={connectionState === "LIVE" ? "default" : "outline"}
              className={dashboardStatusPillClassName(connectionState)}
            >
              <HugeiconsIcon icon={Activity02Icon} data-icon="inline-start" strokeWidth={1.8} />
              {connectionState === "LIVE" ? "Live" : "Offline"}
            </Badge>
          </div>
          <div className="space-y-1">
            <div className="flex items-center justify-between gap-3">
              <p className="text-lg font-semibold tracking-tight text-sidebar-foreground">Session rail</p>
              <SectionHelp section="sessionRail" />
            </div>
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
            onClick={onNewSession}
          >
            <HugeiconsIcon icon={BubbleChatAddIcon} data-icon="inline-start" strokeWidth={1.8} />
            New session
          </Button>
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

      <div className="flex min-h-0 flex-1 flex-col px-3 pb-4">
        <div className="mb-3 px-1 text-sm font-medium text-sidebar-foreground/75">Active sessions</div>
        <ScrollArea className="min-h-0 flex-1 pr-1">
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
            <div className="space-y-2">
              {sessions.map((session) => {
                const deltaPositive = session.latest_emotion_delta >= 0;
                return (
                  <button
                    key={session.id}
                    type="button"
                    className={`flex w-full items-center justify-between rounded-[1.35rem] border px-4 py-3 text-left transition ${
                      session.id === selectedSessionId
                        ? "border-primary/45 bg-primary/6 shadow-sm"
                        : "border-sidebar-border/80 bg-background/65 hover:bg-background"
                    }`}
                    onClick={() => onSelectSession(session.id)}
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <HugeiconsIcon
                        icon={deltaPositive ? CheckmarkCircle02Icon : Activity02Icon}
                        strokeWidth={1.8}
                      />
                      <span className="truncate text-sm font-medium text-sidebar-foreground">
                        {session.id.slice(0, 8)}
                      </span>
                    </div>
                    <span className={deltaPositive ? "text-chart-2" : "text-destructive"}>
                      {deltaPositive ? "+" : ""}
                      {session.latest_emotion_delta}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </ScrollArea>
      </div>
    </aside>
  );
}
