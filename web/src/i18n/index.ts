import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en.json";
import ru from "./ru.json";
import uz from "./uz.json";

export const LANGUAGES = { uz: "O‘zbekcha", ru: "Русский", en: "English" } as const;
export type Language = keyof typeof LANGUAGES;
export type TextKey = keyof typeof en;

declare module "i18next" {
  interface CustomTypeOptions {
    resources: { translation: typeof en };
  }
}

const SAVED = "xop.language";

/** Until the profile is loaded: the last choice on this device, then the browser, then Uzbek. */
export function firstLanguage(saved: string | null, browser: readonly string[]): Language {
  const wanted = [saved, ...browser.map((tag) => tag.slice(0, 2))];
  return wanted.find((code): code is Language => code !== null && code in LANGUAGES) ?? "uz";
}

export function setLanguage(language: Language): void {
  localStorage.setItem(SAVED, language);
  document.documentElement.lang = language;
  void i18n.changeLanguage(language);
}

const CHOSEN = "xop.languageChosen";

/**
 * The language of the sign-in page goes to the profile: a new one is Uzbek, whatever the
 * user has just read. Kept over the way to Cognito and back.
 */
export function keepForProfile(): void {
  sessionStorage.setItem(CHOSEN, i18n.language);
}

export function takeChosen(): Language | null {
  const chosen = sessionStorage.getItem(CHOSEN) as Language | null;
  sessionStorage.removeItem(CHOSEN);
  return chosen;
}

const language = firstLanguage(localStorage.getItem(SAVED), navigator.languages);
document.documentElement.lang = language;
void i18n.use(initReactI18next).init({
  lng: language,
  fallbackLng: "en",
  resources: { en: { translation: en }, ru: { translation: ru }, uz: { translation: uz } },
  interpolation: { escapeValue: false }, // React escapes
});

export default i18n;
