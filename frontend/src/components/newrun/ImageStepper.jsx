import { useState } from "react";
import { SUBTYPE, FACTOR } from "../../lib/labels";

/**
 * The newest images of a run, one at a time, with arrows to move between them.
 * `images` is newest first. Left goes to an older image, right to a newer one. It follows the
 * newest image until the user steps back; then it stays on the chosen image while new ones
 * arrive, until they step forward to the newest again.
 */
export default function ImageStepper({ images }) {
  const [pinned, setPinned] = useState(null); // scene id being looked at, null = follow newest
  const found = pinned ? images.findIndex((x) => x.scene_id === pinned) : -1;
  const at = found < 0 ? 0 : found;
  const shown = images[at];
  const older = images[at + 1];
  const newer = images[at - 1];
  const goOlder = () => older && setPinned(older.scene_id);
  const goNewer = () => newer && setPinned(at - 1 === 0 ? null : newer.scene_id);
  const onKey = (e) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); goOlder(); }
    if (e.key === "ArrowRight") { e.preventDefault(); goNewer(); }
  };
  if (!shown?.image_url) return <p className="cap muted">No images yet.</p>;
  return (
    <div className="stepper" onKeyDown={onKey}>
      <div className="frame" tabIndex={0} aria-label="Image viewer. Use the left and right arrow keys to move between images.">
        <img src={shown.image_url} alt={`${SUBTYPE[shown.subtype] ?? shown.subtype}, ${FACTOR[shown.factor] ?? shown.factor}`} />
        <button type="button" className="step prev" onClick={goOlder} disabled={!older} aria-label="Older image" title="Older image">‹</button>
        <button type="button" className="step next" onClick={goNewer} disabled={!newer} aria-label="Newer image" title="Newer image">›</button>
      </div>
      <p className="cap muted" aria-live="polite">
        {SUBTYPE[shown.subtype] ?? shown.subtype} · {FACTOR[shown.factor] ?? shown.factor}
      </p>
      <p className="cap muted step-count">
        Image {images.length - at} of {images.length}{at === 0 ? " (newest)" : ""}
        {at > 0 && <button type="button" className="linklike" onClick={() => setPinned(null)}>Back to newest</button>}
      </p>
    </div>
  );
}
