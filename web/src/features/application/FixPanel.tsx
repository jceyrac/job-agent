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
    <section className="fix" aria-labelledby="fix-title">
      <h2 id="fix-title" className="job-card__title">Needs you</h2>
      <p className="prepare__hint">{FIX_COPY.intro}</p>
      {fields.map((f) =>
        f.kind === "text" ? (
          <div key={f.key} className="fix__field">
            <label className="prepare__label" htmlFor={`fix-${f.key}`}>{f.label}</label>
            <input
              id={`fix-${f.key}`}
              className="prepare__field"
              value={values[f.key] ?? ""}
              onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
            />
          </div>
        ) : (
          <div key={f.key} className="fix__field" role="group" aria-labelledby={`fix-${f.key}-l`}>
            <span className="prepare__label" id={`fix-${f.key}-l`}>{f.label}</span>
            <p className="prepare__hint">{FIX_COPY.contactHint}</p>
            <div className="isheet__seg">
              {f.options?.map((o) => (
                <button
                  key={o.value}
                  type="button"
                  className="chip"
                  aria-pressed={values[f.key] === o.value}
                  onClick={() => setValues((v) => ({ ...v, [f.key]: o.value }))}
                >
                  {o.label}
                </button>
              ))}
            </div>
          </div>
        ),
      )}
      {message && <p className="prepare__error" role="status">{message}</p>}
      <div className="fix__actions">
        <button type="button" className="prepare__cancel" disabled={pending}
                onClick={() => send({ kind: "stop", gate_seq: run.gate?.seq ?? null })}>
          {FIX_COPY.stop}
        </button>
        <button type="button" className="prepare__start" disabled={pending || !canContinue(fields, values)}
                onClick={() => send(fixBody(run, values))}>
          {FIX_COPY.continue}
        </button>
      </div>
    </section>
  );
}
