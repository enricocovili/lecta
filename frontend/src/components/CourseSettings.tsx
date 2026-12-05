// Course settings (name, address, language, repository, delete), opened from the course page.
import { useEffect, useState } from "react";
import { del, get, patch, post, put } from "../lib/api";
import { LANGUAGES } from "./CoursesBrowser";
import { Icon } from "./icons";
import type { Course } from "./types";
import { Confirm, toast, toastError } from "./ui";

export default function CourseSettings({ course, onSaved }: { course: Course; onSaved: () => void }) {
  const [form, setForm] = useState({
    name: course.name,
    slug: course.slug,
    academic_year: course.academic_year ?? "",
    language: course.language,
    tags: course.tags.join(", "),
    description: course.description ?? "",
  });
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmSlug, setConfirmSlug] = useState("");
  const [busy, setBusy] = useState(false);

  const save = async () => {
    setBusy(true);
    try {
      await patch(`/api/courses/${course.id}`, {
        ...form,
        academic_year: form.academic_year || null,
        description: form.description || null,
        tags: form.tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      });
      toast("Impostazioni salvate");
      window.dispatchEvent(new Event("lecta:tree-changed"));
      onSaved();
    } catch (e) {
      toastError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="pg-settings">
      <div className="section-label">Generali</div>
      <div className="card pg-pad stack">
        <div className="form-grid">
          <label className="field">
            Nome
            <input type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </label>
          <label className="field">
            Slug <span className="hint">usato negli indirizzi</span>
            <input type="text" className="mono" value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value })} />
          </label>
          <label className="field">
            Anno accademico
            <input type="text" value={form.academic_year} onChange={(e) => setForm({ ...form, academic_year: e.target.value })} />
          </label>
          <label className="field">
            Lingua <span className="hint">in cui rispondono gli assistenti</span>
            <select value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Tag <span className="hint">separati da virgola</span>
            <input type="text" value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} />
          </label>
        </div>
        <label className="field">
          Descrizione
          <textarea className="prose" rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        </label>
      </div>

      <div className="row" style={{ marginTop: "1.25rem" }}>
        <button className="btn primary" onClick={save} disabled={busy}>
          <Icon name="check" />
          Salva impostazioni
        </button>
      </div>

      <CourseRepo course={course} onChange={onSaved} />

      <div className="section-label">Zona pericolosa</div>
      <div className="card pg-pad pg-danger-zone">
        <div className="grow">
          <div className="pg-row-title">Elimina la materia</div>
          <div className="pg-row-sub">Le lezioni e i laboratori della materia vengono cancellati.</div>
        </div>
        <button className="btn danger" onClick={() => setConfirmDelete(true)}>
          <Icon name="trash" />
          Elimina materia…
        </button>
      </div>
      {confirmDelete && (
        <Confirm
          title="Elimina materia"
          danger
          confirmLabel="Elimina definitivamente"
          message={
            <div className="stack">
              <div>
                Vengono eliminati la materia, le sue lezioni e i loro laboratori. Scrivi <code>{course.slug}</code> per confermare.
              </div>
              <input type="text" value={confirmSlug} onChange={(e) => setConfirmSlug(e.target.value)} aria-label="Slug di conferma" />
            </div>
          }
          onConfirm={async () => {
            await post(`/api/courses/${course.id}/delete`, { confirm_slug: confirmSlug });
            location.href = "/admin";
          }}
          onClose={() => setConfirmDelete(false)}
        />
      )}
    </div>
  );
}

interface RepoState {
  configured: boolean;
  repo: string | null;
  url: string | null;
}

// The course's repository on Forgejo (docs/REPOSITORY.md): made here, or an existing one linked.
function CourseRepo({ course, onChange }: { course: Course; onChange: () => void }) {
  const [state, setState] = useState<RepoState | null>(null);
  const [name, setName] = useState(course.slug);
  const [existing, setExisting] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmUnlink, setConfirmUnlink] = useState(false);
  useEffect(() => {
    get<RepoState>(`/api/courses/${course.id}/repo`).then(setState).catch(toastError);
  }, [course.id]);
  if (!state) return null;

  const run = async (f: () => Promise<RepoState>, done: string) => {
    setBusy(true);
    try {
      setState(await f());
      toast(done);
      onChange();
    } catch (e) {
      toastError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="section-label">Repository Git</div>
      <div className="card pg-pad stack" data-testid="course-repo">
        {!state.configured ? (
          <div className="muted">Forgejo non è collegato: un admin lo imposta in Impostazioni → Repository Git.</div>
        ) : state.repo ? (
          <div className="row">
            <div className="grow">
              <div className="pg-row-title">
                <a href={state.url ?? "#"} target="_blank" rel="noreferrer" className="mono">
                  {state.repo}
                </a>
              </div>
              <div className="pg-row-sub">«Invia al repo» in una lezione vi scrive appunti e slide; le lezioni aggiunte lì da altri si importano dalla pagina della materia.</div>
            </div>
            <button className="btn" onClick={() => setConfirmUnlink(true)} disabled={busy}>
              <Icon name="x" />
              Scollega
            </button>
          </div>
        ) : (
          <>
            <div className="pg-row-sub">Un repository privato su Forgejo dove inviare appunti e slide delle lezioni, da condividere con i compagni.</div>
            <div className="row">
              <label className="field grow">
                Nuovo repository
                <input type="text" className="mono" value={name} onChange={(e) => setName(e.target.value)} />
              </label>
              <button className="btn primary" disabled={busy || !name.trim()} onClick={() => run(() => post<RepoState>(`/api/courses/${course.id}/repo`, { name }), "Repository creato")}>
                <Icon name="plus" />
                Crea
              </button>
            </div>
            <div className="row">
              <label className="field grow">
                Oppure collega uno esistente <span className="hint">proprietario/nome</span>
                <input type="text" className="mono" value={existing} onChange={(e) => setExisting(e.target.value)} placeholder="mario/segnali" />
              </label>
              <button className="btn" disabled={busy || !existing.includes("/")} onClick={() => run(() => put<RepoState>(`/api/courses/${course.id}/repo`, { repo: existing }), "Repository collegato")}>
                <Icon name="link" />
                Collega
              </button>
            </div>
          </>
        )}
      </div>
      {confirmUnlink && (
        <Confirm
          title="Scollega il repository"
          message="Lecta smette di inviare e importare lezioni. Il repository resta su Forgejo con tutto quello che contiene."
          confirmLabel="Scollega"
          onConfirm={() => run(() => del<RepoState>(`/api/courses/${course.id}/repo`), "Repository scollegato")}
          onClose={() => setConfirmUnlink(false)}
        />
      )}
    </>
  );
}
