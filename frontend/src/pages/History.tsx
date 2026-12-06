import { useEffect, useState } from "react";
import { useApp } from "../App";
import { api, HistoryRow, StudentRow } from "../api";
import { Avatar, ErrorBox, Seg, Spinner, useApi, useUi } from "../ui";

const DOT: Record<string, string> = {
  absent: "var(--bad)", unavailable: "var(--bad)", complete: "var(--ok)", substitute: "var(--warn)",
  pin: "var(--make)", exclude: "var(--hint)", include: "var(--hint)", recompute: "var(--accent)", cancel: "var(--hint)",
};

function when(s: string) {
  const d = new Date(s);
  return d.toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export default function History() {
  const app = useApp();
  const { version } = useUi();
  const [cls, setCls] = useState<number | null>(null);
  const [view, setView] = useState<"log" | "stats">("log");
  const [rows, setRows] = useState<HistoryRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [more, setMore] = useState(true);
  const q = cls ? `&class_id=${cls}` : "";

  useEffect(() => {
    setRows(null);
    api<HistoryRow[]>(`/history?limit=40${q}`).then((r) => { setRows(r); setMore(r.length === 40); }).catch((e) => setError(e.message));
  }, [q, version]);

  const loadMore = async () => {
    if (!rows?.length) return;
    const r = await api<HistoryRow[]>(`/history?limit=40&before_id=${rows[rows.length - 1].id}${q}`);
    setRows([...rows, ...r]);
    setMore(r.length === 40);
  };

  return (
    <>
      <div className="mb-2"><Seg value={view} options={[["log", "Журнал изменений"], ["stats", "Итоги по ученикам"]]} onChange={setView} /></div>
      <div className="mb-3.5"><Seg value={cls} options={[[null, "Все"], ...app.classes.map((c) => [c.id, c.name] as [number, string])]} onChange={setCls} /></div>
      {view === "stats" ? <Stats classId={cls ?? app.classes[0]?.id} /> : error ? <ErrorBox error={error} /> : !rows ? <Spinner /> : (
        <>
          {rows.length === 0 && <div className="card text-center text-hint">Записей пока нет</div>}
          <div className="relative pl-[22px] before:absolute before:left-[7px] before:top-1.5 before:bottom-1.5 before:w-0.5 before:bg-line">
            {rows.map((h) => (
              <div key={h.id} className="relative mb-2.5">
                <span className="absolute -left-5 top-4 w-3 h-3 rounded-full bg-card" style={{ border: `3px solid ${DOT[h.action] ?? "var(--accent)"}` }} />
                <div className="card !mb-0">
                  <div className="text-hint text-xs">{when(h.created_at)} · {h.actor}</div>
                  <div className="text-sm mt-0.5 whitespace-pre-line">{h.text}</div>
                </div>
              </div>
            ))}
          </div>
          {more && rows.length > 0 && <button className="btn-soft !h-10" onClick={loadMore}>Показать ещё</button>}
        </>
      )}
    </>
  );
}

function Stats({ classId }: { classId?: number }) {
  const { data, error } = useApi<StudentRow[]>(classId ? `/classes/${classId}/students` : null);
  const ui = useUi();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner />;
  return (
    <>
      <div className="card !py-1">
        {data.map((s) => (
          <div key={s.id} className="row-item">
            <Avatar name={s.full_name} />
            <div className="flex-1 min-w-0 font-medium truncate">{s.full_name}</div>
            <div className="text-right text-xs text-hint leading-5">
              дежурств <b className="text-text">{s.duties}</b> · пропусков <b className="text-bad">{s.absences}</b><br />
              отработок <b className="text-text">{s.makeups}</b> · должен <b className="text-make">{s.debt}</b>
            </div>
          </div>
        ))}
      </div>
      <button className="btn-soft !h-10" onClick={() => ui.run(() => api("/export", "POST", { format: "xlsx", class_id: classId }), "Таблица отправлена в чат с ботом")}>
        Вся статистика в Excel</button>
    </>
  );
}
