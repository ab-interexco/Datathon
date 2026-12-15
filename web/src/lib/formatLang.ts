/**
 * Display helpers per language (no business logic): numbers, percentages and dates with Intl.
 *
 *   en  ->  1,234.5 · 28% · today 15:29 · 15 Dec 2026 15:29
 *   fr  ->  1 234,5 · 28 % · aujourd'hui 15:29 · 15 déc. 2026 15:29
 *
 * Same behaviour as lib/format.ts for English (that file stays the English default until every
 * screen uses the language hook).
 */
export type Lang = "en" | "fr";

const LOCALE: Record<Lang, string> = { en: "en-GB", fr: "fr-FR" };

const WORDS: Record<Lang, { today: string; yesterday: string }> = {
  en: { today: "today", yesterday: "yesterday" },
  fr: { today: "aujourd'hui", yesterday: "hier" },
};

export interface LangFormat {
  locale: string;
  /** 1234.5 -> "1,234.5" / "1 234,5"; not a number -> "—". */
  number: (n: number | null | undefined, maxDecimals?: number) => string;
  /** 28 -> "28%" / "28 %"; one decimal when not whole; not a number -> "—". */
  pct: (n: number | null | undefined) => string;
  /** "today 15:29", "yesterday 09:02" or "12 Dec 2026 15:29" (fr: "aujourd'hui 15:29", "12 déc. 2026 15:29"). */
  when: (iso: string | null | undefined) => string;
  /** French: "2026-12-15" -> "15 déc. 2026". English: the date as the API sent it (unchanged screens). */
  date: (isoOrDay: string | null | undefined) => string;
  /** "15 Dec 15:29" / "15 déc. 15:29" (short, for chart axes). */
  short: (iso: string | null | undefined) => string;
}

const cache = new Map<Lang, LangFormat>();

export function makeFormat(lang: Lang): LangFormat {
  const hit = cache.get(lang);
  if (hit) return hit;
  const locale = LOCALE[lang];
  const nf = new Intl.NumberFormat(locale);
  const nfBy = new Map<number, Intl.NumberFormat>();
  const nfMax = (d: number) => {
    let f = nfBy.get(d);
    if (!f) {
      f = new Intl.NumberFormat(locale, { maximumFractionDigits: d });
      nfBy.set(d, f);
    }
    return f;
  };
  const pctWhole = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 0 });
  const pctOne = new Intl.NumberFormat(locale, { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const time = (d: Date) => d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
  const day = (d: Date) => d.toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" });
  const sameDay = (a: Date, b: Date) =>
    a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
  const parse = (s: string) => {
    // "2026-12-15" alone is a calendar day: read it as local midnight, not UTC.
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : new Date(s);
  };

  const f: LangFormat = {
    locale,
    number: (n, maxDecimals) =>
      typeof n === "number" && Number.isFinite(n) ? (maxDecimals === undefined ? nf : nfMax(maxDecimals)).format(n) : "—",
    pct: (n) => {
      if (typeof n !== "number" || !Number.isFinite(n)) return "—";
      return (Number.isInteger(n) ? pctWhole : pctOne).format(n / 100);
    },
    when: (iso) => {
      if (!iso) return "";
      const d = parse(iso);
      if (Number.isNaN(d.getTime())) return iso;
      const now = new Date();
      if (sameDay(d, now)) return `${WORDS[lang].today} ${time(d)}`;
      const y = new Date(now);
      y.setDate(now.getDate() - 1);
      if (sameDay(d, y)) return `${WORDS[lang].yesterday} ${time(d)}`;
      return `${day(d)} ${time(d)}`;
    },
    date: (s) => {
      if (!s) return "";
      if (lang === "en") return s;
      const d = parse(s);
      return Number.isNaN(d.getTime()) ? s : day(d);
    },
    short: (iso) => {
      if (!iso) return "";
      const d = parse(iso);
      if (Number.isNaN(d.getTime())) return iso;
      return `${d.toLocaleDateString(locale, { day: "numeric", month: "short" })} ${time(d)}`;
    },
  };
  cache.set(lang, f);
  return f;
}
