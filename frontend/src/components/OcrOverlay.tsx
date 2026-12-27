import type { OcrPreview } from "../lib/types";

type Props = {
  preview: OcrPreview;
  threshold?: number;
  picked?: number[];
  /** Tapping a word selects it, to be used as a form value. */
  onToggle?: (index: number) => void;
};

/** The image Tesseract actually read (after cleanup) with a box per word; low-confidence words stand out. */
export function OcrOverlay({ preview, threshold = 60, picked = [], onToggle }: Props) {
  const low = preview.boxes.filter((b) => b.conf < threshold).length;
  return (
    <figure className="ocr-overlay" data-testid="ocr-overlay">
      <div className="ocr-canvas" style={{ aspectRatio: `${preview.width} / ${preview.height}` }}>
        <img src={preview.image} alt="Cleaned-up receipt as read by OCR" />
        {/* a shortcut for touch and mouse; with a keyboard the same values are typed in the form */}
        <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden>
          {preview.boxes.map((b, i) => (
            <rect key={i} x={b.x} y={b.y} width={b.w} height={b.h} onClick={onToggle && (() => onToggle(i))}
              className={`box${b.conf < threshold ? " low" : ""}${picked.includes(i) ? " picked" : ""}${onToggle ? " tappable" : ""}`}>
              <title>{`${b.text} (${b.conf}%)`}</title>
            </rect>
          ))}
        </svg>
      </div>
      <figcaption className="small muted">
        {preview.boxes.length} words read · {low} below {threshold}% confidence (orange)
      </figcaption>
    </figure>
  );
}
