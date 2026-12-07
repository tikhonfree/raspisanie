/** Мастер первой настройки: классы → ученики → кто уже дежурил → пропуски. */
import { useState } from "react";
import { api, Me } from "../api";
import { DaysPicker, Icon, Stepper, useUi } from "../ui";
import Guide from "./Guide";

interface WClass { name: string; weekdays: number[]; seats: number; text: string; served: number[]; debts: Record<number, number> }

const STEPS = ["Классы", "Ученики", "Кто уже дежурил", "Пропуски"];
const emptyClass = (): WClass => ({ name: "", weekdays: [], seats: 2, text: "", served: [], debts: {} });
const names = (c: WClass) => c.text.split("\n").map((s) => s.trim()).filter(Boolean);

export default function Wizard({ me, onDone }: { me: Me; onDone: () => void }) {
  const ui = useUi();
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [classes, setClasses] = useState<WClass[]>([emptyClass()]);
  const [guide, setGuide] = useState(true);
  const upd = (i: number, patch: Partial<WClass>) => setClasses(classes.map((c, j) => (j === i ? { ...c, ...patch } : c)));

  const canNext = step === 0 ? classes.length > 0 && classes.every((c) => c.name.trim() && c.weekdays.length)
    : step === 1 ? classes.every((c) => names(c).length > 0) : true;

  const finish = async () => {
    setBusy(true);
    const r = await ui.run(() => api("/onboarding", "POST", {
      tracking_start: me.today,
      classes: classes.map((c) => ({
        name: c.name.trim(), weekdays: c.weekdays, seats: c.seats, students: names(c),
        served: c.served.filter((i) => i < names(c).length), debts: c.debts,
      })),
    }), "Готово! Расписание построено до конца учебного года");
    setBusy(false);
    if (r) onDone();
  };

  if (guide) return <Guide onClose={() => setGuide(false)} />;

  return (
    <div className="max-w-[560px] mx-auto px-3.5 pt-5 pb-10 screen" key={step}>
      <div className="flex gap-1.5 mb-4">{STEPS.map((_, i) => <i key={i} className={`flex-1 h-[5px] rounded-full ${i <= step ? "bg-accent" : "bg-line"}`} />)}</div>
      <div className="flex justify-between items-center">
        <span className="text-hint text-xs">Шаг {step + 1} из 4</span>
        <button className="text-accent text-[13px] font-semibold" onClick={() => setGuide(true)}>Как это работает?</button>
      </div>
      <h2 className="h2 !mt-0.5">{STEPS[step]}</h2>

      {step === 0 && (
        <>
          <p className="text-hint mb-3">Здравствуйте! Давайте настроим график. Напишите название класса и выберите, в какой день недели он дежурит. Всё можно поменять потом в настройках.</p>
          {classes.map((c, i) => (
            <div key={i} className="card">
              <div className="flex gap-2 items-center">
                <input className="input !py-2 font-semibold flex-1" value={c.name} placeholder="Название класса" onChange={(e) => upd(i, { name: e.target.value })} />
                {classes.length > 1 && <button className="icon-btn text-hint" aria-label="Убрать класс" onClick={() => setClasses(classes.filter((_, j) => j !== i))}><Icon n="trash" /></button>}
              </div>
              <DaysPicker value={c.weekdays} onChange={(v) => upd(i, { weekdays: v })} />
              <div className="flex justify-between items-center mt-3">
                <span className="text-sm">Дежурных за раз</span>
                <Stepper value={c.seats} min={1} max={6} onChange={(v) => upd(i, { seats: v })} />
              </div>
            </div>
          ))}
          <button className="btn-soft" onClick={() => setClasses([...classes, emptyClass()])}>
            <Icon n="plus" />Добавить класс</button>
        </>
      )}

      {step === 1 && (
        <>
          <p className="text-hint mb-3">Вставьте список учеников <b className="text-text">в том порядке, в котором они дежурят</b>. Одна строка — один ученик.</p>
          {classes.map((c, i) => (
            <div key={i} className="card">
              <div className="font-semibold mb-2">{c.name}</div>
              <textarea className="input" rows={7} value={c.text} placeholder={"Фамилия Имя\nФамилия Имя\n…"}
                onChange={(e) => upd(i, { text: e.target.value, served: [], debts: {} })} />
              <div className="text-hint text-xs mt-1.5">Учеников: {names(c).length}</div>
            </div>
          ))}
        </>
      )}

      {step === 2 && (
        <>
          <p className="text-hint mb-3">Учебный год уже идёт? Отметьте, кто <b className="text-text">уже отдежурил в текущем круге</b> — очередь продолжится с первого неотмеченного. Если начинаете с начала — ничего не отмечайте.</p>
          {classes.map((c, i) => (
            <div key={i}>
              <h3 className="h3">{c.name}</h3>
              <div className="card !py-1">
                {names(c).map((n, k) => {
                  const on = c.served.includes(k);
                  return (
                    <button key={k} className="row-item w-full text-left" onClick={() => upd(i, { served: on ? c.served.filter((x) => x !== k) : [...c.served, k] })}>
                      <span className={`w-6 h-6 rounded-lg border-2 grid place-items-center flex-none ${on ? "bg-accent border-accent text-white" : "border-line"}`}>{on && <Icon n="check" size={15} />}</span>
                      <span className="flex-1">{n}</span><span className="text-hint text-xs">{k + 1}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </>
      )}

      {step === 3 && (
        <>
          <p className="text-hint mb-3">Есть ученики, которые <b className="text-text">должны отработать</b> пропуски? Укажите, сколько дежурств. Если нет — просто нажмите «Построить расписание».</p>
          {classes.map((c, i) => (
            <div key={i}>
              <h3 className="h3">{c.name}</h3>
              <div className="card !py-1">
                {names(c).map((n, k) => (
                  <div key={k} className="row-item">
                    <span className="flex-1">{n}</span>
                    <Stepper value={c.debts[k] ?? 0} min={0} max={10} onChange={(v) => upd(i, { debts: { ...c.debts, [k]: v } })} />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </>
      )}

      <div className="flex gap-2 mt-4">
        {step > 0 && <button className="btn-ghost !w-2/5" onClick={() => setStep(step - 1)}>Назад</button>}
        {step < 3
          ? <button className="btn-primary" disabled={!canNext} onClick={() => setStep(step + 1)}>Дальше</button>
          : <button className="btn-primary" disabled={busy} onClick={finish}>Построить расписание</button>}
      </div>
    </div>
  );
}
