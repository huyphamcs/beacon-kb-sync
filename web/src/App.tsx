import {
  Bot,
  Database,
  FlaskConical,
  Mail,
  Menu,
  MessageSquarePlus,
  Moon,
  Phone,
  Sparkles,
  Sun,
  User,
  Video,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Markdown from "react-markdown";
import {
  AgentActivity,
  type AgentActivityItem,
} from "@/components/agents/agent-activity";
import {
  AISidebar,
  type SidebarResource,
} from "@/components/agents/ai-sidebar";
import { ThinkingShimmer } from "@/components/agents/loading-states/thinking-shimmer";
import {
  Message,
  MessageAvatar,
  MessageBubble,
  MessageBubbleContent,
  MessageContent,
  MessageGroup,
  MessageHeader,
  MessageScroller,
} from "@/components/agents/message";
import {
  type PromptCommand,
  PromptInput,
} from "@/components/agents/prompt-input";
import { StreamingResponse } from "@/components/agents/streaming-response";
import { TooltipProvider } from "@/components/motion/tooltip";
import {
  type ChatMessage,
  type Conversation,
  getMockOptiBotReply,
  type HealthInfo,
  INITIAL_MOCK_CONVERSATIONS,
  MOCK_HEALTH,
  STARTER_PROMPTS,
} from "@/lib/mock-optibot";
import { cn } from "@/lib/utils";

const SLASH_COMMANDS: PromptCommand[] = [
  {
    value: "youtube",
    label: "YouTube Video",
    description: "How do I add a YouTube video?",
    icon: <Video className="size-3.5" />,
  },
  {
    value: "trash",
    label: "Restore from Trash",
    description: "How do I restore deleted content from Trash?",
    icon: <Sparkles className="size-3.5" />,
  },
  {
    value: "splitscreen",
    label: "Split Screen & Zones",
    description: "How do Split Screens & Screen Zones work?",
    icon: <Sparkles className="size-3.5" />,
  },
  {
    value: "caching",
    label: "Offline Caching",
    description: "How does offline caching work?",
    icon: <Database className="size-3.5" />,
  },
];

function nowTimeLabel() {
  return new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function stripArticleUrlLines(text: string): string {
  return text
    .split("\n")
    .filter((line) => !/^Article URL:\s*https?:\/\//i.test(line.trim()))
    .join("\n")
    .trim();
}

export default function App() {
  const initialMockFlag = useMemo(() => {
    const params = new URLSearchParams(window.location.search);
    return (
      params.get("mock") === "1" || import.meta.env.VITE_MOCK_MODE === "true"
    );
  }, []);

  const [mockMode, setMockMode] = useState<boolean>(initialMockFlag);
  const [backendReachable, setBackendReachable] = useState<boolean | null>(
    null,
  );
  const [health, setHealth] = useState<HealthInfo>(MOCK_HEALTH);
  const [dark, setDark] = useState<boolean>(false);
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(false);

  const [conversations, setConversations] = useState<Conversation[]>(
    INITIAL_MOCK_CONVERSATIONS,
  );
  const [activeConvId, setActiveConvId] = useState<string>(
    INITIAL_MOCK_CONVERSATIONS[0].id,
  );
  const [input, setInput] = useState<string>("");
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [liveSteps, setLiveSteps] = useState<AgentActivityItem[]>([]);

  const abortRef = useRef<AbortController | null>(null);
  const streamTimerRef = useRef<number | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    let cancelled = false;
    async function checkHealth() {
      if (initialMockFlag) {
        setMockMode(true);
        setHealth(MOCK_HEALTH);
        return;
      }
      try {
        const res = await fetch("/api/health");
        if (!res.ok) throw new Error("Backend unavailable");
        const data = (await res.json()) as HealthInfo;
        if (!cancelled) {
          setBackendReachable(true);
          setHealth(data);
        }
      } catch {
        if (!cancelled) {
          setBackendReachable(false);
          setMockMode(true);
          setHealth(MOCK_HEALTH);
        }
      }
    }
    checkHealth();
    return () => {
      cancelled = true;
    };
  }, [initialMockFlag]);

  const activeConversation = useMemo(
    () =>
      conversations.find((c) => c.id === activeConvId) ?? conversations[0],
    [conversations, activeConvId],
  );

  const sidebarItems: SidebarResource[] = useMemo(
    () =>
      conversations.map((conv) => ({
        id: conv.id,
        label: conv.title,
        kind: "file",
      })),
    [conversations],
  );

  const handleNewChat = useCallback(() => {
    const id = `conv-${Date.now()}`;
    const next: Conversation = {
      id,
      title: "New conversation",
      threadId: null,
      messages: [],
    };
    setConversations((prev) => [next, ...prev]);
    setActiveConvId(id);
    setSidebarOpen(false);
  }, []);

  const streamTextIntoMessage = useCallback(
    (convId: string, msgId: string, fullText: string) => {
      const tokens = fullText.split(/(\s+)/);
      let cursor = 0;

      if (streamTimerRef.current) {
        window.clearInterval(streamTimerRef.current);
      }

      streamTimerRef.current = window.setInterval(() => {
        cursor = Math.min(tokens.length, cursor + 4);
        const partial = tokens.slice(0, cursor).join("");
        const done = cursor >= tokens.length;

        setConversations((prev) =>
          prev.map((conv) =>
            conv.id !== convId
              ? conv
              : {
                  ...conv,
                  messages: conv.messages.map((m) =>
                    m.id === msgId
                      ? { ...m, content: partial, streaming: !done }
                      : m,
                  ),
                },
          ),
        );

        if (done && streamTimerRef.current) {
          window.clearInterval(streamTimerRef.current);
          streamTimerRef.current = null;
        }
      }, 22);
    },
    [],
  );

  const handleStop = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    if (streamTimerRef.current) {
      window.clearInterval(streamTimerRef.current);
      streamTimerRef.current = null;
    }
    setIsLoading(false);
  }, []);

  const handleSend = useCallback(
    async (rawPrompt: string) => {
      const prompt = rawPrompt.trim();
      if (!prompt || isLoading || !activeConversation) return;

      const convId = activeConversation.id;
      const userMsg: ChatMessage = {
        id: `u-${Date.now()}`,
        role: "user",
        content: prompt,
        timestamp: nowTimeLabel(),
      };

      const shortTitle =
        prompt.length > 36 ? `${prompt.slice(0, 36).trim()}…` : prompt;

      setConversations((prev) =>
        prev.map((c) =>
          c.id !== convId
            ? c
            : {
                ...c,
                title: c.messages.length === 0 ? shortTitle : c.title,
                messages: [...c.messages, userMsg],
              },
        ),
      );
      setInput("");
      setIsLoading(true);
      setLiveSteps([
        {
          id: "live-1",
          type: "step",
          label: mockMode
            ? "Searching mock OptiSigns knowledge base"
            : "Querying OptiSigns knowledge base",
          status: "active",
        },
      ]);

      try {
        if (mockMode) {
          await new Promise((r) => setTimeout(r, 650));
          const mockRes = getMockOptiBotReply(prompt);
          const assistantMsgId = `a-${Date.now()}`;
          const assistantMsg: ChatMessage = {
            id: assistantMsgId,
            role: "assistant",
            content: "",
            citations: mockRes.citations,
            activity: mockRes.activity,
            durationSec: mockRes.durationSec,
            streaming: true,
            timestamp: nowTimeLabel(),
          };
          setConversations((prev) =>
            prev.map((c) =>
              c.id !== convId
                ? c
                : { ...c, messages: [...c.messages, assistantMsg] },
            ),
          );
          setIsLoading(false);
          streamTextIntoMessage(convId, assistantMsgId, mockRes.reply);
          return;
        }

        const controller = new AbortController();
        abortRef.current = controller;
        const startedAt = Date.now();

        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: prompt,
            thread_id: activeConversation.threadId,
          }),
          signal: controller.signal,
        });

        if (!res.ok) {
          throw new Error(`API error ${res.status}`);
        }

        const data = (await res.json()) as {
          thread_id: string;
          reply: string;
          citations: Array<{ title: string; url: string; domain?: string }>;
          steps: string[];
          mode: "openai" | "local-kb";
        };

        const durationSec = Math.max(
          1,
          Math.round((Date.now() - startedAt) / 1000),
        );
        const cleanReply = stripArticleUrlLines(data.reply);
        const assistantMsgId = `a-${Date.now()}`;
        const assistantMsg: ChatMessage = {
          id: assistantMsgId,
          role: "assistant",
          content: "",
          citations: data.citations.map((c, idx) => ({
            id: `cit-${Date.now()}-${idx}`,
            title: c.title,
            url: c.url,
            domain: c.domain ?? "support.optisigns.com",
          })),
          activity: data.steps.map((step, idx) => ({
            id: `step-${Date.now()}-${idx}`,
            type: "step",
            label: step,
            status: "complete",
          })),
          durationSec,
          streaming: true,
          timestamp: nowTimeLabel(),
        };

        setConversations((prev) =>
          prev.map((c) =>
            c.id !== convId
              ? c
              : {
                  ...c,
                  threadId: data.thread_id,
                  messages: [...c.messages, assistantMsg],
                },
          ),
        );
        setIsLoading(false);
        streamTextIntoMessage(convId, assistantMsgId, cleanReply);
      } catch (err) {
        if ((err as Error).name === "AbortError") {
          setIsLoading(false);
          return;
        }
        // Fallback seamlessly to mock reply if live backend fails mid-session
        const fallback = getMockOptiBotReply(prompt);
        const assistantMsgId = `a-${Date.now()}`;
        const assistantMsg: ChatMessage = {
          id: assistantMsgId,
          role: "assistant",
          content: "",
          citations: fallback.citations,
          activity: fallback.activity,
          durationSec: 1,
          streaming: true,
          timestamp: nowTimeLabel(),
        };
        setConversations((prev) =>
          prev.map((c) =>
            c.id !== convId
              ? c
              : { ...c, messages: [...c.messages, assistantMsg] },
          ),
        );
        setMockMode(true);
        setIsLoading(false);
        streamTextIntoMessage(convId, assistantMsgId, fallback.reply);
      }
    },
    [activeConversation, isLoading, mockMode, streamTextIntoMessage],
  );

  const handleSlashCommand = useCallback(
    (cmdValue: string) => {
      const cmd = SLASH_COMMANDS.find((c) => c.value === cmdValue);
      if (cmd?.description && typeof cmd.description === "string") {
        setInput(cmd.description);
      }
    },
    [],
  );

  const activeModeLabel = mockMode
    ? "Mock Data Mode"
    : health.mode === "openai"
      ? "OpenAI Assistants"
      : "Local KB";

  return (
    <TooltipProvider>
      <div className="flex h-dvh w-full overflow-hidden bg-background text-foreground">
        {/* Mobile sidebar backdrop */}
        {sidebarOpen && (
          <div
            className="fixed inset-0 z-30 bg-black/40 lg:hidden"
            onClick={() => setSidebarOpen(false)}
          />
        )}

        {/* Sidebar */}
        <aside
          className={cn(
            "fixed inset-y-0 left-0 z-40 flex w-72 shrink-0 flex-col border-r border-border bg-card transition-transform duration-200 lg:static lg:translate-x-0",
            sidebarOpen ? "translate-x-0" : "-translate-x-full",
          )}
        >
          <div className="flex items-center justify-between border-b border-border px-4 py-3.5">
            <div className="flex items-center gap-2.5">
              <div className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground shadow-sm">
                <Bot className="size-4" />
              </div>
              <div>
                <h1 className="text-sm font-semibold leading-tight">OptiBot</h1>
                <p className="text-[11px] text-muted-foreground">
                  OptiSigns Support AI
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              className="rounded-md p-1 text-muted-foreground hover:bg-muted lg:hidden"
              aria-label="Close sidebar"
            >
              <X className="size-4" />
            </button>
          </div>

          <div className="p-3">
            <button
              type="button"
              onClick={handleNewChat}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-border bg-background px-3 py-2 text-xs font-medium transition-colors hover:bg-muted"
            >
              <MessageSquarePlus className="size-3.5 text-primary" />
              New Chat
            </button>
          </div>

          <div className="flex-1 overflow-y-auto px-2 pb-3">
            <p className="px-2 pb-1.5 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
              Conversations
            </p>
            <AISidebar
              items={sidebarItems}
              activeId={activeConvId}
              onActiveChange={(id) => {
                setActiveConvId(id);
                setSidebarOpen(false);
              }}
              ariaLabel="Chat history"
            />
          </div>

          {/* Knowledge Base Status & Contact */}
          <div className="space-y-2.5 border-t border-border p-3 text-xs">
            <div className="rounded-lg border border-border bg-muted/40 p-2.5">
              <div className="flex items-center justify-between">
                <span className="font-medium text-foreground">
                  Knowledge Base
                </span>
                <span className="rounded-full bg-accent px-2 py-0.5 text-[10px] font-semibold text-accent-foreground">
                  {health.articles_count} docs
                </span>
              </div>
              {health.last_run && (
                <p className="mt-1 text-[11px] text-muted-foreground">
                  Last sync: +{health.last_run.added} added,{" "}
                  {health.last_run.updated} updated, {health.last_run.skipped}{" "}
                  skipped
                </p>
              )}
            </div>

            <div className="space-y-1 px-1 text-[11px] text-muted-foreground">
              <p className="font-medium text-foreground">
                Need human support?
              </p>
              <p className="flex items-center gap-1.5">
                <Phone className="size-3 text-primary" />
                (832) 410-8132 · Mon–Fri 9AM–5PM CDT
              </p>
              <p className="flex items-center gap-1.5">
                <Mail className="size-3 text-primary" />
                support@optisigns.com
              </p>
            </div>
          </div>
        </aside>

        {/* Main Chat Area */}
        <main className="flex min-w-0 flex-1 flex-col">
          {/* Header */}
          <header className="flex items-center justify-between border-b border-border bg-card/60 px-4 py-3 backdrop-blur">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                className="rounded-md p-1.5 text-muted-foreground hover:bg-muted lg:hidden"
                aria-label="Open sidebar"
              >
                <Menu className="size-4" />
              </button>
              <h2 className="truncate text-sm font-semibold">
                {activeConversation?.title ?? "OptiBot"}
              </h2>
              <span
                className={cn(
                  "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium",
                  mockMode
                    ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                    : "bg-accent text-accent-foreground",
                )}
              >
                {mockMode ? (
                  <FlaskConical className="size-3" />
                ) : (
                  <Sparkles className="size-3" />
                )}
                {activeModeLabel}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  const nextMock = !mockMode;
                  setMockMode(nextMock);
                  if (nextMock) {
                    setHealth(MOCK_HEALTH);
                  } else if (backendReachable) {
                    fetch("/api/health")
                      .then((r) => r.json())
                      .then((d: HealthInfo) => setHealth(d))
                      .catch(() => setMockMode(true));
                  }
                }}
                title={
                  backendReachable === false
                    ? "Backend not detected — running in standalone Mock Data Mode"
                    : "Toggle between Mock Data Mode and Live Backend API"
                }
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors",
                  mockMode
                    ? "border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                    : "border-border bg-background text-foreground hover:bg-muted",
                )}
              >
                <FlaskConical className="size-3.5" />
                <span className="hidden sm:inline">
                  {mockMode ? "Mock: ON" : "Mock: OFF"}
                </span>
              </button>

              <button
                type="button"
                onClick={() => setDark((d) => !d)}
                className="rounded-lg border border-border bg-background p-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                aria-label="Toggle theme"
              >
                {dark ? (
                  <Sun className="size-4" />
                ) : (
                  <Moon className="size-4" />
                )}
              </button>
            </div>
          </header>

          {/* Messages */}
          <div className="relative flex min-h-0 flex-1 flex-col">
            {activeConversation && activeConversation.messages.length === 0 ? (
              <div className="flex flex-1 flex-col items-center justify-center px-4 py-10">
                <div className="w-full max-w-xl text-center">
                  <div className="mx-auto mb-4 grid size-12 place-items-center rounded-2xl bg-primary/10 text-primary">
                    <Bot className="size-6" />
                  </div>
                  <h3 className="text-xl font-semibold tracking-tight">
                    Hi, I&apos;m OptiBot
                  </h3>
                  <p className="mt-1.5 text-sm text-muted-foreground">
                    Ask me anything about OptiSigns — YouTube apps, playlists,
                    split screens, caching, or restoring deleted assets.
                  </p>

                  <div className="mt-6 grid gap-2.5 sm:grid-cols-2">
                    {STARTER_PROMPTS.map((q) => (
                      <button
                        key={q}
                        type="button"
                        onClick={() => handleSend(q)}
                        className="rounded-xl border border-border bg-card p-3 text-left text-xs font-medium text-foreground transition-all hover:border-primary/50 hover:bg-accent/50"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <MessageScroller
                followOutput
                className="flex-1 px-4 py-6 sm:px-6"
              >
                <div className="mx-auto w-full max-w-3xl">
                  <MessageGroup spacing="default">
                    {activeConversation?.messages.map((msg) => (
                      <Message key={msg.id} from={msg.role} animateIn>
                        <MessageAvatar
                          className={
                            msg.role === "assistant"
                              ? "bg-primary text-primary-foreground"
                              : "bg-secondary text-secondary-foreground"
                          }
                        >
                          {msg.role === "assistant" ? (
                            <Bot className="size-3.5" />
                          ) : (
                            <User className="size-3.5" />
                          )}
                        </MessageAvatar>
                        <MessageContent>
                          <MessageHeader>
                            <span className="font-medium text-foreground/80">
                              {msg.role === "assistant" ? "OptiBot" : "You"}
                            </span>
                            <span>·</span>
                            <span>{msg.timestamp}</span>
                          </MessageHeader>

                          {msg.role === "user" ? (
                            <MessageBubble variant="soft">
                              <MessageBubbleContent>
                                {msg.content}
                              </MessageBubbleContent>
                            </MessageBubble>
                          ) : (
                            <div className="w-full space-y-2.5 rounded-2xl border border-border bg-card p-4 shadow-xs">
                              {msg.activity && msg.activity.length > 0 && (
                                <AgentActivity
                                  items={msg.activity}
                                  status="complete"
                                  duration={msg.durationSec ?? 1}
                                  defaultOpen={false}
                                />
                              )}
                              <StreamingResponse
                                status={
                                  msg.streaming ? "streaming" : "complete"
                                }
                                copyText={msg.content}
                                sources={msg.citations ?? []}
                                defaultSourcesOpen={true}
                                onRetry={() => {
                                  const idx =
                                    activeConversation.messages.findIndex(
                                      (m) => m.id === msg.id,
                                    );
                                  const prevUser = activeConversation.messages
                                    .slice(0, idx)
                                    .reverse()
                                    .find((m) => m.role === "user");
                                  if (prevUser) handleSend(prevUser.content);
                                }}
                              >
                                <Markdown>{msg.content}</Markdown>
                              </StreamingResponse>
                            </div>
                          )}
                        </MessageContent>
                      </Message>
                    ))}

                    {isLoading && (
                      <Message from="assistant" animateIn>
                        <MessageAvatar className="bg-primary text-primary-foreground">
                          <Bot className="size-3.5" />
                        </MessageAvatar>
                        <MessageContent>
                          <MessageHeader>
                            <span className="font-medium text-foreground/80">
                              OptiBot
                            </span>
                            <span>·</span>
                            <ThinkingShimmer>
                              Searching OptiSigns docs…
                            </ThinkingShimmer>
                          </MessageHeader>
                          <div className="w-full rounded-2xl border border-border bg-card p-4 shadow-xs">
                            <AgentActivity
                              items={liveSteps}
                              status="working"
                              activeLabel="Searching OptiSigns Help Center"
                            />
                          </div>
                        </MessageContent>
                      </Message>
                    )}
                  </MessageGroup>
                </div>
              </MessageScroller>
            )}
          </div>

          {/* Prompt Composer */}
          <div className="border-t border-border bg-card/60 px-4 py-3 backdrop-blur sm:px-6">
            <div className="mx-auto w-full max-w-3xl">
              <PromptInput
                value={input}
                onValueChange={setInput}
                onSubmit={(val) => handleSend(val)}
                loading={isLoading}
                onStop={handleStop}
                commands={SLASH_COMMANDS}
                onCommand={handleSlashCommand}
                placeholder="Ask OptiBot about OptiSigns (type / for quick prompts)…"
              />
            </div>
          </div>
        </main>
      </div>
    </TooltipProvider>
  );
}
