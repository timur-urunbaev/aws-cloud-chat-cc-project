import { useSyncExternalStore } from "react";
import { ApiError, request } from "../api/client";
import {
  conversationKey,
  queryClient,
  refreshList,
  type FullConversation,
  type Message,
} from "../api/queries";
import { readEvents, type BusyState } from "../api/sse";
import { toBlocks, toRows, toText, type ToolRow } from "./tools";

/** `text` is from the API in the user's language, null for a lost connection. */
export interface ReplyError {
  code: string;
  text: string | null;
  retryable: boolean;
}

/** A question whose reply is not finished. Lives outside of the pages, so leaving one does not stop it. */
export interface Live {
  question: { id: string; text: string };
  state: BusyState;
  replyId: string;
  reply: string;
  tools: ToolRow[];
  stopping: boolean;
  error: ReplyError | null;
}

const CANCEL_MS = 4000;
const BUSY_WAIT_MS = 1000;
const BUSY_TRIES = 5;

const lives = new Map<string, Live>();
const streams = new Map<string, AbortController>();
const listeners = new Set<() => void>();

function set(id: string, live: Live | null): void {
  if (live) lives.set(id, live);
  else lives.delete(id);
  listeners.forEach((listener) => listener());
}

function change(id: string, part: Partial<Live>): void {
  const live = lives.get(id);
  if (live) set(id, { ...live, ...part });
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const getLive = (id: string): Live | null => lives.get(id) ?? null;
export const useLive = (id: string): Live | null => useSyncExternalStore(subscribe, () => getLive(id));
export const isRunning = (live: Live | null): live is Live => live !== null && live.error === null;

/** Everything before the question: it may be saved already, with a failed reply. */
export function before(messages: Message[], questionId: string): Message[] {
  const index = messages.findIndex((message) => message.id === questionId);
  return index < 0 ? messages : messages.slice(0, index);
}

/** Moves a finished reply to the loaded conversation. */
function finish(id: string, status: Message["status"]): void {
  const live = lives.get(id);
  if (!live) return;
  const message = (
    role: Message["role"],
    messageId: string,
    text: string,
    ended: Message["status"],
    tools: ToolRow[] = [],
  ): Message => ({
    id: messageId,
    role,
    content: [...toBlocks(tools), ...(text ? [{ type: "text", text }] : [])],
    status: ended,
    created_at: new Date().toISOString(),
  });
  queryClient.setQueryData<FullConversation>(
    conversationKey(id),
    (old) =>
      old && {
        ...old,
        messages: [
          ...before(old.messages, live.question.id),
          message("user", live.question.id, live.question.text, "complete"),
          message("assistant", live.replyId || crypto.randomUUID(), live.reply, status, live.tools),
        ],
      },
  );
  set(id, null);
  void refreshList();
}

async function open(id: string, question: Live["question"], repeat: boolean, signal: AbortSignal) {
  for (let tries = 1; ; tries++) {
    try {
      return await request(`/conversations/${id}/messages`, { method: "POST", json: question, signal });
    } catch (error) {
      // After a lost connection the server needs a moment to notice it and stop the old reply.
      const busy = error instanceof ApiError && error.status === 409;
      if (!busy || !repeat || tries === BUSY_TRIES || signal.aborted) throw error;
      await new Promise((resolve) => setTimeout(resolve, BUSY_WAIT_MS));
    }
  }
}

async function run(id: string, question: Live["question"], repeat: boolean): Promise<void> {
  if (isRunning(getLive(id))) return;
  const controller = new AbortController();
  streams.set(id, controller);
  set(id, { question, state: "thinking", replyId: "", reply: "", tools: [], stopping: false, error: null });
  const fail = (error: ReplyError) => {
    if (lives.get(id)?.stopping) finish(id, "interrupted");
    else change(id, { error });
  };
  const lost: ReplyError = { code: "network", text: null, retryable: true };
  try {
    const response = await open(id, question, repeat, controller.signal);
    if (!response.body) return fail(lost);
    for await (const { event, data } of readEvents(response.body)) {
      if (event === "message_start") change(id, { replyId: data.message_id });
      else if (event === "status") change(id, { state: data.state });
      else if (event === "delta")
        change(id, { reply: (lives.get(id)?.reply ?? "") + data.text, state: "writing" });
      else if (event === "tool_call") {
        const { reply = "", tools = [] } = lives.get(id) ?? {};
        const { tool_call_id, service, tool } = data;
        change(id, {
          tools: [...tools, { id: tool_call_id, service, tool, state: "running" }],
          // What follows is a new paragraph.
          reply: reply && reply.trimEnd() + "\n\n",
        });
      } else if (event === "tool_result")
        change(id, {
          tools: (lives.get(id)?.tools ?? []).map((row) =>
            row.id === data.tool_call_id ? { ...row, state: data.ok ? "done" : "failed" } : row,
          ),
        });
      else if (event === "error")
        return fail({ code: data.code, text: data.message_localized, retryable: data.retryable });
      else if (event === "done") return finish(id, data.status);
    }
    fail(lost);
  } catch (error) {
    if (error instanceof ApiError && error.status > 0) {
      const retryable = ![404, 422].includes(error.status) && error.code !== "budget_exceeded";
      fail({ code: error.code, text: error.message, retryable });
    } else fail(lost);
  } finally {
    streams.delete(id);
  }
}

export function send(id: string, text: string): void {
  // The question before may have been saved or not. The server knows.
  if (getLive(id)?.error) void queryClient.invalidateQueries({ queryKey: conversationKey(id) });
  void run(id, { id: crypto.randomUUID(), text }, false);
}

/** Asks the same question again. It keeps its id, so the server does not save it twice. */
export function retry(id: string, question: Live["question"]): void {
  void run(id, question, true);
}

export function stop(id: string): void {
  const controller = streams.get(id);
  if (!controller || getLive(id)?.stopping) return;
  change(id, { stopping: true });
  const abort = () => controller.abort();
  // The server also stops when the connection is closed, only without the final event.
  setTimeout(abort, CANCEL_MS);
  request(`/conversations/${id}/cancel`, { method: "POST" }).catch(abort);
}

export interface Turn {
  id: string;
  role: "user" | "assistant";
  text: string;
  tools: ToolRow[];
  status: Message["status"];
}

/** What is shown of the saved messages: of several replies to one question only the last. */
export function toTurns(messages: Message[], live: Live | null): Turn[] {
  const saved = live ? before(messages, live.question.id) : messages;
  return saved
    .filter((message) => message.role !== "tool")
    .filter((message, i, all) => message.role === "user" || all[i + 1]?.role !== "assistant")
    .map((message) => ({
      id: message.id,
      role: message.role as Turn["role"],
      text: toText(message.content),
      tools: toRows(message.content),
      status: message.status,
    }));
}
