/** Общие элементы интерфейса: иконки, шторка, уведомления, загрузка данных, форматирование дат. */
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { haptic } from "./telegram";

// ------------------------------------------------------------------ иконки
const PATHS: Record<string, string> = {
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  cal: '<rect x="3" y="4" width="18" height="18" rx="3"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  mark: '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="m8 12 3 3 5-6"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  pause: '<circle cx="12" cy="12" r="9"/><path d="M10 9v6M14 9v6"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>',
  swap: '<path d="M7 16V4M3 8l4-4 4 4M17 8v12M21 16l-4 4-4-4"/>',
  people: '<circle cx="9" cy="8" r="4"/><path d="M2 21v-1a6 6 0 0 1 12 0v1M19 8v6M16 11h6"/>',
  ban: '<circle cx="12" cy="12" r="9"/><path d="m5.7 5.7 12.6 12.6"/>',
  down: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  warn: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0zM12 9v4M12 17h.01"/>',
  up: '<path d="m18 15-6-6-6 6"/>',
  dn: '<path d="m6 9 6 6 6-6"/>',
  chev: '<path d="m9 18 6-6-6-6"/>',
  left: '<path d="m15 18-6-6 6-6"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
  star: '<path d="m12 2 3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z"/>',
  undo: '<path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-15-6.7L3 13"/>',
};
export function Icon({ n, className = "", size }: { n: string; className?: string; size?: number }) {
  return (
    <svg className={`i ${className}`} viewBox="0 0 24 24" style={size ? { width: size, height: size } : undefined}
      dangerouslySetInnerHTML={{ __html: PATHS[n] ?? "" }} />
  );
}

// ------------------------------------------------------------------ даты
const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
export const MONTHS_NOM = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"];
export const WD_SHORT = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"];
const WD_FULL = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"];
export const parseDate = (s: string) => {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
};
export const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const wdIndex = (d: Date) => (d.getDay() + 6) % 7; // 0 = понедельник
export const fmtDay = (s: string) => {
  const d = parseDate(s);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
};
export const fmtFull = (s: string) => {
  const d = parseDate(s);
  const w = WD_FULL[wdIndex(d)];
  return `${w[0].toUpperCase()}${w.slice(1)}, ${d.getDate()} ${MONTHS[d.getMonth()]}`;
};
export const daysBetween = (a: string, b: string) => Math.round((parseDate(b).getTime() - parseDate(a).getTime()) / 86400000);
export const whenText = (today: string, s: string) => {
  const n = daysBetween(today, s);
  if (n === 0) return "сегодня";
  if (n === 1) return "завтра";
  if (n === -1) return "вчера";
  if (n > 1) return `через ${n} ${plural(n, "день", "дня", "дней")}`;
  return `${-n} ${plural(-n, "день", "дня", "дней")} назад`;
};
export function plural(n: number, one: string, few: string, many: string) {
  const a = Math.abs(n) % 100, b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b > 1 && b < 5) return few;
  if (b === 1) return one;
  return many;
}

// ------------------------------------------------------------------ мелкие элементы
const COLORS = ["#2F7CF6", "#7C4DDB", "#1E9E62", "#D9682B", "#C2417A", "#0F9AA8", "#8A6D1F"];
export function Avatar({ name }: { name: string }) {
  const c = COLORS[[...name].reduce((a, ch) => a + ch.charCodeAt(0), 0) % COLORS.length];
  const initials = name.split(" ").slice(0, 2).map((p) => p[0] ?? "").join("");
  return (
    <div className="w-[38px] h-[38px] rounded-full grid place-items-center font-bold text-sm flex-none"
      style={{ background: `${c}22`, color: c }}>{initials}</div>
  );
}

export function KindChip({ kind, pinned }: { kind?: string | null; pinned?: boolean }) {
  if (pinned) return <span className="chip bg-muted text-hint">Вручную</span>;
  if (kind === "makeup") return <span className="chip bg-make-soft text-make">Отработка</span>;
  if (kind === "sub") return <span className="chip bg-warn-soft text-warn">Замена</span>;
  if (kind === "extra") return <span className="chip bg-warn-soft text-warn">Внеочередное</span>;
  return null; // обычное дежурство по очереди — без ярлыка, чтобы не загромождать экран
}

export function Toggle({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) {
  return <button aria-label={label} className={`toggle ${on ? "on" : ""}`} onClick={() => { haptic.tap(); onChange(!on); }} />;
}

export function Stepper({ value, min, max, onChange }: { value: number; min: number; max: number; onChange: (v: number) => void }) {
  return (
    <div className="flex items-center gap-1 bg-muted rounded-xl p-[3px]">
      <button className="w-[34px] h-[30px] rounded-[9px] text-lg font-semibold text-accent" disabled={value <= min}
        onClick={() => onChange(Math.max(min, value - 1))}>−</button>
      <span className="min-w-[22px] text-center font-bold">{value}</span>
      <button className="w-[34px] h-[30px] rounded-[9px] text-lg font-semibold text-accent" disabled={value >= max}
        onClick={() => onChange(Math.min(max, value + 1))}>+</button>
    </div>
  );
}

export function Seg<T extends string | number | null>({ value, options, onChange }: {
  value: T; options: [T, string][]; onChange: (v: T) => void;
}) {
  return (
    <div className="seg">
      {options.map(([v, l]) => (
        <button key={String(v)} className={value === v ? "on" : ""} onClick={() => { haptic.tap(); onChange(v); }}>{l}</button>
      ))}
    </div>
  );
}

export const WEEKDAY_BTNS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];
export function DaysPicker({ value, onChange }: { value: number[]; onChange: (v: number[]) => void }) {
  return (
    <div className="flex gap-1.5 mt-2">
      {WEEKDAY_BTNS.map((d, i) => {
        const on = value.includes(i + 1);
        return (
          <button key={d} className={`flex-1 h-9 rounded-[10px] text-[13px] font-semibold ${on ? "bg-accent text-on-accent" : "bg-muted text-hint"}`}
            onClick={() => {
              haptic.tap();
              const next = on ? value.filter((x) => x !== i + 1) : [...value, i + 1].sort();
              if (next.length) onChange(next);
            }}>{d}</button>
        );
      })}
    </div>
  );
}

export function Spinner() {
  return <div className="flex justify-center py-16"><div className="spinner" /></div>;
}

export function ErrorBox({ error, retry }: { error: string; retry?: () => void }) {
  return (
    <div className="card text-center py-8">
      <div className="text-bad mb-2 flex justify-center"><Icon n="warn" size={32} /></div>
      <div className="mb-4">{error}</div>
      {retry && <button className="btn-soft" onClick={retry}>Попробовать ещё раз</button>}
    </div>
  );
}

export function Empty({ icon, title, text, children }: { icon: string; title: string; text?: string; children?: ReactNode }) {
  return (
    <div className="card text-center py-8 px-5">
      <div className="w-16 h-16 rounded-full bg-accent-soft text-accent grid place-items-center mx-auto mb-3"><Icon n={icon} size={30} /></div>
      <div className="font-semibold text-[17px]">{title}</div>
      {text && <div className="text-hint text-sm mt-1">{text}</div>}
      {children && <div className="mt-4">{children}</div>}
    </div>
  );
}

// ------------------------------------------------------------------ шторка, тост, обновление данных
interface Ui {
  sheet: (content: ReactNode | null) => void;
  toast: (text: string, kind?: "ok" | "err") => void;
  refresh: () => void;
  version: number;
  run: <T>(fn: () => Promise<T>, okText?: string) => Promise<T | undefined>;
}
const UiCtx = createContext<Ui>(null!);
export const useUi = () => useContext(UiCtx);

export function UiProvider({ children }: { children: ReactNode }) {
  const [sheet, setSheet] = useState<ReactNode | null>(null);
  const [toast, setToast] = useState<{ text: string; kind: string } | null>(null);
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);
  const showToast = useCallback((text: string, kind = "ok") => {
    setToast({ text, kind });
    if (kind === "ok") haptic.ok(); else haptic.err();
    window.setTimeout(() => setToast((t) => (t?.text === text ? null : t)), 2600);
  }, []);
  const run = useCallback(async <T,>(fn: () => Promise<T>, okText?: string) => {
    try {
      const r = await fn();
      if (okText) showToast(okText);
      refresh();
      return r;
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "Что-то пошло не так", "err");
      return undefined;
    }
  }, [refresh, showToast]);
  return (
    <UiCtx.Provider value={{ sheet: setSheet, toast: showToast, refresh, version, run }}>
      {children}
      {sheet && (
        <div className="sheet-wrap fixed inset-0 z-20 flex items-end bg-black/45" onClick={(e) => e.target === e.currentTarget && setSheet(null)}>
          <div className="sheet bg-card w-full max-w-[560px] mx-auto rounded-t-3xl px-4 pt-2 pb-[calc(22px+env(safe-area-inset-bottom))] max-h-[88%] overflow-y-auto">
            <div className="w-10 h-[5px] rounded-full bg-line mx-auto mt-1 mb-3" />
            {sheet}
          </div>
        </div>
      )}
      {toast && (
        <div className={`fixed left-4 right-4 bottom-[86px] z-30 max-w-[528px] mx-auto rounded-[14px] px-3.5 py-3 text-sm flex gap-2.5 items-center sheet ${toast.kind === "ok" ? "bg-[#14161A] text-white" : "bg-bad text-white"}`}>
          <Icon n={toast.kind === "ok" ? "check" : "warn"} className={toast.kind === "ok" ? "text-[#3CC27F]" : ""} />
          {toast.text}
        </div>
      )}
    </UiCtx.Provider>
  );
}

/** Загрузка данных с автоматическим обновлением после любых изменений. */
export function useApi<T>(path: string | null) {
  const { version } = useUi();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    api<T>(path).then((d) => { if (alive) { setData(d); setError(null); } })
      .catch((e) => alive && setError(e instanceof ApiError ? e.message : "Ошибка загрузки"));
    return () => { alive = false; };
  }, [path, version, n]);
  return { data, error, reload: () => setN((x) => x + 1), setData };
}
