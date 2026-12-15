import { useId, useLayoutEffect, useRef } from "react";

// One styled field for every Master CV editor (X4): label above (13 px / 500 / text-2),
// a 44 px input for short values, an auto-growing textarea (3 rows minimum) for long text.
export function Field({ label, value, onChange, error, long = false, placeholder }: {
  label: string; value: string; onChange: (v: string) => void; error?: string; long?: boolean; placeholder?: string;
}) {
  const id = useId();
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [value, long]);
  const common = {
    id, "aria-invalid": !!error, "aria-describedby": error ? `${id}-err` : undefined,
    className: `mfield__control${error ? " field--error" : ""}`, placeholder,
  };
  return (
    <div className="mfield">
      <label className="mfield__label" htmlFor={id}>{label}</label>
      {long
        ? <textarea ref={ref} {...common} value={value} onChange={(e) => onChange(e.target.value)} />
        : <input {...common} value={value} onChange={(e) => onChange(e.target.value)} />}
      {error && <span id={`${id}-err`} className="master__error">{error}</span>}
    </div>
  );
}
