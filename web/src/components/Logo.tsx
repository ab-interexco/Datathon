import { useT } from "../lib/i18n";
/** AEGIS shield (from docs/design/D_Home.dc.html): black outside, red inside, white check. */
export function AegisShield({ size = 38 }: { size?: number }) {
  const { t } = useT();
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" role="img" aria-label={t("AEGIS logo")}>
      <path d="M20 3 L35 9 V20 C35 29 28.5 35 20 37 C11.5 35 5 29 5 20 V9 Z" fill="#111111" />
      <path d="M20 8 L30 12 V20 C30 26.5 25.8 30.6 20 32 Z" fill="#C8102E" />
      <path
        d="M13.5 20.5 L18 25 L27 15"
        fill="none"
        stroke="#FFFFFF"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Official Société Générale logo file, never redrawn or recoloured. */
export function SgLogo() {
  return <img src="/logos/sg-logo.png" alt="Société Générale" className="block h-[24px] w-auto max-w-none shrink-0 sm:h-[30px]" />;
}
