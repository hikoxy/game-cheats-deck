import {
  BindingLifecycleError,
  bindTrainerToApp,
  deleteTrainerAfterConfirmation,
  unbindTrainerFromApp,
  type BindingLifecycleDependencies,
  type SteamAppDetails,
} from "./bindingLifecycle";
import type { InstalledTrainer } from "./types";
import { parseLaunchOptions, trainerPathFromLaunchOptions } from "./utils/launchOptions";

export type BindingActionStatus = "idle" | "busy" | "error";

export interface BindingActionText {
  openBeforeBinding: string;
  bindingTrainer: string;
  trainerBound: string;
  failedBindTrainer: string;
  unbindingTrainer: string;
  trainerUnbound: string;
  failedUnbindTrainer: string;
  deletingTrainer(name: string): string;
  trainerDeleted: string;
  failedDeleteTrainer: string;
  launchOptionsDidNotPersist(appid: number): string;
  bindingRecordFailed(appid: number): string;
  bindingRollbackFailed(appid: number): string;
  appUnbindFailed(appid: number): string;
  trainerDeleteFailed: string;
  launchOptionsConflict(appid: number): string;
  launchOptionsRollbackFailed(appid: number): string;
  trainerUntracked: string;
}

function boundPath(launchOptions?: string): string | null {
  if (!launchOptions) return null;
  return trainerPathFromLaunchOptions(parseLaunchOptions(launchOptions));
}

export function ownedBoundPath(appid: number, launchOptions: string | undefined, records: Awaited<ReturnType<BindingLifecycleDependencies["listBindings"]>>): string | null {
  const path = boundPath(launchOptions);
  if (!path) return null;
  const normalized = path.replaceAll("\\", "/");
  return records.some((record) => record.appid === appid && record.trainer_path.replaceAll("\\", "/") === normalized)
    ? path
    : null;
}

function bindingErrorMessage(error: unknown, text: BindingActionText, fallback: string): string {
  if (error instanceof BindingLifecycleError) {
    const appid = error.appid ?? 0;
    switch (error.code) {
      case "launch_options_not_persisted":
        return text.launchOptionsDidNotPersist(appid);
      case "binding_record_failed":
        return text.bindingRecordFailed(appid);
      case "binding_record_rollback_failed":
        return text.bindingRollbackFailed(appid);
      case "app_unbind_failed":
        return text.appUnbindFailed(appid);
      case "trainer_delete_failed":
        return text.trainerDeleteFailed;
      case "launch_options_conflict":
        return text.launchOptionsConflict(appid);
      case "launch_options_rollback_failed":
        return text.launchOptionsRollbackFailed(appid);
      case "trainer_untracked":
        return text.trainerUntracked;
    }
  }
  return error instanceof Error ? error.message : fallback;
}

export function createBindingActions({
  appid,
  text,
  dependencies,
  refreshLibrary,
  confirmDelete,
  notify,
  validateBinding,
  setStatus,
  setMessage,
  setBoundTrainerPath,
  boundMessage,
}: {
  appid: number | null;
  text: BindingActionText;
  dependencies: BindingLifecycleDependencies;
  refreshLibrary: () => Promise<InstalledTrainer[]>;
  confirmDelete: (trainer: InstalledTrainer) => Promise<boolean>;
  notify: (message: string) => void;
  validateBinding: (appid: number, details: SteamAppDetails) => void;
  setStatus: (status: BindingActionStatus) => void;
  setMessage: (message: string) => void;
  setBoundTrainerPath: (path: string | null) => void;
  boundMessage: string;
}) {
  async function refreshCurrentBinding() {
    if (appid === null) return;
    const currentDetails = await dependencies.readAppDetails(appid).catch(() => null);
    if (currentDetails) {
      const records = await dependencies.listBindings().catch(() => []);
      setBoundTrainerPath(ownedBoundPath(appid, currentDetails.strLaunchOptions, records));
    }
  }

  async function bind(trainer: InstalledTrainer) {
    if (appid === null) {
      setStatus("error");
      setMessage(text.openBeforeBinding);
      return;
    }
    setStatus("busy");
    setMessage(text.bindingTrainer);
    try {
      const savedDetails = await bindTrainerToApp(
        appid,
        trainer,
        dependencies,
        (details) => validateBinding(appid, details),
      );
      setBoundTrainerPath(ownedBoundPath(appid, savedDetails.strLaunchOptions, await dependencies.listBindings()));
      setStatus("idle");
      setMessage(boundMessage);
      notify(text.trainerBound);
    } catch (error) {
      await refreshCurrentBinding();
      setStatus("error");
      setMessage(bindingErrorMessage(error, text, text.failedBindTrainer));
    }
  }

  async function unbind() {
    if (appid === null) {
      setStatus("error");
      setMessage(text.openBeforeBinding);
      return;
    }
    setStatus("busy");
    setMessage(text.unbindingTrainer);
    try {
      const savedDetails = await unbindTrainerFromApp(appid, dependencies);
      setBoundTrainerPath(boundPath(savedDetails.strLaunchOptions));
      setStatus("idle");
      setMessage(text.trainerUnbound);
      notify(text.trainerUnbound);
    } catch (error) {
      await refreshCurrentBinding();
      setStatus("error");
      setMessage(bindingErrorMessage(error, text, text.failedUnbindTrainer));
    }
  }

  async function deleteTrainer(trainer: InstalledTrainer) {
    let confirmed = false;
    try {
      const deleted = await deleteTrainerAfterConfirmation(trainer, dependencies, async () => {
        confirmed = await confirmDelete(trainer);
        if (confirmed) {
          setStatus("busy");
          setMessage(text.deletingTrainer(trainer.trainer_name));
        }
        return confirmed;
      });
      if (!deleted) return;
      await refreshLibrary();
      await refreshCurrentBinding();
      setStatus("idle");
      setMessage(text.trainerDeleted);
      notify(text.trainerDeleted);
    } catch (error) {
      if (confirmed) await refreshCurrentBinding();
      setStatus("error");
      setMessage(bindingErrorMessage(error, text, text.failedDeleteTrainer));
    }
  }

  return { bind, unbind, deleteTrainer };
}
