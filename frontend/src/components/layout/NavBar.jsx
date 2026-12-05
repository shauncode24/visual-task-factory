import { NavLink } from "react-router-dom";

const ITEMS = [
  { to: "/", label: "New Run", end: true },
  { to: "/results", label: "Results" },
  { to: "/explore", label: "Explore" },
  { to: "/history", label: "History" },
];

export default function NavBar() {
  return (
    <header className="nav">
      <span className="nav-brand">Visual Task Factory</span>
      <nav className="nav-tabs">
        {ITEMS.map((i) => (
          <NavLink key={i.to} to={i.to} end={i.end} className={({ isActive }) => `nav-tab${isActive ? " active" : ""}`}>
            {i.label}
          </NavLink>
        ))}
      </nav>
    </header>
  );
}