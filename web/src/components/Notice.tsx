import { useTranslation } from "react-i18next";
import { Mascot } from "./Mascot";

interface Props {
  text?: string;
  action?: string;
  onAction?: () => void;
}

/** A whole page that is loading, failed or empty. */
export function Notice({ text, action, onAction }: Props) {
  const { t } = useTranslation();
  return (
    <div
      className="flex h-full flex-1 flex-col items-center justify-center gap-4 p-6 text-center"
      role="status"
    >
      <Mascot size={64} state={text ? "idle" : "busy"} />
      <p className={text ? "text-soft" : "sr-only"}>{text ?? t("loading")}</p>
      {action && (
        <button
          onClick={onAction}
          className="h-11 rounded-xl border border-line bg-raised px-5 text-sm font-semibold"
        >
          {action}
        </button>
      )}
    </div>
  );
}
