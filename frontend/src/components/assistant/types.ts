// Shapes of the assistants' API (docs/LESSONS.md, docs/LABS.md).

export interface Hunk {
  from_line: number;
  to_line: number;
}

export interface ChangedFile {
  path: string;
  op: "modify" | "create" | "delete" | "rename" | "comment";
  added: number;
  removed: number;
  hunks: Hunk[];
  /** a lab's file (the lab assistant), and the comments it added there */
  file_id?: number;
  comments?: number;
}

export interface Step {
  id: string;
  name: string;
  label: string;
  status: "ok" | "error" | "running";
  summary?: string | null;
}

export interface ChangeInfo {
  status: "applied" | "undone";
  files: ChangedFile[];
}

export type Mode = "ask" | "edit" | "explain";

export interface SelectionScope {
  from_line: number;
  to_line?: number;
  text: string;
}

export interface Scope {
  /** the lab file being looked at (a lab's conversation) */
  file_id?: number | null;
  /** the lesson's page asked about (a lesson's conversation) */
  page_id?: number | null;
  /** the area of that page asked about: x0, y0, x1, y1 in page widths */
  region?: number[];
  selection?: SelectionScope;
  mode?: Mode;
}

export interface Message {
  id: number;
  role: "user" | "assistant";
  status: "streaming" | "done" | "error" | "cancelled" | string;
  content: string;
  scope: Scope;
  steps: Step[];
  change: ChangeInfo | null;
  suggestions: string[];
  error: string | null;
  cost_usd?: number;
  created_at?: string;
}

export interface SessionInfo {
  id: number;
  title: string;
  created_at?: string;
  updated_at?: string;
}
