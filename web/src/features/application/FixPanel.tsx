import { useState } from "react";
import { api } from "../../lib/api";
import { FIX_COPY, canContinue, decisionOutcome, fixBody, fixFields, type FixValues } from "./fix";
import type { RunView } from "./preparation";

// Board S054-Fix: only the fields the run asks for; Continue stays off until they are filled.
export function FixPanel({ jobId, run, onChanged }: {
  jobId: string;
  run: RunView;
  onChanged: () => void;
}) {
  const fields = fixFields(run);
  const [values, setValues] = useState<FixValues>({});
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function send(body: Record<string, unknown>) {
    setPending(true);
    setMessage(null);
    try {
      const r = await api.decide(jobId, body);
      const out = decisionOutcome(r.status, r.body);
      if (out.kind === "missing") setMessage("Some details are still missing.");
      else if (out.kind === "already") setMessage("Already decided, possibly on another device.");
      else if (out.kind === "error") setMessage("Couldn't save — try again.");
      if (out.kind !== "error" && out.kind !== "missing") onChanged();
    } catch {
      setMessage("Couldn't save — try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="fix" aria-label="Missing details">
      <p className="ws__note">{FIX_COPY.intro}</p>
      {fields.map((f) => {
        const empty = (values[f.key] ?? "").trim() === "";
        const bad = touched[f.key] && empty;
        return f.kind === "text" ? (
          <label key={f.key} className="fix__field prepare__label" htmlFor={`fix-${f.key}`}>
            {f.label}
            <input
              id={`fix-${f.key}`}
              className={`prepare__field fix__input${bad ? " fix__input--bad" : ""}`}
              value={values[f.key] ?? ""}
              aria-invalid={bad || undefined}
              onBlur={() => setTouched((t) => ({ ...t, [f.key]: true }))}
              onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
            />
            {bad && <span className="fix__required" role="alert">{FIX_COPY.required}</span>}
          </label>
        ) : (
          <div key={f.key} className="fix__field">
            <span className="prepare__label" id={`fix-${f.key}-l`}>{f.label}</span>
            <div className="seg" role="radiogroup" aria-labelledby={`fix-${f.key}-l`}>
              {f.options?.map((o) => (
                <button
                  key={o.value}
                  type="button"
                  role="radio"
                  aria-checked={values[f.key] === o.value}
                  className="seg__item"
                  onClick={() => setValues((v) => ({ ...v, [f.key]: o.value }))}
                >
                  {o.label}
                </button>
              ))}
            </div>
            <span className="fix__hint">{FIX_COPY.contactHint}</span>
          </div>
        );
      })}
      {message && <p className="prepare__error" role="status">{message}</p>}
      <div className="ws__bottom ws__bottom--inline">
        <button type="button" className="ws__btn" disabled={pending}
                onClick={() => send({ kind: "stop", gate_seq: run.gate?.seq ?? null })}>
          {FIX_COPY.stop}
        </button>
        <span className="ws__spacer" />
        <button type="button" className="ws__btn ws__btn--primary" disabled={pending || !canContinue(fields, values)}
                onClick={() => send(fixBody(run, values))}>
          {FIX_COPY.continue}
        </button>
      </div>
    </section>
  );
}
