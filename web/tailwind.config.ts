import type { Config } from "tailwindcss";

// Design tokens from docs/05_UI_REDESIGN.md section 4 (chosen D_ design: white, black and red).
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        page: "#FAFAFA",
        card: "#FFFFFF",
        line: "#EBEBEB",
        field: "#CFCFCF",
        ink: {
          DEFAULT: "#111111",
          soft: "#3D3D3D",
          muted: "#5C5C5C",
          body: "#4A4A4A",
          faint: "#6B6B6B",
        },
        chip: "#F2F2F2",
        accent: { DEFAULT: "#C8102E", soft: "#FDECEC" },
        // Importance chips (High / Medium / Low)
        first: { DEFAULT: "#C8102E", bg: "#FDECEC" },
        soon: { DEFAULT: "#B54708", bg: "#FEF0E1" },
        info: { DEFAULT: "#475467", bg: "#F2F2F2" },
        // Done / complete
        done: { DEFAULT: "#067647", bg: "#E7F6EE" },
        // Decision colours (4 choices kept visually different)
        decision: {
          real: "#B42318",
          normal: "#067647",
          falsealarm: "#1D44B8",
          later: "#B54708",
        },
        progress: { amber: "#F79009" },
      },
      fontFamily: {
        title: ["Manrope", "system-ui", "sans-serif"],
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Consolas", "monospace"],
      },
      fontSize: {
        title: ["40px", { lineHeight: "1.1", letterSpacing: "-0.01em" }],
      },
      borderRadius: {
        card: "16px",
        panel: "20px",
        choice: "14px",
      },
      minHeight: {
        touch: "44px",
      },
    },
  },
  plugins: [],
} satisfies Config;
