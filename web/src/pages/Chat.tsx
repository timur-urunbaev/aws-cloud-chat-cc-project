import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "wouter";
import { ApiError } from "../api/client";
import { createConversation, useConversation, useConversations, type Me } from "../api/queries";
import { ChatInput } from "../components/ChatInput";
import { ConversationMenu } from "../components/ConversationMenu";
import { Icon } from "../components/Icon";
import { Mascot } from "../components/Mascot";
import { MessageList } from "../components/MessageList";
import { Notice } from "../components/Notice";
import { isRunning, retry, send, stop, toTurns, useLive } from "../state/chatStore";

function Frame({ title, menu, children }: { title: string; menu?: ReactNode; children: ReactNode }) {
  const { t } = useTranslation();
  useEffect(() => {
    document.title = `${title} · Xop`;
    return () => {
      document.title = "Xop";
    };
  }, [title]);
  return (
    <main className="flex h-full min-w-0 flex-1 flex-col overflow-hidden bg-ground md:rounded-2xl md:bg-surface">
      <header className="flex h-16 shrink-0 items-center gap-1.5 border-b border-raised px-2.5 md:h-14 md:border-0 md:px-5">
        <Link
          href="/"
          aria-label={t("back")}
          className="flex size-11 items-center justify-center rounded-full md:hidden"
        >
          <Icon name="back" size={22} />
        </Link>
        <h1 className="min-w-0 flex-1 truncate text-[15px]">{title}</h1>
        {menu}
      </header>
      {children}
    </main>
  );
}

const InputBox = ({ children }: { children: ReactNode }) => (
  <div className="shrink-0 px-3 pb-[max(16px,env(safe-area-inset-bottom))] md:px-6 md:pb-5">
    <div className="mx-auto max-w-[720px]">{children}</div>
  </div>
);

export function NewChat({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [, navigate] = useLocation();
  const [error, setError] = useState<string | null>(null);

  async function start(text: string): Promise<boolean> {
    setError(null);
    try {
      const { id } = await createConversation();
      send(id, text);
      navigate(`/c/${id}`, { replace: true });
      return true;
    } catch (problem) {
      setError(problem instanceof ApiError && problem.status > 0 ? problem.message : t("offline"));
      return false;
    }
  }

  return (
    <Frame title={t("newChat")}>
      <div className="flex flex-1 flex-col items-center justify-center gap-5 p-6 text-center">
        <Mascot size={96} state="alive" />
        <p className="text-2xl leading-snug font-extrabold">
          {me.display_name ? t("greetingName", { name: me.display_name }) : t("greeting")}
          <br />
          <span className="text-violet-soft">{t("howToHelp")}</span>
        </p>
      </div>
      <InputBox>
        {error && (
          <p role="alert" className="px-3 pb-2 text-sm text-danger">
            {error}
          </p>
        )}
        <ChatInput running={false} onSend={start} />
      </InputBox>
    </Frame>
  );
}

export function Chat({ id }: { id: string }) {
  const { t } = useTranslation();
  const [, navigate] = useLocation();
  const { data, error, refetch } = useConversation(id);
  const { data: list } = useConversations();
  const live = useLive(id);
  const turns = useMemo(() => toTurns(data?.messages ?? [], live), [data, live]);

  if (!data) {
    const missing = error instanceof ApiError && [404, 422].includes(error.status);
    return (
      <Frame title={t("newChat")}>
        {!error ? (
          <Notice />
        ) : missing ? (
          <Notice text={t("notFound")} action={t("newChat")} onAction={() => navigate("/")} />
        ) : (
          <Notice text={t("loadFailed")} action={t("retry")} onAction={() => void refetch()} />
        )}
      </Frame>
    );
  }

  // The list is loaded again after the first reply and knows the new title.
  const title = list?.find((item) => item.id === id)?.title ?? data.title;
  return (
    <Frame
      title={title ?? t("newChat")}
      menu={<ConversationMenu conversation={{ id, title }} className="size-11 md:size-9" />}
    >
      <MessageList
        turns={turns}
        live={live}
        onRetry={(question) => retry(id, { id: question.id, text: question.text })}
        onNewChat={() => navigate("/new")}
      />
      <InputBox>
        <ChatInput
          running={isRunning(live)}
          stopping={live?.stopping}
          onStop={() => stop(id)}
          onSend={(text) => {
            send(id, text);
            return true;
          }}
        />
      </InputBox>
    </Frame>
  );
}
