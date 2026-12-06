/** Каркас приложения: вход, навигация, нижняя панель вкладок. */
import { createContext, useContext, useEffect, useState } from "react";
import { api, ApiError, Klass, Me } from "./api";
import { inTelegram, tg } from "./telegram";
import { Icon, Spinner, useApi, useUi } from "./ui";
import Home from "./pages/Home";
import Schedule from "./pages/Schedule";
import Mark from "./pages/Mark";
import Students from "./pages/Students";
import History from "./pages/History";
import SettingsPage from "./pages/Settings";
import Wizard from "./pages/Wizard";

export type Tab = "home" | "schedule" | "mark" | "students" | "history" | "settings";
interface AppState {
  me: Me;
  classes: Klass[];
  className: (id: number) => string;
  go: (tab: Tab, param?: number | null) => void;
  param: number | null;
  reloadMe: () => void;
}
const AppCtx = createContext<AppState>(null!);
export const useApp = () => useContext(AppCtx);

const TABS: [Tab, string, string][] = [
  ["home", "Главная", "home"], ["schedule", "Расписание", "cal"], ["mark", "Отметить", "mark"],
  ["students", "Ученики", "users"], ["history", "История", "clock"],
];
const TITLES: Record<Tab, string> = {
  home: "График дежурств", schedule: "Расписание", mark: "Отметить дежурство",
  students: "Ученики", history: "История", settings: "Настройки",
};

export default function App() {
  const { version } = useUi();
  const [me, setMe] = useState<Me | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [meN, setMeN] = useState(0);
  const [tab, setTab] = useState<Tab>("home");
  const [param, setParam] = useState<number | null>(null);
  const [stack, setStack] = useState<Tab[]>([]);
  const classes = useApi<Klass[]>(me?.settings.onboarded ? "/classes" : null);
  const dash = useApi<{ to_mark: unknown[] }>(me?.settings.onboarded ? "/dashboard" : null);

  useEffect(() => {
    api<Me>("/me").then(setMe).catch((e) => setErr(e instanceof ApiError ? e : new ApiError(0, "x", "Ошибка")));
  }, [meN, version]);

  const go = (t: Tab, p: number | null = null) => {
    if (t !== tab) setStack((s) => (TABS.some(([id]) => id === t) ? [] : [...s, tab]));
    setTab(t);
    setParam(p);
    window.scrollTo(0, 0);
  };
  const back = () => {
    const prev = stack[stack.length - 1] ?? "home";
    setStack((s) => s.slice(0, -1));
    setTab(prev);
  };

  // Системная кнопка «Назад» Telegram на экранах без вкладки (настройки)
  useEffect(() => {
    const t = tg;
    if (!t || !inTelegram || tab !== "settings") return;
    t.BackButton.show();
    t.BackButton.onClick(back);
    return () => { t.BackButton.offClick(back); t.BackButton.hide(); };
  });

  if (err && !me) return <Blocked err={err} />;
  if (!me) return <Spinner />;
  if (!me.settings.onboarded) return <Wizard me={me} onDone={() => setMeN((n) => n + 1)} />;

  const list = classes.data ?? [];
  const state: AppState = {
    me, classes: list, className: (id) => list.find((c) => c.id === id)?.name ?? "", go, param,
    reloadMe: () => setMeN((n) => n + 1),
  };
  const Page = { home: Home, schedule: Schedule, mark: Mark, students: Students, history: History, settings: SettingsPage }[tab];
  const toMark = (dash.data?.to_mark.length ?? 0) > 0;

  return (
    <AppCtx.Provider value={state}>
      <div className="max-w-[560px] mx-auto min-h-full flex flex-col">
        <header className="sticky top-0 z-10 h-[52px] flex items-center justify-between px-3.5 bg-card border-b border-line">
          {tab === "settings" && !inTelegram ? (
            <button className="icon-btn" onClick={back} aria-label="Назад"><Icon n="left" /></button>
          ) : <div className="w-[38px]" />}
          <div className="font-semibold text-base">{TITLES[tab]}</div>
          <button className="icon-btn" onClick={() => go("settings")} aria-label="Настройки"
            style={{ visibility: tab === "settings" ? "hidden" : "visible" }}><Icon n="gear" /></button>
        </header>
        <main className="flex-1 px-3.5 pt-3.5 pb-28">
          <div className="screen" key={tab + String(param)}><Page /></div>
        </main>
        <nav className="fixed bottom-0 inset-x-0 z-10 bg-card border-t border-line">
          <div className="max-w-[560px] mx-auto flex px-1 pt-1.5 pb-[calc(8px+env(safe-area-inset-bottom))]">
            {TABS.map(([id, label, icon]) => (
              <button key={id} onClick={() => go(id)}
                className={`flex-1 flex flex-col items-center gap-0.5 text-[11px] py-1 relative ${tab === id ? "text-accent font-semibold" : "text-hint"}`}>
                <Icon n={icon} />{label}
                {id === "mark" && toMark && <span className="absolute top-0.5 right-[calc(50%-18px)] w-2 h-2 rounded-full bg-bad" />}
              </button>
            ))}
          </div>
        </nav>
      </div>
    </AppCtx.Provider>
  );
}

function Blocked({ err }: { err: ApiError }) {
  const title = err.status === 403 ? "Нет доступа" : err.status === 401 ? "Откройте приложение через бота" : "Не удалось загрузить";
  return (
    <div className="max-w-[480px] mx-auto px-5 pt-20 text-center">
      <div className="w-16 h-16 rounded-full bg-warn-soft text-warn grid place-items-center mx-auto mb-4"><Icon n="warn" size={30} /></div>
      <div className="text-xl font-bold mb-2">{title}</div>
      <div className="text-hint">{err.message}</div>
      <button className="btn-soft mt-6" onClick={() => location.reload()}>Обновить</button>
    </div>
  );
}
