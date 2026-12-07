import { useApp } from "../App";
import { Dashboard, DutyDate } from "../api";
import { ErrorBox, fmtFull, Icon, KindChip, Spinner, useApi, whenText } from "../ui";
import { DateBadge, openDuty } from "./Schedule";
import { useUi } from "../ui";

function greeting() {
  const h = new Date().getHours();
  if (h < 5) return "Доброй ночи";
  if (h < 12) return "Доброе утро";
  if (h < 18) return "Добрый день";
  return "Добрый вечер";
}

export default function Home() {
  const app = useApp();
  const ui = useUi();
  const { data, error, reload } = useApi<Dashboard>("/dashboard");
  if (error) return <ErrorBox error={error} retry={reload} />;
  if (!data) return <Spinner />;
  const [hero, ...rest] = data.upcoming;
  const firstName = app.me.name.split(" ")[0];

  return (
    <>
      <h2 className="h2">{greeting()}{firstName ? `, ${firstName}` : ""}! 👋</h2>

      {data.to_mark.map((d) => (
        <div key={d.id} className="flex gap-3 items-center bg-warn-soft rounded-2xl px-3.5 py-3 mb-2.5">
          <Icon n="warn" className="text-warn" />
          <div className="flex-1 min-w-0">
            <div className="font-semibold">Отметьте дежурство</div>
            <div className="text-xs">{app.className(d.class_id)} · {fmtFull(d.date).toLowerCase()}</div>
          </div>
          <button className="chip bg-card text-warn px-3 py-1.5" onClick={() => app.go("mark", d.id)}>Отметить</button>
        </div>
      ))}
      {data.warnings.map((w) => (
        <div key={w} className="flex gap-3 items-center bg-bad-soft rounded-2xl px-3.5 py-3 mb-2.5 text-sm">
          <Icon n="warn" className="text-bad" />{w}
        </div>
      ))}

      {hero ? (
        <button className="hero rounded-[22px] p-4 mb-2.5 w-full text-left" onClick={() => openDuty(ui, app, hero)}>
          <div className="text-[13px] opacity-85">Ближайшее · {whenText(data.today, hero.date)}</div>
          <div className="text-[22px] font-bold mt-0.5 mb-3">{fmtFull(hero.date)} · {app.className(hero.class_id)}</div>
          {hero.slots.map((s) => (
            <div key={s.id} className="flex items-center justify-between bg-white/15 rounded-xl px-3 py-2.5 mt-1.5">
              <span className="font-semibold">{s.planned_name}</span>
              {(s.pinned || s.planned_kind === "makeup" || s.planned_kind === "extra") && (
                <span className="text-xs bg-white/20 px-2 py-0.5 rounded-full">
                  {s.pinned ? "Вручную" : s.planned_kind === "makeup" ? "Отработка" : "Внеочередное"}
                </span>
              )}
            </div>
          ))}
        </button>
      ) : (
        <div className="card text-center text-hint py-6">Ближайших дежурств нет — каникулы или конец учебного года.</div>
      )}

      {rest.slice(0, 2).map((d) => <UpcomingCard key={d.id} d={d} />)}

      <h3 className="h3">Статистика за год</h3>
      <div className="grid grid-cols-3 gap-2 mb-2.5">
        <Stat v={data.stats.duties ?? 0} label="дежурств" />
        <Stat v={data.stats.absences ?? 0} label="пропусков" color="var(--bad)" />
        <Stat v={data.stats.debt ?? 0} label="должны отработать" color="var(--make)" />
      </div>

      <h3 className="h3">Очередь по классам</h3>
      {data.classes.map((c, i) => {
        const pct = c.available ? Math.round((c.served_in_round / c.available) * 100) : 0;
        const color = i % 2 ? "var(--make)" : "var(--accent)";
        return (
          <button key={c.id} className="card w-full text-left" onClick={() => app.go("students", c.id)}>
            <div className="flex justify-between items-center">
              <div>
                <div className="font-semibold">{c.name}</div>
                <div className="text-hint text-xs">Круг: отдежурили {c.served_in_round} из {c.available}</div>
              </div>
              <span className="chip bg-accent-soft text-accent">{c.students} уч.</span>
            </div>
            <div className="h-2 rounded-full bg-muted overflow-hidden mt-2">
              <i className="block h-full rounded-full" style={{ width: `${pct}%`, background: color }} />
            </div>
          </button>
        );
      })}
    </>
  );
}

function Stat({ v, label, color }: { v: number; label: string; color?: string }) {
  return (
    <div className="bg-card rounded-2xl p-3" style={{ boxShadow: "var(--shadow)" }}>
      <div className="text-[22px] font-bold" style={{ color }}>{v}</div>
      <div className="text-hint text-xs leading-tight">{label}</div>
    </div>
  );
}

function UpcomingCard({ d }: { d: DutyDate }) {
  const app = useApp();
  const ui = useUi();
  return (
    <button className="card w-full text-left" onClick={() => openDuty(ui, app, d)}>
      <div className="flex gap-3 items-start">
        <DateBadge d={d} />
        <div className="flex-1 min-w-0">
          <div className="flex justify-between items-center">
            <span className="font-semibold">{app.className(d.class_id)}</span>
            <Icon n="chev" className="text-hint" size={18} />
          </div>
          <div className="flex flex-col gap-1 mt-1.5">
            {d.slots.map((s) => (
              <div key={s.id} className="flex justify-between items-center gap-2">
                <span className="truncate">{s.planned_name}</span>
                <KindChip kind={s.planned_kind} pinned={s.pinned} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </button>
  );
}
