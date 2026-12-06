import { useState } from "react";
import { useApp } from "../App";
import { api, DutyDate, Holiday, StudentRow } from "../api";
import {
  Avatar, ErrorBox, fmtDay, fmtFull, Icon, iso, KindChip, MONTHS_NOM, parseDate, Seg, Spinner, useApi, useUi,
  WD_SHORT, wdIndex,
} from "../ui";

type App = ReturnType<typeof useApp>;
type Ui = ReturnType<typeof useUi>;

export const classColor = (app: App, classId: number) =>
  app.classes.findIndex((c) => c.id === classId) % 2 ? "make" : "accent";

export function DateBadge({ d }: { d: DutyDate }) {
  const app = useApp();
  const c = classColor(app, d.class_id);
  const dt = parseDate(d.date);
  return (
    <div className={`w-[52px] flex-none text-center rounded-[14px] py-1.5 ${c === "make" ? "bg-make-soft text-make" : "bg-accent-soft text-accent"}`}>
      <div className="text-xl font-bold leading-tight">{dt.getDate()}</div>
      <div className="text-[11px] font-semibold uppercase">{WD_SHORT[wdIndex(dt)]}</div>
    </div>
  );
}

function StatusChip({ d }: { d: DutyDate }) {
  if (d.status === "cancelled") return <span className="chip bg-muted text-hint">Отменено</span>;
  if (d.status === "done") return <span className="chip bg-ok-soft text-ok">Проведено</span>;
  if (d.needs_mark) return <span className="chip bg-warn-soft text-warn">Не отмечено</span>;
  if (d.locked || d.is_today) return <span className="chip bg-accent-soft text-accent">Подтверждено</span>;
  return <span className="chip bg-muted text-hint">Прогноз</span>;
}

function SlotLine({ s, d }: { s: DutyDate["slots"][number]; d: DutyDate }) {
  if (d.status === "done" || s.attendance !== "pending") {
    if (s.attendance === "absent")
      return (
        <div className="flex justify-between items-center gap-2">
          <span className="truncate"><span className="line-through text-hint">{s.planned_name}</span> → {s.actual_name || "никто"}</span>
          <span className="chip bg-warn-soft text-warn">Замена</span>
        </div>
      );
    return (
      <div className="flex justify-between items-center gap-2">
        <span className="truncate">{s.planned_name}</span>
        <KindChip kind={s.actual_kind ?? s.planned_kind} pinned={s.pinned} />
      </div>
    );
  }
  return (
    <div className="flex justify-between items-center gap-2">
      <span className={`truncate ${d.status === "cancelled" ? "text-hint" : ""}`}>{s.planned_name}</span>
      <KindChip kind={s.planned_kind} pinned={s.pinned} />
    </div>
  );
}

export function DutyCard({ d }: { d: DutyDate }) {
  const app = useApp();
  const ui = useUi();
  return (
    <button className={`card w-full text-left ${d.forecast ? "forecast" : ""}`} onClick={() => openDuty(ui, app, d)}>
      <div className="flex gap-3 items-start">
        <DateBadge d={d} />
        <div className="flex-1 min-w-0">
          <div className="flex justify-between items-center gap-2">
            <span className="font-semibold">{app.className(d.class_id)} · {fmtDay(d.date)}</span>
            <StatusChip d={d} />
          </div>
          <div className="flex flex-col gap-1 mt-1.5">
            {d.slots.map((s) => <SlotLine key={s.id} s={s} d={d} />)}
            {d.status === "cancelled" && d.cancel_reason && <div className="text-hint text-xs">{d.cancel_reason}</div>}
          </div>
        </div>
      </div>
    </button>
  );
}

// ------------------------------------------------------------------ шторка дежурства
export function openDuty(ui: Ui, app: App, d: DutyDate) {
  ui.sheet(<DutySheet ui={ui} app={app} d={d} />);
}

function DutySheet({ ui, app, d }: { ui: Ui; app: App; d: DutyDate }) {
  const today = app.me.today;
  const future = d.status === "planned" && d.date >= today && d.slots.every((s) => s.attendance === "pending");
  const seats = d.seats ?? app.classes.find((c) => c.id === d.class_id)?.seats ?? 2;
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    ui.sheet(null);
    await ui.run(fn, ok);
  };
  return (
    <>
      <div className="text-lg font-bold">{app.className(d.class_id)} · {fmtFull(d.date).toLowerCase()}</div>
      <div className="text-hint mb-3"><StatusChip d={d} /></div>
      <div className="rounded-2xl bg-bg p-3 mb-2">
        {d.slots.length === 0 && <div className="text-hint text-sm">Никто не назначен</div>}
        {d.slots.map((s) => (
          <div key={s.id} className="flex items-center gap-3 py-1.5">
            <Avatar name={s.attendance === "absent" ? s.actual_name || "?" : s.planned_name} />
            <div className="flex-1 min-w-0">
              {s.attendance === "absent" ? (
                <><div className="font-semibold">{s.actual_name || "Без замены"}</div>
                  <div className="text-xs text-hint">вместо {s.planned_name} (не пришёл)</div></>
              ) : <div className="font-semibold">{s.planned_name}</div>}
            </div>
            {future ? (
              s.pinned ? (
                <button className="chip bg-muted text-hint py-1.5" onClick={() => act(() => api(`/slots/${s.id}/pin`, "DELETE"), "Ручное назначение снято")}>Снять</button>
              ) : (
                <button className="chip bg-accent-soft text-accent py-1.5" onClick={() => pickStudent(ui, app, d, (sid) =>
                  act(() => api(`/slots/${s.id}/pin`, "PUT", { student_id: sid }), "Назначено, расписание пересчитано"))}>Заменить</button>
              )
            ) : <KindChip kind={s.attendance === "absent" ? "sub" : s.actual_kind ?? s.planned_kind} pinned={s.pinned} />}
          </div>
        ))}
      </div>
      {future && (
        <>
          <div className="text-sm font-semibold mt-3 mb-2">Дежурных в этот день</div>
          <Seg value={seats} options={[[1, "1"], [2, "2"], [3, "3"], [4, "4"]]}
            onChange={(v) => act(() => api(`/dates/${d.id}/seats`, "PUT", { seats: v }), `Дежурных: ${v}`)} />
          <p className="text-hint text-xs mt-2 mb-1">Кнопка «Заменить» закрепляет ученика. Тот, кого заменили, встанет на ближайшую свободную дату.</p>
        </>
      )}
      <div className="mt-2">
        {d.needs_mark && (
          <button className="action" onClick={() => { ui.sheet(null); app.go("mark", d.id); }}>
            <Icon n="mark" className="text-accent" />Отметить посещаемость</button>
        )}
        {d.status === "done" && (
          <button className="action" onClick={() => act(async () => { await api(`/dates/${d.id}/reopen`, "POST"); app.go("mark", d.id); }, "Можно исправить отметку")}>
            <Icon n="edit" className="text-accent" />Исправить отметку</button>
        )}
        {d.status === "cancelled" && (
          <button className="action" onClick={() => act(() => api(`/dates/${d.id}/restore`, "POST"), "Дежурство возвращено")}>
            <Icon n="undo" className="text-accent" />Вернуть дежурство</button>
        )}
        {d.status === "planned" && (
          <button className="action text-bad" onClick={() => cancelSheet(ui, d)}>
            <Icon n="ban" />Отменить дежурство в этот день</button>
        )}
      </div>
    </>
  );
}

export function cancelSheet(ui: Ui, d: DutyDate) {
  let reason = "";
  ui.sheet(
    <>
      <div className="text-lg font-bold mb-1">Дежурство не состоится?</div>
      <p className="text-hint mb-3">Например, экскурсия или отмена уроков. Никому не начислится пропуск, очередь не сдвинется.</p>
      <input className="input mb-3" placeholder="Причина (необязательно)" onChange={(e) => (reason = e.target.value)} />
      <button className="btn-primary" onClick={() => { ui.sheet(null); ui.run(() => api(`/dates/${d.id}/cancel`, "POST", { reason }), "Дежурство отменено"); }}>Подтвердить</button>
    </>,
  );
}

export function pickStudent(ui: Ui, app: App, d: DutyDate, onPick: (id: number) => void, title = "Кого поставить?") {
  ui.sheet(<StudentPicker classId={d.class_id} exclude={new Set(d.slots.flatMap((s) => [s.planned, s.actual]).filter(Boolean) as number[])}
    title={title} onPick={onPick} app={app} />);
}

function StudentPicker({ classId, exclude, title, onPick }: { classId: number; exclude: Set<number>; title: string; onPick: (id: number) => void; app: App }) {
  const { data } = useApi<StudentRow[]>(`/classes/${classId}/students`);
  return (
    <>
      <div className="text-lg font-bold mb-2">{title}</div>
      {!data ? <Spinner /> : data.filter((s) => !exclude.has(s.id)).map((s) => (
        <button key={s.id} className="action" onClick={() => onPick(s.id)}>
          <Avatar name={s.full_name} />
          <span className="flex-1">{s.full_name}</span>
          {s.debt > 0 && <span className="chip bg-make-soft text-make">Должен {s.debt}</span>}
          {s.served_in_round && <span className="chip bg-muted text-hint">Уже дежурил</span>}
        </button>
      ))}
    </>
  );
}

// ------------------------------------------------------------------ экран
export default function Schedule() {
  const app = useApp();
  const ui = useUi();
  const t = parseDate(app.me.today);
  const [month, setMonth] = useState(new Date(t.getFullYear(), t.getMonth(), 1));
  const [cls, setCls] = useState<number | null>(null);
  const from = iso(month);
  const to = iso(new Date(month.getFullYear(), month.getMonth() + 1, 0));
  const { data, error, reload } = useApi<{ dates: DutyDate[] }>(`/schedule?date_from=${from}&date_to=${to}${cls ? `&class_id=${cls}` : ""}`);
  const hol = useApi<Holiday[]>("/holidays");

  const dates = data?.dates ?? [];
  const byDay = new Map<string, DutyDate[]>();
  dates.forEach((d) => byDay.set(d.date, [...(byDay.get(d.date) ?? []), d]));
  const isHoliday = (s: string) => (hol.data ?? []).some((h) => (!h.class_id || !cls || h.class_id === cls) && h.date_from <= s && s <= h.date_to);
  const monthHolidays = (hol.data ?? []).filter((h) => h.date_to >= from && h.date_from <= to);

  const first = wdIndex(month);
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const cells: (Date | null)[] = [...Array(first).fill(null), ...Array.from({ length: days }, (_, i) => new Date(month.getFullYear(), month.getMonth(), i + 1))];

  return (
    <>
      <div className="flex gap-2 mb-3">
        <div className="flex-1">
          <Seg value={cls} options={[[null, "Все"], ...app.classes.map((c) => [c.id, c.name] as [number, string])]} onChange={setCls} />
        </div>
        <button className="icon-btn bg-accent-soft" onClick={() => exportSheet(ui, app, cls)} aria-label="Экспорт"><Icon n="down" /></button>
      </div>

      <div className="card">
        <div className="flex justify-between items-center mb-2.5">
          <button className="icon-btn" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))} aria-label="Предыдущий месяц"><Icon n="left" /></button>
          <span className="font-semibold">{MONTHS_NOM[month.getMonth()]} {month.getFullYear()}</span>
          <button className="icon-btn" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))} aria-label="Следующий месяц"><Icon n="chev" /></button>
        </div>
        <div className="grid grid-cols-7 gap-1 text-center text-[13px]">
          {["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map((w) => <div key={w} className="text-hint text-[11px] pb-1.5">{w}</div>)}
          {cells.map((c, i) => {
            if (!c) return <div key={i} />;
            const s = iso(c);
            const ds = byDay.get(s) ?? [];
            const col = ds[0] ? classColor(app, ds[0].class_id) : null;
            const style = col === "make" ? "bg-make-soft text-make font-bold" : col ? "bg-accent-soft text-accent font-bold" : wdIndex(c) >= 5 ? "text-hint opacity-50" : "";
            return (
              <button key={i} disabled={!ds.length} onClick={() => ds[0] && openDuty(ui, app, ds[0])}
                className={`h-[38px] rounded-[11px] flex flex-col items-center justify-center !opacity-100 ${style} ${!ds.length && isHoliday(s) ? "hol" : ""} ${s === app.me.today ? "outline outline-2 outline-accent" : ""} ${ds[0]?.status === "cancelled" ? "line-through" : ""}`}>
                {c.getDate()}
                {ds.length > 0 && <small className="text-[9px] leading-none">{ds.map((d) => app.className(d.class_id)).join(" ")}</small>}
              </button>
            );
          })}
        </div>
      </div>

      <h3 className="h3">Дежурства за месяц</h3>
      {error ? <ErrorBox error={error} retry={reload} /> : !data ? <Spinner /> : (
        <>
          {monthHolidays.map((h) => (
            <div key={h.id} className="flex items-center gap-2.5 px-3.5 py-3 rounded-2xl bg-muted text-hint mb-2.5 text-sm">
              <Icon n="sun" />{h.title || "Без дежурств"} · {fmtDay(h.date_from)} — {fmtDay(h.date_to)}
            </div>
          ))}
          {dates.length === 0 && <div className="card text-center text-hint">В этом месяце дежурств нет</div>}
          {dates.map((d) => <DutyCard key={d.id} d={d} />)}
          <p className="text-hint text-xs text-center mt-1.5">Пунктирная рамка — прогноз: он может измениться после пропусков.<br />Нажмите на дежурство, чтобы изменить его.</p>
        </>
      )}
    </>
  );
}

// ------------------------------------------------------------------ экспорт
function exportSheet(ui: Ui, app: App, cls: number | null) {
  ui.sheet(<ExportSheet ui={ui} app={app} initialClass={cls} />);
}

function ExportSheet({ ui, app, initialClass }: { ui: Ui; app: App; initialClass: number | null }) {
  const [period, setPeriod] = useState<"month" | "quarter" | "year">("month");
  const [cls, setCls] = useState<number | null>(initialClass);
  const t = parseDate(app.me.today);
  const range = () => {
    if (period === "year") return { date_from: app.me.settings.tracking_start, date_to: app.me.settings.year_end };
    const start = new Date(t.getFullYear(), t.getMonth(), 1);
    const end = new Date(t.getFullYear(), t.getMonth() + (period === "month" ? 1 : 3), 0);
    return { date_from: iso(start), date_to: iso(end) };
  };
  const go = (format: "pdf" | "xlsx") => {
    ui.sheet(null);
    ui.run(() => api("/export", "POST", { format, class_id: cls, ...range() }), "Файл отправлен вам в чат с ботом");
  };
  return (
    <>
      <div className="text-lg font-bold mb-3">Экспорт и печать</div>
      <Seg value={period} options={[["month", "Месяц"], ["quarter", "3 месяца"], ["year", "Весь год"]]} onChange={setPeriod} />
      <div className="mt-2"><Seg value={cls} options={[[null, "Все классы"], ...app.classes.map((c) => [c.id, c.name] as [number, string])]} onChange={setCls} /></div>
      <div className="mt-2">
        <button className="action" onClick={() => go("pdf")}><Icon n="down" className="text-accent" />PDF — для печати</button>
        <button className="action" onClick={() => go("xlsx")}><Icon n="list" className="text-accent" />Таблица Excel (с статистикой)</button>
      </div>
      <p className="text-hint text-xs mt-2">Бот пришлёт файл в чат. Оттуда его можно распечатать или переслать.</p>
    </>
  );
}
