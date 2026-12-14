/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Research surfaces
        void: "#080f19",
        nebula: "#0b0f1f",
        panel: "#101b28",
        panel2: "#1a2d40",
        edge: "#263748",
        ink: "#f1f6fa",
        dim: "#a3b4c7",
        faint: "#859bb2",
        accent: "#5c9eff",
        accent2: "#63e8cd",
        good: "#3ddc97",
        warn: "#ffb454",
        danger: "#ff5d7a",
      },
      fontFamily: {
        sans: ["Manrope Variable", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        glow: "0 0 24px -4px rgba(48,169,172,0.45)",
        glowcyan: "0 0 24px -4px rgba(56,232,255,0.4)",
      },
      keyframes: {
        twinkle: {
          "0%,100%": { opacity: "0.3" },
          "50%": { opacity: "1" },
        },
        floatup: {
          "0%": { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        twinkle: "twinkle 4s ease-in-out infinite",
        floatup: "floatup 0.4s ease-out both",
      },
    },
  },
  plugins: [],
};
