/** Клиент API. Каждый запрос подписан данными Telegram (initData) — сервер их проверяет. */
import { tg } from "./telegram";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

function authHeader(): string {
  if (tg?.initData) return `tma ${tg.initData}`;
  // Локальная разработка без Telegram: сервер принимает это только при заданном DEV_USER_ID.
  return import.meta.env.DEV ? "dev" : "";
}

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api${path}`, {
      method,
      headers: { Authorization: authHeader(), ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "network", "Нет связи с сервером. Проверьте интернет и попробуйте ещё раз");
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = data?.error ?? {};
    throw new ApiError(r.status, e.code ?? "error", e.message ?? "Что-то пошло не так");
  }
  return data as T;
}

// ------------------------------------------------------------------ типы ответов
export interface Settings {
  timezone: string;
  year_start: string;
  year_end: string;
  tracking_start: string;
  onboarded: boolean;
  remind_eve_time: string;
  remind_mark_time: string;
  notify_changes: boolean;
  remind_eve: boolean;
  remind_mark: boolean;
}
export interface Me {
  id: number;
  name: string;
  role: "owner" | "assistant";
  today: string;
  settings: Settings;
}
export interface Klass {
  id: number;
  name: string;
  weekdays: number[];
  seats: number;
  duties_per_absence: number;
  max_consecutive: number | null;
  max_debt: number | null;
  auto_substitute: boolean;
}
export interface Slot {
  id: number;
  seat_no: number;
  planned: number | null;
  planned_name: string;
  planned_kind: string;
  attendance: "pending" | "present" | "absent";
  actual: number | null;
  actual_name: string;
  actual_kind: string | null;
  pinned: boolean;
}
export interface DutyDate {
  id: number;
  class_id: number;
  date: string;
  status: "planned" | "done" | "cancelled";
  seats: number | null;
  cancel_reason: string;
  locked: boolean;
  is_past: boolean;
  is_today: boolean;
  needs_mark: boolean;
  forecast: boolean;
  slots: Slot[];
  unavailable: number[];
}
export interface StudentRow {
  id: number;
  full_name: string;
  position: number;
  debt: number;
  credit: number;
  served_in_round: boolean;
  duties: number;
  absences: number;
  makeups: number;
  substitutions: number;
  next_duty: string | null;
  exclusions: { id: number; date_from: string; date_to: string | null; reason: string }[];
}
export interface Dashboard {
  today: string;
  classes: (Klass & { students: number; served_in_round: number; available: number; debt_total: number })[];
  upcoming: DutyDate[];
  to_mark: DutyDate[];
  stats: { duties?: number; absences?: number; debt?: number };
  warnings: string[];
}
export interface Holiday {
  id: number;
  date_from: string;
  date_to: string;
  title: string;
  class_id: number | null;
}
export interface HistoryRow {
  id: number;
  created_at: string;
  actor: string;
  action: string;
  class_id: number | null;
  text: string;
}
export interface AdminRow {
  id: number;
  name: string;
  role: string;
  me: boolean;
}
