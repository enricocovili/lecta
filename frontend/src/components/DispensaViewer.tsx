// The course's dispensa, read in Lecta (docs/REPOSITORY.md, «La dispensa»): its pages drawn by pdf.js as the lessons' slides
// are, read-only, with the lesson's search (Ctrl+F) over their text, and back at the page last read on this device.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { fmtDate, get } from "../lib/api";
import { dispensaPdf } from "./CourseDispensa";
import { Icon } from "./icons";
import { bringIntoView, FindBar, selectedWords, SlideMarks, useLessonFind, type PageFind } from "./lessons/FindBar";
import SlideView, { usePdfDoc, type PdfDoc } from "./lessons/SlideView";
import type { PageState } from "./lessons/useLesson";
import type { Course, Dispensa } from "./types";
import { ErrorBox, Loading, useApi } from "./ui";

const ZOOMS = [0.5, 0.67, 0.8, 1, 1.25, 1.5, 2, 3];
const lastPageKey = (courseId: number) => `lecta:dispensa:${courseId}:page`;

export default function DispensaViewer({ courseId }: { courseId: number }) {
  const course = useApi(() => get<Course>(`/api/courses/${courseId}`), [courseId]);
  const dispensa = useApi(() => get<Dispensa | null>(`/api/courses/${courseId}/dispensa`), [courseId]);
  const d = dispensa.data;
  const { doc, error: pdfError } = usePdfDoc(d ? dispensaPdf(courseId, d) : null);
  const back = `/admin/courses/${courseId}`;

  if (dispensa.error || course.error) return <Shell back={back} error={dispensa.error ?? course.error} />;
  if (dispensa.loading) return <Shell back={back} loading />;
  if (!d) return <Shell back={back} error="Questa materia non ha una dispensa: il suo repository non ha una release con un PDF, né un PDF in dispensa/." />;
  return <Reader courseId={courseId} courseName={course.data?.name ?? ""} d={d} doc={doc} pdfError={pdfError} back={back} />;
}

function Shell({ back, error, loading }: { back: string; error?: string | null; loading?: boolean }) {
  return (
    <div className="les" data-testid="dispensa-viewer">
      <header className="wsb">
        <a className="btn ghost icon wsb-back" href={back} aria-label="Torna alla materia" title="Torna alla materia">
          <Icon name="arrow-left" />
        </a>
        <span className="dsp-title">Dispensa</span>
      </header>
      <div className="dsp-scroll">{loading ? <Loading /> : <ErrorBox error={error ?? null} />}</div>
    </div>
  );
}

function Reader({ courseId, courseName, d, doc, pdfError, back }: { courseId: number; courseName: string; d: Dispensa; doc: PdfDoc | null; pdfError: string | null; back: string }) {
  const scroller = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(1);
  const [current, setCurrent] = useState(0);
  const [ratios, setRatios] = useState<number[] | null>(null);

  // The size of every page, read once (a dispensa is mostly one size, but a landscape page may be in it).
  useEffect(() => {
    if (!doc) return;
    let cancelled = false;
    Promise.all(Array.from({ length: doc.numPages }, (_, i) => doc.getPage(i + 1).then((p) => {
      const v = p.getViewport({ scale: 1 });
      return v.height / v.width;
    }))).then((r) => !cancelled && setRatios(r), () => !cancelled && setRatios(Array(doc.numPages).fill(Math.SQRT2)));
    return () => {
      cancelled = true;
    };
  }, [doc]);

  // The search sees the dispensa as a lesson whose pages are all slides, with no notes and nothing written on them.
  const pages = useMemo<PageState[]>(
    () => (ratios ?? []).map((ratio, i) => ({ id: i + 1, position: i + 1, kind: "slide", slide_page: i + 1, ratio, notes: "", ink: [], version: 0 })),
    [ratios],
  );
  const find = useLessonFind(pages, doc, current);

  const goTo = useCallback((index: number, smooth = true) => {
    document.getElementById(`dispensa-page-${index + 1}`)?.scrollIntoView({ block: "start", behavior: smooth ? "smooth" : "auto" });
  }, []);

  // Back where this device left it; the page being read is remembered as it changes.
  const restored = useRef(false);
  useLayoutEffect(() => {
    if (!ratios || restored.current) return;
    restored.current = true;
    const saved = Number(localStorage.getItem(lastPageKey(courseId)) || 0);
    if (saved > 0 && saved < ratios.length) goTo(saved, false);
  }, [ratios, courseId, goTo]);
  useEffect(() => {
    if (restored.current) localStorage.setItem(lastPageKey(courseId), String(current));
  }, [current, courseId]);

  // A zoom, or a narrower or wider window (a phone turned), keeps the page being read at the top: the pages change height,
  // and the scroll offset alone would land on another page (which would then be remembered as the last one read).
  const currentRef = useRef(current);
  currentRef.current = current;
  const zoomed = useRef(false);
  useLayoutEffect(() => {
    if (zoomed.current) goTo(currentRef.current, false);
    zoomed.current = true;
  }, [zoom, goTo]);
  const hasPages = !!ratios;
  useEffect(() => {
    const el = scroller.current;
    if (!el || !hasPages) return;
    let width = el.clientWidth;
    // Resize observers run after layout and before the intersection observers: the page under the band is still this one.
    const ro = new ResizeObserver(() => {
      if (el.clientWidth === width) return;
      width = el.clientWidth;
      goTo(currentRef.current, false);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [hasPages, goTo]);

  const show = find.show;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
        e.preventDefault();
        show(selectedWords());
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [show]);

  const total = ratios?.length ?? 0;
  const zi = ZOOMS.indexOf(zoom);
  return (
    <div className="les dsp" data-testid="dispensa-viewer">
      <header className="wsb">
        <a className="btn ghost icon wsb-back" href={back} aria-label="Torna alla materia" title="Torna alla materia">
          <Icon name="arrow-left" />
        </a>
        <span className="dsp-title" title={d.title}>
          {d.source === "release" ? d.title : `Dispensa (${d.file})`}
        </span>
        <span className="les-course muted small">{courseName}</span>
        <span className="badge wsb-ro" title={d.source === "release" ? "La release da cui viene" : "Il commit che l’ha cambiata per ultimo"}>
          {d.version}
          {d.date ? ` · ${fmtDate(d.date)}` : ""}
        </span>
        <span className="grow" />
        <a className="btn ghost" href={dispensaPdf(courseId, d, true)} data-testid="dispensa-download">
          <Icon name="download" />
          <span className="wsb-lbl">Scarica</span>
        </a>
        <a className="btn ghost icon" href={d.url} target="_blank" rel="noreferrer" title="Apri su Forgejo" aria-label="Apri su Forgejo">
          <Icon name="external" />
        </a>
      </header>
      <div className="les-tools" role="toolbar" aria-label="Lettura">
        <span className="grow" />
        <button
          type="button"
          className={`btn icon ${find.open ? "active" : ""}`}
          aria-pressed={find.open}
          onClick={() => (find.open ? find.close() : find.show())}
          aria-label="Cerca nella dispensa"
          title="Cerca nella dispensa (Ctrl+F)"
          data-testid="find-open"
        >
          <Icon name="search" />
        </button>
        <div className="btn-group les-pager">
          <button type="button" className="btn icon" onClick={() => goTo(current - 1)} disabled={current <= 0} aria-label="Pagina precedente" title="Pagina precedente">
            <Icon name="chevron-up" />
          </button>
          <PageInput current={current} total={total} onGo={goTo} />
          <button type="button" className="btn icon" onClick={() => goTo(current + 1)} disabled={current >= total - 1} aria-label="Pagina successiva" title="Pagina successiva">
            <Icon name="chevron-down" />
          </button>
        </div>
        <div className="btn-group">
          <button type="button" className="btn icon" onClick={() => setZoom(ZOOMS[zi - 1])} disabled={zi <= 0} aria-label="Riduci" title="Riduci">
            <Icon name="minus" />
          </button>
          <button type="button" className="btn les-zoom mono" onClick={() => setZoom(1)} title="Torna al 100%">
            {Math.round(zoom * 100)}%
          </button>
          <button type="button" className="btn icon" onClick={() => setZoom(ZOOMS[zi + 1])} disabled={zi >= ZOOMS.length - 1} aria-label="Ingrandisci" title="Ingrandisci">
            <Icon name="plus" />
          </button>
        </div>
      </div>
      {find.open && (
        <FindBar
          find={find}
          where={find.hit ? `pagina ${find.hit.pid}` : null}
          onClose={find.close}
          placeholder="Cerca nella dispensa"
          label="Cerca nella dispensa"
          readingText="Leggo la dispensa…"
        />
      )}
      <div className="dsp-scroll" ref={scroller} data-testid="dispensa-scroll">
        {pdfError && <div className="alert danger">Non riesco a leggere la dispensa: {pdfError}</div>}
        {!doc || !ratios ? (
          !pdfError && <Loading />
        ) : (
          <div className="dsp-pages" style={{ ["--zoom" as string]: zoom }}>
            {ratios.map((ratio, i) => (
              <DispensaPage key={i} doc={doc} index={i} ratio={ratio} zoom={zoom} scroller={scroller} find={find.byPage.get(i + 1) ?? null} onVisible={setCurrent} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/** «12 / 124»: the page being read; typing a number and Enter goes there. */
function PageInput({ current, total, onGo }: { current: number; total: number; onGo: (index: number) => void }) {
  const [typed, setTyped] = useState<string | null>(null);
  return (
    <span className="les-pageno mono dsp-pageno" data-testid="page-number">
      <input
        type="text"
        inputMode="numeric"
        aria-label="Vai alla pagina"
        value={typed ?? String(total ? current + 1 : 0)}
        style={{ width: `${String(total).length + 1}ch` }}
        onFocus={(e) => {
          setTyped(e.target.value);
          e.target.select();
        }}
        onChange={(e) => setTyped(e.target.value.replace(/\D/g, ""))}
        onBlur={() => setTyped(null)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            const n = Number(typed);
            if (n >= 1 && n <= total) onGo(n - 1);
            (e.target as HTMLInputElement).blur();
          } else if (e.key === "Escape") (e.target as HTMLInputElement).blur();
        }}
      />
      {` / ${total}`}
    </span>
  );
}

function DispensaPage({ doc, index, ratio, zoom, scroller, find, onVisible }: {
  doc: PdfDoc;
  index: number;
  ratio: number;
  zoom: number;
  scroller: RefObject<HTMLDivElement | null>;
  find: PageFind | null;
  onVisible: (index: number) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [near, setNear] = useState(index < 3);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useLayoutEffect(() => {
    if (box.current) setWidth(box.current.clientWidth);
  }, [zoom]);

  // Near the viewport → drawn; the band in the middle of the viewport → the page being read.
  useEffect(() => {
    const el = box.current;
    const root = scroller.current;
    if (!el || !root) return;
    const io = new IntersectionObserver((es) => es.forEach((e) => setNear(e.isIntersecting)), { root, rootMargin: "1400px 0px" });
    const mid = new IntersectionObserver((es) => es.forEach((e) => e.isIntersecting && onVisible(index)), { root, rootMargin: "-45% 0px -45% 0px" });
    io.observe(el);
    mid.observe(el);
    return () => {
      io.disconnect();
      mid.disconnect();
    };
  }, [scroller, index, onVisible]);

  // The occurrence being looked at is brought into view when the search moves to it.
  const seek = find?.current ? find.seek : 0;
  useEffect(() => {
    const root = scroller.current;
    if (!seek || !root) return;
    const frame = requestAnimationFrame(() => {
      const r = (box.current?.querySelector("[data-find-current]") ?? box.current)?.getBoundingClientRect();
      if (r) bringIntoView(root, r);
    });
    return () => cancelAnimationFrame(frame);
  }, [seek, scroller]);

  return (
    <div ref={box} id={`dispensa-page-${index + 1}`} className="dsp-page" style={{ aspectRatio: `${1 / ratio}` }} data-testid="dispensa-page">
      <SlideView doc={doc} pageNo={index + 1} width={width} height={width * ratio} active={near} />
      {find && <SlideMarks find={find} ratio={ratio} />}
    </div>
  );
}
