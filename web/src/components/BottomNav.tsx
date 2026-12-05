import { NavLink } from "react-router-dom";
import { Newspaper, FileText, Network, Menu } from "lucide-react";

const ITEMS = [
  { to: "/", label: "Feed", icon: Newspaper, end: true },
  { to: "/applications", label: "Applications", icon: FileText, end: false },
  { to: "/network", label: "Network", icon: Network, end: false },
  { to: "/more", label: "More", icon: Menu, end: false },
];

// The design system's BottomNav: renders the four-section nav. `className` picks
// between the mobile bottom bar and the desktop left rail.
export function BottomNav({ className }: { className: string }) {
  return (
    <nav className={className} aria-label="Primary">
      {ITEMS.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) => (isActive ? "active" : "")}
        >
          <Icon size={20} strokeWidth={1.75} aria-hidden />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
