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
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { SectionHelp } from "@/components/dashboard/section-help";
import {
  dashboardPillClassName,
  dashboardStatusPillClassName,
} from "@/components/dashboard/pill-styles";
import type { LiveWorkspaceTurn, SessionSummary } from "@/lib/types";

type SessionWorkspaceProps = {
  session: SessionSummary | null;
  turns: LiveWorkspaceTurn[];
  partialTranscript: string | null;
  tokenStream: string;
  emotionTrail: number[];
  connectionState: "LIVE" | "OFFLINE";
  composerValue: string;
  onComposerChange: (value: string) => void;
  onSendMessage: () => void | Promise<void>;
  canSendMessage: boolean;
};

const chartConfig = {
  score: {
    label: "Emotion score",
    color: "var(--chart-2)",
  },
} satisfies ChartConfig;

export function SessionWorkspace({
  session,
  turns,
  partialTranscript,
  tokenStream,
  emotionTrail,
  connectionState,
  composerValue,
  onComposerChange,
  onSendMessage,
  canSendMessage,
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
            {session ? `Selected ${session.id.slice(0, 8)} · ${session.state}` : "No session selected"}
          </div>
        </div>
      </CardHeader>

      <CardContent className="px-6 pb-6">
        <div className="mb-4 rounded-[1.5rem] border border-border/60 bg-background/75 p-4">
          <div className="mb-3 flex items-center justify-between gap-3">
            <div>
              <p className="text-sm font-medium text-foreground">Talk to agent</p>
              <p className="text-xs leading-5 text-muted-foreground">
                Start a new session, write the caller utterance, send it, and watch the streamed answer.
              </p>
            </div>
            <Button className="rounded-full" onClick={onSendMessage} disabled={!canSendMessage}>
              Send turn
            </Button>
          </div>
          <Textarea
            value={composerValue}
            onChange={(event) => onComposerChange(event.target.value)}
            placeholder="Write the customer utterance here."
            className="min-h-28 resize-none rounded-[1.25rem]"
          />
        </div>
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,0.95fr)_minmax(0,1fr)]">
          <Card size="sm" className="border border-border/70 bg-background/75 shadow-none">
            <CardHeader>
              <CardTitle className="text-base">Transcript</CardTitle>
              <CardDescription>User turns, prefix output, main route output, and handoff responses.</CardDescription>
            </CardHeader>
            <CardContent>
              {turns.length || partialTranscript ? (
                <ScrollArea className="h-[38rem] pr-4">
                  <div className="flex flex-col gap-4">
                    {turns.map((turn) => (
                      <div key={turn.id} className="rounded-[1.5rem] border border-border/60 bg-card/85 p-4">
                        <div className="flex items-center justify-between gap-3">
                          <Badge variant="outline" className={`rounded-full ${turnTone(turn.role)}`}>
                            {turnLabel(turn.role)}
                          </Badge>
                          <span className="text-xs text-muted-foreground">{turn.route ?? "n/a"}</span>
                        </div>
                        <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-foreground/90">{turn.content}</p>
                      </div>
                    ))}
                    {partialTranscript ? (
                      <div className="rounded-[1.5rem] border border-dashed border-primary/40 bg-primary/5 p-4">
                        <div className="flex items-center justify-between gap-3">
                          <Badge variant="outline" className={`rounded-full ${turnTone("USER")}`}>
                            Caller live
                          </Badge>
                          <span className="text-xs text-muted-foreground">partial</span>
                        </div>
                        <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-foreground/90">{partialTranscript}</p>
                      </div>
                    ) : null}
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
                {tokenStream.length ? (
                  <motion.div
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.18 }}
                    className="min-h-64 rounded-[1.5rem] border border-border/60 bg-card p-4"
                  >
                    <p className="whitespace-pre-wrap text-sm leading-7 text-foreground/90">{tokenStream}</p>
                  </motion.div>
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
                <MetricRow label="State" value={session?.state ?? "n/a"} />
                <Separator />
                <MetricRow label="Emotion score" value={session ? String(session.emotion_score) : "n/a"} />
                <Separator />
                <MetricRow
                  label="Emotion delta"
                  value={
                    session
                      ? `${session.latest_emotion_delta >= 0 ? "+" : ""}${session.latest_emotion_delta}`
                      : "n/a"
                  }
                />
                <Separator />
                <MetricRow label="Handoff" value={session?.handoff_reason ?? "No handoff"} />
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

function turnLabel(role: string) {
  if (role === "USER") return "Caller";
  if (role === "ASSISTANT") return "Agent";
  if (role === "PREFIX") return "Prefix";
  if (role === "HANDOFF") return "Handoff";
  return role;
}

function turnTone(role: string) {
  if (role === "USER") return "border-primary/40 bg-primary/10 text-primary";
  if (role === "ASSISTANT") return "border-chart-2/40 bg-chart-2/10 text-chart-2";
  if (role === "PREFIX") return "border-chart-5/40 bg-chart-5/10 text-chart-5";
  if (role === "HANDOFF") return "border-destructive/40 bg-destructive/10 text-destructive";
  return "";
}

function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="max-w-[13rem] text-right text-sm font-medium text-foreground">{value}</span>
    </div>
  );
}
