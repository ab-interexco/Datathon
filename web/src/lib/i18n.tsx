/**
 * AEGIS – two languages (English default, French), no extra package.
 *
 *   <LanguageProvider> ... </LanguageProvider>       (around the whole app)
 *   const { t, tn, tr, label, help, fmt, apiMsg, lang, setLang } = useT();
 *
 *   t("Save my decision")                               -> "Enregistrer ma décision" in French
 *   t("Running for {s} s", { s: 12 })                   -> "En cours depuis 12 s"
 *   tn(n, "{n} alert", "{n} alerts")                    -> picks the form (French: 0 and 1 are singular)
 *   tr("Your decisions are now saved in {version} …", { version: <b>version 2</b> })  -> ReactNode
 *   label("status", "False positive")                   -> "Fausse alerte"
 *   official("status", "False positive")                -> "False positive" (official terms never change)
 *   apiMsg(err.message)                                 -> French when the API message is known
 *   fmt.pct(28) / fmt.when(iso) / fmt.number(1234.5)    -> "28 %" / "aujourd'hui 15:29" / "1 234,5"
 *
 * The keys of t() are the English sentences listed in words.fr.ts (UI_FR): English is the key
 * itself; a sentence missing from UI_FR does not compile. Reasons and proof files come from the
 * AEGIS engine and are never translated here (see components/OriginalText.tsx). Alert summaries and
 * control names: French mode shows the French text sent by the API (summary_fr / name_fr, display
 * only) and falls back to the official English text when it is null.
 *
 * Language: saved in localStorage "aegis_lang"; first visit -> English (the default, whatever the browser
 * language), French only once chosen with the EN | FR switch. <html lang> follows the choice.
 */
import { createContext, Fragment, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  entries as enEntries,
  help as enHelp,
  label as enLabel,
  official as enOfficial,
  ROLES,
  SCREENS,
  TEXT,
  type RoleCode,
  type ScreenKey,
  type Word,
  type WordKind,
} from "./words";
import { FR_DICTS, ROLES_FR, SCREENS_FR, TEXT_FR, UI_FR, type FrWord, type UiKey } from "./words.fr";
import { apiMessageFr } from "./apiMessages.fr";
import { makeFormat, type Lang, type LangFormat } from "./formatLang";

export type { Lang, UiKey };
export const LANGS: readonly Lang[] = ["en", "fr"] as const;
export const LANG_STORAGE_KEY = "aegis_lang";

type Vars = Record<string, string | number | null | undefined>;

/* ------------------------------------------------------------------ language choice */
function isLang(v: unknown): v is Lang {
  return v === "en" || v === "fr";
}

function initialLang(): Lang {
  try {
    const saved = window.localStorage.getItem(LANG_STORAGE_KEY);
    if (isLang(saved)) return saved;
  } catch {
    /* storage blocked: English */
  }
  // English is always the default (even on a French Windows / browser): French only when chosen with EN | FR.
  return "en";
}

/** Current language for code outside React (e.g. lib/api.ts error messages). */
let currentLang: Lang = typeof window !== "undefined" ? initialLang() : "en";
export function getLang(): Lang {
  return currentLang;
}

/* ------------------------------------------------------------------ text helpers */
/** French typography: non-breaking space before : ; ? ! and inside « » (written as normal spaces). */
function frenchSpaces(s: string): string {
  return s
    .replace(/ ([:;?!»])/g, " $1")
    .replace(/« /g, "« ");
}

function fill(template: string, vars?: Vars): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (all, name: string) => {
    const v = vars[name];
    return v === undefined || v === null ? all : String(v);
  });
}

/** Fixed sentence in the given language (English = the key). */
export function translate(lang: Lang, key: UiKey, vars?: Vars): string {
  if (lang === "fr") return fill(frenchSpaces(UI_FR[key]), vars);
  return fill(key, vars);
}

/** API message in the current language (for code outside React, e.g. lib/api.ts). */
export function apiText(message: string): string {
  if (!message || currentLang !== "fr") return message;
  const m = apiMessageFr(message);
  return m ? frenchSpaces(m) : message;
}

/** words.ts TEXT sentence in the current language (for code outside React). */
export function fixedText(key: keyof typeof TEXT): string {
  return currentLang === "fr" ? frenchSpaces(TEXT_FR[key]) : TEXT[key];
}

/** Fixed sentence in the current language (for code outside React). */
export function tNow(key: UiKey, vars?: Vars): string {
  return translate(currentLang, key, vars);
}

const frPlural = typeof Intl !== "undefined" ? new Intl.PluralRules("fr-FR") : null;
function isOne(lang: Lang, n: number): boolean {
  if (lang === "fr") return frPlural ? frPlural.select(n) === "one" : n < 2;
  return n === 1;
}

/** Same as translate(), with the rich parts ({name} -> any React node). */
function translateRich(lang: Lang, key: UiKey, parts: Record<string, ReactNode>): ReactNode {
  const template = lang === "fr" ? frenchSpaces(UI_FR[key]) : key;
  const out: ReactNode[] = [];
  let last = 0;
  const re = /\{(\w+)\}/g;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(template))) {
    if (m.index > last) out.push(template.slice(last, m.index));
    const name = m[1]!;
    out.push(<Fragment key={`${name}-${i++}`}>{name in parts ? parts[name] : m[0]}</Fragment>);
    last = m.index + m[0].length;
  }
  if (last < template.length) out.push(template.slice(last));
  return <>{out}</>;
}

function frWord(kind: WordKind, code: string): FrWord | undefined {
  return (FR_DICTS as Record<WordKind, Record<string, FrWord>>)[kind]?.[code];
}

/** Codes of words.ts that have no French yet (empty when complete). Used by tests and in dev. */
export function missingFrenchWords(): string[] {
  const kinds = Object.keys(FR_DICTS) as WordKind[];
  const out: string[] = [];
  for (const kind of kinds) {
    for (const e of enEntries(kind)) {
      const fr = frWord(kind, e.code);
      if (!fr) out.push(`${kind}.${e.code}`);
      else if (e.help && !fr.help) out.push(`${kind}.${e.code}.help`);
    }
  }
  return out;
}

/* ------------------------------------------------------------------ the context */
export interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** Fixed sentence; {name} placeholders filled with vars (values are not translated). */
  t: (key: UiKey, vars?: Vars) => string;
  /** Singular / plural form; {n} is filled with the number formatted for the language. */
  tn: (n: number, one: UiKey, other: UiKey, vars?: Vars) => string;
  /** Sentence with React parts (bold words, links, code). */
  tr: (key: UiKey, parts: Record<string, ReactNode>) => ReactNode;
  /** Simple label of a code (words.ts kinds); falls back to English, then to the code. */
  label: (kind: WordKind, code: string | null | undefined) => string;
  /** Official term: always as stored in the data (not translated). */
  official: (kind: WordKind, code: string | null | undefined) => string;
  /** Help sentence of a code. */
  help: (kind: WordKind, code: string | null | undefined) => string;
  /** All entries of a kind, with labels in the current language. */
  entries: (kind: WordKind) => Array<{ code: string } & Word>;
  /** Menu / page name of a screen. */
  screen: (key: ScreenKey) => string;
  /** Role name. */
  role: (code: RoleCode | string) => string;
  /** Fixed sentences of words.ts TEXT. */
  text: (key: keyof typeof TEXT) => string;
  /** "Original data", "Validation data (known issues)" or "Your file: <name>" in the current language. */
  runDataLabel: (r: object | null | undefined) => string;
  /** French for a known API message (detail, field message, job message); else the message itself. */
  apiMsg: (message: string | null | undefined) => string;
  /** Numbers, percentages and dates for the current language. */
  fmt: LangFormat;
}

function build(lang: Lang, setLang: (l: Lang) => void): I18n {
  const fr = lang === "fr";
  const label: I18n["label"] = (kind, code) => {
    if (code == null || code === "") return "—";
    return (fr && frWord(kind, code)?.label) || enLabel(kind, code);
  };
  const help: I18n["help"] = (kind, code) => {
    if (code == null) return "";
    if (fr) {
      const h = frWord(kind, code)?.help;
      if (h !== undefined) return frenchSpaces(h);
    }
    return enHelp(kind, code);
  };
  const t: I18n["t"] = (key, vars) => translate(lang, key, vars);
  const fmt = makeFormat(lang);
  return {
    lang,
    setLang,
    t,
    tn: (n, one, other, vars) => translate(lang, isOne(lang, n) ? one : other, { n: fmt.number(n), ...vars }),
    tr: (key, parts) => translateRich(lang, key, parts),
    label: (kind, code) => (fr ? frenchSpaces(label(kind, code)) : label(kind, code)),
    official: enOfficial,
    help,
    entries: (kind) =>
      enEntries(kind).map((e) => (fr ? { ...e, label: label(kind, e.code), help: help(kind, e.code) || e.help } : e)),
    screen: (key) => (fr ? SCREENS_FR[key] : SCREENS[key].label),
    role: (code) => {
      const r = ROLES.find((x) => x.code === code);
      if (!r) return String(code);
      return fr ? ROLES_FR[r.code] : r.label;
    },
    text: (key) => (fr ? frenchSpaces(TEXT_FR[key]) : TEXT[key]),
    runDataLabel: (r) => {
      const x = r as { dataset?: string | null; [key: string]: unknown } | null | undefined;
      if (!x) return "—";
      if (x.dataset === "imported") {
        const n = [x.import_file_name, x.original_name, x.import_name, x.file_name, x.input_file].find(
          (v) => typeof v === "string" && v,
        );
        return n ? t("Your file: {name}", { name: String(n) }) : label("dataset", "imported");
      }
      return label("dataset", x.dataset ?? "");
    },
    apiMsg: (message) => {
      if (!message) return "";
      if (!fr) return message;
      const m = apiMessageFr(message);
      return m ? frenchSpaces(m) : message;
    },
    fmt,
  };
}

const I18nContext = createContext<I18n | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => currentLang);
  const setLang = useCallback((l: Lang) => {
    if (!isLang(l)) return;
    currentLang = l;
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, l);
    } catch {
      /* storage blocked: the choice lasts until the page is closed */
    }
    setLangState(l);
  }, []);

  useEffect(() => {
    currentLang = lang;
    document.documentElement.lang = lang;
  }, [lang]);

  // Another tab changed the language: follow it.
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === LANG_STORAGE_KEY && isLang(e.newValue)) setLangState(e.newValue);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  useEffect(() => {
    if (import.meta.env.DEV) {
      const missing = missingFrenchWords();
      if (missing.length) console.warn(`[AEGIS] French words missing: ${missing.join(", ")}`);
    }
  }, []);

  const value = useMemo(() => build(lang, setLang), [lang, setLang]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

/** Texts, labels and formats in the current language. Outside the provider: English (never crashes). */
export function useT(): I18n {
  const ctx = useContext(I18nContext);
  return ctx ?? fallback;
}

const fallback: I18n = build("en", () => undefined);
