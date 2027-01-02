import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "wouter";
import { useSaveMe, type Me } from "../api/queries";
import { auth } from "../auth";
import { Icon } from "../components/Icon";
import { LanguageSwitch } from "../components/LanguageSwitch";
import { setLanguage, type Language } from "../i18n";

const SECTION = "flex flex-col gap-4 rounded-2xl border border-line bg-raised p-5 md:p-6";

export function Settings({ me }: { me: Me }) {
  const { t, i18n } = useTranslation();
  const save = useSaveMe();

  const saveName = useSaveMe();
  const [name, setName] = useState(me.display_name ?? "");

  function choose(language: Language) {
    const old = i18n.language as Language;
    setLanguage(language);
    save.mutate({ language }, { onError: () => setLanguage(old) });
  }

  return (
    <div className="h-full flex-1 overflow-y-auto bg-ground">
      <header className="flex h-16 items-center gap-2 border-b border-line bg-raised px-2 md:px-7">
        <Link
          href="/"
          aria-label={t("toChat")}
          className="flex h-11 min-w-11 items-center justify-center gap-1.5 rounded-lg text-sm text-soft"
        >
          <Icon name="back" />
          <span className="hidden md:inline">{t("toChat")}</span>
        </Link>
        <h1 className="text-lg font-semibold">{t("settings")}</h1>
      </header>
      <main className="mx-auto flex max-w-2xl flex-col gap-5 p-4 md:py-8">
        <section className={SECTION}>
          <div>
            <h2 className="font-semibold">{t("language")}</h2>
            <p className="text-[13px] text-muted">{t("languageHint")}</p>
          </div>
          <LanguageSwitch value={i18n.language as Language} onChange={choose} />
          {save.isError && (
            <p role="alert" className="text-sm text-danger">
              {t("offline")}
            </p>
          )}
        </section>
        <section className={SECTION}>
          <h2 className="font-semibold">{t("account")}</h2>
          <form
            className="flex flex-col gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              saveName.mutate({ display_name: name.trim() });
            }}
          >
            <label htmlFor="name" className="text-sm">
              {t("name")} <span className="block text-[13px] text-muted">{t("nameHint")}</span>
            </label>
            <div className="flex gap-2">
              <input
                id="name"
                value={name}
                maxLength={80}
                autoComplete="given-name"
                onChange={(event) => setName(event.target.value)}
                className="glass h-11 min-w-0 flex-1 rounded-xl px-3 text-base"
              />
              <button
                disabled={!name.trim() || name.trim() === me.display_name || saveName.isPending}
                className="h-11 rounded-xl bg-box px-4 text-sm font-semibold disabled:opacity-50"
              >
                {t("save")}
              </button>
            </div>
            {saveName.isError && (
              <p role="alert" className="text-sm text-danger">
                {t("offline")}
              </p>
            )}
          </form>
          <button
            onClick={() => void auth.signOut()}
            className="h-11 rounded-xl border border-line text-sm font-semibold"
          >
            {t("signOut")}
          </button>
        </section>
      </main>
    </div>
  );
}
