import { useEffect, useRef, useState } from "react";
import { Minus, Plus, X } from "lucide-react";
import { stepZoom, visiblePage } from "./review";

// Full-screen CV: every page in one vertical scroll, the indicator follows the page most in view,
// pinch zoom is the browser's (touch-action allows it) with +/- buttons for a mouse.
export function PagesViewer({ pages, urlOf, startAt, onClose }: {
  pages: number[]; urlOf: (page: number) => string; startAt: number; onClose: () => void;
}) {
  const [zoom, setZoom] = useState(1);
  const [page, setPage] = useState(startAt);
  const scroller = useRef<HTMLDivElement>(null);
  const imgs = useRef<(HTMLImageElement | null)[]>([]);

  useEffect(() => {
    imgs.current[startAt - 1]?.scrollIntoView?.({ block: "start" });
  }, [startAt]);

  useEffect(() => {
    const root = scroller.current;
    if (!root || typeof IntersectionObserver === "undefined") return;
    const ratios = pages.map(() => 0);
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        const i = imgs.current.indexOf(e.target as HTMLImageElement);
        if (i >= 0) ratios[i] = e.intersectionRatio;
      }
      setPage(visiblePage(ratios));
    }, { root, threshold: [0, 0.25, 0.5, 0.75, 1] });
    imgs.current.forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, [pages, zoom]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label="CV pages">
      <div className="viewer__bar">
        <button type="button" aria-label="Close" onClick={onClose}><X size={18} aria-hidden /></button>
        <span className="viewer__page" role="status">{`Page ${page} of ${pages.length}`}</span>
        <button type="button" aria-label="Zoom out" disabled={zoom <= 1} onClick={() => setZoom(stepZoom(zoom, -1))}><Minus size={18} aria-hidden /></button>
        <button type="button" aria-label="Zoom in" disabled={zoom >= 3} onClick={() => setZoom(stepZoom(zoom, 1))}><Plus size={18} aria-hidden /></button>
      </div>
      <div className="viewer__scroll" ref={scroller}>
        <div className="viewer__pages" style={{ width: `${zoom * 100}%` }}>
          {pages.map((p, i) => (
            <img key={p} ref={(el) => { imgs.current[i] = el; }} className="viewer__img" style={{ width: "100%" }}
                 src={urlOf(p)} alt={`CV page ${p} of ${pages.length}`} />
          ))}
        </div>
      </div>
    </div>
  );
}
