import { useEffect, useRef, useState } from "react";

// The undo bar shown for ~5 s after archive/queue (FR-003/FR-004). The timer is
// started once (I8); Undo is disabled while its request is pending.
export function UndoToast({
  message,
  onUndo,
  onClose,
}: {
  message: string;
  onUndo: () => Promise<void> | void;
  onClose: () => void;
}) {
  const [pending, setPending] = useState(false);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    const t = setTimeout(() => onCloseRef.current(), 5000);
    return () => clearTimeout(t);
  }, []);

  async function handleUndo() {
    setPending(true);
    try {
      await onUndo();
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="undo-bar" role="status">
      <span>{message}</span>
      <button type="button" onClick={handleUndo} disabled={pending}>
        Undo
      </button>
    </div>
  );
}
