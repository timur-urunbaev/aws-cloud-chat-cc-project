import { useEffect, useState } from "react";
import { useConversations, type Conversation } from "../api/queries";

export type Period = "today" | "yesterday" | "earlier";

export function periodOf(date: Date, now = new Date()): Period {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  return date >= today ? "today" : date >= yesterday ? "yesterday" : "earlier";
}

export function matches(conversation: Conversation, query: string): boolean {
  const text = `${conversation.title ?? ""} ${conversation.summary ?? ""}`.toLocaleLowerCase();
  return query
    .toLocaleLowerCase()
    .split(/\s+/)
    .every((word) => text.includes(word));
}

/** The history with a search. The API has none, so a search loads all pages. */
export function useHistory() {
  const [query, setQuery] = useState("");
  const list = useConversations();
  const { data = [], hasNextPage, isFetchingNextPage, isError, fetchNextPage } = list;
  const wanted = query.trim();

  useEffect(() => {
    if (wanted && hasNextPage && !isFetchingNextPage && !isError) void fetchNextPage();
  }, [wanted, hasNextPage, isFetchingNextPage, isError, fetchNextPage]);

  return { query, setQuery, list, items: wanted ? data.filter((item) => matches(item, wanted)) : data };
}
