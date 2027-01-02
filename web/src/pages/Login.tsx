import { useState } from "react";
import { useTranslation } from "react-i18next";
import { auth } from "../auth";
import { LanguageSwitch } from "../components/LanguageSwitch";
import { Mascot } from "../components/Mascot";
import { keepForProfile, setLanguage, type Language } from "../i18n";

export function Login({ failed = false }: { failed?: boolean }) {
  const { t, i18n } = useTranslation();
  const [name, setName] = useState("timur");
  const [error, setError] = useState(failed);
  return (
    <main className="flex h-full flex-col items-center justify-center gap-6 p-6 text-center">
      <Mascot size={96} state="alive" />
      <div>
        <h1 className="text-3xl font-extrabold">Xop</h1>
        <p className="mt-1 text-soft">{t("tagline")}</p>
      </div>
      <form
        className="flex w-full max-w-72 flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          keepForProfile();
          auth.signIn(name).catch(() => setError(true));
        }}
      >
        {auth.isDev && (
          <label className="flex flex-col gap-1.5 text-left text-[13px] text-muted">
            {t("devName")}
            <input
              required
              pattern="[a-z0-9\-]{1,32}"
              autoCapitalize="none"
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="glass h-12 rounded-xl px-4 text-base text-ink"
            />
          </label>
        )}
        <button className="h-12 rounded-xl bg-ink font-bold text-ground">{t("signIn")}</button>
        {auth.isDev && <p className="text-xs text-muted">{t("devSignIn")}</p>}
        {error && (
          <p role="alert" className="text-sm text-danger">
            {t("signInFailed")}
          </p>
        )}
      </form>
      <LanguageSwitch value={i18n.language as Language} onChange={setLanguage} />
    </main>
  );
}
