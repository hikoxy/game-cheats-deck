import { describe, expect, it } from "vitest";

import { protonBindingWarning } from "../src/appSupport";

describe("Proton trainer binding support", () => {
  it("warns when the selected app launches a native Linux executable", () => {
    expect(
      protonBindingWarning({
        appid: 1942280,
        displayName: "Brotato",
        shortcutExe: "/home/deck/.local/share/Steam/steamapps/common/Brotato/Brotato.x86_64",
      }),
    ).toContain("native Linux executable");
  });

  it("allows Windows executables that should run through Proton", () => {
    expect(
      protonBindingWarning({
        appid: 2358720,
        displayName: "Black Myth: Wukong",
        shortcutExe: "b1.exe",
      }),
    ).toBeNull();
  });
});
