// «Invia al repo» (docs/REPOSITORY.md): the lesson's notes and PDF go to its course's repository on Forgejo, only what
// changed since the last time. Files changed in the repository meanwhile are shown in a dialog before writing over them.
import { useCallback, useEffect, useState } from "react";
import { get, post } from "../../lib/api";
import { Icon } from "../icons";
import { Modal, toast, toastError } from "../ui";

interface RepoStatus {
  repo: string | null;
  folder?: string;
  url?: string;
  pushed_at?: string | null;
  pending?: string[];
}

interface PushResult {
  status: "pushed" | "unchanged" | "conflict";
  sent: { path: string; action: string }[];
  conflicts: { path: string; reason: string }[];
  kept: string[];
  commit_url: string | null;
  url: string;
}

const base = (p: string) => p.split("/").pop();

/** The state of the lesson in the repository and the action that sends it; `flush` saves what is still unsaved first. */
export function useRepoPush(lessonId: number, enabled: boolean, flush: () => Promise<boolean>) {
  const [status, setStatus] = useState<RepoStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState<PushResult | null>(null);

  const refresh = useCallback(() => {
    if (enabled) get<RepoStatus>(`/api/lessons/${lessonId}/repo`).then(setStatus).catch(() => setStatus(null));
  }, [lessonId, enabled]);
  useEffect(refresh, [refresh]);

  const send = useCallback(
    async (force = false) => {
      setBusy(true);
      try {
        if (!(await flush())) throw new Error("Non riesco a salvare la lezione: riprova quando torna la connessione");
        const r = await post<PushResult>(`/api/lessons/${lessonId}/repo/push`, { force });
        if (r.status === "conflict") {
          setConflict(r);
        } else if (r.status === "pushed") {
          setConflict(null);
          toast(`Inviato al repo: ${r.sent.map((s) => base(s.path)).join(", ")}`);
        } else {
          toast(r.kept.length ? `Niente di nuovo da inviare (${r.kept.map(base).join(", ")}: modificato nel repository, lasciato com'è)` : "Niente di nuovo da inviare");
        }
      } catch (e) {
        toastError(e);
      } finally {
        setBusy(false);
        refresh();
      }
    },
    [lessonId, flush, refresh],
  );

  const visible = enabled && !!status?.repo;
  const pending = status?.pending?.length ?? 0;
  const title = !status?.repo
    ? ""
    : `Invia appunti e slide a ${status.repo}${status.pushed_at ? "" : " (mai inviata)"}${pending ? ` · da inviare: ${status.pending!.join(", ")}` : " · tutto inviato"}`;

  const dialog = conflict && (
    <Modal
      title="Modificato nel repository"
      onClose={() => setConflict(null)}
      actions={
        <>
          <button className="btn" onClick={() => setConflict(null)}>
            Annulla
          </button>
          <button className="btn danger" disabled={busy} onClick={() => void send(true)} data-testid="repo-push-force">
            Invia comunque
          </button>
        </>
      }
    >
      <div className="stack">
        <div>Dopo l'ultimo invio qualcuno ha cambiato questi file nel repository: inviando, le loro modifiche vengono sostituite (restano nella cronologia di Forgejo).</div>
        <ul>
          {conflict.conflicts.map((c) => (
            <li key={c.path}>
              <code>{c.path}</code> — {c.reason}
            </li>
          ))}
        </ul>
        <a href={conflict.url} target="_blank" rel="noreferrer">
          Guarda la cartella su Forgejo
        </a>
      </div>
    </Modal>
  );

  return { visible, busy, pending, title, send, dialog, url: status?.url };
}

export function RepoPushButton({ push, className = "" }: { push: ReturnType<typeof useRepoPush>; className?: string }) {
  if (!push.visible) return null;
  return (
    <button type="button" className={`btn ghost ${className}`} disabled={push.busy} onClick={() => void push.send()} title={push.title} data-testid="repo-push">
      <Icon name={push.busy ? "loader" : "upload"} className={push.busy ? "spin" : ""} />
      <span className="wsb-lbl">Invia al repo{push.pending ? " •" : ""}</span>
    </button>
  );
}
