import { useState } from "react";
import { Link } from "react-router-dom";
import { Check, ChevronRight, Monitor, Moon, Sun } from "lucide-react";
import { APPEARANCE_LABEL, applyToDocument, readAppearance, saveAppearance, type Appearance } from "../../lib/appearance";

type Getter = () => Storage;
const deviceStorage: Getter = () => window.localStorage;

const OPTIONS: { value: Appearance; help: string; Icon: typeof Sun }[] = [
  { value: "system", help: "Follow this device's setting", Icon: Monitor },
  { value: "light", help: "Always light", Icon: Sun },
  { value: "dark", help: "Always dark", Icon: Moon },
];

// More > Appearance (boards S055-Appearance, S055-Appearance-Dark): applies at once, no Save button.
export function AppearancePage({ getStorage = deviceStorage }: { getStorage?: Getter }) {
  // The choice lives in state: with blocked storage it holds for the session instead of snapping back to System.
  const [mode, setMode] = useState<Appearance>(() => readAppearance(getStorage));
  function choose(next: Appearance) {
    setMode(next);
    applyToDocument(next);
    saveAppearance(next, getStorage);
  }
  return (
    <div className="master">
      <Link className="master__back" to="/more">← More</Link>
      <header className="feed__header"><h1 className="feed__title">Appearance</h1></header>
      <fieldset className="appearance">
        <legend className="appearance__legend">How the app looks</legend>
        {OPTIONS.map(({ value, help, Icon }) => (
          <label key={value} className={`appearance__row${mode === value ? " appearance__row--on" : ""}`}>
            <input className="appearance__input" type="radio" name="appearance" value={value}
                   checked={mode === value} onChange={() => choose(value)} />
            <span className="appearance__dot" aria-hidden />
            <Icon size={20} aria-hidden />
            <span className="appearance__text">
              <span className="appearance__title">{APPEARANCE_LABEL[value]}</span>
              <span className="appearance__help">{help}</span>
            </span>
            {mode === value && <Check className="appearance__check" size={20} aria-hidden />}
          </label>
        ))}
      </fieldset>
      <p className="master__intro">Saved on this device only. Nothing is sent to the server.</p>
    </div>
  );
}

// The More screen's row: the current choice is its value.
export function AppearanceRow({ getStorage = deviceStorage }: { getStorage?: Getter }) {
  return (
    <Link className="mrow" to="/more/appearance">
      <span className="mrow__text"><span className="mrow__label">Appearance</span></span>
      <span className="mrow__hint">{APPEARANCE_LABEL[readAppearance(getStorage)]}</span>
      <ChevronRight size={18} aria-hidden />
    </Link>
  );
}
