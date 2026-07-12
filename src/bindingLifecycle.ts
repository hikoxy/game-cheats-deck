import type { BindingRecord, InstalledTrainer } from "./types";
import { parseLaunchOptions, trainerPathFromLaunchOptions } from "./utils/launchOptions";

export interface SteamAppDetails {
  strLaunchOptions?: string;
  strDisplayName?: string;
  strShortcutExe?: string;
}

export interface BindingLifecycleDependencies {
  readAppDetails(appid: number): Promise<SteamAppDetails>;
  setLaunchOptions(appid: number, launchOptions: string): void;
  waitForReadback(delayMs: number): Promise<void>;
  now(): number;
  bindLaunchOptions(appid: number, currentOptions: string, trainerPath: string): Promise<string>;
  unbindLaunchOptions(appid: number, currentOptions: string): Promise<string>;
  listBindings(): Promise<BindingRecord[]>;
  recordBinding(appid: number, trainerId: string, trainerPath: string): Promise<void>;
  forgetBinding(appid: number): Promise<void>;
  deleteTrainer(trainerId: string): Promise<boolean>;
  isTrainerSafelyTracked(trainerId: string): Promise<boolean>;
}

export type BindingLifecycleErrorCode =
  | "launch_options_not_persisted"
  | "binding_record_failed"
  | "binding_record_rollback_failed"
  | "app_unbind_failed"
  | "trainer_delete_failed"
  | "launch_options_conflict"
  | "launch_options_rollback_failed"
  | "trainer_untracked";

export class BindingLifecycleError extends Error {
  constructor(
    readonly code: BindingLifecycleErrorCode,
    readonly appid?: number,
    readonly cause?: unknown,
    readonly rollbackError?: unknown,
  ) {
    super(code);
    this.name = "BindingLifecycleError";
  }
}

function normalizedPath(value: string): string {
  return value.replaceAll("\\", "/");
}

function semanticLaunchOptions(value: string): string {
  return JSON.stringify(parseLaunchOptions(value).map((option) => ({
    ...option,
    value: option.value?.replace(/^(["'])(.*)\1$/, "$2"),
  })));
}

function matchingOwnedRecord(records: BindingRecord[], appid: number, launchOptions: string): BindingRecord | null {
  const parsed = parseLaunchOptions(launchOptions);
  const hasTrainerKeys = parsed.some((option) =>
    option.key === "PROTON_REMOTE_DEBUG_CMD" || option.key === "PRESSURE_VESSEL_FILESYSTEMS_RW");
  if (!hasTrainerKeys) return null;
  const currentPath = trainerPathFromLaunchOptions(parsed);
  if (!currentPath) return null;
  return records.find((record) =>
    record.appid === appid && normalizedPath(record.trainer_path) === normalizedPath(currentPath)) ?? null;
}

const PERSISTENCE_TIMEOUT_MS = 5_000;
const POLL_INTERVAL_MS = 250;

async function readAppDetailsBeforeDeadline(
  appid: number,
  deadline: number,
  dependencies: BindingLifecycleDependencies,
): Promise<SteamAppDetails> {
  const remaining = deadline - dependencies.now();
  if (remaining <= 0) throw new BindingLifecycleError("launch_options_not_persisted", appid);
  return new Promise<SteamAppDetails>((resolve, reject) => {
    const timeout = setTimeout(
      () => reject(new BindingLifecycleError("launch_options_not_persisted", appid)),
      remaining,
    );
    dependencies.readAppDetails(appid).then(
      (details) => {
        clearTimeout(timeout);
        resolve(details);
      },
      (error) => {
        clearTimeout(timeout);
        reject(error);
      },
    );
  });
}

export async function persistAndVerifyLaunchOptions(
  appid: number,
  launchOptions: string,
  dependencies: BindingLifecycleDependencies,
): Promise<SteamAppDetails> {
  const deadline = dependencies.now() + PERSISTENCE_TIMEOUT_MS;
  dependencies.setLaunchOptions(appid, launchOptions);
  while (dependencies.now() < deadline) {
    const delay = Math.min(POLL_INTERVAL_MS, deadline - dependencies.now());
    await dependencies.waitForReadback(delay);
    const savedDetails = await readAppDetailsBeforeDeadline(appid, deadline, dependencies);
    if (savedDetails && semanticLaunchOptions(savedDetails.strLaunchOptions ?? "") === semanticLaunchOptions(launchOptions)) {
      return savedDetails;
    }
  }
  throw new BindingLifecycleError("launch_options_not_persisted", appid);
}

async function restoreOriginal(appid: number, original: string, dependencies: BindingLifecycleDependencies, cause: unknown): Promise<never> {
  try {
    await persistAndVerifyLaunchOptions(appid, original, dependencies);
  } catch (rollbackError) {
    throw new BindingLifecycleError("launch_options_rollback_failed", appid, cause, rollbackError);
  }
  throw cause;
}

export async function bindTrainerToApp(
  appid: number,
  trainer: InstalledTrainer,
  dependencies: BindingLifecycleDependencies,
  validate?: (details: SteamAppDetails) => void,
): Promise<SteamAppDetails> {
  const details = await dependencies.readAppDetails(appid);
  validate?.(details);
  const parsed = parseLaunchOptions(details.strLaunchOptions ?? "");
  const hasTrainerKeys = parsed.some((option) =>
    option.key === "PROTON_REMOTE_DEBUG_CMD" || option.key === "PRESSURE_VESSEL_FILESYSTEMS_RW");
  if (hasTrainerKeys && !matchingOwnedRecord(await dependencies.listBindings(), appid, details.strLaunchOptions ?? "")) {
    throw new BindingLifecycleError("launch_options_conflict", appid);
  }
  const launchOptions = await dependencies.bindLaunchOptions(appid, details.strLaunchOptions ?? "", trainer.trainer_path);
  let savedDetails: SteamAppDetails;
  try {
    savedDetails = await persistAndVerifyLaunchOptions(appid, launchOptions, dependencies);
  } catch (error) {
    return restoreOriginal(appid, details.strLaunchOptions ?? "", dependencies, error);
  }
  try {
    await dependencies.recordBinding(appid, trainer.id, trainer.trainer_path);
  } catch (recordError) {
    try {
      await persistAndVerifyLaunchOptions(appid, details.strLaunchOptions ?? "", dependencies);
    } catch (rollbackError) {
      throw new BindingLifecycleError(
        "binding_record_rollback_failed",
        appid,
        recordError,
        rollbackError,
      );
    }
    throw new BindingLifecycleError("binding_record_failed", appid, recordError);
  }
  return savedDetails;
}

export async function unbindTrainerFromApp(
  appid: number,
  dependencies: BindingLifecycleDependencies,
): Promise<SteamAppDetails> {
  const details = await dependencies.readAppDetails(appid);
  if (!matchingOwnedRecord(await dependencies.listBindings(), appid, details.strLaunchOptions ?? "")) {
    throw new BindingLifecycleError("launch_options_conflict", appid);
  }
  const launchOptions = await dependencies.unbindLaunchOptions(appid, details.strLaunchOptions ?? "");
  let savedDetails: SteamAppDetails;
  try {
    savedDetails = await persistAndVerifyLaunchOptions(appid, launchOptions, dependencies);
  } catch (error) {
    return restoreOriginal(appid, details.strLaunchOptions ?? "", dependencies, error);
  }
  await dependencies.forgetBinding(appid);
  return savedDetails;
}

export async function deleteTrainerSafely(
  trainer: InstalledTrainer,
  dependencies: BindingLifecycleDependencies,
): Promise<void> {
  if (!(await dependencies.isTrainerSafelyTracked(trainer.id))) {
    throw new BindingLifecycleError("trainer_untracked");
  }
  const bindings = (await dependencies.listBindings()).filter((binding) => binding.trainer_id === trainer.id);
  for (const binding of bindings) {
    try {
      const details = await dependencies.readAppDetails(binding.appid);
      const originalOptions = details.strLaunchOptions ?? "";
      const parsedOptions = parseLaunchOptions(details.strLaunchOptions ?? "");
      const currentTrainerPath = trainerPathFromLaunchOptions(parsedOptions);
      const hasTrainerKeys = parsedOptions.some((option) =>
        option.key === "PROTON_REMOTE_DEBUG_CMD" || option.key === "PRESSURE_VESSEL_FILESYSTEMS_RW");
      if (!currentTrainerPath && !hasTrainerKeys) continue;
      if (!currentTrainerPath || normalizedPath(currentTrainerPath) !== normalizedPath(binding.trainer_path)) {
        throw new BindingLifecycleError("launch_options_conflict", binding.appid);
      }
      const launchOptions = await dependencies.unbindLaunchOptions(binding.appid, details.strLaunchOptions ?? "");
      try {
        await persistAndVerifyLaunchOptions(binding.appid, launchOptions, dependencies);
      } catch (persistenceError) {
        await restoreOriginal(binding.appid, originalOptions, dependencies, persistenceError);
      }
    } catch (error) {
      throw new BindingLifecycleError("app_unbind_failed", binding.appid, error);
    }
  }
  if (!(await dependencies.deleteTrainer(trainer.id))) {
    throw new BindingLifecycleError("trainer_delete_failed");
  }
  for (const binding of bindings) await dependencies.forgetBinding(binding.appid);
}

export async function deleteTrainerAfterConfirmation(
  trainer: InstalledTrainer,
  dependencies: BindingLifecycleDependencies,
  confirm: () => Promise<boolean>,
): Promise<boolean> {
  if (!(await confirm())) return false;
  await deleteTrainerSafely(trainer, dependencies);
  return true;
}
