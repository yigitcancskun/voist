"use client";

import { HugeiconsIcon } from "@hugeicons/react";
import {
  AiBrain03Icon,
  AiChat02Icon,
  AiNetworkIcon,
  AiVoiceIcon,
  BubbleChatAddIcon,
} from "@hugeicons/core-free-icons";
import { Line, LineChart, CartesianGrid, XAxis } from "recharts";
import { motion } from "framer-motion";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Badge } from "@/components/ui/badge";
import { SectionHelp } from "@/components/dashboard/section-help";
import {
  dashboardPillClassName,
  dashboardStatusPillClassName,
} from "@/components/dashboard/pill-styles";
import type { SessionDetail } from "@/lib/types";

type SessionWorkspaceProps = {
  detail: SessionDetail | null;
  streamTokens: string[];
  emotionTrail: number[];
  connectionState: "LIVE" | "OFFLINE";
};

const chartConfig = {
  score: {
    label: "Emotion score",
    color: "var(--chart-2)",
  },
} satisfies ChartConfig;

export function SessionWorkspace({
  detail,
  streamTokens,
  emotionTrail,
  connectionState,
}: SessionWorkspaceProps) {
  const chartData = emotionTrail.map((score, index) => ({
    point: `T${index + 1}`,
    score,
  }));

  return (
    <Card className="border border-border/60 bg-card/80 shadow-sm backdrop-blur">
      <CardHeader className="gap-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Badge variant="outline" className={dashboardPillClassName()}>
                <HugeiconsIcon icon={AiChat02Icon} data-icon="inline-start" strokeWidth={1.8} />
                Session workspace
              </Badge>
              <SectionHelp section="liveWorkspace" />
              <Badge
                variant={connectionState === "LIVE" ? "default" : "outline"}
                className={dashboardStatusPillClassName(connectionState)}
              >
                <HugeiconsIcon icon={AiVoiceIcon} data-icon="inline-start" strokeWidth={1.8} />
                {connectionState}
              </Badge>
            </div>
            <CardTitle className="text-2xl">Transcript, token stream, and emotion trace</CardTitle>
            <CardDescription>
              Read the live transcript, model output, and emotion telemetry in one continuous workspace.
            </CardDescription>
          </div>
          <div className="rounded-[1.5rem] border border-border/60 bg-background/70 px-4 py-3 text-sm text-muted-foreground">
            {detail ? `Selected ${detail.session.id.slice(0, 8)} · ${detail.session.state}` : "No session selected"}
          </div>
        </div>
      </CardHeader>

      <CardContent className="px-6 pb-6">
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,0.95fr)_minmax(0,1fr)]">
          <Card size="sm" className="border border-border/70 bg-background/75 shadow-none">
            <CardHeader>
              <CardTitle className="text-base">Transcript</CardTitle>
              <CardDescription>User turns, prefix output, main route output, and handoff responses.</CardDescription>
            </CardHeader>
            <CardContent>
              {detail?.turns.length ? (
                <ScrollArea className="h-[38rem] pr-4">
                  <div className="flex flex-col gap-4">
                    {detail.turns.map((turn) => (
                      <div key={`${turn.created_at}-${turn.content}`} className="rounded-[1.5rem] border border-border/60 bg-card/85 p-4">
                        <div className="flex items-center justify-between gap-3">
                          <Badge variant="outline" className="rounded-full">
                            {turn.role}
                          </Badge>
                          <span className="text-xs text-muted-foreground">{turn.route ?? "n/a"}</span>
                        </div>
                        <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-foreground/90">{turn.content}</p>
                      </div>
                    ))}
                  </div>
                </ScrollArea>
              ) : (
                <Empty className="border border-dashed border-border/70 bg-card/50">
                  <EmptyHeader>
                    <EmptyMedia variant="icon">
                      <HugeiconsIcon icon={BubbleChatAddIcon} strokeWidth={1.8} />
                    </EmptyMedia>
                    <EmptyTitle>Transcript waiting</EmptyTitle>
                    <EmptyDescription>New turns will appear here as soon as a live session starts.</EmptyDescription>
                  </EmptyHeader>
                </Empty>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-4">
            <Card size="sm" className="border border-border/70 bg-background/75 shadow-none">
              <CardHeader>
                <CardTitle className="text-base">Token stream</CardTitle>
                <CardDescription>Live model output rendered incrementally for the operator.</CardDescription>
              </CardHeader>
              <CardContent>
                {streamTokens.length ? (
                  <div className="flex min-h-64 flex-wrap gap-2">
                    {streamTokens.map((token, index) => (
                      <motion.span
                        key={`${token}-${index}`}
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.18 }}
                        className="rounded-full border border-border/60 bg-card px-3 py-1.5 text-sm text-foreground/90"
                      >
                        {token}
                      </motion.span>
                    ))}
                  </div>
                ) : (
                  <Empty className="border border-dashed border-border/70 bg-card/50">
                    <EmptyHeader>
                      <EmptyMedia variant="icon">
                        <HugeiconsIcon icon={AiVoiceIcon} strokeWidth={1.8} />
                      </EmptyMedia>
                      <EmptyTitle>No streamed tokens yet</EmptyTitle>
                      <EmptyDescription>Token output will stream here when the websocket feed is live.</EmptyDescription>
                    </EmptyHeader>
                  </Empty>
                )}
              </CardContent>
            </Card>

            <Card size="sm" className="border border-border/70 bg-background/75 shadow-none">
              <CardHeader>
                <CardTitle className="text-base">State summary</CardTitle>
                <CardDescription>Current state, emotional drift, and handoff context.</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <MetricRow label="State" value={detail?.session.state ?? "n/a"} />
                <Separator />
                <MetricRow label="Emotion score" value={detail ? String(detail.session.emotion_score) : "n/a"} />
                <Separator />
                <MetricRow
                  label="Emotion delta"
                  value={
                    detail
                      ? `${detail.session.latest_emotion_delta >= 0 ? "+" : ""}${detail.session.latest_emotion_delta}`
                      : "n/a"
                  }
                />
                <Separator />
                <MetricRow label="Handoff" value={detail?.session.handoff_reason ?? "No handoff"} />
              </CardContent>
            </Card>
          </div>

          <Card size="sm" className="border border-border/70 bg-background/75 shadow-none">
            <CardHeader>
              <div className="flex items-center gap-2">
                <HugeiconsIcon icon={AiNetworkIcon} strokeWidth={1.8} className="text-primary" />
                <CardTitle className="text-base">Emotion trace</CardTitle>
              </div>
              <CardDescription>Session score curve generated by the CPU emotion analyzer.</CardDescription>
            </CardHeader>
            <CardContent>
              <ChartContainer config={chartConfig} className="h-[24rem] w-full">
                <LineChart accessibilityLayer data={chartData} margin={{ left: 12, right: 12 }}>
                  <CartesianGrid vertical={false} />
                  <XAxis
                    axisLine={false}
                    dataKey="point"
                    tickLine={false}
                    tickMargin={10}
                  />
                  <ChartTooltip cursor={false} content={<ChartTooltipContent indicator="line" />} />
                  <Line
                    dataKey="score"
                    dot={false}
                    stroke="var(--color-score)"
                    strokeWidth={2.5}
                    type="monotone"
                  />
                </LineChart>
              </ChartContainer>
              <div className="mt-4 flex items-start gap-3 rounded-[1.5rem] border border-border/60 bg-card/70 p-4 text-sm text-muted-foreground">
                <HugeiconsIcon icon={AiBrain03Icon} strokeWidth={1.8} />
                <p>
                  Rising negative drift increases handoff pressure. Flat or recovering movement usually indicates a more stable call.
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      </CardContent>
    </Card>
  );
}

function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="max-w-[13rem] text-right text-sm font-medium text-foreground">{value}</span>
    </div>
  );
}
