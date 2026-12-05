import { useState } from "react";

export default function Accordion({ title, defaultOpen = false, onToggle, children }) {
  const [open, setOpen] = useState(defaultOpen);
  const flip = () => { setOpen(!open); onToggle?.(!open); };
  return (
    <section className="acc">
      <button type="button" className="acc-head" aria-expanded={open} onClick={flip}>
        <span>{title}</span><span className="acc-icon">{open ? "−" : "+"}</span>
      </button>
      {open && <div className="acc-body">{children}</div>}
    </section>
  );
}