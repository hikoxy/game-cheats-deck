import { describe, expect, it } from "vitest";

import {
  bindTrainerLaunchOptions,
  parseLaunchOptions,
  trainerPathFromLaunchOptions,
} from "../src/utils/launchOptions";

describe("CheatDeck-style launch options", () => {
  it("adds Proton debug command and filesystem access without dropping existing options", () => {
    const result = bindTrainerLaunchOptions(
      "LANG=ja_JP.UTF-8 gamemoderun %command% --skip-launcher",
      "/home/deck/GC Deck Trainers/Elden Ring/Elden Ring Trainer.exe",
    );

    expect(result).toBe(
      "LANG=ja_JP.UTF-8 PROTON_REMOTE_DEBUG_CMD=\"'/home/deck/GC Deck Trainers/Elden Ring/Elden Ring Trainer.exe'\" PRESSURE_VESSEL_FILESYSTEMS_RW=\"/home/deck/GC Deck Trainers/Elden Ring\" gamemoderun %command% --skip-launcher",
    );
  });

  it("replaces a previous trainer binding instead of duplicating it", () => {
    const result = bindTrainerLaunchOptions(
      "PROTON_REMOTE_DEBUG_CMD=\"'/old/trainer.exe'\" PRESSURE_VESSEL_FILESYSTEMS_RW=\"/old\" %command%",
      "/home/deck/trainers/new.exe",
    );

    expect(result).toBe(
      "PROTON_REMOTE_DEBUG_CMD=\"'/home/deck/trainers/new.exe'\" PRESSURE_VESSEL_FILESYSTEMS_RW=\"/home/deck/trainers\" %command%",
    );
  });

  it("escapes quotes in the trainer path before applying Proton double quoting", () => {
    const result = bindTrainerLaunchOptions(
      "%command%",
      "/home/deck/trainers/Bob's \"Trainer\".exe",
    );

    expect(result).toBe(
      "PROTON_REMOTE_DEBUG_CMD=\"'/home/deck/trainers/Bob\\'s \\\"Trainer\\\".exe'\" PRESSURE_VESSEL_FILESYSTEMS_RW=\"/home/deck/trainers\" %command%",
    );
  });

  it("can read the currently bound trainer path", () => {
    const options = parseLaunchOptions(
      "PROTON_REMOTE_DEBUG_CMD=\"'/home/deck/trainers/new.exe'\" %command%",
    );

    expect(trainerPathFromLaunchOptions(options)).toBe("/home/deck/trainers/new.exe");
  });

  it("round-trips trainer paths containing single and double quotes", () => {
    const trainerPath = "/home/deck/trainers/Bob's \"My Trainer\".exe";
    const bound = bindTrainerLaunchOptions("%command%", trainerPath);

    expect(trainerPathFromLaunchOptions(parseLaunchOptions(bound))).toBe(trainerPath);
  });

  it.each([
    [String.raw`/home/deck/trainers/Bob's/A\"B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\"B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/Bob's/A\\"B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\\\"B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/Bob's/A\\\"B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\\\\\"B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/A\'B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\'B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/A\\'B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\\\'B Trainer.exe'" %command%`],
    [String.raw`/home/deck/trainers/A\\\'B Trainer.exe`, String.raw`PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\\\\\'B Trainer.exe'" %command%`],
  ])("parses the fixed Python backslash-quote fixture %#", (trainerPath, pythonOptions) => {
    expect(trainerPathFromLaunchOptions(parseLaunchOptions(pythonOptions))).toBe(trainerPath);
    expect(bindTrainerLaunchOptions("%command%", trainerPath)).toContain(pythonOptions.replace(" %command%", ""));
  });
});
