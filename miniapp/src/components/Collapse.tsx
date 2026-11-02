import { useState, type ReactNode } from "react";

export function Collapse({ title, children, defaultOpen = true }: { title: string; children: ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="card stack">
      <button className="collapse-summary" type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        <h2>{title}</h2>
        <span className="muted">{open ? "Свернуть" : "Развернуть"}</span>
      </button>
      {open ? <div className="stack">{children}</div> : null}
    </section>
  );
}
