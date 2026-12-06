/** Цвета берутся из CSS-переменных: их задаёт тема Telegram (см. src/telegram.ts). */
/** @type {import('tailwindcss').Config} */
const v = (name) => `var(--${name})`;
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: v("bg"), card: v("card"), text: v("text"), hint: v("hint"), line: v("line"),
        accent: v("accent"), "accent-soft": v("accent-soft"), "on-accent": v("on-accent"),
        ok: v("ok"), "ok-soft": v("ok-soft"), bad: v("bad"), "bad-soft": v("bad-soft"),
        warn: v("warn"), "warn-soft": v("warn-soft"), make: v("make"), "make-soft": v("make-soft"),
        muted: v("muted-soft"),
      },
      borderRadius: { card: "18px" },
    },
  },
  plugins: [],
};
