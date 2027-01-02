import { useTranslation } from "react-i18next";
import type { useHistory } from "./history";

/** What stands under the history, or in its place. */
export function HistoryState({ history }: { history: ReturnType<typeof useHistory> }) {
  const { t } = useTranslation();
  const { list, items, query } = history;
  const button = (text: string, onClick: () => void) => (
    <button onClick={onClick} className="h-11 self-start rounded-lg px-2 text-[13px] font-semibold text-soft">
      {text}
    </button>
  );
  if (list.isError)
    return (
      <div className="px-2 text-[13px] text-muted">
        <p role="alert">{t("loadFailed")}</p>
        {button(t("retry"), () => void list.refetch())}
      </div>
    );
  if (list.isPending || list.isFetchingNextPage)
    return <p className="px-2 text-[13px] text-muted">{t("loading")}</p>;
  if (!items.length)
    return <p className="px-2 text-[13px] text-muted">{t(query.trim() ? "nothingFound" : "historyEmpty")}</p>;
  return list.hasNextPage ? button(t("showMore"), () => void list.fetchNextPage()) : null;
}
