export interface AppConfig {
  apiUrl: string;
  region: string;
  userPoolId: string;
  webClientId: string;
  cognitoEndpoint: string;
  demoMode: boolean;
}

let loaded: AppConfig | undefined;

export async function loadConfig(): Promise<AppConfig> {
  const response = await fetch("/config.json", { cache: "no-store" });
  if (!response.ok) throw new Error("config.json is missing. Run make web or make web-dev.");
  loaded = (await response.json()) as AppConfig;
  return loaded;
}

export function config(): AppConfig {
  if (!loaded) throw new Error("Configuration is not loaded yet.");
  return loaded;
}
