import { useT, type Lang } from "../lib/i18n";

const OPTIONS: Array<{ lang: Lang; short: string }> = [
  { lang: "en", short: "EN" },
  { lang: "fr", short: "FR" },
];

/**
 * Compact EN | FR switch for the top bar and the sign-in page. Two real buttons with aria-pressed,
 * 44 px high, keyboard usable; each button says its language in that language ("English" /
 * "Français") so a reader of the other language can find it.
 */
export function LanguageSwitch({ className = "" }: { className?: string }) {
  const { lang, setLang, t } = useT();
  return (
    <div
      role="group"
      aria-label={t("Language")}
      className={`inline-flex min-h-[44px] items-stretch rounded-full bg-chip p-0 ${className}`}
    >
      {OPTIONS.map((o) => {
        const on = lang === o.lang;
        return (
          <button
            key={o.lang}
            type="button"
            lang={o.lang}
            aria-pressed={on}
            title={o.lang === "en" ? "English" : "Français"}
            onClick={() => setLang(o.lang)}
            className={`min-h-[44px] min-w-[48px] cursor-pointer rounded-full border-0 px-3.5 text-[13px] font-semibold tracking-[0.04em] ${
              on ? "bg-ink text-white" : "bg-transparent text-ink-soft hover:text-accent"
            }`}
          >
            {o.short}
            <span className="sr-only">{o.lang === "en" ? " – English" : " – Français"}</span>
          </button>
        );
      })}
    </div>
  );
}
