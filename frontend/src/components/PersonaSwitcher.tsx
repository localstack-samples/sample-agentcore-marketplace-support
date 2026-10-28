import { useEffect, useState } from "react";
import { signIn, type Session } from "../auth";

interface Persona {
  username: string;
  name: string;
  group: string;
}

interface DemoLogins {
  password: string;
  personas: Persona[];
}

/** Demo mode only: signs in as a seeded persona with a real Cognito sign-in. */
export function useDemoLogins(): DemoLogins | undefined {
  const [logins, setLogins] = useState<DemoLogins>();
  useEffect(() => {
    fetch("/personas.json")
      .then((response) => (response.ok ? response.json() : undefined))
      .then(setLogins)
      .catch(() => setLogins(undefined));
  }, []);
  return logins;
}

export default function PersonaSwitcher({ onSwitch }: { onSwitch: (session: Session) => void }) {
  const logins = useDemoLogins();
  if (!logins) return null;
  return (
    <select
      aria-label="Switch persona"
      defaultValue=""
      onChange={async (event) => onSwitch(await signIn(event.target.value, logins.password))}
    >
      <option value="" disabled>
        Switch persona
      </option>
      {logins.personas.map((persona) => (
        <option key={persona.username} value={persona.username}>
          {persona.name} ({persona.group})
        </option>
      ))}
    </select>
  );
}
