/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["DM Sans", "sans-serif"],
        mono: ["DM Mono", "monospace"],
      },
      colors: {
        merev: {
          void: "#080B12",
          nav: "#0B1019",
          card: "#0E1522",
          elevated: "#121B2B",
          teal: "#2DD4BF",
          cyan: "#22D3EE",
        },
        nexora: {
          bg: "#060608",
          intent: "#7DD3FC",
          reasoning: "#A78BFA",
          planning: "#34D399",
          execution: "#F59E0B",
          reflection: "#F472B6",
          memory: "#60A5FA",
        },
      },
      animation: {
        "spin-slow": "spin 8s linear infinite",
        "pulse-slow": "pulse 3s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
