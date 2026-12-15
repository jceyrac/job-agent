import { useEffect, useRef } from "react";
import type { MasterContent } from "./masterCvView";
import { editEntry, fieldKind, type ListKey } from "./sectionEditor";
import { Field } from "./Field";

// One-item sheet (boards S052F-Item / -Competency / -Education): bottom sheet on a phone,
// 440 px side panel on desktop. Edits go to the page draft; Done only closes the sheet.
export function ItemSheet({ draft, listKey, index, error, onChange, onRemove, onClose, onUse }: {
  draft: MasterContent; listKey: ListKey; index: number; error?: string;
  onChange: (c: MasterContent) => void; onRemove: () => void; onClose: () => void;
  onUse?: (to: "always" | "optional") => void;
}) {
  const item = ((draft[listKey] ?? []) as { label: string; text: string }[])[index];
  const doneRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  if (!item) return null;
  const edu = listKey === "education" || listKey === "optional_education";
  return (
    <div className="isheet-backdrop">
      <button type="button" className="isheet-scrim" aria-label="Close" tabIndex={-1} onClick={onClose} />
      <div className="isheet" role="dialog" aria-modal="true" aria-label="Edit item">
        <div className="isheet__body">
          <Field label="Label" value={item.label} error={error}
                 onChange={(v) => onChange(editEntry(draft, listKey, index, { label: v }))} />
          <Field label={listKey === "competencies" ? "Skills" : "Details"} value={item.text}
                 long={fieldKind(listKey, "text") === "textarea"}
                 onChange={(v) => onChange(editEntry(draft, listKey, index, { text: v }))} />
          {edu && onUse && (
            <div className="mfield">
              <span className="mfield__label" id="isheet-use">Used in</span>
              <div className="isheet__seg" role="group" aria-labelledby="isheet-use">
                <button type="button" aria-pressed={listKey === "education"} onClick={() => onUse("always")}>In every CV</button>
                <button type="button" aria-pressed={listKey === "optional_education"} onClick={() => onUse("optional")}>If relevant</button>
              </div>
            </div>
          )}
        </div>
        <div className="isheet__footer">
          <button type="button" className="isheet__remove" onClick={onRemove}>Remove</button>
          <button type="button" ref={doneRef} className="master__save" onClick={onClose}>Done</button>
        </div>
      </div>
    </div>
  );
}
