export type LaunchOptionType = "env" | "pre_cmd" | "flag_args";

export interface LaunchOption {
  type: LaunchOptionType;
  key: string;
  value?: string;
}

const TRAINER_KEYS = new Set(["PROTON_REMOTE_DEBUG_CMD", "PRESSURE_VESSEL_FILESYSTEMS_RW"]);

function splitCommand(input: string): string[] {
  const tokens: string[] = [];
  let current = "";
  let quote: "'" | '"' | null = null;

  for (let i = 0; i < input.length; i += 1) {
    const char = input[i];
    if (char === "\\" && quote !== "'" && i + 1 < input.length) {
      current += char + input[i + 1];
      i += 1;
      continue;
    }
    if ((char === "'" || char === '"') && !quote) {
      quote = char;
      current += char;
      continue;
    }
    if (char === quote) {
      quote = null;
      current += char;
      continue;
    }
    if (/\s/.test(char) && !quote) {
      if (current) {
        tokens.push(current);
        current = "";
      }
      continue;
    }
    current += char;
  }

  if (current) tokens.push(current);
  return tokens;
}

function stripOuterQuotes(value: string): string {
  if (
    (value.startsWith('"') && value.endsWith('"')) ||
    (value.startsWith("'") && value.endsWith("'"))
  ) {
    return value.slice(1, -1);
  }
  return value;
}

function quote(value: string): string {
  if (/^[A-Za-z0-9_./:-]+$/.test(value)) {
    return value;
  }
  return `"${value.replaceAll("\\", "\\\\").replaceAll('"', '\\"')}"`;
}

function quoteOption(option: LaunchOption): string {
  if (TRAINER_KEYS.has(option.key)) {
    return `"${option.value ?? ""}"`;
  }
  return quote(option.value ?? "");
}

function dirname(path: string): string {
  const normalized = path.replaceAll("\\", "/");
  const index = normalized.lastIndexOf("/");
  return index <= 0 ? "." : normalized.slice(0, index);
}

function escapeTrainerPath(path: string): string {
  return path.replaceAll("\\", "\\\\").replace(/(['"])/g, "\\$1");
}

export function parseLaunchOptions(input: string): LaunchOption[] {
  const [beforeCommandRaw, afterCommandRaw = ""] = input.split("%command%");
  const beforeTokens = splitCommand(beforeCommandRaw.trim());
  const afterTokens = splitCommand(afterCommandRaw.trim());
  const parsed: LaunchOption[] = [];

  for (const token of beforeTokens) {
    const envMatch = token.match(/^([A-Za-z_][A-Za-z0-9_]*)=(.*)$/);
    if (envMatch) {
      parsed.push({
        type: "env",
        key: envMatch[1],
        value: stripOuterQuotes(envMatch[2]),
      });
    } else {
      parsed.push({ type: "pre_cmd", key: token });
    }
  }

  for (let index = 0; index < afterTokens.length; index += 1) {
    const key = afterTokens[index];
    const next = afterTokens[index + 1];
    if (key.startsWith("--") && next && !next.startsWith("-")) {
      parsed.push({ type: "flag_args", key, value: next });
      index += 1;
    } else {
      parsed.push({ type: "flag_args", key });
    }
  }

  return parsed;
}

export function stringifyLaunchOptions(options: LaunchOption[]): string {
  const env = options
    .filter((option) => option.type === "env")
    .map((option) => `${option.key}=${quoteOption(option)}`);
  const preCommand = options.filter((option) => option.type === "pre_cmd").map((option) => option.key);
  const flags = options
    .filter((option) => option.type === "flag_args")
    .map((option) => (option.value ? `${option.key} ${option.value}` : option.key));

  const result = [...env, ...preCommand, "%command%", ...flags].join(" ").trim();
  return result === "%command%" ? "" : result;
}

export function bindTrainerLaunchOptions(currentOptions: string, trainerPath: string): string {
  const options = parseLaunchOptions(currentOptions).filter((option) => !TRAINER_KEYS.has(option.key));
  const escapedTrainerPath = escapeTrainerPath(trainerPath);
  const trainerDir = escapedTrainerPath.replace(/\/[^/]+$/, "");

  options.push({
    type: "env",
    key: "PROTON_REMOTE_DEBUG_CMD",
    value: `'${escapedTrainerPath}'`,
  });
  options.push({
    type: "env",
    key: "PRESSURE_VESSEL_FILESYSTEMS_RW",
    value: trainerDir,
  });

  return stringifyLaunchOptions(options);
}

export function trainerPathFromLaunchOptions(options: LaunchOption[]): string | null {
  const value = options.find((option) => option.key === "PROTON_REMOTE_DEBUG_CMD")?.value;
  if (!value) return null;
  return stripOuterQuotes(stripOuterQuotes(value)).replace(/\\([\\'"])/g, "$1");
}
