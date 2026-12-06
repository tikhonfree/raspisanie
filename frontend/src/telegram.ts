/** Тонкая обёртка над Telegram WebApp SDK (скрипт telegram-web-app.js подключён в index.html). */

type ThemeParams = Record<string, string | undefined>;
interface TgButton {
  show(): void;
  hide(): void;
  onClick(cb: () => void): void;
  offClick(cb: () => void): void;
}
interface WebApp {
  initData: string;
  colorScheme: "light" | "dark";
  themeParams: ThemeParams;
  ready(): void;
  expand(): void;
  BackButton: TgButton;
  HapticFeedback?: { impactOccurred(s: string): void; notificationOccurred(s: string): void };
  onEvent(e: string, cb: () => void): void;
  openTelegramLink?(url: string): void;
  enableClosingConfirmation?(): void;
  disableClosingConfirmation?(): void;
  setHeaderColor?(c: string): void;
  setBackgroundColor?(c: string): void;
}

declare global {
  interface Window {
    Telegram?: { WebApp?: WebApp };
  }
}

export const tg: WebApp | undefined = window.Telegram?.WebApp;
export const inTelegram = !!tg?.initData;

export type ThemeChoice = "auto" | "light" | "dark";

export function getThemeChoice(): ThemeChoice {
  return (localStorage.getItem("theme") as ThemeChoice) || "auto";
}

/** Применить тему: «как в Telegram» берёт цвета пользователя, иначе — фирменная палитра. */
export function applyTheme(choice: ThemeChoice = getThemeChoice()) {
  localStorage.setItem("theme", choice);
  const root = document.documentElement;
  const scheme =
    choice === "auto"
      ? tg?.colorScheme ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")
      : choice;
  root.dataset.theme = scheme;
  const vars = ["bg", "card", "text", "hint", "accent", "on-accent"];
  vars.forEach((v) => root.style.removeProperty(`--${v}`));
  const p = tg?.themeParams;
  if (choice === "auto" && p && inTelegram) {
    const set = (k: string, val?: string) => val && root.style.setProperty(`--${k}`, val);
    set("bg", p.secondary_bg_color || p.bg_color);
    set("card", p.section_bg_color || p.bg_color);
    set("text", p.text_color);
    set("hint", p.hint_color || p.subtitle_text_color);
    set("accent", p.button_color || p.link_color);
    set("on-accent", p.button_text_color);
  }
  const bg = getComputedStyle(root).getPropertyValue("--bg").trim();
  try {
    tg?.setHeaderColor?.(bg);
    tg?.setBackgroundColor?.(bg);
  } catch {
    /* старые клиенты Telegram не поддерживают смену цвета */
  }
}

export function initTelegram() {
  tg?.ready();
  tg?.expand();
  applyTheme();
  tg?.onEvent("themeChanged", () => applyTheme());
}

export const haptic = {
  tap: () => tg?.HapticFeedback?.impactOccurred("light"),
  ok: () => tg?.HapticFeedback?.notificationOccurred("success"),
  err: () => tg?.HapticFeedback?.notificationOccurred("error"),
};
