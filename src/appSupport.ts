export interface SteamAppLaunchDetails {
  appid: number;
  displayName?: string;
  shortcutExe?: string;
}

export function protonBindingWarning(details: SteamAppLaunchDetails): string | null {
  const shortcutExe = details.shortcutExe?.trim();
  if (!shortcutExe) return null;

  const lower = shortcutExe.toLowerCase();
  const looksNativeLinux =
    lower.endsWith(".x86_64") ||
    lower.endsWith(".x86") ||
    lower.endsWith(".sh") ||
    lower.includes("/linux") ||
    (!lower.endsWith(".exe") && !lower.endsWith(".bat"));

  if (!looksNativeLinux) return null;

  const name = details.displayName ? `${details.displayName} ` : "";
  return `${name}appears to launch a native Linux executable. Force Proton in Steam Properties > Compatibility, then bind the trainer again.`;
}
