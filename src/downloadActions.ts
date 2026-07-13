import type { InstalledTrainer, MirrorEntry } from "./types";

export interface DownloadAndBindDependencies {
  download(entry: MirrorEntry): Promise<InstalledTrainer>;
  refreshLibrary(): Promise<InstalledTrainer[]>;
  bind(trainer: InstalledTrainer): Promise<void>;
}

export async function downloadAndBindTrainer(
  entry: MirrorEntry,
  dependencies: DownloadAndBindDependencies,
): Promise<InstalledTrainer> {
  const trainer = await dependencies.download(entry);

  // The freshly returned trainer is sufficient for binding. A transient list
  // refresh failure must not turn a successful install back into a two-step flow.
  await dependencies.refreshLibrary().catch(() => undefined);
  await dependencies.bind(trainer);
  return trainer;
}
