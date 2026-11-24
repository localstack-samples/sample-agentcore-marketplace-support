import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { signOut, type Session } from "../auth";
import { config } from "../config";
import PersonaSwitcher from "./PersonaSwitcher";
import Logo from "./Logo";

interface Props {
  session: Session;
  isStaff: boolean;
  onSessionChange: (session: Session | undefined) => void;
}

export default function TopBar({ session, isStaff, onSessionChange }: Props) {
  const navigate = useNavigate();
  const section = currentSection(useLocation().pathname);
  const links = isStaff
    ? [["/console", "Support console"], ["/ops", "Ops dashboard"]]
    : [["/orders", "My orders"], ["/tickets", "My tickets"]];
  return (
    <header className="topbar">
      <div className="brand-group">
        <NavLink to="/" className="brand">
          <Logo />
        </NavLink>
        <span className="brand-area">{isStaff ? "Support" : "Help"}</span>
      </div>
      <nav>
        {links.map(([to, label]) => (
          <NavLink key={to} to={to} className={() => (section.startsWith(to) ? "active" : "")}>
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="who">
        {config().demoMode && (
          <PersonaSwitcher
            onSwitch={(next) => {
              onSessionChange(next);
              navigate("/");
            }}
          />
        )}
        <span>{session.name}</span>
        <button
          className="btn"
          onClick={() => {
            signOut();
            onSessionChange(undefined);
          }}
        >
          Sign out
        </button>
      </div>
    </header>
  );
}

/** The big-screen trace is part of the support console, so its tab stays active there. */
function currentSection(pathname: string): string {
  return pathname.startsWith("/trace") ? "/console" : pathname;
}
