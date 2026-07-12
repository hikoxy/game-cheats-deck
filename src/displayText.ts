import type { InstalledTrainer, MirrorEntry } from "./types";

export function sourceLabel(origin?: string): string {
  if (!origin) return "Unknown";
  return origin.toLowerCase().startsWith("fling") ? "FLiNG" : origin;
}

export function resultSummary(entry: Pick<MirrorEntry, "game_name" | "origin" | "version">): string {
  return [entry.game_name, sourceLabel(entry.origin), entry.version].filter(Boolean).join(" · ");
}

export function trainerSummary(trainer: Pick<InstalledTrainer, "game_name">): string {
  return `${trainer.game_name} · Installed`;
}
