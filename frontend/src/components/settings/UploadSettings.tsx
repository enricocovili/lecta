import { NumberField, SaveButton, SetCard, useSection } from "./common";

interface Uploads {
  max_file_mb: number;
  [k: string]: unknown;
}

export function UploadSettings() {
  const s = useSection<Uploads>("uploads");
  if (!s.value) return null;
  return (
    <SetCard title="Limiti dei file" actions={<SaveButton onClick={() => s.save()} busy={s.saving} />}>
      <div className="form-grid">
        <NumberField label="Dimensione massima delle slide di una lezione (MB)" value={s.value.max_file_mb} min={1} onChange={(v) => s.set("max_file_mb", v)} />
      </div>
    </SetCard>
  );
}
