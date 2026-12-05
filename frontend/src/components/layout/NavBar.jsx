import { NavLink } from "react-router-dom";

const ITEMS = [
  { to: "/", label: "New Run", end: true },
  { to: "/results", label: "Results" },
  { to: "/explore", label: "Explore" },
  { to: "/history", label: "History" },
];

export default function NavBar() {
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex max-w-6xl items-center gap-10 px-6 py-4">
        <span className="text-lg font-semibold">Visual Task Factory</span>
        <nav className="flex gap-6">
          {ITEMS.map((i) => (
            <NavLink key={i.to} to={i.to} end={i.end}
              className={({ isActive }) =>
                `pb-1 text-sm font-medium ${isActive ? "border-b-2 border-accent text-ink" : "text-muted hover:text-ink"}`}>
              {i.label}
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  );
}