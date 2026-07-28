import { describe, expect, it, vi } from "vitest";

import {
  BindingLifecycleError,
  bindTrainerToApp,
  deleteTrainerAfterConfirmation,
  deleteTrainerSafely,
  persistAndVerifyLaunchOptions,
  unbindTrainerFromApp,
  type BindingLifecycleDependencies,
} from "../src/bindingLifecycle";
import type { BindingRecord, InstalledTrainer } from "../src/types";
import { bindTrainerLaunchOptions } from "../src/utils/launchOptions";

const trainer: InstalledTrainer = {
  id: "elden-ring",
  game_name: "Elden Ring",
  trainer_name: "Elden Ring Trainer",
  origin: "fling",
  trainer_path: "/home/deck/game-cheats-deck/trainers/elden-ring/trainer.exe",
};

function dependencies(overrides: Partial<BindingLifecycleDependencies> = {}): BindingLifecycleDependencies {
  let now = 0;
  return {
    readAppDetails: vi.fn(async () => ({ strLaunchOptions: "" })),
    setLaunchOptions: vi.fn(),
    waitForReadback: vi.fn(async (delayMs: number) => { now += delayMs; }),
    now: vi.fn(() => now),
    bindLaunchOptions: vi.fn(async () => "BOUND %command%"),
    unbindLaunchOptions: vi.fn(async () => ""),
    listBindings: vi.fn(async () => []),
    recordBinding: vi.fn(async () => undefined),
    forgetBinding: vi.fn(async () => undefined),
    deleteTrainer: vi.fn(async () => true),
    isTrainerSafelyTracked: vi.fn(async () => true),
    ...overrides,
  };
}

function record(appid: number, trainerPath = trainer.trainer_path): BindingRecord {
  return {
    appid,
    trainer_id: trainer.id,
    trainer_path: trainerPath,
    bound_at: "2026-07-12T00:00:00+00:00",
  };
}

describe("binding lifecycle", () => {
  it("records only after Steam confirms the bound launch options", async () => {
    const events: string[] = [];
    let reads = 0;
    const deps = dependencies({
      readAppDetails: vi.fn(async () => {
        reads += 1;
        events.push(`read:${reads}`);
        return { strLaunchOptions: reads === 1 ? "%command%" : "BOUND %command%" };
      }),
      setLaunchOptions: vi.fn(() => events.push("set")),
      recordBinding: vi.fn(async () => {
        events.push("record");
      }),
    });

    await bindTrainerToApp(570, trainer, deps);

    expect(events).toEqual(["read:1", "set", "read:2", "record"]);
    expect(deps.recordBinding).toHaveBeenCalledWith(570, trainer.id, trainer.trainer_path);
  });

  it("does not record when Steam readback does not match", async () => {
    let reads = 0;
    let current = "%command%";
    const deps = dependencies({
      readAppDetails: vi.fn(async () => {
        reads += 1;
        return { strLaunchOptions: reads === 1 ? "%command%" : current };
      }),
      setLaunchOptions: vi.fn((_appid, options) => {
        current = options === "%command%" ? "%command%" : "OLD %command%";
      }),
    });

    await expect(bindTrainerToApp(570, trainer, deps)).rejects.toMatchObject({
      code: "launch_options_not_persisted",
      appid: 570,
    });
    expect(deps.recordBinding).not.toHaveBeenCalled();
    expect(deps.setLaunchOptions).toHaveBeenLastCalledWith(570, "%command%");
  });

  it("polls through stale snapshots before recording success", async () => {
    const deps = dependencies({
      readAppDetails: vi.fn()
        .mockResolvedValueOnce({ strLaunchOptions: "%command%" })
        .mockResolvedValueOnce({ strLaunchOptions: "OLD %command%" })
        .mockResolvedValueOnce({ strLaunchOptions: "BOUND %command%" }),
    });

    await bindTrainerToApp(570, trainer, deps);

    expect(deps.readAppDetails).toHaveBeenCalledTimes(3);
    expect(deps.recordBinding).toHaveBeenCalledTimes(1);
  });

  it("accepts Steam whitespace and quoting normalization as equivalent", async () => {
    const deps = dependencies({
      bindLaunchOptions: vi.fn(async () => 'LANG="ja"   %command%   --safe'),
      readAppDetails: vi.fn()
        .mockResolvedValueOnce({ strLaunchOptions: "%command%" })
        .mockResolvedValueOnce({ strLaunchOptions: "LANG=ja %command% --safe" }),
    });

    await bindTrainerToApp(570, trainer, deps);
    expect(deps.recordBinding).toHaveBeenCalledTimes(1);
  });

  it("enforces a five-second wall-clock deadline including a slow read", async () => {
    vi.useFakeTimers();
    try {
      const deps = dependencies({
        now: () => Date.now(),
        waitForReadback: vi.fn(async (delayMs: number) => {
          await new Promise<void>((resolve) => setTimeout(resolve, delayMs));
        }),
        readAppDetails: vi.fn(async () => {
          await new Promise<void>((resolve) => setTimeout(resolve, 10_000));
          return { strLaunchOptions: "BOUND %command%" };
        }),
      });
      let settled = false;
      const result = persistAndVerifyLaunchOptions(570, "BOUND %command%", deps)
        .catch((error) => error)
        .finally(() => { settled = true; });

      await vi.advanceTimersByTimeAsync(4_999);
      expect(settled).toBe(false);
      await vi.advanceTimersByTimeAsync(1);

      await expect(result).resolves.toMatchObject({ code: "launch_options_not_persisted", appid: 570 });
      expect(deps.readAppDetails).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("aggregates permanent persistence failure with rollback failure", async () => {
    let reads = 0;
    const deps = dependencies({
      readAppDetails: vi.fn(async () => {
        reads += 1;
        return { strLaunchOptions: reads === 1 ? "%command%" : "UNEXPECTED %command%" };
      }),
    });

    await expect(bindTrainerToApp(570, trainer, deps)).rejects.toMatchObject({
      code: "launch_options_rollback_failed",
      appid: 570,
      cause: { code: "launch_options_not_persisted" },
      rollbackError: { code: "launch_options_not_persisted" },
    });
    expect(deps.recordBinding).not.toHaveBeenCalled();
  });

  it("restores and verifies original options when registry persistence fails", async () => {
    const events: string[] = [];
    const original = "MANGOHUD=1 %command%";
    const bound = "BOUND %command%";
    const deps = dependencies({
      readAppDetails: vi
        .fn()
        .mockResolvedValueOnce({ strLaunchOptions: original })
        .mockResolvedValueOnce({ strLaunchOptions: bound })
        .mockResolvedValueOnce({ strLaunchOptions: original }),
      setLaunchOptions: vi.fn((_appid, options) => events.push(`set:${options}`)),
      recordBinding: vi.fn(async () => {
        events.push("record:fail");
        throw new Error("disk full");
      }),
    });

    await expect(bindTrainerToApp(570, trainer, deps)).rejects.toMatchObject({
      code: "binding_record_failed",
      appid: 570,
    });
    expect(events).toEqual([`set:${bound}`, "record:fail", `set:${original}`]);
    expect(deps.readAppDetails).toHaveBeenCalledTimes(3);
  });

  it("aggregates registry and rollback failures without leaving a silent error", async () => {
    const deps = dependencies({
      readAppDetails: vi
        .fn()
        .mockResolvedValueOnce({ strLaunchOptions: "%command%" })
        .mockResolvedValueOnce({ strLaunchOptions: "BOUND %command%" })
        .mockResolvedValueOnce({ strLaunchOptions: "BOUND %command%" }),
      recordBinding: vi.fn(async () => {
        throw new Error("disk full");
      }),
    });

    const error = await bindTrainerToApp(570, trainer, deps).catch((caught) => caught);

    expect(error).toBeInstanceOf(BindingLifecycleError);
    expect(error).toMatchObject({ code: "binding_record_rollback_failed", appid: 570 });
    expect(error.cause).toMatchObject({ message: "disk full" });
    expect(error.rollbackError).toBeInstanceOf(Error);
  });

  it("validates Steam app details before mutating launch options", async () => {
    const deps = dependencies({
      readAppDetails: vi.fn(async () => ({ strLaunchOptions: "%command%", strShortcutExe: "/game/start" })),
    });

    await expect(
      bindTrainerToApp(570, trainer, deps, () => {
        throw new Error("Force Proton first");
      }),
    ).rejects.toThrow("Force Proton first");

    expect(deps.setLaunchOptions).not.toHaveBeenCalled();
    expect(deps.recordBinding).not.toHaveBeenCalled();
  });

  it("unbinds, verifies, then forgets the current app binding", async () => {
    const events: string[] = [];
    const deps = dependencies({
      readAppDetails: vi
        .fn()
        .mockImplementationOnce(async () => ({ strLaunchOptions: `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%` }))
        .mockImplementationOnce(async () => {
          events.push("readback");
          return { strLaunchOptions: "%command% --safe" };
        }),
      unbindLaunchOptions: vi.fn(async () => "%command% --safe"),
      listBindings: vi.fn(async () => [record(570)]),
      setLaunchOptions: vi.fn(() => events.push("set")),
      forgetBinding: vi.fn(async () => {
        events.push("forget");
      }),
    });

    await unbindTrainerFromApp(570, deps);

    expect(events).toEqual(["set", "readback", "forget"]);
  });

  it("rejects unbind when registry ownership is absent", async () => {
    const deps = dependencies({
      readAppDetails: vi.fn(async () => ({ strLaunchOptions: `PROTON_REMOTE_DEBUG_CMD="'/manual.exe'" %command%` })),
      listBindings: vi.fn(async () => []),
    });

    await expect(unbindTrainerFromApp(570, deps)).rejects.toMatchObject({ code: "launch_options_conflict" });
    expect(deps.setLaunchOptions).not.toHaveBeenCalled();
  });

  it("cancelling delete confirmation performs no mutation", async () => {
    const deps = dependencies();

    const deleted = await deleteTrainerAfterConfirmation(trainer, deps, async () => false);

    expect(deleted).toBe(false);
    expect(deps.listBindings).not.toHaveBeenCalled();
    expect(deps.deleteTrainer).not.toHaveBeenCalled();
    expect(deps.setLaunchOptions).not.toHaveBeenCalled();
  });

  it("blocks untracked trainer deletion before Steam or file mutation", async () => {
    const deps = dependencies({ isTrainerSafelyTracked: vi.fn(async () => false) });

    await expect(deleteTrainerSafely(trainer, deps)).rejects.toMatchObject({ code: "trainer_untracked" });
    expect(deps.listBindings).not.toHaveBeenCalled();
    expect(deps.deleteTrainer).not.toHaveBeenCalled();
  });

  it("unbinds and verifies every active app before deleting trainer files", async () => {
    const options = new Map([
      [570, `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`],
      [730, `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`],
    ]);
    const events: string[] = [];
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(570), record(730)]),
      readAppDetails: vi.fn(async (appid) => ({ strLaunchOptions: options.get(appid) })),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      setLaunchOptions: vi.fn((appid, value) => {
        events.push(`set:${appid}`);
        options.set(appid, value);
      }),
      forgetBinding: vi.fn(async (appid) => {
        events.push(`forget:${appid}`);
      }),
      deleteTrainer: vi.fn(async () => {
        events.push("delete");
        return true;
      }),
    });

    await deleteTrainerSafely(trainer, deps);

    expect(events).toEqual(["set:570", "set:730", "forget:570", "forget:730", "delete"]);
  });

  it("rejects a stale ownership record without changing launch options or files", async () => {
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(570)]),
      readAppDetails: vi.fn(async () => ({
        strLaunchOptions: `PROTON_REMOTE_DEBUG_CMD="'/home/deck/other.exe'" %command%`,
      })),
    });

    await expect(deleteTrainerSafely(trainer, deps)).rejects.toMatchObject({ code: "app_unbind_failed" });

    expect(deps.setLaunchOptions).not.toHaveBeenCalled();
    expect(deps.unbindLaunchOptions).not.toHaveBeenCalled();
    expect(deps.forgetBinding).not.toHaveBeenCalled();
    expect(deps.deleteTrainer).not.toHaveBeenCalled();
  });

  it("recognizes a quoted trainer path as active before deleting files", async () => {
    const quotedTrainer = {
      ...trainer,
      trainer_path: "/home/deck/gcm/trainers/Bob's \"My Trainer\".exe",
    };
    let currentOptions = bindTrainerLaunchOptions("%command%", quotedTrainer.trainer_path);
    const events: string[] = [];
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(570, quotedTrainer.trainer_path)]),
      readAppDetails: vi.fn(async () => ({ strLaunchOptions: currentOptions })),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      setLaunchOptions: vi.fn((_appid, options) => {
        events.push("unbind");
        currentOptions = options;
      }),
      forgetBinding: vi.fn(async () => {
        events.push("forget");
      }),
      deleteTrainer: vi.fn(async () => {
        events.push("delete");
        return true;
      }),
    });

    await deleteTrainerSafely(quotedTrainer, deps);

    expect(events).toEqual(["unbind", "forget", "delete"]);
  });

  it.each([
    [String.raw`/home/deck/trainers/Bob's/A\"B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\"B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/Bob's/A\\"B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\\\"B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/Bob's/A\\\"B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\\\\\"B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/A\'B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\'B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/A\\'B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\\\'B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/A\\\'B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\\\\\'B Trainer.exe'" %command%`],
  ])("treats fixed Python backslash-quote fixture %# as active before delete", async (trainerPath, launchOptions) => {
    const escapedTrainer = { ...trainer, trainer_path: trainerPath };
    let currentOptions = launchOptions;
    const events: string[] = [];
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(570, trainerPath)]),
      readAppDetails: vi.fn(async () => ({ strLaunchOptions: currentOptions })),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      setLaunchOptions: vi.fn((_appid, options) => {
        events.push("unbind");
        currentOptions = options;
      }),
      forgetBinding: vi.fn(async () => {
        events.push("forget");
      }),
      deleteTrainer: vi.fn(async () => {
        events.push("delete");
        return true;
      }),
    });

    await deleteTrainerSafely(escapedTrainer, deps);

    expect(events).toEqual(["unbind", "forget", "delete"]);
  });

  it("aborts file deletion and identifies the appid when active unbind fails", async () => {
    const options = new Map([
      [570, `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`],
      [730, `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`],
    ]);
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(570), record(730)]),
      readAppDetails: vi.fn(async (appid) => {
        if (appid === 730) throw new Error("Steam details unavailable");
        return { strLaunchOptions: options.get(appid) };
      }),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      setLaunchOptions: vi.fn((appid, value) => options.set(appid, value)),
    });

    await expect(deleteTrainerSafely(trainer, deps)).rejects.toMatchObject({
      code: "app_unbind_failed",
      appid: 730,
    });
    expect(deps.deleteTrainer).not.toHaveBeenCalled();
  });

  it("restores and verifies the failing app original options during multi-app delete", async () => {
    const original = (appid: number) => `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" APPID=${appid} %command%`;
    const options = new Map([[570, original(570)], [730, original(730)]]);
    const sets: Array<[number, string]> = [];
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(570), record(730)]),
      readAppDetails: vi.fn(async (appid) => ({ strLaunchOptions: options.get(appid) })),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      setLaunchOptions: vi.fn((appid, value) => {
        sets.push([appid, value]);
        if (appid === 570 || value === original(730)) options.set(appid, value);
      }),
    });

    const error = await deleteTrainerSafely(trainer, deps).catch((caught) => caught);

    expect(error).toMatchObject({ code: "app_unbind_failed", appid: 730 });
    expect(options.get(730)).toBe(original(730));
    expect(sets.filter(([appid]) => appid === 730)).toEqual([[730, "%command%"], [730, original(730)]]);
    expect(deps.deleteTrainer).not.toHaveBeenCalled();
    expect(deps.forgetBinding).not.toHaveBeenCalled();
  });

  it("aggregates delete unbind persistence and rollback failures", async () => {
    const original = `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`;
    let options = original;
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(730)]),
      readAppDetails: vi.fn(async () => ({ strLaunchOptions: options })),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      setLaunchOptions: vi.fn((_appid, value) => {
        if (value === "%command%") options = "BROKEN %command%";
      }),
    });

    const error = await deleteTrainerSafely(trainer, deps).catch((caught) => caught);

    expect(error).toMatchObject({
      code: "app_unbind_failed",
      appid: 730,
      cause: {
        code: "launch_options_rollback_failed",
        cause: { code: "launch_options_not_persisted" },
        rollbackError: { code: "launch_options_not_persisted" },
      },
    });
    expect(deps.deleteTrainer).not.toHaveBeenCalled();
    expect(deps.forgetBinding).not.toHaveBeenCalled();
  });

  it("does not report success when trainer files were not deleted", async () => {
    let currentOptions = `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`;
    const deps = dependencies({
      listBindings: vi.fn(async () => [record(570)]),
      readAppDetails: vi.fn(async () => ({ strLaunchOptions: currentOptions })),
      setLaunchOptions: vi.fn((_appid, value) => { currentOptions = value; }),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      deleteTrainer: vi.fn(async () => false),
    });

    await expect(deleteTrainerSafely(trainer, deps)).rejects.toMatchObject({ code: "trainer_delete_failed" });
    expect(deps.forgetBinding).toHaveBeenCalledWith(570);
  });

  it("retries file deletion after a prior verified unbind and cleared record", async () => {
    let currentOptions = `PROTON_REMOTE_DEBUG_CMD="'${trainer.trainer_path}'" %command%`;
    let bindings = [record(570)];
    const deps = dependencies({
      listBindings: vi.fn(async () => bindings),
      readAppDetails: vi.fn(async () => ({ strLaunchOptions: currentOptions })),
      setLaunchOptions: vi.fn((_appid, value) => { currentOptions = value; }),
      unbindLaunchOptions: vi.fn(async () => "%command%"),
      forgetBinding: vi.fn(async (appid) => {
        bindings = bindings.filter((binding) => binding.appid !== appid);
      }),
      deleteTrainer: vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true),
    });

    await expect(deleteTrainerSafely(trainer, deps)).rejects.toMatchObject({ code: "trainer_delete_failed" });
    await deleteTrainerSafely(trainer, deps);

    expect(deps.unbindLaunchOptions).toHaveBeenCalledTimes(1);
    expect(deps.forgetBinding).toHaveBeenCalledWith(570);
    expect(deps.forgetBinding).toHaveBeenCalledTimes(1);
    expect(deps.deleteTrainer).toHaveBeenCalledTimes(2);
  });
});
