export interface AutoSearchDetails {
  strDisplayName?: string;
}

export interface RefreshIndexResultDetails {
  ok: boolean;
  cached: boolean;
  entries: number;
  error?: string;
}

const EDITION_SUFFIXES = [
  /\s+deluxe edition$/i,
  /\s+ultimate edition$/i,
  /\s+standard edition$/i,
  /\s+complete edition$/i,
  /\s+digital deluxe edition$/i,
];

export function autoSearchQueryFromAppDetails(details: AutoSearchDetails): string | null {
  let name = details.strDisplayName?.trim() ?? "";
  for (const suffix of EDITION_SUFFIXES) {
    name = name.replace(suffix, "");
  }
  name = name.trim();
  return name.length >= 2 ? name : null;
}

export function shouldAutoSearchApp(appid: number | null, searchedAppid: number | null): boolean {
  return appid !== null && searchedAppid !== appid;
}

export function resolveActiveAppId(routeAppid: number | undefined, liveAppid: number | null): number | null {
  return routeAppid ?? liveAppid ?? null;
}

export function autoSearchFailureState(hasLocalTrainer: boolean, errorMessage: string) {
  if (hasLocalTrainer) {
    return {
      status: "idle" as const,
      message: "Trainer search is unavailable. Showing downloaded trainer information for this game.",
    };
  }
  return {
    status: "error" as const,
    message: errorMessage,
  };
}

export function refreshIndexFailureState(
  hasLocalIndex: boolean,
  localIndexMessage: string,
  errorMessage: string,
) {
  if (hasLocalIndex) {
    return {
      status: "idle" as const,
      message: localIndexMessage,
    };
  }
  return {
    status: "error" as const,
    message: errorMessage,
  };
}

export function refreshIndexResultState(
  result: RefreshIndexResultDetails,
  successMessage: string,
  localIndexMessage: string,
  fallbackErrorMessage: string,
) {
  if (result.ok) {
    return {
      status: "idle" as const,
      message: successMessage,
    };
  }
  return refreshIndexFailureState(
    Boolean(result.cached && result.entries > 0),
    localIndexMessage,
    result.error ?? fallbackErrorMessage,
  );
}
