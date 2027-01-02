import { useTranslation } from "react-i18next";
import type { ToolRow } from "../state/tools";
import { Icon } from "./Icon";

/** "yandex-go" → "Yandex Go" */
export const serviceName = (slug: string) =>
  slug.replace(/(^|-)(\w)/g, (_, dash: string, letter: string) => (dash ? " " : "") + letter.toUpperCase());

// Tools of a server that was registered later have no text here.
const labelOf = (row: ToolRow) => `tool_${row.tool}` as "tool_estimate_fare";

/** What the assistant asked of the services for this reply. */
export function ToolRows({ rows }: { rows: ToolRow[] }) {
  const { t, i18n } = useTranslation();
  if (rows.length === 0) return null;
  return (
    <ul className="flex flex-col gap-1 text-xs text-muted" aria-label={t("usedServices")}>
      {rows.map((row) => (
        <li key={row.id} data-state={row.state} className="flex items-center gap-2">
          <span
            className={
              row.state === "running"
                ? "status-text text-violet-soft"
                : row.state === "failed"
                  ? "text-danger"
                  : ""
            }
          >
            <Icon
              name={row.state === "running" ? "more" : row.state === "done" ? "check" : "close"}
              size={14}
            />
          </span>
          <span className="min-w-0 wrap-anywhere">
            <b className="font-semibold text-soft">{serviceName(row.service)}</b>
            {i18n.exists(labelOf(row)) && ` · ${t(labelOf(row))}`}
            {row.state === "failed" && ` · ${t("toolFailed")}`}
          </span>
        </li>
      ))}
    </ul>
  );
}
