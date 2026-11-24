import { useState, type FormEvent } from "react";
import { signIn, type Session } from "../auth";
import { useDemoLogins } from "../components/PersonaSwitcher";
import { config } from "../config";
import Logo from "../components/Logo";

export default function LoginPage({ onSignedIn }: { onSignedIn: (session: Session) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string>();
  const demo = useDemoLogins();
  const submit = async (event: FormEvent, user = username, secret = password) => {
    event.preventDefault();
    try {
      onSignedIn(await signIn(user, secret));
    } catch (problem) {
      setError((problem as Error).message);
    }
  };
  return (
    <div className="login stack">
      <div className="brand">
        <Logo />
      </div>
      <h1>StackLift Help Center</h1>
      <form className="card stack" onSubmit={submit}>
        <label className="field">
          <span>Email</span>
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
        </label>
        <label className="field">
          <span>Password</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </label>
        <button className="btn btn-primary" type="submit">
          Sign in
        </button>
        {error && <div className="error">{error}</div>}
      </form>
      {config().demoMode && demo && (
        <div className="card stack">
          <h2>Demo personas</h2>
          <div className="personas">
            {demo.personas.map((persona) => (
              <button key={persona.username} className="btn" onClick={(e) => submit(e, persona.username, demo.password)}>
                {persona.name} <span className="muted">· {persona.group}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
