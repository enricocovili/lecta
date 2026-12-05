// Course settings (name, address, language, delete), opened from the course page.
import { useState } from "react";
import { patch, post } from "../lib/api";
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
