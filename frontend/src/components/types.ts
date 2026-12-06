export interface Course {
  id: number;
  name: string;
  slug: string;
  academic_year: string | null;
  language: string;
  tags: string[];
  description: string | null;
  repo?: string | null; // "owner/name" on Forgejo (docs/REPOSITORY.md)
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

export interface TreeCourse {
  id: number;
  name: string;
  slug: string;
  /** ok | wip */
  status?: string;
  owner_id?: number | null;
  owner?: string | null;
  /** The user may change it (and add lessons to it). */
  can_write?: boolean;
}

/** A course's dispensa as it is now in its repository (docs/REPOSITORY.md, «La dispensa»). */
export interface Dispensa {
  id: string; // the version, for the PDF's address (dispensa.pdf?v=id)
  source: "release" | "branch";
  version: string; // the release's tag, or the short commit
  title: string;
  date: string | null;
  size: number;
  pages: number | null; // from the release's notes, when they say it
  file: string;
  url: string; // on Forgejo
}
