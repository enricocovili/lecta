import { SetCard } from "./common";

/** How to back up the whole server (admins only). */
export default function BackupSettings() {
  return (
    <div className="set-stack">
      <SetCard title="Backup completo e ripristino">
        <p className="set-help" style={{ color: "var(--fg)" }}>
          Per un backup completo (database, slide e file caricati, segreti) usa gli script del repository sul server:
        </p>
        <pre className="small">{`scripts/backup.sh              # → backups/lecta-YYYYmmdd-HHMM.tar.gz
scripts/restore.sh <archivio>  # ferma lo stack, ripristina DB e volumi, lo riavvia`}</pre>
        <p className="set-help">
          L'archivio contiene il dump di Postgres e i volumi <code>app-data</code> e <code>secrets</code> (lì c'è la chiave che cifra le tue chiavi API: conservalo al
          sicuro). Vedi docs/DEPLOY.md → Backup and restore.
        </p>
      </SetCard>
    </div>
  );
}
