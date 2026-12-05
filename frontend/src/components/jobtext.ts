// Italian wording for jobs: kind names, the backend's (English) progress texts and
// the "Compilazione PDF · 2 di 3" stage labels of the activity lists.
// Dependency-free on purpose: imported by the Home, the jobs list and the job page.

export interface JobLike {
  kind: string;
  status: string;
  progress: number;
  progress_text: string;
}

export interface JobStage {
  /** Short Italian name of the current stage ("Compilazione PDF"). */
  label: string;
  /** 1-based visible step (≤ steps). */
  step: number;
  steps: number;
}

const KIND_LABEL: Record<string, string> = {
  publish: "Pubblicazione",
  "index.rebuild": "Indicizzazione",
  "embeddings.benchmark": "Benchmark embeddings",
  "demo.sleep": "Job di prova",
};

export function jobKindLabel(kind: string): string {
  return KIND_LABEL[kind] ?? kind.replace(/[._]/g, " ");
}

type Rule = [RegExp, (m: RegExpMatchArray) => string];

// Every text passed to ctx.progress(...) in backend/app (pipeline/*, worker/*).
const RULES: Rule[] = [
  [/^clean build \(review markers stripped\)$/i, () => "Compilazione pulita (segni di revisione rimossi)"],
  [/^splitting chapters$/i, () => "Divisione dei capitoli"],
  [/^(\d+) chunks embedded, (\d+) chapters left$/i, (m) => `${m[1]} frammenti indicizzati, ${m[2]} capitoli rimanenti`],
  [/^step (\d+)\/(\d+)$/i, (m) => `Passo ${m[1]} di ${m[2]}`],
];

/** Translate a backend progress text; unknown texts are returned unchanged. */
export function translateProgress(text: string): string {
  const t = (text ?? "").trim();
  if (!t) return "";
  for (const [re, fn] of RULES) {
    const m = t.match(re);
    if (m) return fn(m);
  }
  return t;
}

function publishStage(text: string): [string, number] {
  const t = text.toLowerCase();
  if (t.startsWith("clean build")) return ["Compilazione PDF", 2];
  if (t.startsWith("splitting")) return ["Divisione capitoli", 3];
  return ["", 0];
}

/**
 * The stage a job is in, as shown above its progress bar:
 * "In coda · 1 di 3", "Compilazione PDF · 2 di 3", "Completato".
 */
export function jobStage(job: JobLike): JobStage {
  const text = job.progress_text ?? "";
  const steps = job.kind === "publish" ? 3 : 1;
  let [label, step] = job.kind === "publish" ? publishStage(text) : ["", 0];
  if (!step) {
    // Unknown text: estimate the step from the progress fraction.
    step = Math.min(steps, Math.max(1, Math.ceil((job.progress || 0) * steps)));
  }
  switch (job.status) {
    case "queued":
      return { label: "In coda", step: 1, steps };
    case "succeeded":
      return { label: job.kind === "publish" ? "Pubblicato" : "Completato", step: steps, steps };
    case "cancelled":
      return { label: "Annullato", step, steps };
    case "failed":
      // The red pill/bar already says it failed; the label says where.
      return { label: label || "Non riuscito", step, steps };
    default:
      return { label: label || translateProgress(text) || jobKindLabel(job.kind), step, steps };
  }
}

/** Names of the visible steps of a job kind (what `jobStage().step` counts), e.g. for a stepper. */
export function jobSteps(kind: string): string[] {
  if (kind === "publish") return ["Preparazione", "Compilazione PDF", "Divisione capitoli"];
  return [jobKindLabel(kind)];
}

/** Italian version of the English job titles the backend generates ("Publish “X”"). */
export function translateJobTitle(title: string): string {
  const rules: Rule[] = [
    [/^Publish (“.*”)$/, (m) => `Pubblicazione di ${m[1]}`],
    [/^Embedding benchmark$/, () => "Benchmark embeddings"],
    [/^Rebuild the retrieval index$/, () => "Ricostruzione dell'indice di ricerca"],
  ];
  for (const [re, fn] of rules) {
    const m = title.match(re);
    if (m) return fn(m);
  }
  return title;
}
