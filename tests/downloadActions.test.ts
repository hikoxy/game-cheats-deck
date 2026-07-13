import { describe, expect, it, vi } from "vitest";

import { downloadAndBindTrainer } from "../src/downloadActions";
import type { InstalledTrainer, MirrorEntry } from "../src/types";

const entry: MirrorEntry = {
  id: "elden-ring",
  game_name: "Elden Ring",
  trainer_name: "Elden Ring Trainer",
  origin: "fling",
  author: "FLiNG",
  url: "https://flingtrainer.com/trainer/elden-ring-trainer/",
};

const trainer: InstalledTrainer = {
  ...entry,
  trainer_path: "/home/deck/homebrew/data/game-cheats-deck/trainers/Elden Ring Trainer/trainer.exe",
  trainer_dir: "/home/deck/homebrew/data/game-cheats-deck/trainers/Elden Ring Trainer",
};

describe("download-and-bind action", () => {
  it("binds the exact trainer returned by the completed download", async () => {
    const events: string[] = [];
    const download = vi.fn(async () => {
      events.push("download");
      return trainer;
    });
    const refreshLibrary = vi.fn(async () => {
      events.push("refresh");
      return [trainer];
    });
    const bind = vi.fn(async () => {
      events.push("bind");
    });

    await expect(downloadAndBindTrainer(entry, { download, refreshLibrary, bind })).resolves.toBe(trainer);

    expect(events).toEqual(["download", "refresh", "bind"]);
    expect(bind).toHaveBeenCalledWith(trainer);
  });

  it("still binds after a transient library refresh failure", async () => {
    const bind = vi.fn(async () => undefined);

    await downloadAndBindTrainer(entry, {
      download: vi.fn(async () => trainer),
      refreshLibrary: vi.fn(async () => {
        throw new Error("library unavailable");
      }),
      bind,
    });

    expect(bind).toHaveBeenCalledWith(trainer);
  });

  it("does not bind when the download fails", async () => {
    const bind = vi.fn(async () => undefined);

    await expect(downloadAndBindTrainer(entry, {
      download: vi.fn(async () => {
        throw new Error("download failed");
      }),
      refreshLibrary: vi.fn(async () => []),
      bind,
    })).rejects.toThrow("download failed");

    expect(bind).not.toHaveBeenCalled();
  });
});
