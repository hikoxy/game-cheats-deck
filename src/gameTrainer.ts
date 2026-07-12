import type { InstalledTrainer, MirrorEntry } from "./types";

export type TrainerBindingState = "not_downloaded" | "downloaded" | "bound";

function normalize(value: string): string {
  return value
    .replace(/[\u00a9\u00ae\u2120\u2122]/g, "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}

function normalizePath(value: string): string {
  return value.replaceAll("\\", "/");
}

export function findDownloadedTrainerForResult(
  result: MirrorEntry,
  library: InstalledTrainer[],
): InstalledTrainer | null {
  return library.find((trainer) => trainer.id === result.id || trainer.trainer_name === result.trainer_name) ?? null;
}

export function relevantInstalledTrainers(gameName: string, library: InstalledTrainer[]): InstalledTrainer[] {
  const normalizedGame = normalize(gameName);
  if (!normalizedGame) return [];
  return library.filter((trainer) =>
    (trainer.game_aliases?.length ? trainer.game_aliases : [trainer.game_name]).some(
      (candidate) => normalize(candidate) === normalizedGame,
    ),
  );
}

export function trainerBindingState(
  trainer: InstalledTrainer | null,
  boundTrainerPath: string | null,
): TrainerBindingState {
  if (!trainer) return "not_downloaded";
  if (boundTrainerPath && normalizePath(trainer.trainer_path) === normalizePath(boundTrainerPath)) {
    return "bound";
  }
  return "downloaded";
}
