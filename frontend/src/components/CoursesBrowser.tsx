// The home page: the user's subjects, each with its state (decision 134).
import { useEffect, useState } from "react";
import { get, post } from "../lib/api";
import { canCreate, otherOwner, type Role } from "../lib/roles";
import { Icon } from "./icons";
import { NewLessonButton } from "./lessons/NewLesson";
import { COURSE_TONE, CoursePill, courseStateText, fmtUpdated, useCourseStates, type CourseState } from "./pagekit";
import type { Course } from "./types";
import { Dot, Empty, ErrorBox, Loading, Modal, Seg, toastError, useApi, useLocalStorage, usePoll } from "./ui";

export const LANGUAGES = [
  { code: "it", label: "Italiano" },
  { code: "en", label: "Inglese" },
  { code: "fr", label: "Francese" },
  { code: "de", label: "Tedesco" },
  { code: "es", label: "Spagnolo" },
  { code: "pt", label: "Portoghese" },
];

export function NewCourseModal({ onClose, onCreated }: { onClose: () => void; onCreated: (c: Course) => void }) {
  const [name, setName] = useState("");
  const [year, setYear] = useState(() => {
    const d = new Date();
    const y = d.getMonth() >= 8 ? d.getFullYear() : d.getFullYear() - 1;
    return `${y}/${String(y + 1).slice(2)}`;
  });
  const [language, setLanguage] = useState("it");
  const [tags, setTags] = useState("");
  const [busy, setBusy] = useState(false);

  const create = async () => {
    setBusy(true);
    try {
      const c = await post<Course>("/api/courses", {
        name,
        academic_year: year || null,
        language,
        tags: tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      });
      window.dispatchEvent(new Event("lecta:tree-changed"));
      onCreated(c);
    } catch (e) {
      toastError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title="Nuova materia"
      onClose={onClose}
      actions={
        <>
          <button className="btn" onClick={onClose}>
            Annulla
          </button>
          <button className="btn primary" disabled={!name.trim() || busy} onClick={create}>
            <Icon name="plus" />
            Crea materia
          </button>
        </>
      }
    >
      <div className="stack">
        <label className="field">
          Nome
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} autoFocus placeholder="Analisi Matematica I" />
        </label>
        <div className="form-grid">
          <label className="field">
            Anno accademico
            <input type="text" value={year} onChange={(e) => setYear(e.target.value)} />
          </label>
          <label className="field">
            Lingua
            <select value={language} onChange={(e) => setLanguage(e.target.value)}>
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="field">
          Tag <span className="hint">separati da virgola</span>
          <input type="text" value={tags} onChange={(e) => setTags(e.target.value)} />
        </label>
      </div>
    </Modal>
  );
}

function metaLine(c: Course) {
  return `${c.academic_year ? `${c.academic_year} · ` : ""}aggiornata ${fmtUpdated(c.updated_at)}`;
}

/** «Continua: <title>» into the lesson last written in (decision 136), on the card and under the row of the list. */
function ContinueLink({ c }: { c: Course }) {
  if (!c.last_lesson) return null;
  return (
    <a className="pg-continue" href={`/admin/courses/${c.id}/lessons/${c.last_lesson.number}`} data-testid="course-continue">
      <Icon name="notebook" />
      <span className="ellipsis">
        {c.can_write && c.last_lesson.status !== "completed" ? "Continua" : "Ultima lezione"}: {c.last_lesson.title}
      </span>
      <Icon name="chevron-right" />
    </a>
  );
}

function CourseCard({ c, st, owner }: { c: Course; st: CourseState | undefined; owner: string | null }) {
  const state = courseStateText(st);
  return (
    <div className="card pg-course-card">
      <div className="row between pg-nw">
        <CoursePill status={st?.status} />
      </div>
      <a className="card-link pg-course-name" href={`/admin/courses/${c.id}`}>
        {c.name}
      </a>
      <div className="pg-course-meta">
        {owner && <span data-testid="course-owner">di {owner} · </span>}
        {state ? <span className={state.tone === "danger" ? "text-danger" : ""}>{state.text}</span> : metaLine(c)}
      </div>
      <ContinueLink c={c} />
      {c.tags.length > 0 && (
        <div className="row pg-course-tags">
          {c.tags.map((t) => (
            <span key={t} className="badge">
              {t}
            </span>
          ))}
        </div>
      )}
      <div className="row pg-course-actions">
        <a className="btn" href={`/admin/courses/${c.id}`}>
          <Icon name="sparkles" />
          Apri
        </a>
      </div>
    </div>
  );
}

export default function CoursesBrowser({ role, userId }: { role?: Role; userId?: number }) {
  const { data, error, loading, reload } = useApi(() => get<Course[]>("/api/courses"));
  const states = useCourseStates();
  // While something runs the cards follow it.
  const busy = (states.data ?? []).some((s) => s.status === "working");
  usePoll(states.reload, busy ? 4000 : 20000);
  const [saved, setView] = useLocalStorage<"grid" | "list">("lecta.courses.view", "grid");
  // The page is rendered on the server with the default view: the saved one is shown once hydrated, or React would
  // keep the server's «Griglia» highlighted over the list.
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => setHydrated(true), []);
  const view = hydrated ? saved : "grid";
  const [showNew, setShowNew] = useState(false);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    if (canCreate(role) && new URLSearchParams(location.search).get("new")) setShowNew(true);
  }, []);

  const stateOf = (id: number) => (states.data ?? []).find((s) => s.id === id);
  const courses = (data ?? []).filter((c) =>
    `${c.name} ${c.academic_year ?? ""} ${c.tags.join(" ")}`.toLowerCase().includes(filter.toLowerCase()),
  );

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Materie</h1>
        </div>
        {canCreate(role) && (
          <div className="row">
            <button className="btn" onClick={() => setShowNew(true)}>
              <Icon name="plus" />
              Nuova materia
            </button>
            <NewLessonButton className="btn primary" testId="new-lesson">
              <Icon name="notebook" />
              Prendi appunti a lezione
            </NewLessonButton>
          </div>
        )}
      </div>
      <div className="pg-toolbar">
        <label className="pg-search">
          <Icon name="search" />
          <input type="search" placeholder="Filtra per nome, anno o tag" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filtra materie" />
        </label>
        <Seg<"grid" | "list">
          value={view}
          onChange={setView}
          options={[
            { key: "grid", label: <><Icon name="grid" />Griglia</> },
            { key: "list", label: <><Icon name="list" />Elenco</> },
          ]}
        />
      </div>
      <ErrorBox error={error} />
      {loading && !data ? (
        <Loading />
      ) : courses.length === 0 ? (
        <Empty icon="folder">
          {filter ? "Nessuna materia corrisponde al filtro." : canCreate(role) ? "Nessuna materia. Creane una e prendi appunti nelle sue lezioni." : "Nessuna materia."}
        </Empty>
      ) : view === "grid" ? (
        <div className="pg-course-grid">
          {courses.map((c) => (
            <CourseCard key={c.id} c={c} st={stateOf(c.id)} owner={otherOwner(c, userId)} />
          ))}
        </div>
      ) : (
        <div className="card flush">
          <div className="rows">
            {courses.map((c) => {
              const st = stateOf(c.id);
              const state = courseStateText(st);
              return (
                <div key={c.id} className="pg-course-item">
                  <a className="pg-course-row" href={`/admin/courses/${c.id}`}>
                    <Dot tone={COURSE_TONE[st?.status ?? "ok"] ?? ""} />
                    <div className="grow">
                      <div className="pg-row-title">{c.name}</div>
                      <div className="pg-row-sub">
                        {otherOwner(c, userId) && <span data-testid="course-owner">di {otherOwner(c, userId)} · </span>}
                        {state ? <span className={state.tone === "danger" ? "text-danger" : ""}>{state.text} · </span> : null}
                        {metaLine(c)}
                      </div>
                    </div>
                    <Icon name="chevron-right" className="faint" />
                  </a>
                  <ContinueLink c={c} />
                </div>
              );
            })}
          </div>
        </div>
      )}
      {showNew && <NewCourseModal onClose={() => setShowNew(false)} onCreated={(c) => (location.href = `/admin/courses/${c.id}`)} />}
    </div>
  );
}
