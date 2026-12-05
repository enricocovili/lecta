// Settings → Repository Git: the Forgejo server the courses' notes are sent to (docs/REPOSITORY.md). The token is
// write-only: the page only learns whether one is stored.
import { useEffect, useState } from "react";
import { get, post, put } from "../../lib/api";
import { Icon } from "../icons";
import { toast, toastError } from "../ui";
import { SaveButton, SetCard } from "./common";

interface Repo {
  url: string;
  public_url: string;
  owner: string;
  hook_url: string;
  has_token: boolean;
}

export default function RepoSettings() {
  const [value, setValue] = useState<Repo | null>(null);
  const [token, setToken] = useState("");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  useEffect(() => {
    get<Repo>("/api/forgejo").then(setValue).catch(toastError);
  }, []);
  if (!value) return null;
  const set = (k: keyof Repo, v: string) => setValue({ ...value, [k]: v });

  const save = async (removeToken = false) => {
    setSaving(true);
    try {
      const saved = await put<Repo>("/api/forgejo", {
        url: value.url, public_url: value.public_url, owner: value.owner, hook_url: value.hook_url,
        token: removeToken ? "" : token.trim() ? token.trim() : null,
      });
      setValue(saved);
      setToken("");
      toast("Impostazioni salvate");
    } catch (e) {
      toastError(e);
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    setTesting(true);
    try {
      const r = await post<{ ok: boolean; login?: string; version?: string; error?: string }>("/api/forgejo/test");
      setResult(r.ok ? `Connesso come ${r.login} (Forgejo ${r.version})` : r.error ?? "Errore");
    } catch (e) {
      toastError(e);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="set-stack">
      <SetCard
        title="Forgejo"
        actions={
          <>
            <button className="btn" type="button" onClick={test} disabled={testing || !value.has_token} data-testid="forgejo-test">
              <Icon name={testing ? "loader" : "activity"} className={testing ? "spin" : ""} />
              Prova la connessione
            </button>
            <SaveButton onClick={() => save()} busy={saving} />
          </>
        }
      >
        <p className="muted small">
          Ogni materia può avere un repository: «Invia al repo» in una lezione vi scrive gli appunti e le slide, e le lezioni
          aggiunte al repository da altri entrano in Lecta.
        </p>
        <div className="form-grid">
          <label className="field">
            Indirizzo per Lecta <span className="hint">come il server raggiunge Forgejo, es. http://forgejo:3000</span>
            <input type="url" className="mono" value={value.url} onChange={(e) => set("url", e.target.value)} />
          </label>
          <label className="field">
            Indirizzo pubblico <span className="hint">per i link, es. https://git.esempio.it</span>
            <input type="url" className="mono" value={value.public_url} onChange={(e) => set("public_url", e.target.value)} />
          </label>
          <label className="field">
            Proprietario dei nuovi repository <span className="hint">un'organizzazione; vuoto: l'account del token</span>
            <input type="text" className="mono" value={value.owner} onChange={(e) => set("owner", e.target.value)} />
          </label>
          <label className="field">
            Indirizzo di Lecta per Forgejo{" "}
            <span className="hint">per il webhook che importa le lezioni nuove a ogni push, es. http://lecta-frontend:4321; vuoto: solo «Importa dal repo»</span>
            <input type="url" className="mono" value={value.hook_url} onChange={(e) => set("hook_url", e.target.value)} />
          </label>
          <label className="field">
            Token di accesso{" "}
            <span className="hint">{value.has_token ? "salvato: scrivine uno nuovo per sostituirlo" : "permessi: repository e utente (lettura e scrittura)"}</span>
            <input type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} placeholder={value.has_token ? "••••••••" : ""} />
          </label>
        </div>
        {value.has_token && (
          <button className="btn ghost small" type="button" onClick={() => save(true)} disabled={saving}>
            <Icon name="trash" />
            Rimuovi il token
          </button>
        )}
        {result && (
          <div className="muted small" role="status" data-testid="forgejo-result">
            {result}
          </div>
        )}
      </SetCard>
    </div>
  );
}
