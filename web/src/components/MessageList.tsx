import { useLayoutEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { isRunning, type Live, type Turn } from "../state/chatStore";
import { Markdown } from "./Markdown";
import { Mascot } from "./Mascot";
import { ToolRows } from "./ToolRows";

interface Props {
  turns: Turn[];
  live: Live | null;
  onRetry: (question: Live["question"]) => void;
  onNewChat: () => void;
}

const NEAR_BOTTOM = 80;

function Question({ text }: { text: string }) {
  const { t } = useTranslation();
  return (
    <div className="ml-auto max-w-[82%] rounded-[18px] rounded-br-[5px] bg-box px-4 py-2.5 wrap-anywhere whitespace-pre-wrap md:mr-0 md:ml-10 md:max-w-none md:rounded-xl md:border md:border-line">
      <span className="sr-only">{t("you")}: </span>
      {text}
    </div>
  );
}

function Problem({ text, action, onAction }: { text: string; action?: string; onAction: () => void }) {
  return (
    <div
      className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-raised px-4 py-3"
      role="alert"
    >
      <span className="flex-1 basis-48 text-soft">{text}</span>
      {action && (
        <button
          onClick={onAction}
          className="h-10 rounded-lg border border-line px-4 text-[13px] font-semibold"
        >
          {action}
        </button>
      )}
    </div>
  );
}

export function MessageList({ turns, live, onRetry, onNewChat }: Props) {
  const { t } = useTranslation();
  const box = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const questionId = live?.question.id;
  const last = turns.at(-1);
  const lastQuestion = turns.findLast((turn) => turn.role === "user");
  const unanswered = !live && last && (last.role === "user" || last.status === "failed");

  // A new question is always shown. A growing reply is followed only from the bottom.
  useLayoutEffect(() => {
    atBottom.current = true;
  }, [questionId]);
  useLayoutEffect(() => {
    if (box.current && atBottom.current) box.current.scrollTop = box.current.scrollHeight;
  }, [turns, live]);

  const busy = isRunning(live) && !(live.reply && live.state === "writing");
  return (
    <div
      ref={box}
      onScroll={({ currentTarget: el }) => {
        atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM;
      }}
      tabIndex={0}
      aria-label={t("history")}
      role="region"
      className="min-h-0 flex-1 overflow-y-auto px-4 pt-4 pb-5 focus-visible:outline-none"
    >
      <div className="mx-auto flex max-w-[720px] flex-col gap-5 text-[15px] leading-relaxed">
        {turns.map((turn) =>
          turn.role === "user" ? (
            <Question key={turn.id} text={turn.text} />
          ) : (
            <div key={turn.id} className="flex flex-col gap-2">
              <Mascot size={24} />
              <ToolRows rows={turn.tools} />
              {turn.text && turn.status !== "failed" && <Markdown text={turn.text} />}
              {turn.status === "interrupted" && <p className="text-xs text-muted">{t("stopped")}</p>}
            </div>
          ),
        )}
        {unanswered && lastQuestion && (
          <Problem text={t("replyFailed")} action={t("retry")} onAction={() => onRetry(lastQuestion)} />
        )}
        {live && (
          <>
            <Question text={live.question.text} />
            <div className="flex flex-col gap-2">
              <div className="flex items-center gap-2 text-xs text-violet-soft">
                <Mascot size={24} state={busy ? "busy" : "idle"} />
                {busy && <span className="status-text">{t(live.state)}</span>}
              </div>
              <ToolRows rows={live.tools} />
              {live.reply && <Markdown text={live.reply} />}
              {live.error && (
                <Problem
                  text={live.error.text ?? t("connectionLost")}
                  action={
                    live.error.code === "budget_exceeded"
                      ? t("newChat")
                      : live.error.retryable
                        ? t("retry")
                        : undefined
                  }
                  onAction={() =>
                    live.error?.code === "budget_exceeded" ? onNewChat() : onRetry(live.question)
                  }
                />
              )}
            </div>
          </>
        )}
      </div>
      {/* Only the state is announced, not every piece of the text. */}
      <p role="status" className="sr-only">
        {isRunning(live) ? t(live.state) : last?.role === "assistant" && !unanswered ? t("replyReady") : ""}
      </p>
    </div>
  );
}
