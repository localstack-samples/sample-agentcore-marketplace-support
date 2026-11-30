// Deploy settings. Each one is read from an environment variable of the same name in
// upper case (for example ENABLE_STOP_SESSION=true), so `make deploy` stays the only entry point.

export type Target = "aws" | "localstack";

export interface Config {
  target: Target;
  region: string;
  project: string;
  /** LocalStack gateway as seen from this machine. Used only when target is localstack. */
  localstackEndpoint: string;
  /** Fixed CloudFront distribution ID on LocalStack, so the web app has a stable URL. */
  localstackSiteName: string;
  modelId: string;
  openaiBaseUrl: string;
  runtimeIdleTimeout: number;
  runtimeMaxLifetime: number;
  invokerMaxConcurrency: number;
  notificationEmail: string;
  /** Persona switcher in the web app. Unset means on for LocalStack and off for AWS. */
  demoMode: boolean;
  logRetentionDays: number;
  enableLongTermMemory: boolean;
  enableSpecialistAgent: boolean;
  enableStopSession: boolean;
}

function text(name: string, fallback: string): string {
  const value = process.env[name];
  return value === undefined || value === "" ? fallback : value;
}

function number(name: string, fallback: number): number {
  const value = Number(text(name, String(fallback)));
  if (!Number.isFinite(value)) throw new Error(`${name} must be a number`);
  return value;
}

function flag(name: string, fallback: boolean): boolean {
  const value = text(name, String(fallback)).toLowerCase();
  if (!["true", "false", "1", "0"].includes(value)) throw new Error(`${name} must be true or false`);
  return value === "true" || value === "1";
}

export function loadConfig(): Config {
  const target = text("TARGET", "localstack");
  if (target !== "aws" && target !== "localstack") throw new Error("TARGET must be aws or localstack");
  return {
    target,
    region: text("AWS_REGION", "us-east-1"),
    project: text("PROJECT", "stacklift-support"),
    localstackEndpoint: text("LOCALSTACK_ENDPOINT", "http://localhost.localstack.cloud:4566"),
    localstackSiteName: text("LOCALSTACK_SITE_NAME", "agentcore"),
    modelId: text("MODEL_ID", "google/gemini-3.8-flash"),
    openaiBaseUrl: text("OPENAI_BASE_URL", "https://openrouter.ai/api/v1"),
    runtimeIdleTimeout: number("RUNTIME_IDLE_TIMEOUT", 300),
    runtimeMaxLifetime: number("RUNTIME_MAX_LIFETIME", 900),
    invokerMaxConcurrency: number("INVOKER_MAX_CONCURRENCY", 3),
    notificationEmail: text("NOTIFICATION_EMAIL", ""),
    // Demo mode publishes the persona password with the site, so it stays off on AWS unless asked for.
    demoMode: flag("DEMO_MODE", target === "localstack"),
    logRetentionDays: number("LOG_RETENTION_DAYS", 7),
    enableLongTermMemory: flag("ENABLE_LONG_TERM_MEMORY", false),
    enableSpecialistAgent: flag("ENABLE_SPECIALIST_AGENT", false),
    enableStopSession: flag("ENABLE_STOP_SESSION", false),
  };
}
