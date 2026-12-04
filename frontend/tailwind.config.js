/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // deep-space palette
        void: "#05060c",
        nebula: "#0b0f1f",
        panel: "#0f1426",
        panel2: "#141a30",
        edge: "#1e2640",
        ink: "#e8ecff",
        dim: "#8a93b8",
        faint: "#5a6488",
        accent: "#7c5cff",
        accent2: "#38e8ff",
        good: "#3ddc97",
        warn: "#ffb454",
        danger: "#ff5d7a",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        glow: "0 0 24px -4px rgba(124,92,255,0.45)",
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
