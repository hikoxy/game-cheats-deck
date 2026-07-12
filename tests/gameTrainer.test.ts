import { describe, expect, it } from "vitest";

import {
  findDownloadedTrainerForResult,
  relevantInstalledTrainers,
  trainerBindingState,
} from "../src/gameTrainer";
import type { InstalledTrainer, MirrorEntry } from "../src/types";

const result: MirrorEntry = {
  id: "fling-main-black-myth-wukong-trainer",
  game_name: "Black Myth: Wukong",
  trainer_name: "Black Myth: Wukong Trainer",
  origin: "fling_main",
};

const trainer: InstalledTrainer = {
  ...result,
  trainer_path: "/home/deck/trainers/Black Myth/fling-main-black-myth-wukong-trainer.exe",
};

describe("current game trainer state", () => {
  it("matches downloaded trainers to FLiNG search results by id", () => {
    expect(findDownloadedTrainerForResult(result, [trainer])).toBe(trainer);
  });

  it("limits installed trainer rows to the current game", () => {
    const other: InstalledTrainer = {
      id: "other",
      game_name: "Elden Ring",
      trainer_name: "Elden Ring Trainer",
      origin: "fling_main",
      trainer_path: "/home/deck/trainers/Elden Ring/trainer.exe",
    };

    expect(relevantInstalledTrainers("Black Myth: Wukong", [trainer, other])).toEqual([trainer]);
  });

  it("matches Steam titles that include a decorative trademark symbol", () => {
    const darkSoulsTrainer: InstalledTrainer = {
      id: "fling-archive-dark-souls-ii-scholar-of-the-first-sin",
      game_name: "Dark Souls II Scholar of the First Sin",
      trainer_name: "Dark Souls II Scholar of the First Sin Trainer",
      origin: "fling_archive",
      trainer_path: "/home/deck/trainers/Dark Souls II/trainer.exe",
    };

    expect(relevantInstalledTrainers("DARK SOULS™ II: Scholar of the First Sin", [darkSoulsTrainer])).toEqual([
      darkSoulsTrainer,
    ]);
  });

  it("includes a downloaded trainer when the Steam title matches its Chinese alias", () => {
    const mafiaTrainer = {
      id: "fling-main-mafia-ii-definitive-edition-trainer",
      game_name: "Mafia II: Definitive Edition",
      game_aliases: ["四海兄弟II 最终版", "四海兄弟2：最终版"],
      trainer_name: "Mafia II: Definitive Edition Trainer",
      origin: "fling_main",
      trainer_path: "/home/deck/trainers/Mafia II/trainer.exe",
    } as InstalledTrainer & { game_aliases: string[] };

    expect(relevantInstalledTrainers("四海兄弟II 最终版", [mafiaTrainer])).toEqual([mafiaTrainer]);
  });

  it("reports bound trainers when launch options point at the same path", () => {
    expect(
      trainerBindingState(
        trainer,
        "/home/deck/trainers/Black Myth/fling-main-black-myth-wukong-trainer.exe",
      ),
    ).toBe("bound");
  });
});
