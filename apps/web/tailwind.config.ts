import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#060b11",
        steel: "#101922",
        grid: "#1b2836",
        mist: "#8fa6be",
        signal: "#9cf6d1",
        ember: "#ff7b72",
      },
      fontFamily: {
        display: ["var(--font-space-grotesk)"],
        mono: ["var(--font-ibm-plex-mono)"],
      },
      boxShadow: {
        panel: "0 0 0 1px rgba(143,166,190,0.14)",
      },
      keyframes: {
        pulseLine: {
          "0%": { transform: "scaleX(0.2)", opacity: "0.2" },
          "50%": { transform: "scaleX(1)", opacity: "1" },
          "100%": { transform: "scaleX(0.2)", opacity: "0.2" }
        }
      },
      animation: {
        pulseLine: "pulseLine 2.2s ease-in-out infinite"
      }
    },
  },
  plugins: [],
};

export default config;

