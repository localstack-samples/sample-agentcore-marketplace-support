import { NavLink, useNavigate } from "react-router-dom";
import { signOut, type Session } from "../auth";
import { config } from "../config";
import PersonaSwitcher from "./PersonaSwitcher";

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
      <NavLink to="/" className="brand">
        <img src="/favicon.svg" alt="" className="brand-mark" />
        StackLift <span className="muted">{isStaff ? "Support" : "Help"}</span>
      </NavLink>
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
