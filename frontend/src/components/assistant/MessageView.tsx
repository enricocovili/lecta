// One message of the conversation: the user's request, or the assistant's turn (activity, reply,
// what it changed with the Annulla button, follow-up suggestions).
import { useState } from "react";
import { Icon } from "../icons";
import { Markdown } from "./Markdown";
import type { Message, Mode, Scope, Step } from "./types";

export interface MessageCtx {
  onAsk: (text: string, opts?: { mode?: Mode; scope?: Scope; noScope?: boolean }) => Promise<boolean> | boolean;
  onUndo: (replyId: number) => Promise<boolean>;
  /** a lab's conversation: open one of its files, and name the file a message was about */
  onFile?: (path: string) => void;
  fileName?: (fileId: number) => string | null;
  /** a lesson's question: bring the answer into the notes of the page asked about (`prev`: the question) */
  onKeep?: (m: Message, prev: Message | null) => boolean;
}

// ------------------------------------------------------------------ user

function UserMessage({ m, ctx }: { m: Message; ctx: MessageCtx }) {
  const file = m.scope.file_id != null ? (ctx.fileName?.(m.scope.file_id) ?? "File") : null;
  const sel = m.scope.selection;
  return (
    <div className="ai-msg user" data-testid="ai-message" data-role="user">
      {(sel || file) && (
        <div className="ai-scope-chip" title={file ?? undefined}>
          <Icon name={sel ? "pencil" : "code"} />
          <span>
            {file ?? "File"}
            {sel && <> · «{sel.text.replace(/\s+/g, " ").slice(0, 70)}{sel.text.length > 70 ? "…" : ""}»</>}
          </span>
        </div>
      )}
      <div className="ai-bubble">{m.content}</div>
    </div>
  );
}

// ------------------------------------------------------------------ activity

function StepIcon({ status }: { status: Step["status"] }) {
  if (status === "running") return <Icon name="loader" className="spin" />;
  if (status === "error") return <Icon name="alert-circle" className="text-danger" />;
  return <Icon name="check" className="text-ok" />;
}

function Steps({ steps, live }: { steps: Step[]; live: boolean }) {
  const [open, setOpen] = useState(false);
  if (steps.length === 0) return null;
  const failed = steps.filter((s) => s.status === "error").length;
  const expanded = live || open;
  return (
    <div className={`ai-steps ${live ? "live" : ""}`} data-testid="ai-steps">
      {live ? (
        <div className="ai-steps-head">
          <Icon name="loader" className="spin" />
          Sta lavorando · {steps.length} {steps.length === 1 ? "azione" : "azioni"}
        </div>
      ) : (
        <button type="button" className="ai-steps-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name={open ? "chevron-down" : "chevron-right"} />
          Ha fatto {steps.length} {steps.length === 1 ? "azione" : "azioni"}
          {failed > 0 && <span className="text-danger"> · {failed} non riuscit{failed === 1 ? "a" : "e"}</span>}
        </button>
      )}
      {expanded && (
        <ol className="ai-steps-list">
          {steps.map((s) => (
            <li key={s.id} className={`ai-step ${s.status}`} data-testid="ai-tool-step" data-status={s.status}>
              <StepIcon status={s.status} />
              <span className="ai-step-label">{s.label}</span>
              {s.summary && <span className="ai-step-sum">{s.summary}</span>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ what changed

const OP_LABEL: Record<string, string> = { create: "nuovo", delete: "eliminato", rename: "rinominato", comment: "commentato" };

function ChangeCard({ m, live, canUndo, ctx }: { m: Message; live: boolean; canUndo: boolean; ctx: MessageCtx }) {
  const [busy, setBusy] = useState(false);
  const c = m.change;
  if (!c || c.files.length === 0) return null;
  const undone = c.status === "undone";
  const n = c.files.length;
  const undo = async () => {
    setBusy(true);
    await ctx.onUndo(m.id);
    setBusy(false);
  };
  return (
    <div className={`ai-change ${undone ? "undone" : ""}`} data-testid="ai-change-card" data-status={c.status}>
      <div className="ai-change-head">
        <Icon name={live ? "loader" : undone ? "refresh" : "check-circle"} className={live ? "spin" : ""} />
        <strong>{live ? "Sto modificando…" : undone ? "Annullato" : n > 0 && c.files.every((f) => f.op === "comment") ? "Ho aggiunto dei commenti" : `Ho modificato ${n} file`}</strong>
        {undone && <span className="badge">ripristinato</span>}
      </div>
      <ul className="ai-change-files">
        {c.files.map((f) => (
          <li key={f.path}>
            {ctx.onFile && f.file_id != null ? (
              <button type="button" className="ai-change-link" disabled={undone} onClick={() => ctx.onFile!(f.path)} title={f.path}>
                {f.path}
              </button>
            ) : (
              <span className="ai-change-link">{f.path}</span>
            )}
            {OP_LABEL[f.op] && <span className="badge">{OP_LABEL[f.op]}</span>}
            {f.op !== "comment" && (
              <span className="ai-diff mono">
                <span className="add">+{f.added}</span> <span className="del">−{f.removed}</span>
              </span>
            )}
            {f.comments ? <span className="badge">{f.comments === 1 ? "+1 commento" : `+${f.comments} commenti`}</span> : null}
          </li>
        ))}
      </ul>
      {!live && !undone && canUndo && (
        <div className="ai-change-actions">
          <button type="button" className="btn ai-undo" data-testid="ai-undo" onClick={undo} disabled={busy}>
            <Icon name={busy ? "loader" : "history"} className={busy ? "spin" : ""} />
            Annulla
          </button>
          <span className="tiny muted">Ripristina il laboratorio com’era prima di questa risposta.</span>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ assistant

function AssistantMessage({ m, prev, last, canUndo, ctx }: { m: Message; prev: Message | null; last: boolean; canUndo: boolean; ctx: MessageCtx }) {
  const live = m.status === "streaming";
  const [kept, setKept] = useState(false);
  return (
    <div className={`ai-msg assistant ${m.status}`} data-testid="ai-message" data-role="assistant" data-status={m.status}>
      <div className="ai-avatar" aria-hidden="true">
        <Icon name="sparkles" />
      </div>
      <div className="ai-msg-body">
        <Steps steps={m.steps} live={live} />
        {m.content && <Markdown text={m.content} />}
        {live && !m.content && m.steps.length === 0 && (
          <div className="ai-typing" role="status" aria-label="L’assistente sta scrivendo">
            <span />
            <span />
            <span />
          </div>
        )}
        <ChangeCard m={m} live={live} canUndo={canUndo} ctx={ctx} />
        {ctx.onKeep && m.status === "done" && m.content.trim() && (
          <div className="ai-keep">
            <button
              type="button"
              className="btn sm"
              onClick={() => ctx.onKeep!(m, prev) && setKept(true)}
              data-testid="ai-keep"
              title="Aggiunge questa risposta in fondo agli appunti della pagina, dove puoi modificarla; Ctrl+Z la toglie"
            >
              <Icon name={kept ? "check" : "plus"} />
              {kept ? "Aggiunta agli appunti" : "Aggiungi agli appunti"}
            </button>
          </div>
        )}
        {m.status === "cancelled" && <div className="ai-note tiny muted">Interrotto.</div>}
        {m.status === "error" && (
          <div className="ai-error" role="alert">
            <Icon name="alert-circle" />
            <span className="grow">{m.error || "Qualcosa è andato storto."}</span>
            {prev && (
              <button type="button" className="btn sm" onClick={() => ctx.onAsk(prev.content, { scope: prev.scope })}>
                <Icon name="refresh" />
                Riprova
              </button>
            )}
          </div>
        )}
        {last && !live && m.suggestions.length > 0 && (
          <div className="ai-suggestions" aria-label="Suggerimenti">
            {m.suggestions.map((s) => (
              <button key={s} type="button" className="ai-chip" onClick={() => ctx.onAsk(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function MessageView({ m, prev, last, canUndo, ctx }: { m: Message; prev: Message | null; last: boolean; canUndo: boolean; ctx: MessageCtx }) {
  return m.role === "user" ? <UserMessage m={m} ctx={ctx} /> : <AssistantMessage m={m} prev={prev} last={last} canUndo={canUndo} ctx={ctx} />;
}
