import { useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "wouter";
import type { Me } from "../api/queries";
import { HistoryCards } from "../components/HistoryCards";
import { HistoryState } from "../components/HistoryState";
import { useHistory } from "../components/history";
import { Icon } from "../components/Icon";
import { Mascot } from "../components/Mascot";

/** The first screen on a phone. */
export function Home({ me }: { me: Me }) {
  const { t } = useTranslation();
  const scroller = useRef<HTMLDivElement>(null);
  const history = useHistory();
  return (
    <div className="relative h-full w-full min-w-0 bg-surface">
      <div ref={scroller} className="scrollbar-none h-full overflow-y-auto px-5 pt-4 pb-36">
        <header className="flex items-center justify-between">
          <div className="flex items-center gap-2.5 font-extrabold">
            <span className="flex size-11 items-center justify-center rounded-[14px] bg-box">
              <Mascot size={34} state="alive" />
            </span>
            Xop
          </div>
          <Link
            href="/settings"
            aria-label={t("settings")}
            className="flex size-11 items-center justify-center rounded-full border border-line bg-raised"
          >
            <Icon name="settings" size={20} />
          </Link>
        </header>
        <main>
          <h1 className="mt-6 mb-5 text-[22px] leading-snug font-extrabold">
            {me.display_name ? t("greetingName", { name: me.display_name }) : t("greeting")}
            <br />
            <span className="text-violet-soft">{t("howToHelp")}</span>
          </h1>
          <label className="glass flex h-12 items-center gap-2.5 rounded-full px-4 text-muted">
            <Icon name="search" />
            <span className="sr-only">{t("searchChats")}</span>
            <input
              type="search"
              placeholder={t("searchChats")}
              value={history.query}
              onChange={(event) => history.setQuery(event.target.value)}
              className="min-w-0 flex-1 bg-transparent text-base text-ink placeholder:text-muted"
            />
          </label>
          <h2 className="mt-7 mb-3.5 text-lg font-bold">{t("history")}</h2>
          <HistoryCards items={history.items} scroller={scroller} />
          <div className="mt-3 flex flex-col">
            <HistoryState history={history} />
          </div>
        </main>
      </div>
      <nav
        aria-label={t("newChat")}
        className="absolute inset-x-0 bottom-0 bg-linear-to-b from-transparent to-surface to-50% px-4 pt-10 pb-6"
      >
        <Link
          href="/new"
          className="glass flex h-15 items-center justify-between rounded-full pr-2 pl-5 text-[15px] text-muted"
        >
          {t("startChat")}
          <span className="flex size-11 items-center justify-center rounded-full bg-violet text-ink">
            <Icon name="forward" />
          </span>
        </Link>
      </nav>
    </div>
  );
}
