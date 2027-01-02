import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "wouter";
import type { Me } from "../api/queries";
import { ConversationMenu } from "./ConversationMenu";
import { HistoryState } from "./HistoryState";
import { periodOf, useHistory, type Period } from "./history";
import { Icon } from "./Icon";
import { Mascot } from "./Mascot";

const PERIODS: Period[] = ["today", "yesterday", "earlier"];

export function Sidebar({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [path] = useLocation();
  const [searching, setSearching] = useState(false);
  const history = useHistory();
  const name = me.display_name ?? "";

  return (
    <aside className="flex w-[260px] shrink-0 flex-col gap-4 overflow-hidden px-3 py-4">
      <div className="flex items-center justify-between px-1.5">
        <Link href="/" className="flex items-center gap-2 text-[15px] font-extrabold">
          <Mascot size={28} />
          Xop
        </Link>
        <button
          aria-label={t("searchChats")}
          aria-expanded={searching}
          onClick={() => {
            setSearching(!searching);
            history.setQuery("");
          }}
          className="flex size-9 items-center justify-center rounded-lg text-muted hover:bg-box"
        >
          <Icon name={searching ? "close" : "search"} size={17} />
        </button>
      </div>
      {searching && (
        <input
          autoFocus
          type="search"
          aria-label={t("searchChats")}
          placeholder={t("searchChats")}
          value={history.query}
          onChange={(event) => history.setQuery(event.target.value)}
          className="glass h-10 rounded-xl px-3 text-[13px] placeholder:text-muted"
        />
      )}
      <Link
        href="/"
        className="flex h-9 items-center gap-2.5 rounded-lg px-2 text-[13px] font-semibold hover:bg-box"
      >
        <Icon name="plus" size={16} />
        {t("newChat")}
      </Link>
      <nav aria-label={t("history")} className="-mx-1 flex min-h-0 flex-1 flex-col overflow-y-auto px-1">
        {PERIODS.map((period) => {
          const items = history.items.filter((item) => periodOf(new Date(item.updated_at)) === period);
          if (!items.length) return null;
          return (
            <section key={period} className="mb-3.5">
              <h2 className="px-2 pb-1.5 text-xs text-muted">{t(period)}</h2>
              <ul className="flex flex-col gap-px">
                {items.map((item) => {
                  const open = path === `/c/${item.id}`;
                  return (
                    <li
                      key={item.id}
                      className={`group flex items-center rounded-lg text-[13px] ${open ? "bg-box" : "text-soft hover:bg-raised"}`}
                    >
                      <Link
                        href={`/c/${item.id}`}
                        aria-current={open ? "page" : undefined}
                        className="min-w-0 flex-1 truncate rounded-lg p-2"
                      >
                        {item.title ?? t("newChat")}
                      </Link>
                      <ConversationMenu
                        conversation={item}
                        className={`size-8 ${open ? "" : "opacity-0 group-hover:opacity-100 focus-visible:opacity-100 data-[state=open]:opacity-100"}`}
                      />
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
        <HistoryState history={history} />
      </nav>
      <div className="flex items-center gap-2.5 px-1.5">
        <div
          className="flex size-8 items-center justify-center rounded-full bg-line text-xs font-bold"
          aria-hidden="true"
        >
          {(name || "X").slice(0, 1).toLocaleUpperCase()}
        </div>
        <div className="min-w-0 flex-1 truncate text-[13px] font-semibold">{name}</div>
        <Link
          href="/settings"
          aria-label={t("settings")}
          className="flex size-9 items-center justify-center rounded-lg text-muted hover:bg-box"
        >
          <Icon name="settings" />
        </Link>
      </div>
    </aside>
  );
}
