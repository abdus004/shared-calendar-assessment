/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#172923",
        muted: "#69766f",
        canvas: "#f7f8f6",
        forest: "#28644e",
        mint: "#e6f0e9",
        line: "#e5e9e5",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "0 18px 54px rgba(26, 49, 38, 0.07)",
      },
    },
  },
  plugins: [],
};
