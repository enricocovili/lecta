// Italian wording for jobs: kind names, the backend's (English) progress texts and
// the stage labels of the activity lists.
// Dependency-free on purpose: imported by the Home, the jobs list and the job page.

export interface JobLike {
  kind: string;
  status: string;
  progress: number;
  progress_text: string;
}

export interface JobStage {
  /** Short Italian name of the current stage. */
  label: string;
  /** 1-based visible step (≤ steps). */
  step: number;
  steps: number;
}

const KIND_LABEL: Record<string, string> = {
  "demo.sleep": "Job di prova",
};

export function jobKindLabel(kind: string): string {
  return KIND_LABEL[kind] ?? kind.replace(/[._]/g, " ");
}

type Rule = [RegExp, (m: RegExpMatchArray) => string];

// Every text passed to ctx.progress(...) in backend/app (pipeline/*, worker/*).
const RULES: Rule[] = [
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

/**
 * The stage a job is in, as shown above its progress bar:
 * "In coda", "Passo 2 di 3", "Completato".
 */
export function jobStage(job: JobLike): JobStage {
  const text = job.progress_text ?? "";
  const steps = 1;
  let [label, step]: [string, number] = ["", 0];
  if (!step) {
    // Unknown text: estimate the step from the progress fraction.
    step = Math.min(steps, Math.max(1, Math.ceil((job.progress || 0) * steps)));
  }
  switch (job.status) {
    case "queued":
      return { label: "In coda", step: 1, steps };
    case "succeeded":
      return { label: "Completato", step: steps, steps };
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
  return [jobKindLabel(kind)];
}

/** Italian version of the English job titles the backend generates. */
export function translateJobTitle(title: string): string {
  const rules: Rule[] = [
  ];
  for (const [re, fn] of rules) {
    const m = title.match(re);
    if (m) return fn(m);
  }
  return title;
}
