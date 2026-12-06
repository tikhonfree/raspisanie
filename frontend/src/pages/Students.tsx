import { useState } from "react";
import { useApp } from "../App";
import { api, StudentRow } from "../api";
import { Avatar, Empty, ErrorBox, fmtDay, iso, Icon, parseDate, Seg, Spinner, Stepper, useApi, useUi } from "../ui";

type Ui = ReturnType<typeof useUi>;

export default function Students() {
  const app = useApp();
  const ui = useUi();
  const [cls, setCls] = useState<number>(app.param ?? app.classes[0]?.id ?? 0);
  const { data, error, reload, setData } = useApi<StudentRow[]>(cls ? `/classes/${cls}/students` : null);
  const klass = app.classes.find((c) => c.id === cls);

  const move = (i: number, dir: number) => {
    if (!data) return;
    const j = i + dir;
    if (j < 0 || j >= data.length) return;
    const next = [...data];
    [next[i], next[j]] = [next[j], next[i]];
    setData(next);
    ui.run(() => api(`/classes/${cls}/order`, "PUT", { ids: next.map((s) => s.id) }));
  };

  if (!app.classes.length) return <Empty icon="users" title="Нет классов" text="Добавьте класс в настройках" />;
  return (
    <>
      <div className="mb-3">
        <Seg value={cls} options={app.classes.map((c) => [c.id, c.name] as [number, string])} onChange={setCls} />
      </div>
      <div className="flex gap-2 mb-3">
        <button className="btn-primary !h-11" onClick={() => addSheet(ui, cls, klass?.name ?? "", false)}><Icon n="plus" />Добавить</button>
        <button className="btn-soft !h-11" onClick={() => addSheet(ui, cls, klass?.name ?? "", true)}><Icon n="list" />Списком</button>
      </div>
      {error ? <ErrorBox error={error} retry={reload} /> : !data ? <Spinner /> : data.length === 0 ? (
        <Empty icon="users" title="В классе пока нет учеников" text="Нажмите «Списком» и вставьте фамилии — по одной в строке." />
      ) : (
        <div className="card !py-1">
          {data.map((s, i) => {
            const excl = s.exclusions[0];
            return (
              <div key={s.id} className="row-item cursor-pointer" onClick={() => studentSheet(ui, s, klass?.name ?? "", app.me.today)}>
                <div className="w-[26px] h-[26px] rounded-lg bg-muted text-hint grid place-items-center text-xs font-bold flex-none">{i + 1}</div>
                <div className="flex-1 min-w-0">
                  <div className={`font-medium truncate ${excl ? "text-hint" : ""}`}>{s.full_name}</div>
                  <div className="flex gap-1.5 mt-0.5 flex-wrap">
                    {s.debt > 0 && <span className="chip bg-make-soft text-make">Должен {s.debt}</span>}
                    {s.served_in_round && <span className="chip bg-ok-soft text-ok">В этом круге ✓</span>}
                    {excl && <span className="chip bg-muted text-hint">Исключён {excl.date_to ? `до ${fmtDay(excl.date_to)}` : "до отмены"}</span>}
                    {!excl && s.next_duty && <span className="chip bg-accent-soft text-accent">{fmtDay(s.next_duty)}</span>}
                  </div>
                </div>
                <div className="flex">
                  <button className="w-8 h-9 grid place-items-center text-hint" aria-label="Выше" onClick={(e) => { e.stopPropagation(); move(i, -1); }}><Icon n="up" /></button>
                  <button className="w-8 h-9 grid place-items-center text-hint" aria-label="Ниже" onClick={(e) => { e.stopPropagation(); move(i, 1); }}><Icon n="dn" /></button>
                </div>
              </div>
            );
          })}
        </div>
      )}
      <p className="text-hint text-xs text-center">Номер — место в очереди. Стрелками меняется порядок.</p>
    </>
  );
}

function addSheet(ui: Ui, cls: number, name: string, bulk: boolean) {
  let text = "";
  const submit = async () => {
    const names = text.split("\n").map((s) => s.trim()).filter(Boolean);
    if (!names.length) return;
    ui.sheet(null);
    const r = await ui.run(() => api<{ added: string[]; skipped: string[] }>(`/classes/${cls}/students`, "POST", { names }));
    if (r) ui.toast(`Добавлено: ${r.added.length}${r.skipped.length ? `, уже были в списке: ${r.skipped.length}` : ""}`);
  };
  ui.sheet(
    <>
      <div className="text-lg font-bold">{bulk ? "Добавить списком" : "Новый ученик"} · {name}</div>
      <p className="text-hint my-2">{bulk ? "По одному ученику в строке. Порядок строк — порядок в конце очереди." : "Ученик встанет в конец очереди."}</p>
      {bulk ? (
        <textarea className="input" rows={7} placeholder={"Иванов Иван\nПетров Пётр\nСидорова Анна"} onChange={(e) => (text = e.target.value)} />
      ) : (
        <input className="input" placeholder="Фамилия Имя" autoFocus onChange={(e) => (text = e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()} />
      )}
      <button className="btn-primary mt-3" onClick={submit}>Добавить</button>
    </>,
  );
}

function studentSheet(ui: Ui, s: StudentRow, className: string, today: string) {
  const excl = s.exclusions[0];
  ui.sheet(
    <>
      <div className="flex items-center gap-3 mb-3">
        <Avatar name={s.full_name} />
        <div><div className="text-lg font-bold">{s.full_name}</div><div className="text-hint text-xs">{className}</div></div>
      </div>
      <div className="grid grid-cols-4 gap-2 mb-2">
        {[[s.duties, "дежурств"], [s.absences, "пропусков"], [s.makeups, "отработок"], [s.debt, "должен"]].map(([v, l], i) => (
          <div key={i} className="bg-bg rounded-2xl p-2.5">
            <div className="text-xl font-bold" style={{ color: i === 1 ? "var(--bad)" : i === 3 ? "var(--make)" : undefined }}>{v}</div>
            <div className="text-hint text-[11px]">{l}</div>
          </div>
        ))}
      </div>
      {s.next_duty && <div className="text-sm text-hint mb-1">Следующее дежурство: <b className="text-text">{fmtDay(s.next_duty)}</b></div>}
      {s.substitutions > 0 && <div className="text-sm text-hint mb-1">Выходил на замену: {s.substitutions}</div>}
      <button className="action" onClick={() => renameSheet(ui, s)}><Icon n="edit" className="text-accent" />Изменить ФИО</button>
      {excl ? (
        <button className="action" onClick={() => { ui.sheet(null); ui.run(() => api(`/exclusions/${excl.id}`, "DELETE"), `${s.full_name.split(" ")[0]} снова в очереди`); }}>
          <Icon n="undo" className="text-accent" />Вернуть в очередь</button>
      ) : (
        <button className="action" onClick={() => ui.sheet(<ExcludeSheet ui={ui} s={s} today={today} />)}><Icon n="pause" className="text-accent" />Временно исключить</button>
      )}
      <button className="action" onClick={() => ui.sheet(<DebtSheet ui={ui} s={s} />)}><Icon n="swap" className="text-accent" />Изменить долг вручную</button>
      <button className="action text-bad" onClick={() => removeSheet(ui, s)}><Icon n="trash" />Убрать из класса</button>
    </>,
  );
}

function renameSheet(ui: Ui, s: StudentRow) {
  let v = s.full_name;
  ui.sheet(
    <>
      <div className="text-lg font-bold mb-3">ФИО ученика</div>
      <input className="input mb-3" defaultValue={s.full_name} onChange={(e) => (v = e.target.value)} />
      <button className="btn-primary" onClick={() => { if (!v.trim()) return; ui.sheet(null); ui.run(() => api(`/students/${s.id}`, "PUT", { full_name: v }), "ФИО изменено"); }}>Сохранить</button>
    </>,
  );
}

function ExcludeSheet({ ui, s, today }: { ui: Ui; s: StudentRow; today: string }) {
  const t = parseDate(today);
  const [len, setLen] = useState<number | null>(14);
  const [reason, setReason] = useState("");
  const save = () => {
    const to = len ? iso(new Date(t.getFullYear(), t.getMonth(), t.getDate() + len)) : null;
    ui.sheet(null);
    ui.run(() => api(`/students/${s.id}/exclusions`, "POST", { date_from: today, date_to: to, reason }), "Ученик исключён, расписание пересчитано");
  };
  return (
    <>
      <div className="text-lg font-bold">Временно исключить</div>
      <p className="text-hint my-2">Ученик пропускается без долга и потом вернётся на своё место в очереди.</p>
      <Seg value={len} options={[[7, "Неделя"], [14, "2 недели"], [30, "Месяц"], [null, "До отмены"]]} onChange={setLen} />
      <input className="input my-3" placeholder="Причина, например: болеет" value={reason} onChange={(e) => setReason(e.target.value)} />
      <button className="btn-primary" onClick={save}>Исключить</button>
    </>
  );
}

function DebtSheet({ ui, s }: { ui: Ui; s: StudentRow }) {
  const [v, setV] = useState(s.debt);
  const [reason, setReason] = useState("");
  return (
    <>
      <div className="text-lg font-bold">Долг: {s.full_name}</div>
      <p className="text-hint my-2">Сколько дополнительных дежурств ученик должен отработать.</p>
      <div className="flex justify-between items-center bg-bg rounded-2xl p-3 mb-3">
        <span className="font-semibold">Отработок</span><Stepper value={v} min={0} max={20} onChange={setV} />
      </div>
      <input className="input mb-3" placeholder="Причина (сохранится в истории)" value={reason} onChange={(e) => setReason(e.target.value)} />
      <button className="btn-primary" onClick={() => { ui.sheet(null); ui.run(() => api(`/students/${s.id}/debt`, "PUT", { debt: v, reason }), "Долг изменён"); }}>Готово</button>
    </>
  );
}

function removeSheet(ui: Ui, s: StudentRow) {
  ui.sheet(
    <>
      <div className="text-lg font-bold">Убрать {s.full_name} из класса?</div>
      <p className="text-hint my-2">История дежурств сохранится, ученик пропадёт из очереди.</p>
      <button className="btn-danger" onClick={() => { ui.sheet(null); ui.run(() => api(`/students/${s.id}`, "DELETE"), "Ученик убран, история сохранена"); }}>Убрать</button>
    </>,
  );
}
