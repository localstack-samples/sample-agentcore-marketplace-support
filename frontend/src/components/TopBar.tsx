import { NavLink, useNavigate } from "react-router-dom";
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
          <NavLink key={to} to={to}>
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
