/** Обучение в картинках: как настроить приложение и как им пользоваться. */
import { ReactNode, useRef, useState } from "react";
import { haptic } from "../telegram";
import { Icon } from "../ui";

const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];

/** Серая полоска вместо текста — картинка-схема без «чужих» данных. */
const Bar = ({ w, strong }: { w: string; strong?: boolean }) => (
  <i className={`block h-2.5 rounded-full ${strong ? "bg-hint opacity-60" : "bg-line"}`} style={{ width: w }} />
);
const Frame = ({ children }: { children: ReactNode }) => (
  <div className="w-full max-w-[300px] mx-auto rounded-[22px] bg-bg p-3 border border-line" style={{ boxShadow: "var(--shadow)" }}>
    {children}
  </div>
);
const Pointer = ({ children }: { children: ReactNode }) => (
  <div className="flex items-center gap-1.5 text-accent text-[13px] font-semibold mt-2.5 justify-center">
    <Icon n="up" size={16} />{children}
  </div>
);
const Check = ({ on }: { on: boolean }) => (
  <span className={`w-5 h-5 rounded-md border-2 grid place-items-center flex-none ${on ? "bg-accent border-accent text-white" : "border-line"}`}>
    {on && <Icon n="check" size={13} />}
  </span>
);

interface Slide { title: string; text: ReactNode; pic: ReactNode }

const SLIDES: Slide[] = [
  {
    title: "График дежурств",
    text: "Приложение само составит очередь до конца учебного года, учтёт пропуски и отработки и напомнит в Telegram. Настройка займёт пару минут — покажем по шагам.",
    pic: (
      <Frame>
        <div className="hero rounded-2xl p-3">
          <div className="text-[11px] opacity-85">Ближайшее дежурство</div>
          <div className="font-bold mb-2">Четверг · ваш класс</div>
          <div className="bg-white/20 rounded-lg h-7 mb-1.5" />
          <div className="bg-white/20 rounded-lg h-7" />
        </div>
        <div className="grid grid-cols-7 gap-1 mt-3">
          {Array.from({ length: 21 }, (_, i) => (
            <span key={i} className={`h-6 rounded-md ${i % 7 === 3 ? "bg-accent-soft" : "bg-muted"}`} />
          ))}
        </div>
      </Frame>
    ),
  },
  {
    title: "Шаг 1. Классы и дни",
    text: <>Напишите название класса и выберите <b>день недели</b>, когда он дежурит. Ниже — сколько учеников дежурит за раз. Классов может быть сколько угодно: «+ Добавить класс».</>,
    pic: (
      <Frame>
        <div className="card !mb-0 !p-3">
          <div className="input !py-2 font-semibold text-hint">Название класса</div>
          <div className="grid grid-cols-6 gap-1 mt-2.5">
            {DAYS.map((d, i) => (
              <span key={d} className={`text-[11px] font-semibold rounded-lg py-1.5 text-center ${i === 3 ? "bg-accent text-on-accent" : "bg-muted text-hint"}`}>{d}</span>
            ))}
          </div>
          <div className="flex justify-between items-center mt-2.5 text-[13px]">
            Дежурных за раз
            <span className="bg-muted rounded-lg px-2.5 py-1 font-semibold"><span className="text-accent">−</span>&nbsp;&nbsp;2&nbsp;&nbsp;<span className="text-accent">+</span></span>
          </div>
        </div>
        <Pointer>нажмите на нужный день</Pointer>
      </Frame>
    ),
  },
  {
    title: "Шаг 2. Ученики по очереди",
    text: <>Вставьте список класса <b>в том порядке, в котором дежурят</b>: одна строка — один ученик. Можно скопировать из журнала или заметок.</>,
    pic: (
      <Frame>
        <div className="card !mb-0 !p-3">
          {[64, 52, 70, 46, 58].map((w, i) => (
            <div key={i} className="flex items-center gap-2.5 py-1.5">
              <span className="text-[11px] text-hint w-3 text-right">{i + 1}</span>
              <Bar w={`${w}%`} strong />
            </div>
          ))}
        </div>
        <Pointer>первый в списке дежурит первым</Pointer>
      </Frame>
    ),
  },
  {
    title: "Шаг 3. Кто уже дежурил",
    text: <>Если год уже идёт, отметьте галочкой тех, кто <b>уже отдежурил</b> в этом круге. Очередь продолжится с первого без галочки. Начинаете с нуля — ничего не отмечайте.</>,
    pic: (
      <Frame>
        <div className="card !mb-0 !py-1.5 !px-3">
          {[true, true, false, false].map((on, i) => (
            <div key={i} className={`flex items-center gap-2.5 py-2 ${i < 3 ? "border-b border-line" : ""}`}>
              <Check on={on} /><Bar w={`${[60, 48, 66, 52][i]}%`} strong={!on} />
              {i === 2 && <span className="chip bg-accent-soft text-accent ml-auto !text-[10px]">следующий</span>}
            </div>
          ))}
        </div>
      </Frame>
    ),
  },
  {
    title: "Шаг 4. Долги",
    text: <>Кто-то уже должен отработать пропуски? Поставьте число дежурств рядом с фамилией. Если долгов нет — просто нажмите «Построить расписание».</>,
    pic: (
      <Frame>
        <div className="card !mb-0 !py-1.5 !px-3">
          {[0, 2, 0].map((n, i) => (
            <div key={i} className={`flex items-center gap-2.5 py-2 ${i < 2 ? "border-b border-line" : ""}`}>
              <Bar w="50%" strong />
              <span className={`ml-auto rounded-lg px-2.5 py-1 text-[13px] font-semibold ${n ? "bg-make-soft text-make" : "bg-muted"}`}>
                <span className="text-accent">−</span>&nbsp;&nbsp;{n}&nbsp;&nbsp;<span className="text-accent">+</span>
              </span>
            </div>
          ))}
        </div>
        <Pointer>за каждый долг — лишнее дежурство</Pointer>
      </Frame>
    ),
  },
  {
    title: "В день дежурства",
    text: <>Откройте «Отметить». Все пришли — одна кнопка <b>«Все пришли»</b>. Кого-то нет — «Не пришёл»: замена поставится сама, а пропуск ученик отработает позже.</>,
    pic: (
      <Frame>
        <div className="card !mb-2 !p-3">
          <Bar w="55%" strong />
          <div className="grid grid-cols-2 gap-1.5 mt-2.5 text-[12px] font-semibold">
            <span className="rounded-lg py-2 text-center bg-ok-soft text-ok">✓ Пришёл</span>
            <span className="rounded-lg py-2 text-center bg-muted text-hint">✕ Не пришёл</span>
          </div>
        </div>
        <div className="card !mb-2 !p-3">
          <Bar w="48%" strong />
          <div className="grid grid-cols-2 gap-1.5 mt-2.5 text-[12px] font-semibold">
            <span className="rounded-lg py-2 text-center bg-muted text-hint">✓ Пришёл</span>
            <span className="rounded-lg py-2 text-center bg-bad-soft text-bad">✕ Не пришёл</span>
          </div>
          <div className="flex items-center gap-2 mt-2 text-[12px]"><span className="chip bg-warn-soft text-warn !text-[10px]">Замена</span><Bar w="40%" /></div>
        </div>
        <div className="btn-primary !h-9 text-[13px]">Все пришли</div>
      </Frame>
    ),
  },
  {
    title: "Бот напомнит сам",
    text: "Накануне бот пришлёт, кто дежурит, а в день дежурства — напомнит отметить. Время и правила можно поменять в «Настройках» (шестерёнка вверху).",
    pic: (
      <Frame>
        <div className="flex flex-col gap-2">
          <div className="self-start max-w-[85%] bg-card rounded-2xl rounded-bl-md px-3 py-2 text-[13px]" style={{ boxShadow: "var(--shadow)" }}>
            🔔 Завтра дежурство
            <div className="mt-1.5 flex flex-col gap-1"><Bar w="120px" strong /><Bar w="100px" strong /></div>
          </div>
          <div className="self-start max-w-[85%] bg-card rounded-2xl rounded-bl-md px-3 py-2 text-[13px]" style={{ boxShadow: "var(--shadow)" }}>
            ✅ Отметьте, кто пришёл
            <div className="mt-1.5 rounded-lg bg-accent-soft text-accent text-center font-semibold py-1">Все пришли</div>
          </div>
        </div>
      </Frame>
    ),
  },
];

export default function Guide({ onClose, doneLabel = "Начать настройку" }: { onClose: () => void; doneLabel?: string }) {
  const [i, setI] = useState(0);
  const touch = useRef<number | null>(null);
  const last = i === SLIDES.length - 1;
  const go = (n: number) => { if (n >= 0 && n < SLIDES.length) { haptic.tap(); setI(n); } };
  const s = SLIDES[i];

  return (
    <div className="fixed inset-0 z-30 bg-bg flex flex-col"
      onTouchStart={(e) => (touch.current = e.touches[0].clientX)}
      onTouchEnd={(e) => {
        if (touch.current === null) return;
        const dx = e.changedTouches[0].clientX - touch.current;
        touch.current = null;
        if (dx < -50) go(i + 1); else if (dx > 50) go(i - 1);
      }}>
      <div className="max-w-[560px] w-full mx-auto flex-1 flex flex-col px-5 pt-4 pb-[calc(20px+env(safe-area-inset-bottom))] overflow-y-auto">
        <div className="flex justify-between items-center h-9">
          <span className="text-hint text-sm">{i + 1} из {SLIDES.length}</span>
          {!last && <button className="text-accent font-semibold text-[15px]" onClick={onClose}>Пропустить</button>}
        </div>
        <div className="flex-1 flex flex-col justify-center screen" key={i}>
          <div className="py-5">{s.pic}</div>
          <h2 className="text-[22px] font-bold text-center mt-2">{s.title}</h2>
          <p className="text-hint text-center mt-2 leading-snug [&_b]:text-text">{s.text}</p>
        </div>
        <div className="flex justify-center gap-1.5 my-4">
          {SLIDES.map((_, k) => (
            <button key={k} aria-label={`Слайд ${k + 1}`} onClick={() => go(k)}
              className={`h-2 rounded-full transition-all ${k === i ? "w-6 bg-accent" : "w-2 bg-line"}`} />
          ))}
        </div>
        <div className="flex gap-2">
          {i > 0 && <button className="btn-ghost !w-2/5" onClick={() => go(i - 1)}>Назад</button>}
          {last
            ? <button className="btn-primary" onClick={onClose}>{doneLabel}</button>
            : <button className="btn-primary" onClick={() => go(i + 1)}>Дальше</button>}
        </div>
      </div>
    </div>
  );
}
