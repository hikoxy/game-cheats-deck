import { describe, expect, it } from "vitest";

import { resultSummary, trainerSummary } from "../src/displayText";
import type { InstalledTrainer, MirrorEntry } from "../src/types";

describe("display text helpers", () => {
  it("summarizes search results without showing raw URLs", () => {
    const entry: MirrorEntry = {
      id: "fling:black-myth-wukong",
      game_name: "Black Myth: Wukong",
      trainer_name: "Black Myth: Wukong Trainer",
      origin: "fling_live",
      version: "v1.0",
      source_url: "https://flingtrainer.com/trainer/black-myth-wukong-trainer/",
      url: "https://example.com/download.zip",
    };

    const summary = resultSummary(entry);

    expect(summary).toBe("Black Myth: Wukong · FLiNG · v1.0");
    expect(summary).not.toContain("https://");
  });

  it("summarizes installed trainers without showing the local trainer path", () => {
    const trainer: InstalledTrainer = {
      id: "installed:black-myth-wukong",
      game_name: "Black Myth: Wukong",
      trainer_name: "Black Myth: Wukong Trainer",
      origin: "fling_live",
      trainer_path: "/home/deck/homebrew/data/obsolete-plugin/trainers/Black Myth/Trainer.exe",
    };

    const summary = trainerSummary(trainer);

    expect(summary).toBe("Black Myth: Wukong · Installed");
    expect(summary).not.toContain("/home/deck");
    expect(summary).not.toContain("Trainer.exe");
  });
});
