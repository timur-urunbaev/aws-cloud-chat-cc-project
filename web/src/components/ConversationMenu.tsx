import * as Menu from "@radix-ui/react-dropdown-menu";
import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation } from "wouter";
import { useDelete, useRename, type Conversation } from "../api/queries";
import { Icon } from "./Icon";

const MAX_TITLE = 120;
const ITEM = "flex h-11 cursor-pointer items-center rounded-lg px-3 outline-none data-highlighted:bg-box";
const BUTTON = "h-11 rounded-xl border border-line px-4 font-semibold disabled:opacity-50";

interface Props {
  conversation: Pick<Conversation, "id" | "title">;
  className?: string;
}

export function ConversationMenu({ conversation, className = "" }: Props) {
  const { t } = useTranslation();
  const [dialog, setDialog] = useState<"rename" | "delete" | null>(null);
  return (
    <>
      <Menu.Root modal={false}>
        <Menu.Trigger
          aria-label={`${t("chatMenu")}: ${conversation.title ?? t("newChat")}`}
          className={`flex shrink-0 items-center justify-center rounded-lg text-muted hover:bg-box data-[state=open]:bg-box ${className}`}
        >
          <Icon name="more" />
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content
            align="end"
            sideOffset={4}
            className="z-20 min-w-44 rounded-xl border border-line bg-raised p-1 text-sm shadow-lg shadow-black/40"
          >
            <Menu.Item className={ITEM} onSelect={() => setDialog("rename")}>
              {t("rename")}
            </Menu.Item>
            <Menu.Item className={`${ITEM} text-danger`} onSelect={() => setDialog("delete")}>
              {t("delete")}
            </Menu.Item>
          </Menu.Content>
        </Menu.Portal>
      </Menu.Root>
      {dialog && <ChangeDialog kind={dialog} conversation={conversation} onClose={() => setDialog(null)} />}
    </>
  );
}

function ChangeDialog({
  kind,
  conversation: { id, title },
  onClose,
}: {
  kind: "rename" | "delete";
  conversation: Props["conversation"];
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [path, navigate] = useLocation();
  const ref = useRef<HTMLDialogElement>(null);
  const label = useId();
  const [name, setName] = useState(title ?? "");
  const rename = useRename();
  const remove = useDelete();
  const { isPending, isError } = kind === "rename" ? rename : remove;

  useEffect(() => ref.current?.showModal(), []);

  function submit() {
    if (kind === "rename") return rename.mutate({ id, title: name.trim() }, { onSuccess: onClose });
    remove.mutate(id, {
      onSuccess: () => {
        onClose();
        if (path === `/c/${id}`) navigate("/", { replace: true });
      },
    });
  }

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby={label}
      className="w-[min(400px,calc(100vw-32px))] rounded-2xl border border-line bg-raised p-5"
    >
      <form
        className="flex flex-col gap-4 text-sm"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <h2 id={label} className="text-base font-bold">
          {t(kind === "rename" ? "rename" : "deleteTitle")}
        </h2>
        {kind === "rename" ? (
          <input
            autoFocus
            aria-label={t("chatName")}
            value={name}
            maxLength={MAX_TITLE}
            onChange={(event) => setName(event.target.value)}
            className="glass h-11 rounded-xl px-3 text-base"
          />
        ) : (
          <p className="wrap-anywhere text-soft">{t("deleteText", { title: title ?? t("newChat") })}</p>
        )}
        {isError && (
          <p role="alert" className="text-danger">
            {t("offline")}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={BUTTON}>
            {t("cancel")}
          </button>
          <button
            disabled={isPending || (kind === "rename" && !name.trim())}
            className={`${BUTTON} ${kind === "delete" ? "text-danger" : "bg-box"}`}
          >
            {t(kind === "rename" ? "save" : "delete")}
          </button>
        </div>
      </form>
    </dialog>
  );
}
