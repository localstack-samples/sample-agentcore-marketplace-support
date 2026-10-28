import { config } from "./config";

export interface Session {
  idToken: string;
  refreshToken: string;
  expiresAt: number;
  name: string;
  email: string;
  groups: string[];
}

const STORAGE_KEY = "stacklift.session";
const REFRESH_MARGIN_MS = 60_000;

export function currentSession(): Session | undefined {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Session) : undefined;
  } catch {
    return undefined;
  }
}

export async function signIn(username: string, password: string): Promise<Session> {
  const result = await initiateAuth("USER_PASSWORD_AUTH", { USERNAME: username, PASSWORD: password });
  return store(result.IdToken, result.RefreshToken, result.ExpiresIn);
}

export function signOut(): void {
  sessionStorage.removeItem(STORAGE_KEY);
}

export async function validIdToken(): Promise<string> {
  const session = currentSession();
  if (!session) throw new Error("Not signed in.");
  if (Date.now() < session.expiresAt - REFRESH_MARGIN_MS) return session.idToken;
  const result = await initiateAuth("REFRESH_TOKEN_AUTH", { REFRESH_TOKEN: session.refreshToken });
  return store(result.IdToken, session.refreshToken, result.ExpiresIn).idToken;
}

interface AuthResult {
  IdToken: string;
  RefreshToken: string;
  ExpiresIn: number;
}

// Calls the Cognito InitiateAuth API directly, so the app needs no AWS SDK.
async function initiateAuth(flow: string, parameters: Record<string, string>): Promise<AuthResult> {
  const { cognitoEndpoint, webClientId } = config();
  const response = await fetch(cognitoEndpoint, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-amz-json-1.1",
      "X-Amz-Target": "AWSCognitoIdentityProviderService.InitiateAuth",
    },
    body: JSON.stringify({ AuthFlow: flow, ClientId: webClientId, AuthParameters: parameters }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.message ?? "Sign-in failed.");
  return body.AuthenticationResult as AuthResult;
}

function store(idToken: string, refreshToken: string, expiresIn: number): Session {
  const claims = decodeClaims(idToken);
  const session: Session = {
    idToken,
    refreshToken,
    expiresAt: Date.now() + expiresIn * 1000,
    name: String(claims.name ?? claims.email ?? ""),
    email: String(claims.email ?? ""),
    groups: (claims["cognito:groups"] as string[] | undefined) ?? [],
  };
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  return session;
}

function decodeClaims(token: string): Record<string, unknown> {
  const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
  return JSON.parse(decodeURIComponent(escape(atob(payload))));
}
