import { describe, expect, it, vi } from "vitest";

vi.mock("@decky/ui", () => ({
  ConfirmModal: (props: unknown) => props,
  showModal: vi.fn(),
}));

import { showTrainerDeleteConfirmation } from "../src/deleteConfirmation";

const text = {
  title: "Delete trainer?", description: "Remove bindings first.", confirm: "Delete", cancel: "Cancel",
};

describe("Decky delete confirmation adapter", () => {
  it.each([["onCancel", false], ["closeModal", false], ["onOK", true]] as const)(
    "%s resolves %s and closes exactly once",
    async (callback, expected) => {
      let element: any;
      const close = vi.fn();
      const show = vi.fn((modal: unknown) => {
        element = modal;
        return { Close: close };
      });
      const result = showTrainerDeleteConfirmation(text, show);

      element.props[callback]();
      element.props[callback]();

      await expect(result).resolves.toBe(expected);
      expect(close).toHaveBeenCalledTimes(1);
    },
  );
});
