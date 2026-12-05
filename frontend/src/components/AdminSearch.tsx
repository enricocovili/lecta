import { useEffect, useRef, useState } from "react";
import { get } from "../lib/api";
import { Icon } from "./icons";
import { Empty, ErrorBox, Loading } from "./ui";

/** `GET /api/search`: courses and lessons by title, and the pages whose notes match. */
interface Result {
  titles: { type: "course" | "lesson"; id: number; course_id?: number; number?: number; title: string; course_name?: string }[];
  notes: { course_id: number; course_name: string; lesson_id: number; number: number; title: string; page: number; snippet: string }[];
}

const titleHref = (t: Result["titles"][number]) => (t.type === "course" ? `/admin/courses/${t.id}` : `/admin/courses/${t.course_id}/lessons/${t.number}`);

/** The backend marks matches as <<term>>; fragments are joined with "...". */
function Snippet({ text }: { text: string }) {
  const flat = text.replace(/\s+/g, " ").trim();
  const parts = flat.split(/(<<.*?>>)/g);
  return (
    <code className="sch-snippet-text">
      {parts.map((p, i) => (p.startsWith("<<") ? <mark key={i}>{p.slice(2, -2)}</mark> : <span key={i}>{p}</span>))}
    </code>
  );
}

export default function AdminSearch() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Result | null>(null);
  const [done, setDone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const seq = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const run = async (query: string) => {
    const s = ++seq.current;
    if (!query.trim()) {
      setRes(null);
      setDone("");
      history.replaceState(null, "", location.pathname);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const r = await get<Result>(`/api/search?q=${encodeURIComponent(query)}`);
      if (s !== seq.current) return;
      setRes(r);
      setDone(query);
      history.replaceState(null, "", `?q=${encodeURIComponent(query)}`);
    } catch (e) {
      if (s === seq.current) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (s === seq.current) setLoading(false);
    }
  };

  useEffect(() => {
    const initial = new URLSearchParams(location.search).get("q");
    if (initial) {
      setQ(initial);
      run(initial);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Live results while typing (debounced); Enter searches right away.
  const onType = (v: string) => {
    setQ(v);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => run(v), 350);
  };

  const total = res ? res.titles.length + res.notes.length : 0;

  return (
    <div className="sch-page">
      <div className="page-head">
        <h1>Cerca</h1>
      </div>
      <form
        className="sch-form"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (timer.current) clearTimeout(timer.current);
          run(q);
        }}
      >
        <Icon name="search" className="sch-form-ico" />
        <input
          type="search"
          aria-label="Cerca negli appunti"
          value={q}
          onChange={(e) => onType(e.target.value)}
          placeholder="Cerca negli appunti, nelle materie e nelle lezioni"
          autoFocus
        />
        {loading ? <Icon name="loader" className="spin sch-form-busy" /> : null}
        <button className="btn primary" type="submit">
          Cerca
        </button>
      </form>
      {!res && (
      <p className="sch-hint">
        Cerca nei nomi delle materie, nei titoli delle lezioni e negli appunti scritti sulle pagine. Prova per esempio <code>teorema di Lagrange</code>.
      </p>
      )}
      <ErrorBox error={error} />
      {loading && !res && <Loading text="Cerco…" />}
      {res && total === 0 && (
        <Empty icon="search">
          Nessun risultato per <strong>{done}</strong>.
        </Empty>
      )}
      {res && total > 0 && (
        <div className="sch-results">
          {res.titles.length > 0 && (
            <section>
              <div className="section-label">
                <span>
                  Materie e lezioni <span className="mono">· {res.titles.length}</span>
                </span>
              </div>
              <div className="card flush rows">
                {res.titles.map((t) => (
                  <a
                    key={`${t.type}${t.id}`}
                    className="sch-row"
                    href={titleHref(t)}
                  >
                    <Icon name={t.type === "course" ? "folder" : "notebook"} />
                    <span className="grow sch-row-main">
                      <span className={t.type === "course" ? "sch-course" : "sch-title"}>{t.title}</span>
                      <span className="small muted">{t.type === "course" ? "Materia" : `Lezione ${t.number} · ${t.course_name ?? ""}`}</span>
                    </span>
                    <Icon name="chevron-right" className="sch-chev" />
                  </a>
                ))}
              </div>
            </section>
          )}
          <section>
            <div className="section-label">
              <span>
                Negli appunti <span className="mono">· {res.notes.length}</span>
              </span>
            </div>
            {res.notes.length === 0 ? (
              <div className="muted small">Nessuna corrispondenza negli appunti.</div>
            ) : (
              <div className="card flush rows">
                {res.notes.map((n) => (
                  <a key={`${n.lesson_id}:${n.page}`} className="sch-hit" href={`/admin/courses/${n.course_id}/lessons/${n.number}`}>
                    <span className="sch-hit-head">
                      <span className="grow sch-row-main">
                        <span className="sch-title">{n.title}</span>
                        <span className="small muted sch-hit-meta">
                          <Icon name="folder" /> {n.course_name}
                          <span className="faint">·</span>
                          <span>Lezione {n.number}</span>
                        </span>
                      </span>
                      <span className="sch-open">
                        Apri <Icon name="arrow-right" />
                      </span>
                    </span>
                    <span className="sch-snippet">
                      <span className="sch-ln mono" aria-label={`pagina ${n.page}`}>
                        p. {n.page}
                      </span>
                      <Snippet text={n.snippet} />
                    </span>
                  </a>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
