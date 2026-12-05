export interface Course {
  id: number;
  name: string;
  slug: string;
  academic_year: string | null;
  language: string;
  tags: string[];
  description: string | null;
  created_at: string;
  updated_at: string;
  owner_id?: number | null;
  /** The owner's username. */
  owner?: string | null;
  /** The user may change it: otherwise the course and its lessons are read-only. */
  can_write?: boolean;
  /** The lesson last written in (`/api/courses`), when the user may see the course's lessons. */
  last_lesson?: { number: number; title: string; status: string } | null;
}

export interface Job {
  id: number;
  kind: string;
  title: string;
  status: string;
  priority: number;
  progress: number;
  progress_text: string;
  error: string | null;
  result: Record<string, unknown> | null;
  attempts: number;
  course_id: number | null;
  parent_id: number | null;
  cost_usd: number;
  tokens_in: number;
  tokens_out: number;
  cancel_requested: boolean;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  finished_at: string | null;
  payload?: Record<string, unknown>;
  logs?: JobLogEntry[];
}

export interface JobLogEntry {
  id: number;
  ts: string;
  level: string;
  message: string;
  /** Structured details: stage, task, item (page/file), figure, attempt, kind, audit_id, provider, model, … */
  context?: Record<string, unknown> | null;
}

export interface TreeCourse {
  id: number;
  name: string;
  slug: string;
  /** ok | working | error */
  status?: string;
  owner_id?: number | null;
  owner?: string | null;
  /** The user may change it (and add lessons to it). */
  can_write?: boolean;
}
