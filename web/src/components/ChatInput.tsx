import { useId, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { Icon } from "./Icon";
import { useMedia } from "./useMedia";

export const MAX_LENGTH = 4000;

interface Props {
  running: boolean;
  stopping?: boolean;
  /** Returns whether the text was accepted. Otherwise it stays in the field. */
  onSend: (text: string) => boolean | Promise<boolean>;
  onStop?: () => void;
}

export function ChatInput({ running, stopping = false, onSend, onStop }: Props) {
  const { t } = useTranslation();
  const id = useId();
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const touch = useMedia("(pointer: coarse)");
  const length = text.trim().length;
  const tooLong = length > MAX_LENGTH;

  async function submit() {
    if (running || sending || !length || tooLong) return;
    setSending(true);
    try {
      if (await onSend(text.trim())) setText("");
    } finally {
      setSending(false);
    }
  }

  function onKeyDown(event: KeyboardEvent) {
    // On a phone there is no other key for a new line.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing || touch) return;
    event.preventDefault();
    void submit();
  }

  return (
    <form
      className="flex flex-col gap-1.5"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      {tooLong && (
        <p id={`${id}-error`} role="alert" className="px-3 text-xs text-danger">
          {t("tooLong", { length, max: MAX_LENGTH })}
        </p>
      )}
      <div className="glass flex items-end gap-2 rounded-3xl p-1.5 pl-4 md:rounded-2xl">
        <label htmlFor={id} className="sr-only">
          {t("message")}
        </label>
        <textarea
          id={id}
          rows={1}
          autoFocus={!touch}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder={t("messagePlaceholder")}
          aria-invalid={tooLong}
          aria-describedby={tooLong ? `${id}-error` : undefined}
          className="scrollbar-none field-sizing-content max-h-44 min-h-11 flex-1 resize-none bg-transparent py-2.5 text-base leading-6 placeholder:text-muted md:text-[15px]"
        />
        {running ? (
          <button
            type="button"
            onClick={onStop}
            disabled={stopping}
            aria-label={t("stop")}
            className="flex size-11 shrink-0 items-center justify-center rounded-full bg-box disabled:opacity-50 md:rounded-xl"
          >
            <Icon name="stop" />
          </button>
        ) : (
          <button
            type="submit"
            disabled={!length || tooLong || sending}
            aria-label={t("send")}
            className="flex size-11 shrink-0 items-center justify-center rounded-full bg-violet disabled:opacity-50 md:rounded-xl"
          >
            <Icon name="send" />
          </button>
        )}
      </div>
    </form>
  );
}
