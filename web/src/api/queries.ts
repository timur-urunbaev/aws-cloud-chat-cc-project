import { QueryClient, useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import type { Language } from "../i18n";
import { ApiError, getJson, request } from "./client";

export interface Me {
  id: string;
  display_name: string | null;
  language: Language;
  role: "user" | "admin";
}
export interface Conversation {
  id: string;
  title: string | null;
  summary: string | null;
  updated_at: string;
}
/** A piece of a message: text, a call of a tool or its result. */
export interface Block {
  type: string;
  text?: string;
  id?: string;
  name?: string;
  tool_use_id?: string;
  is_error?: boolean;
}
export interface Message {
  id: string;
  role: "user" | "assistant" | "tool";
  content: Block[];
  status: "complete" | "interrupted" | "failed";
  created_at: string;
}
export type FullConversation = Conversation & { messages: Message[] };
interface Page {
  items: Conversation[];
  next_cursor: string | null;
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (count, error) =>
        count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
});

const LIST = ["conversations"];
export const conversationKey = (id: string) => ["conversation", id];

export const useMe = () =>
  useQuery({ queryKey: ["me"], queryFn: () => getJson<Me>("/me"), staleTime: Infinity });

export const useSaveMe = () =>
  useMutation({
    mutationFn: (change: Partial<Pick<Me, "language" | "display_name">>) =>
      getJson<Me>("/me", { method: "PATCH", json: change }),
    onSuccess: (me) => queryClient.setQueryData(["me"], me),
  });

const TITLE_WAIT_MS = 30_000;
const TITLE_POLL_MS = 2000;

/** The title is written 1-3 s after the first reply, and there is no event for it. */
export const isTitlePending = (item: Conversation, now = Date.now()) =>
  item.title === null && now - Date.parse(item.updated_at) < TITLE_WAIT_MS;

export const useConversations = () =>
  useInfiniteQuery({
    queryKey: LIST,
    queryFn: ({ pageParam }) =>
      getJson<Page>(`/conversations?limit=30${pageParam ? `&cursor=${encodeURIComponent(pageParam)}` : ""}`),
    initialPageParam: "",
    getNextPageParam: (page) => page.next_cursor,
    refetchInterval: ({ state }) => {
      const items = state.data?.pages.flatMap((page) => page.items) ?? [];
      return items.some((item) => isTitlePending(item)) && TITLE_POLL_MS;
    },
    select: (data) => data.pages.flatMap((page) => page.items),
  });

export const useConversation = (id: string) =>
  useQuery({
    queryKey: conversationKey(id),
    queryFn: () => getJson<FullConversation>(`/conversations/${id}`),
  });

export async function createConversation(): Promise<Conversation> {
  const created = await getJson<Conversation>("/conversations", { method: "POST" });
  queryClient.setQueryData<FullConversation>(conversationKey(created.id), { ...created, messages: [] });
  return created;
}

export const useRename = () =>
  useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      request(`/conversations/${id}`, { method: "PATCH", json: { title } }),
    onSuccess: async (_, { id, title }) => {
      queryClient.setQueryData<FullConversation>(conversationKey(id), (old) => old && { ...old, title });
      await queryClient.invalidateQueries({ queryKey: LIST });
    },
  });

export const useDelete = () =>
  useMutation({
    mutationFn: (id: string) => request(`/conversations/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST }),
  });

export const refreshList = () => queryClient.invalidateQueries({ queryKey: LIST });
