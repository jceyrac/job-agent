import { useEffect, useRef, useState } from "react";
import { api } from "../../lib/api";

// Note editor (US4, FR-009): save a note without changing status or history.
export function NoteEditor({
  jobId,
  note,
  onDirtyChange,
}: {
  jobId: string;
  note: string | null;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [value, setValue] = useState(note ?? "");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const dirty = value !== (note ?? "");
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;

  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);

  async function save() {
    setSaving(true);
    try {
      await api.setNote(jobId, value);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="note-editor">
      <textarea
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder="Add a note…"
        rows={3}
      />
      <div className="note-editor__actions">
        <button type="button" className="button-primary" disabled={!dirty || saving} onClick={save}>
          {saving ? "Saving…" : "Save note"}
        </button>
        {saved && <span className="note-editor__saved">Saved</span>}
      </div>
    </div>
  );
}
