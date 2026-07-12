import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

describe("binding backend surface", () => {
  it("exposes typed Decky wrappers for the binding registry and unbind computation", () => {
    const source = readFileSync("src/backend.ts", "utf8");

    expect(source).toContain('callable<[], BindingRecord[]>("list_bindings")');
    expect(source).toContain('"record_binding"');
    expect(source).toContain('"forget_binding"');
    expect(source).toContain('callable<[number, string], string>("unbind_trainer_launch_options")');
    expect(source).toContain('callable<[string], boolean>("is_trainer_safely_tracked")');
    expect(source).toContain("listBindings:");
    expect(source).toContain("recordBinding:");
    expect(source).toContain("forgetBinding:");
    expect(source).toContain("unbindLaunchOptions:");
  });

  it("exposes matching Python Decky callables", () => {
    const source = readFileSync("backend/main.py", "utf8");

    expect(source).toContain("async def list_bindings(");
    expect(source).toContain("async def record_binding(");
    expect(source).toContain("async def forget_binding(");
    expect(source).toContain("async def unbind_trainer_launch_options(");
  });
});
