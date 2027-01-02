import { useEffect, useRef, useState, type RefObject } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "wouter";
import type { Conversation } from "../api/queries";
import { periodOf } from "./history";
import { useMedia } from "./useMedia";

const HEIGHT = 148;
const COVERED = -82; // the next card covers all but the date and the title
const GAP = 12;

/**
 * How far each card is unfolded, 0..1: cards low on the screen lie in a stack and come
 * apart on their way up. `top` is the place of the first card on a screen `height` high.
 */
export function unfold(count: number, top: number, height: number): number[] {
  const result: number[] = [];
  let bottom = top;
  for (let i = 0; i < count; i++) {
    const open =
      i === 0 ? 1 : Math.min(1, Math.max(0, (0.95 * height - (bottom + COVERED)) / (0.2 * height)));
    result.push(open);
    bottom += (i === 0 ? 0 : COVERED + open * (GAP - COVERED)) + HEIGHT;
  }
  return result;
}

interface Props {
  items: Conversation[];
  scroller: RefObject<HTMLDivElement | null>;
}

export function HistoryCards({ items, scroller }: Props) {
  const { t, i18n } = useTranslation();
  const list = useRef<HTMLUListElement>(null);
  const still = useMedia("(prefers-reduced-motion: reduce)");
  const [place, setPlace] = useState({ top: 0, height: 0 });

  useEffect(() => {
    const box = scroller.current;
    if (!box) return;
    const measure = () =>
      setPlace({
        top: (list.current?.getBoundingClientRect().top ?? 0) - box.getBoundingClientRect().top,
        height: box.clientHeight,
      });
    measure();
    box.addEventListener("scroll", measure, { passive: true });
    window.addEventListener("resize", measure);
    return () => {
      box.removeEventListener("scroll", measure);
      window.removeEventListener("resize", measure);
    };
  }, [scroller]);

  const open = still || !place.height ? items.map(() => 1) : unfold(items.length, place.top, place.height);
  const when = (value: string) => {
    const date = new Date(value);
    const period = periodOf(date);
    if (period === "yesterday") return t("yesterday");
    const format: Intl.DateTimeFormatOptions =
      period === "today" ? { hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short" };
    return date.toLocaleString(i18n.language, format);
  };

  return (
    <ul ref={list} className="flex flex-col">
      {items.map((item, i) => (
        <li
          key={item.id}
          className="relative"
          style={{ marginTop: i === 0 ? 0 : COVERED + (open[i] ?? 1) * (GAP - COVERED) }}
        >
          <Link
            href={`/c/${item.id}`}
            className={`block rounded-[26px] border border-line px-5 py-4 shadow-[0_-10px_24px_rgb(0_0_0/0.35)] ${i % 2 ? "bg-raised" : "bg-box"}`}
            style={{ height: HEIGHT }}
          >
            <div className="text-xs text-muted">{when(item.updated_at)}</div>
            <div className="mt-1 truncate text-[17px] font-bold">{item.title ?? t("newChat")}</div>
            <p
              className="mt-2 line-clamp-2 text-[13px] leading-normal text-soft"
              style={{ opacity: 0.15 + 0.85 * (open[i + 1] ?? 1) }}
            >
              {item.summary}
            </p>
          </Link>
        </li>
      ))}
    </ul>
  );
}
