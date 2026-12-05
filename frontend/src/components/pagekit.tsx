// Small helpers shared by the workspace pages (courses, lessons).
import { useEffect, useRef, type ReactNode } from "react";
import { get } from "../lib/api";
import { Icon } from "./icons";
import { StatusPill, useApi, type Tone } from "./ui";

/** Per-course state from /api/dashboard (`courses[]`). */
export interface CourseState {
  id: number;
  name: string;
  slug: string;
  updated_at: string;
  status: "ok" | "wip" | string;
  reason: string | null;
  /** whether the user may change the course (its owner, an admin) */
  can_write?: boolean;
}

export function useCourseStates() {
  return useApi(() => get<{ courses: CourseState[] }>("/api/dashboard").then((d) => d.courses ?? []), []);
}

export const COURSE_TONE: Record<string, Tone> = { ok: "ok", wip: "warn" };
export const COURSE_LABEL: Record<string, string> = { ok: "Completata", wip: "In corso" };

export function CoursePill({ status, size = "" }: { status: string | undefined; size?: "" | "sm" }) {
  const s = status ?? "ok";
  return <StatusPill tone={COURSE_TONE[s] ?? ""} label={COURSE_LABEL[s] ?? s} size={size} />;
}

/** "oggi alle 07:24", "ieri alle 18:02", "il 3 set 2025". */
export function fmtUpdated(value: string | null | undefined): string {
  if (!value) return "";
  const d = new Date(value);
  const now = new Date();
  const time = d.toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return `oggi alle ${time}`;
  const y = new Date(now);
  y.setDate(now.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return `ieri alle ${time}`;
  return "il " + d.toLocaleDateString("it-IT", { day: "numeric", month: "short", ...(d.getFullYear() !== now.getFullYear() ? { year: "numeric" } : {}) });
}

// ------------------------------------------------------------------ ⋯ menu

export interface MenuItem {
  label: ReactNode;
  icon?: string;
  onClick: () => void;
  danger?: boolean;
  hidden?: boolean;
}

/** A "⋯" button with a small popover menu (closes on outside click and on pick). */
export function MoreMenu({ items, label = "Altre azioni", size = "sm" }: { items: MenuItem[]; label?: string; size?: "sm" | "xs" | "" }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const on = (e: MouseEvent) => {
      if (ref.current?.open && !ref.current.contains(e.target as Node)) ref.current.open = false;
    };
    document.addEventListener("click", on);
    return () => document.removeEventListener("click", on);
  }, []);
  return (
    <details className="dropdown pg-more" ref={ref}>
      <summary className={`btn ghost icon ${size}`} aria-label={label} title={label}>
        <Icon name="more" />
      </summary>
      <div className="menu-pop">
        {items
          .filter((i) => !i.hidden)
          .map((i, n) => (
            <button
              key={n}
              type="button"
              className={i.danger ? "pg-danger" : ""}
              onClick={() => {
                if (ref.current) ref.current.open = false;
                i.onClick();
              }}
            >
              {i.icon && <Icon name={i.icon} />}
              {i.label}
            </button>
          ))}
      </div>
    </details>
  );
}
