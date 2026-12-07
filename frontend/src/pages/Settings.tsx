import { useState } from "react";
import { useApp } from "../App";
import { AdminRow, api, Holiday, Klass, Settings } from "../api";
import { applyTheme, getThemeChoice, tg, ThemeChoice } from "../telegram";
import Guide from "./Guide";
import { DaysPicker, fmtDay, Icon, Seg, Spinner, Stepper, Toggle, useApi, useUi } from "../ui";

const ABSENCE_TEXT: Record<number, string> = {
  1: "Ученик просто отдежурит пропущенное в ближайшую дату. Остальные не сдвигаются.",
  2: "Одно дежурство — за пропуск, второе — своё очередное.",
  3: "Два дополнительных дежурства за пропуск и своё очередное.",
};

function ClassCard({ c }: { c: Klass }) {
  const ui = useUi();
  const [more, setMore] = useState(false);
  const save = (patch: Partial<Klass> & Record<string, unknown>) => ui.run(() => api(`/classes/${c.id}`, "PUT", patch), "Сохранено, расписание пересчитано");
  return (
    <>
      <h3 className="h3">Класс {c.name}</h3>
      <div className="card !py-1">
        <div className="py-3 border-b border-line">
          <div className="font-semibold">Дни дежурства</div>
          <DaysPicker value={c.weekdays} onChange={(v) => save({ weekdays: v })} />
        </div>
        <div className="flex items-center justify-between gap-3 py-3 border-b border-line">
          <div><div className="font-semibold">Дежурных за раз</div><div className="text-hint text-xs">На отдельную дату можно поставить другое число</div></div>
          <Stepper value={c.seats} min={1} max={6} onChange={(v) => save({ seats: v })} />
        </div>
        <div className="py-3 border-b border-line">
          <div className="font-semibold mb-2">За один пропуск ученик дежурит</div>
          <Seg value={c.duties_per_absence} options={[[1, "1 раз"], [2, "2 раза"], [3, "3 раза"]]} onChange={(v) => save({ duties_per_absence: v })} />
          <div className="mt-2 px-3 py-2.5 rounded-xl bg-accent-soft text-[13px]">{ABSENCE_TEXT[c.duties_per_absence]}</div>
        </div>
        <div className="flex items-center justify-between gap-3 py-3 border-b border-line">
          <div><div className="font-semibold">Автозамена</div><div className="text-hint text-xs">Ставить следующего по очереди, если кто-то не пришёл</div></div>
          <Toggle label="Автозамена" on={c.auto_substitute} onChange={(v) => save({ auto_substitute: v })} />
        </div>
        <button className="action text-accent" onClick={() => setMore(!more)}>
          <Icon n="gear" />{more ? "Скрыть дополнительные" : "Дополнительно"}
        </button>
        {more && (
          <>
            <div className="py-3 border-b border-line">
              <div className="font-semibold mb-2">Не больше дежурств подряд</div>
              <Seg value={c.max_consecutive ?? 0} options={[[0, "Без огранич."], [1, "1"], [2, "2"], [3, "3"]]} onChange={(v) => save({ max_consecutive: v })} />
            </div>
            <div className="py-3 border-b border-line">
              <div className="font-semibold mb-2">Максимальный долг</div>
              <Seg value={c.max_debt ?? -1} options={[[-1, "Без огранич."], [1, "1"], [2, "2"], [4, "4"]]} onChange={(v) => save({ max_debt: v })} />
            </div>
            <button className="action" onClick={() => renameClass(ui, c)}><Icon n="edit" className="text-accent" />Переименовать класс</button>
            <button className="action text-bad" onClick={() => ui.sheet(
              <>
                <div className="text-lg font-bold">Убрать класс {c.name}?</div>
                <p className="text-hint my-2">Класс и его расписание пропадут из приложения. История сохранится.</p>
                <button className="btn-danger" onClick={() => { ui.sheet(null); ui.run(() => api(`/classes/${c.id}`, "DELETE"), "Класс убран"); }}>Убрать</button>
              </>)}><Icon n="trash" />Убрать класс</button>
          </>
        )}
      </div>
    </>
  );
}

function renameClass(ui: ReturnType<typeof useUi>, c: Klass) {
  let v = c.name;
  ui.sheet(
    <>
      <div className="text-lg font-bold mb-3">Название класса</div>
      <input className="input mb-3" defaultValue={c.name} onChange={(e) => (v = e.target.value)} />
      <button className="btn-primary" onClick={() => { ui.sheet(null); ui.run(() => api(`/classes/${c.id}`, "PUT", { name: v }), "Сохранено"); }}>Сохранить</button>
    </>,
  );
}

function NewClass() {
  const ui = useUi();
  const [name, setName] = useState("");
  const [days, setDays] = useState<number[]>([1]);
  return (
    <>
      <div className="text-lg font-bold mb-3">Новый класс</div>
      <input className="input" placeholder="Название класса" value={name} onChange={(e) => setName(e.target.value)} />
      <div className="font-semibold mt-3">Дни дежурства</div>
      <DaysPicker value={days} onChange={setDays} />
      <button className="btn-primary mt-4" disabled={!name.trim()} onClick={() => { ui.sheet(null); ui.run(() => api("/classes", "POST", { name, weekdays: days }), "Класс добавлен"); }}>Добавить</button>
    </>
  );
}

function HolidayForm() {
  const ui = useUi();
  const [f, setF] = useState({ title: "", date_from: "", date_to: "" });
  return (
    <>
      <div className="text-lg font-bold mb-3">Период без дежурств</div>
      <input className="input mb-2" placeholder="Название, например: Зимние каникулы" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-hint">С<input type="date" className="input mt-1" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value, date_to: f.date_to || e.target.value })} /></label>
        <label className="text-xs text-hint">По<input type="date" className="input mt-1" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} /></label>
      </div>
      <button className="btn-primary mt-3" disabled={!f.date_from || !f.date_to} onClick={() => { ui.sheet(null); ui.run(() => api("/holidays", "POST", f), "Добавлено, расписание пересчитано"); }}>Добавить</button>
    </>
  );
}

function Holidays() {
  const ui = useUi();
  const { data } = useApi<Holiday[]>("/holidays");
  return (
    <>
      <h3 className="h3">Каникулы и праздники</h3>
      <div className="card !py-1">
        {!data ? <Spinner /> : data.length === 0 && <div className="py-3 text-hint text-sm">Пока не добавлено. В эти дни дежурств не будет, очередь не сдвинется.</div>}
        {data?.map((h) => (
          <div key={h.id} className="row-item">
            <Icon n="sun" className="text-hint" />
            <div className="flex-1 min-w-0"><div className="font-medium truncate">{h.title || "Без названия"}</div>
              <div className="text-hint text-xs">{fmtDay(h.date_from)}{h.date_to !== h.date_from ? ` — ${fmtDay(h.date_to)}` : ""}</div></div>
            <button className="icon-btn text-hint" aria-label="Удалить" onClick={() => ui.run(() => api(`/holidays/${h.id}`, "DELETE"), "Удалено")}><Icon n="trash" /></button>
          </div>
        ))}
        <button className="action" onClick={() => ui.sheet(<HolidayForm />)}><Icon n="plus" className="text-accent" />Добавить период</button>
        <button className="action" onClick={() => ui.run(() => api("/holidays/preset", "POST"), "Добавлены типовые даты — проверьте их")}>
          <Icon n="star" className="text-accent" />Добавить типовые каникулы (проверьте даты)</button>
      </div>
    </>
  );
}

function Access() {
  const app = useApp();
  const ui = useUi();
  const { data } = useApi<AdminRow[]>("/admins");
  const invite = async () => {
    const r = await ui.run(() => api<{ link: string }>("/invites", "POST"));
    if (!r) return;
    ui.sheet(
      <>
        <div className="text-lg font-bold">Приглашение помощника</div>
        <p className="text-hint my-2">Отправьте ссылку коллеге. Она работает 48 часов и только один раз.</p>
        <div className="bg-bg rounded-2xl p-3 text-sm break-all mb-3">{r.link}</div>
        <button className="btn-primary mb-2" onClick={() => { navigator.clipboard?.writeText(r.link); ui.toast("Ссылка скопирована"); }}>Скопировать ссылку</button>
        {tg?.openTelegramLink && <button className="btn-soft" onClick={() => tg?.openTelegramLink?.(`https://t.me/share/url?url=${encodeURIComponent(r.link)}&text=${encodeURIComponent("Приглашение в график дежурств")}`)}>Отправить в Telegram</button>}
      </>,
    );
  };
  return (
    <>
      <h3 className="h3">Доступ</h3>
      <div className="card !py-1">
        {data?.map((a) => (
          <div key={a.id} className="row-item">
            <div className="flex-1"><div className="font-semibold">{a.name || `ID ${a.id}`}{a.me ? " (вы)" : ""}</div>
              <div className="text-hint text-xs">{a.role === "owner" ? "Руководитель" : "Помощник"}</div></div>
            {app.me.role === "owner" && a.role !== "owner" && (
              <button className="chip bg-bad-soft text-bad py-1.5" onClick={() => ui.run(() => api(`/admins/${a.id}`, "DELETE"), "Доступ закрыт")}>Убрать</button>
            )}
          </div>
        ))}
        {app.me.role === "owner" && <button className="action" onClick={invite}><Icon n="people" className="text-accent" />Пригласить помощника</button>}
      </div>
    </>
  );
}

export default function SettingsPage() {
  const app = useApp();
  const ui = useUi();
  const { data: s } = useApi<Settings>("/settings");
  const [theme, setTheme] = useState<ThemeChoice>(getThemeChoice());
  const [guide, setGuide] = useState(false);
  const put = (patch: Partial<Settings>) => ui.run(() => api("/settings", "PUT", patch), "Сохранено");

  return (
    <>
      {app.classes.map((c) => <ClassCard key={c.id} c={c} />)}
      <button className="btn-soft mt-1" onClick={() => ui.sheet(<NewClass />)}><Icon n="plus" />Добавить класс</button>

      <h3 className="h3">Уведомления в боте</h3>
      {!s ? <Spinner /> : (
        <div className="card !py-1">
          <div className="flex items-center justify-between gap-3 py-3 border-b border-line">
            <div className="flex-1"><div className="font-semibold">Кто дежурит завтра</div><div className="text-hint text-xs">Накануне дежурства</div></div>
            <input type="time" className="input !w-[112px] !p-2" defaultValue={s.remind_eve_time} onBlur={(e) => e.target.value !== s.remind_eve_time && put({ remind_eve_time: e.target.value })} />
            <Toggle label="Напоминание накануне" on={s.remind_eve} onChange={(v) => put({ remind_eve: v })} />
          </div>
          <div className="flex items-center justify-between gap-3 py-3 border-b border-line">
            <div className="flex-1"><div className="font-semibold">Отметить посещаемость</div><div className="text-hint text-xs">В день дежурства</div></div>
            <input type="time" className="input !w-[112px] !p-2" defaultValue={s.remind_mark_time} onBlur={(e) => e.target.value !== s.remind_mark_time && put({ remind_mark_time: e.target.value })} />
            <Toggle label="Напоминание отметить" on={s.remind_mark} onChange={(v) => put({ remind_mark: v })} />
          </div>
          <div className="flex items-center justify-between gap-3 py-3">
            <div><div className="font-semibold">Изменения в расписании</div><div className="text-hint text-xs">На ближайшие 2 недели</div></div>
            <Toggle label="Изменения" on={s.notify_changes} onChange={(v) => put({ notify_changes: v })} />
          </div>
        </div>
      )}

      <h3 className="h3">Учебный год</h3>
      {s && (
        <div className="card">
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-hint">Начало<input type="date" className="input mt-1" defaultValue={s.year_start} onBlur={(e) => e.target.value && e.target.value !== s.year_start && put({ year_start: e.target.value })} /></label>
            <label className="text-xs text-hint">Конец<input type="date" className="input mt-1" defaultValue={s.year_end} onBlur={(e) => e.target.value && e.target.value !== s.year_end && put({ year_end: e.target.value })} /></label>
          </div>
          <div className="text-hint text-xs mt-2">Учёт ведётся с {fmtDay(s.tracking_start)}. Часовой пояс: {s.timezone}.</div>
        </div>
      )}
      <Holidays />
      <Access />

      <h3 className="h3">Помощь</h3>
      <div className="card !py-1">
        <button className="action" onClick={() => setGuide(true)}><Icon n="star" className="text-accent" />Как пользоваться — в картинках</button>
      </div>
      {guide && <Guide onClose={() => setGuide(false)} doneLabel="Понятно" />}

      <h3 className="h3">Оформление</h3>
      <div className="card">
        <div className="font-semibold mb-2">Тема</div>
        <Seg value={theme} options={[["auto", "Как в Telegram"], ["light", "Светлая"], ["dark", "Тёмная"]]}
          onChange={(v) => { setTheme(v); applyTheme(v); }} />
      </div>

      {app.me.role === "owner" && (
        <>
          <h3 className="h3">Данные</h3>
          <div className="card !py-1">
            <button className="action" onClick={() => ui.run(() => api("/export", "POST", { format: "xlsx" }), "Таблица отправлена в чат с ботом")}>
              <Icon n="down" className="text-accent" />Выгрузить всё в Excel</button>
            <button className="action text-bad" onClick={() => ui.sheet(<ResetSheet onDone={app.reloadMe} />)}>
              <Icon n="trash" />Удалить всё и настроить заново</button>
          </div>
        </>
      )}
      <p className="text-hint text-xs text-center mt-4">Резервная копия базы данных создаётся на сервере каждый день.</p>
    </>
  );
}

function ResetSheet({ onDone }: { onDone: () => void }) {
  const ui = useUi();
  const [v, setV] = useState("");
  return (
    <>
      <div className="text-lg font-bold">Удалить все данные?</div>
      <p className="text-hint my-2">Классы, ученики и расписание будут удалены. Журнал изменений сохранится. Чтобы подтвердить, введите слово <b>УДАЛИТЬ</b>.</p>
      <input className="input mb-3" value={v} onChange={(e) => setV(e.target.value)} placeholder="УДАЛИТЬ" />
      <button className="btn-danger" disabled={v !== "УДАЛИТЬ"} onClick={async () => {
        ui.sheet(null);
        if (await ui.run(() => api("/reset", "POST", { confirm: v }), "Данные удалены")) onDone();
      }}>Удалить навсегда</button>
    </>
  );
}
