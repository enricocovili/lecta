// The page of a course: its lessons and their labs, and the course's settings.
import { useState } from "react";
import { del, fmtDate, get, post } from "../lib/api";
import { otherOwner, type Role } from "../lib/roles";
import CourseDispensa from "./CourseDispensa";
import CourseSettings from "./CourseSettings";
import { Icon } from "./icons";
import LessonStatusPill, { type LessonStatus } from "./lessons/LessonStatus";
import { NewLessonButton } from "./lessons/NewLesson";
import { CoursePill } from "./pagekit";
import type { Course, TreeCourse } from "./types";
import { Confirm, Empty, ErrorBox, Loading, Modal, toast, toastError, useApi } from "./ui";

interface LessonRow {
  id: number;
  number: number;
  title: string;
  status: LessonStatus;
  has_pdf: boolean;
  pdf_pages: number;
  page_count: number;
  updated_at: string;
  lab: { files: number; comments: number } | null;
}

// Someone who may only read the course (a viewer) gets no control that changes it.
export default function CourseOverview({ courseId, userId }: { courseId: number; role?: Role; userId?: number }) {
  const course = useApi(() => get<Course>(`/api/courses/${courseId}`), [courseId]);
  const status = useApi(() => get<TreeCourse[]>("/api/tree").then((t) => t.find((c) => c.id === courseId)?.status), [courseId]);
  const lessons = useApi(() => get<LessonRow[]>(`/api/lessons?course_id=${courseId}`), [courseId]);
  const [settings, setSettings] = useState(false);
  const [toDelete, setToDelete] = useState<LessonRow | null>(null);
  const [importing, setImporting] = useState(false);

  if (course.error) return <ErrorBox error={course.error} />;
  const c = course.data;
  if (!c) return <Loading />;
  const labs = [...(lessons.data ?? [])].filter((l) => l.lab).sort((a, b) => a.number - b.number);
  const canWrite = !!c.can_write;
  const owner = otherOwner(c, userId);

  return (
    <div className="co" data-testid="course-overview">
      <div className="page-head">
        <div className="grow">
          <h1>{c.name}</h1>
          <div className="sub row">
            <CoursePill status={status.data ?? undefined} size="sm" />
            {[owner && `di ${owner}`, c.academic_year, c.description].filter(Boolean).join(" · ")}
          </div>
        </div>
        <div className="row co-actions">
          {canWrite && c.repo && (
            <button
              type="button"
              className="btn ghost"
              disabled={importing}
              data-testid="repo-import"
              title={`Importa le lezioni aggiunte da altri in ${c.repo} (cartelle di lezioni/ con un PDF)`}
              onClick={async () => {
                setImporting(true);
                try {
                  const r = await post<{ imported: { title: string }[]; skipped: { folder: string; reason: string }[] }>(`/api/courses/${courseId}/repo/import`);
                  const skipped = r.skipped.length ? ` · saltate: ${r.skipped.map((s) => `${s.folder.split("/").pop()} (${s.reason})`).join(", ")}` : "";
                  toast((r.imported.length ? `Importate: ${r.imported.map((l) => l.title).join(", ")}` : "Nessuna lezione nuova nel repository") + skipped);
                  if (r.imported.length) await lessons.reload();
                } catch (e) {
                  toastError(e);
                } finally {
                  setImporting(false);
                }
              }}
            >
              <Icon name={importing ? "loader" : "download"} className={importing ? "spin" : ""} />
              <span className="wsb-lbl">Importa dal repo</span>
            </button>
          )}
          {canWrite && (
            <button type="button" className="btn ghost icon" onClick={() => setSettings(true)} aria-label="Impostazioni della materia" title="Impostazioni della materia">
              <Icon name="sliders" />
            </button>
          )}
        </div>
      </div>

      {c.repo && <CourseDispensa courseId={courseId} />}

      <section aria-labelledby="co-lessons">
        <div className="section-label">
          <span id="co-lessons">Lezioni</span>
          {canWrite && (
            <NewLessonButton courseId={courseId} className="link link-btn" testId="new-lesson">
              <Icon name="plus" />
              Nuova lezione
            </NewLessonButton>
          )}
        </div>
        {lessons.data === null ? (
          <Loading />
        ) : lessons.data.length === 0 ? (
          <Empty icon="notebook">
            {canWrite ? (
              <>
                Ancora nessuna lezione.{" "}
                <NewLessonButton courseId={courseId} className="link-btn">
                  Creane una
                </NewLessonButton>
                e prendi appunti sulle slide.
              </>
            ) : (
              "Ancora nessuna lezione."
            )}
          </Empty>
        ) : (
          <div className="card flush rows">
            {[...lessons.data]
              .sort((a, b) => a.number - b.number)
              .map((l) => (
                <div key={l.id} className="pg-row co-row" data-testid="overview-lesson">
                  <span className="status-ico pg-kind-ico">
                    <Icon name="notebook" />
                  </span>
                  <div className="grow">
                    <a className="pg-row-title" href={`/admin/courses/${courseId}/lessons/${l.number}`}>
                      {l.title}
                    </a>
                    <div className="pg-row-sub">
                      {l.has_pdf ? `${l.pdf_pages} slide` : `${l.page_count} pagine`}
                      {` · modificata il ${fmtDate(l.updated_at)}`}
                    </div>
                  </div>
                  <LessonStatusPill
                    id={l.id}
                    status={l.status}
                    editable={canWrite}
                    onChange={(s) => lessons.setData((all) => all && all.map((x) => (x.id === l.id ? { ...x, status: s } : x)))}
                  />
                  {canWrite && (
                    <button className="btn ghost icon sm" onClick={() => setToDelete(l)} aria-label={`Elimina ${l.title}`} title="Elimina">
                      <Icon name="trash" />
                    </button>
                  )}
                </div>
              ))}
          </div>
        )}
      </section>

      <section aria-labelledby="co-lab" data-testid="overview-lab">
        <div className="section-label">
          <span id="co-lab">Laboratori</span>
        </div>
        {lessons.data === null ? (
          <Loading />
        ) : labs.length === 0 ? (
          <Empty icon="flask">
            {canWrite
              ? "Ancora nessun laboratorio. Ogni lezione può averne uno: aprilo con «Laboratorio» dalla lezione, carica i file spiegati in classe e commentali."
              : "Ancora nessun laboratorio."}
          </Empty>
        ) : (
          <div className="card flush rows">
            {labs.map((l) => (
              <div key={l.id} className="pg-row co-row" data-testid="overview-lab-row">
                <span className="status-ico pg-kind-ico">
                  <Icon name="flask" />
                </span>
                <div className="grow">
                  <a className="pg-row-title" href={`/admin/courses/${courseId}/lessons/${l.number}/lab`}>
                    Laboratorio · {l.title}
                  </a>
                  <div className="pg-row-sub">
                    {l.lab!.files === 1 ? "1 file" : `${l.lab!.files} file`} · {l.lab!.comments === 1 ? "1 commento" : `${l.lab!.comments} commenti`}
                  </div>
                </div>
                <a className="link small" href={`/admin/courses/${courseId}/lessons/${l.number}`} title="Apri la lezione teorica">
                  <Icon name="notebook" /> Lezione {l.number}
                </a>
              </div>
            ))}
          </div>
        )}
      </section>

      {toDelete && (
        <Confirm
          title="Elimina la lezione"
          danger
          confirmLabel="Elimina"
          message={<>«{toDelete.title}» e tutto ciò che hai scritto a mano e in Markdown vengono eliminati.</>}
          onConfirm={async () => {
            await del(`/api/lessons/${toDelete.id}`);
            await lessons.reload();
          }}
          onClose={() => setToDelete(null)}
        />
      )}

      {settings && canWrite && (
        <Modal title="Impostazioni della materia" wide onClose={() => setSettings(false)}>
          <CourseSettings
            course={c}
            onSaved={() => {
              window.dispatchEvent(new Event("lecta:tree-changed"));
              void course.reload();
            }}
          />
        </Modal>
      )}
    </div>
  );
}
