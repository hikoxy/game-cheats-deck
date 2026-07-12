import { describe, expect, it } from "vitest";

import {
  autoSearchFailureState,
  autoSearchQueryFromAppDetails,
  refreshIndexFailureState,
  refreshIndexResultState,
  resolveActiveAppId,
  shouldAutoSearchApp,
} from "../src/appSearch";
import { resolveContextMenuAppId, resolvePatchedContextMenuAppId } from "../src/menuAppId";

describe("game route auto search", () => {
  it("uses the Steam display name as the initial FLiNG query", () => {
    expect(
      autoSearchQueryFromAppDetails({
        strDisplayName: "Black Myth: Wukong",
      }),
    ).toBe("Black Myth: Wukong");
  });

  it("strips common edition suffixes from display names", () => {
    expect(
      autoSearchQueryFromAppDetails({
        strDisplayName: "ELDEN RING NIGHTREIGN Deluxe Edition",
      }),
    ).toBe("ELDEN RING NIGHTREIGN");
  });

  it("does not auto-search without a usable game name", () => {
    expect(autoSearchQueryFromAppDetails({ strDisplayName: "A" })).toBeNull();
  });

  it("auto-searches again when the Steam appid changes", () => {
    expect(shouldAutoSearchApp(2358720, 1942280)).toBe(true);
  });

  it("does not repeat auto-search for the same Steam appid", () => {
    expect(shouldAutoSearchApp(2358720, 2358720)).toBe(false);
  });

  it("keeps the route appid as the game page context after opening from a game menu", () => {
    expect(resolveActiveAppId(570940, 1245620)).toBe(570940);
  });

  it("uses the route appid as a fallback when the live Steam appid is unavailable", () => {
    expect(resolveActiveAppId(570940, null)).toBe(570940);
  });

  it("uses the live Steam appid only when no route appid is available", () => {
    expect(resolveActiveAppId(undefined, 1245620)).toBe(1245620);
  });

  it("uses the current context menu owner appid instead of a cached fallback appid", () => {
    expect(
      resolveContextMenuAppId(
        [
          {
            _owner: {
              pendingProps: {
                overview: {
                  appid: 1245620,
                },
              },
            },
          },
        ],
        570940,
      ),
    ).toBe(1245620);
  });

  it("uses the current context menu app node appid when owner metadata is absent", () => {
    expect(
      resolveContextMenuAppId(
        [
          {
            props: {
              children: {
                app: {
                  appid: 1245620,
                },
              },
            },
          },
        ],
        570940,
      ),
    ).toBe(1245620);
  });

  it("uses the latest outer menu appid instead of the inner patch's cached appid", () => {
    expect(resolvePatchedContextMenuAppId([], 1942280, 1245620)).toBe(1245620);
  });

  it("keeps the game page usable when live search fails but a local trainer exists", () => {
    expect(autoSearchFailureState(true, "FLiNG search failed: HTTP 503")).toEqual({
      status: "idle",
      message: "Trainer search is unavailable. Showing downloaded trainer information for this game.",
    });
  });

  it("reports live search failures when there is no local trainer fallback", () => {
    expect(autoSearchFailureState(false, "FLiNG search failed: HTTP 503")).toEqual({
      status: "error",
      message: "FLiNG search failed: HTTP 503",
    });
  });

  it("keeps using the local trainer list when refresh fails after a previous sync", () => {
    expect(
      refreshIndexFailureState(
        true,
        "Using the local trainer list.",
        "Trainer list refresh failed: HTTP 503",
      ),
    ).toEqual({
      status: "idle",
      message: "Using the local trainer list.",
    });
  });

  it("reports a successful trainer list refresh as idle", () => {
    expect(
      refreshIndexResultState(
        { ok: true, cached: false, entries: 1134 },
        "Trainer list refreshed with 1134 FLiNG entries.",
        "Using the local trainer list.",
        "Trainer list refresh failed.",
      ),
    ).toEqual({
      status: "idle",
      message: "Trainer list refreshed with 1134 FLiNG entries.",
    });
  });

  it("reports refresh failures when no local trainer index exists", () => {
    expect(
      refreshIndexFailureState(
        false,
        "Using the local trainer list.",
        "Trainer list refresh failed: HTTP 503",
      ),
    ).toEqual({
      status: "error",
      message: "Trainer list refresh failed: HTTP 503",
    });
  });
});
