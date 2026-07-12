import { describe, expect, it, vi } from "vitest";

import { createBindingActions, ownedBoundPath, type BindingActionText } from "../src/bindingActions";
import type { BindingLifecycleDependencies } from "../src/bindingLifecycle";
import type { InstalledTrainer } from "../src/types";

const trainer: InstalledTrainer = {
  id: "trainer",
  game_name: "Game",
  trainer_name: "Trainer",
  origin: "fling",
  trainer_path: "/trainers/trainer.exe",
};

const en: BindingActionText = {
  openBeforeBinding: "Open from a game.", bindingTrainer: "Binding...", trainerBound: "Bound.",
  failedBindTrainer: "Bind failed.", unbindingTrainer: "Unbinding...", trainerUnbound: "Unbound.",
  failedUnbindTrainer: "Unbind failed.", deletingTrainer: (name) => `Deleting ${name}...`,
  trainerDeleted: "Deleted.", failedDeleteTrainer: "Delete failed.",
  launchOptionsDidNotPersist: (appid) => `Launch options did not persist for app ${appid}.`,
  bindingRecordFailed: (appid) => `Could not record binding for app ${appid}.`,
  bindingRollbackFailed: (appid) => `Could not record or roll back binding for app ${appid}.`,
  appUnbindFailed: (appid) => `Failed to unbind app ${appid}.`,
  trainerDeleteFailed: "Trainer files were not deleted.",
  launchOptionsConflict: (appid) => `Launch options conflict for app ${appid}.`,
  launchOptionsRollbackFailed: (appid) => `Launch options rollback failed for app ${appid}.`,
  trainerUntracked: "Remove launch options manually before deleting.",
};

const zh: BindingActionText = {
  ...en,
  failedDeleteTrainer: "删除修改器失败。",
  appUnbindFailed: (appid) => `无法解除应用 ${appid} 的修改器绑定。`,
};

function deps(overrides: Partial<BindingLifecycleDependencies> = {}): BindingLifecycleDependencies {
  let now = 0;
  return {
    readAppDetails: vi.fn(async () => ({ strLaunchOptions: "BOUND %command%" })),
    setLaunchOptions: vi.fn(), waitForReadback: vi.fn(async (delayMs: number) => { now += delayMs; }),
    now: vi.fn(() => now),
    bindLaunchOptions: vi.fn(async () => "BOUND %command%"), unbindLaunchOptions: vi.fn(async () => ""),
    listBindings: vi.fn(async () => []), recordBinding: vi.fn(async () => undefined),
    forgetBinding: vi.fn(async () => undefined), deleteTrainer: vi.fn(async () => true),
    isTrainerSafelyTracked: vi.fn(async () => true), ...overrides,
  };
}

function actions(text: BindingActionText, dependencies: BindingLifecycleDependencies) {
  const messages: string[] = [];
  const paths: Array<string | null> = [];
  const result = createBindingActions({
    appid: 570, text, dependencies, refreshLibrary: vi.fn(async () => []),
    confirmDelete: vi.fn(async () => true), notify: vi.fn(), validateBinding: vi.fn(),
    setStatus: vi.fn(), setMessage: (message) => messages.push(message),
    setBoundTrainerPath: (path) => paths.push(path), boundMessage: "Bound.",
  });
  return { ...result, messages, paths };
}

describe("shared binding page actions", () => {
  it("shows GC Deck ownership only when appid and parsed trainer path match a registry record", () => {
    const launchOptions = `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`;
    const matching = [{ appid: 570, trainer_id: trainer.id, trainer_path: trainer.trainer_path, bound_at: "now" }];

    expect(ownedBoundPath(570, launchOptions, matching)).toBe(trainer.trainer_path);
    expect(ownedBoundPath(730, launchOptions, matching)).toBeNull();
    expect(ownedBoundPath(570, `PROTON_REMOTE_DEBUG_CMD="'/manual.exe'" %command%`, matching)).toBeNull();
  });
  it.each([["English", en, "Failed to unbind app 730."], ["Simplified Chinese", zh, "无法解除应用 730 的修改器绑定。"]])(
    "localizes structured appid failures in %s",
    async (_name, text, expected) => {
      const dependencies = deps({
        listBindings: vi.fn(async () => [{ appid: 730, trainer_id: trainer.id, trainer_path: trainer.trainer_path, bound_at: "now" }]),
        readAppDetails: vi.fn(async (appid) => {
          if (appid === 730) throw new Error("raw English backend error");
          return { strLaunchOptions: "BOUND %command%" };
        }),
      });
      const page = actions(text as BindingActionText, dependencies);

      await page.deleteTrainer(trainer);

      expect(page.messages.at(-1)).toBe(expected);
      expect(page.messages.at(-1)).not.toContain("raw English");
    },
  );

  it("refreshes the current binding before showing an error after partial multi-app cleanup", async () => {
    let currentRead = 0;
    const dependencies = deps({
      listBindings: vi.fn(async () => [
        { appid: 570, trainer_id: trainer.id, trainer_path: trainer.trainer_path, bound_at: "now" },
        { appid: 730, trainer_id: trainer.id, trainer_path: trainer.trainer_path, bound_at: "now" },
      ]),
      readAppDetails: vi.fn(async (appid) => {
        if (appid === 730) throw new Error("offline");
        currentRead += 1;
        return { strLaunchOptions: currentRead === 1 ? `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%` : "%command%" };
      }),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
    });
    const page = actions(en, dependencies);

    await page.deleteTrainer(trainer);

    expect(page.paths.at(-1)).toBe(null);
    expect(page.messages.at(-1)).toBe("Failed to unbind app 730.");
    expect(dependencies.deleteTrainer).not.toHaveBeenCalled();
  });

  it("shows the untracked-installation instruction without mutating Steam or files", async () => {
    const dependencies = deps({ isTrainerSafelyTracked: vi.fn(async () => false) });
    const page = actions(en, dependencies);

    await page.deleteTrainer(trainer);

    expect(page.messages.at(-1)).toBe("Remove launch options manually before deleting.");
    expect(dependencies.setLaunchOptions).not.toHaveBeenCalled();
    expect(dependencies.deleteTrainer).not.toHaveBeenCalled();
  });
});
