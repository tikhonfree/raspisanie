import { useEffect, useState } from "react";
import { useApp } from "../App";
import { api, Dashboard, DutyDate, Slot } from "../api";
import { haptic } from "../telegram";
import { Avatar, Empty, ErrorBox, fmtFull, Icon, KindChip, Spinner, useApi, useUi } from "../ui";
import { cancelSheet, pickStudent } from "./Schedule";

export default function Mark() {
  const app = useApp();
  const { data, error, reload } = useApi<Dashboard>("/dashboard");
  const [selected, setSelected] = useState<number | null>(app.param);
  const [current, setCurrent] = useState<DutyDate | null>(null);

  // отметку можно открыть и для уже проведённого (исправление) — тогда берём дату из расписания
  const fromList = data?.to_mark.find((d) => d.id === selected) ?? null;
  useEffect(() => {
    if (!data) return;
    if (fromList) setCurrent(fromList);
    else if (selected) api<{ dates: DutyDate[] }>("/schedule").then((r) => setCurrent(r.dates.find((d) => d.id === selected) ?? null));
    else setCurrent(data.to_mark[0] ?? null);
  }, [data, selected]); // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <ErrorBox error={error} retry={reload} />;
  if (!data) return <Spinner />;
  if (!current || current.status !== "planned")
    return (
      <Empty icon="check" title="Всё отмечено" text={data.upcoming[0]
        ? `Следующее дежурство — ${fmtFull(data.upcoming[0].date).toLowerCase()} (${app.className(data.upcoming[0].class_id)}). Бот напомнит отметить его.`
        : "Неотмеченных дежурств нет."}>
        <button className="btn-soft" onClick={() => app.go("schedule")}>Открыть расписание</button>
      </Empty>
    );

  return (
    <>
      {data.to_mark.length > 1 && (
        <div className="flex gap-2 overflow-x-auto mb-3 pb-1">
          {data.to_mark.map((d) => (
            <button key={d.id} onClick={() => setSelected(d.id)}
              className={`chip py-1.5 px-3 ${d.id === current.id ? "bg-accent text-on-accent" : "bg-muted text-hint"}`}>
              {app.className(d.class_id)} · {fmtFull(d.date).split(", ")[1]}
            </button>
          ))}
        </div>
      )}
      <MarkDate key={current.id} d={current} onChange={(d) => { if (d.status !== "planned") setSelected(null); setCurrent(d); }} />
    </>
  );
}

function MarkDate({ d, onChange }: { d: DutyDate; onChange: (d: DutyDate) => void }) {
  const app = useApp();
  const ui = useUi();
  const [busy, setBusy] = useState(false);
  const cls = app.classes.find((c) => c.id === d.class_id);
  const call = async (path: string, method = "POST", body?: unknown) => {
    setBusy(true);
    const r = await ui.run(() => api<DutyDate>(path, method, body));
    setBusy(false);
    if (r) onChange(r);
    return r;
  };
  const allPending = d.slots.every((s) => s.attendance === "pending");
  const finish = async () => {
    const r = await call(`/dates/${d.id}/complete`, "POST", { all_present: allPending });
    if (r) { haptic.ok(); ui.toast("Отметка сохранена, расписание обновлено"); }
  };

  return (
    <>
      <div className="rounded-card bg-accent-soft p-3.5 mb-2.5">
        <div className="font-semibold">{cls?.name} · {fmtFull(d.date)}</div>
        <div className="text-xs text-hint">
          Отметьте, кто пришёл.{cls?.auto_substitute ? " Если кого-то нет, замена подберётся автоматически." : ""}
        </div>
      </div>
      <div className="flex flex-col gap-2.5">
        {d.slots.map((s) => <SlotCard key={s.id} s={s} d={d} busy={busy} call={call} perAbsence={cls?.duties_per_absence ?? 2} />)}
      </div>
      <div className="grid gap-2 mt-3.5">
        <button className="btn-primary" disabled={busy} onClick={finish}>{allPending ? "Все пришли" : "Сохранить отметку"}</button>
        <button className="btn-ghost" disabled={busy} onClick={() => cancelSheet(ui, d)}>Дежурство не состоялось</button>
      </div>
      {!allPending && <p className="text-hint text-xs text-center mt-2">Неотмеченные ученики будут считаться пришедшими.</p>}
    </>
  );
}

function SlotCard({ s, d, busy, call, perAbsence }: {
  s: Slot; d: DutyDate; busy: boolean; perAbsence: number;
  call: (path: string, method?: string, body?: unknown) => Promise<DutyDate | undefined>;
}) {
  const app = useApp();
  const ui = useUi();
  const surname = s.planned_name.split(" ")[0];
  return (
    <div className="card !mb-0">
      <div className="flex items-center gap-3">
        <Avatar name={s.planned_name} />
        <div className="flex-1 min-w-0">
          <div className="font-semibold">{s.planned_name}</div>
          <div className="mt-0.5"><KindChip kind={s.planned_kind} pinned={s.pinned} /></div>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2 mt-2.5">
        <button disabled={busy} onClick={() => { haptic.tap(); call(`/slots/${s.id}/present`); }}
          className={`h-11 rounded-xl font-semibold flex items-center justify-center gap-1.5 ${s.attendance === "present" ? "bg-ok text-white" : "bg-muted text-hint"}`}>
          <Icon n="check" />Пришёл</button>
        <button disabled={busy} onClick={() => { haptic.tap(); if (s.attendance !== "absent") call(`/slots/${s.id}/absent`); }}
          className={`h-11 rounded-xl font-semibold flex items-center justify-center gap-1.5 ${s.attendance === "absent" ? "bg-bad text-white" : "bg-muted text-hint"}`}>
          <Icon n="x" />Не пришёл</button>
      </div>
      {s.attendance === "absent" && (
        <div className={`mt-2.5 px-3 py-2.5 rounded-xl ${s.actual ? "bg-ok-soft" : "bg-bad-soft"}`}>
          {s.actual ? (
            <>
              <div className="text-xs text-hint">Вместо него дежурит:</div>
              <div className="flex items-center mt-1.5"><div className="font-semibold flex-1">{s.actual_name}</div><KindChip kind="sub" /></div>
            </>
          ) : <div className="text-sm">Замены нет{d.unavailable.length ? " — свободных учеников не осталось" : ""}.</div>}
          <div className="flex gap-3.5 mt-1.5 flex-wrap">
            {s.actual && <button className="text-accent text-[13px] font-semibold" disabled={busy} onClick={() => call(`/slots/${s.id}/unavailable`)}>Его тоже нет</button>}
            <button className="text-accent text-[13px] font-semibold" disabled={busy}
              onClick={() => pickStudent(ui, app, d, (sid) => { ui.sheet(null); call(`/slots/${s.id}/substitute`, "PUT", { student_id: sid }); },
                `Кто дежурил вместо ${surname}?`)}>Выбрать другого</button>
            {s.actual && <button className="text-hint text-[13px] font-semibold" disabled={busy} onClick={() => call(`/slots/${s.id}/substitute`, "PUT", { student_id: null })}>Без замены</button>}
          </div>
          {perAbsence > 1 && <div className="text-xs text-hint mt-1.5">{surname} получит +{perAbsence - 1} {perAbsence - 1 === 1 ? "отработку" : "отработки"} — система сама поставит {perAbsence - 1 === 1 ? "её" : "их"} в расписание.</div>}
          {perAbsence === 1 && <div className="text-xs text-hint mt-1.5">{surname} отдежурит пропущенное в ближайшую дату.</div>}
        </div>
      )}
    </div>
  );
}
