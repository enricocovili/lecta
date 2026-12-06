// The course's dispensa, compiled in its repository (docs/REPOSITORY.md, «La dispensa»): the latest release's PDF, or the
// one in dispensa/ until there is a release. Nothing shows when the course has no repository or the repository no PDF.
import { fmtDate, fmtSize, get } from "../lib/api";
import { Icon } from "./icons";
import type { Dispensa } from "./types";
import { useApi } from "./ui";

/** What the dispensa is called: the release's name (the commit that made it), or its path in the repository. */
export function dispensaTitle(d: Dispensa): string {
  return d.title || d.file;
}

/** Where it comes from, for a tooltip: the release's tag, or the commit that last changed the file. */
export function dispensaOrigin(d: Dispensa): string {
  return d.source === "release" ? `Release ${d.version}` : `Commit ${d.version}, in ${d.title}`;
}

export function dispensaPdf(courseId: number, d: Dispensa, download = false): string {
  return `/api/courses/${courseId}/dispensa.pdf?v=${encodeURIComponent(d.id)}${download ? "&download=1" : ""}`;
}

export default function CourseDispensa({ courseId }: { courseId: number }) {
  const dispensa = useApi(() => get<Dispensa | null>(`/api/courses/${courseId}/dispensa`), [courseId]);
  const d = dispensa.data;
  if (!dispensa.error && !d) return null; // loading, or none

  return (
    <section aria-labelledby="co-dispensa" data-testid="overview-dispensa">
      <div className="section-label">
        <span id="co-dispensa">Dispensa</span>
      </div>
      <div className="card flush rows">
        {d ? (
          <div className="pg-row co-row">
            <span className="status-ico pg-kind-ico">
              <Icon name="book" />
            </span>
            <div className="grow">
              <a className="pg-row-title" href={`/admin/courses/${courseId}/dispensa`} title={dispensaOrigin(d)}>
                {dispensaTitle(d)}
              </a>
              <div className="pg-row-sub" title={dispensaOrigin(d)}>
                {[d.date && fmtDate(d.date, true), d.pages && `${d.pages} pagine`, fmtSize(d.size)]
                  .filter(Boolean)
                  .join(" · ")}
              </div>
            </div>
            <a className="btn ghost sm" href={`/admin/courses/${courseId}/dispensa`} data-testid="dispensa-open">
              <Icon name="eye" /> Apri
            </a>
            <a className="btn ghost sm" href={dispensaPdf(courseId, d, true)} data-testid="dispensa-download">
              <Icon name="download" /> Scarica
            </a>
            <a className="btn ghost icon sm" href={d.url} target="_blank" rel="noreferrer" title="Apri su Forgejo" aria-label="Apri su Forgejo">
              <Icon name="external" />
            </a>
          </div>
        ) : (
          <div className="pg-row co-row">
            <span className="status-ico pg-kind-ico">
              <Icon name="alert-circle" />
            </span>
            <div className="grow pg-row-sub">La dispensa non è disponibile ora: {dispensa.error}</div>
          </div>
        )}
      </div>
    </section>
  );
}
