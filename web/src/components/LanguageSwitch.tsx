import { useTranslation } from "react-i18next";
import { LANGUAGES, type Language } from "../i18n";

interface Props {
  value: Language;
  onChange: (language: Language) => void;
}

export function LanguageSwitch({ value, onChange }: Props) {
  const { t } = useTranslation();
  return (
    <fieldset className="flex rounded-xl bg-box p-[3px]">
      <legend className="sr-only">{t("language")}</legend>
      {Object.entries(LANGUAGES).map(([code, name]) => (
        <label
          key={code}
          lang={code}
          className="flex h-10 flex-1 cursor-pointer items-center justify-center rounded-lg px-3.5 text-[13px] text-soft has-checked:bg-active has-checked:font-semibold has-checked:text-ink has-focus-visible:outline-2 has-focus-visible:outline-violet-soft"
        >
          <input
            type="radio"
            name="language"
            className="sr-only"
            checked={code === value}
            onChange={() => onChange(code as Language)}
          />
          {name}
        </label>
      ))}
    </fieldset>
  );
}
