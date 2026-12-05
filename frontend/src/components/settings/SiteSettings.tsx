import { SaveButton, SetCard, useSection } from "./common";

interface Site {
  title: string;
  [k: string]: unknown;
}

export default function SiteSettings() {
  const s = useSection<Site>("site");
  if (!s.value) return null;
  return (
    <div className="set-stack">
      <SetCard title="Nome" actions={<SaveButton onClick={() => s.save()} busy={s.saving} />}>
        <label className="field">
          Nome dell'app <span className="hint">nel titolo delle pagine</span>
          <input type="text" value={s.value.title} onChange={(e) => s.set("title", e.target.value)} />
        </label>
      </SetCard>
    </div>
  );
}
