/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#060B18",
          900: "#0B1326",
          800: "#111D38",
          700: "#19294D",
        },
        electric: {
          500: "#2563EB",
          400: "#3B82F6",
        },
        cyan: {
          400: "#22D3EE",
          500: "#06B6D4",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Space Grotesk", "Inter", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      boxShadow: {
        glow: "0 0 30px -5px rgba(34, 211, 238, 0.25)",
        "glow-blue": "0 0 35px -5px rgba(37, 99, 235, 0.35)",
      },
    },
  },
  plugins: [],
};
