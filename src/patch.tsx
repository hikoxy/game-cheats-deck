/*
 * Context menu route adapted from CheatDeck's Decky game menu patch.
 * It gives binding a concrete Steam appid instead of relying on the QAM state.
 */
import {
  afterPatch,
  fakeRenderComponent,
  findInReactTree,
  findInTree,
  findModuleByExport,
  MenuItem,
  Navigation,
  type Export,
  type Patch,
} from "@decky/ui";
import type { FC } from "react";

import { resolveContextMenuAppId, resolvePatchedContextMenuAppId } from "./menuAppId";

const gameRouteBase = "/game-cheats-deck";
const pluginTitle = "GC Deck";

function insertGcDeckItem(children: unknown[], appid: number) {
  const existingIndex = children.findIndex((item: any) => item?.key === "game-cheats-deck");
  if (existingIndex !== -1) children.splice(existingIndex, 1);

  const propertiesIndex = children.findIndex((item) =>
    findInReactTree(item, (node: any) => node?.onSelected && node.onSelected.toString().includes("AppProperties")),
  );
  const insertIndex = propertiesIndex === -1 ? children.length : propertiesIndex;

  children.splice(
    insertIndex,
    0,
    <MenuItem
      key="game-cheats-deck"
      onSelected={() => {
        Navigation.Navigate(`${gameRouteBase}/${appid}`);
      }}
    >
      {pluginTitle}
    </MenuItem>,
  );
}

function isAppContextMenu(items: unknown[]) {
  return !!items?.length && !!findInReactTree(
    items,
    (node: any) => node?.props?.onSelected && node.props.onSelected.toString().includes("launchSource"),
  );
}

function appidFromMenu(component: any, fallback: number) {
  if (component?._owner?.pendingProps?.overview?.appid) {
    return component._owner.pendingProps.overview.appid;
  }
  const foundApp = findInTree(component?.props?.children, (node: any) => node?.app?.appid, {
    walkable: ["props", "children"],
  });
  return foundApp?.app?.appid ?? fallback;
}

function patchMenuItems(menuItems: unknown[], cachedAppid: number, latestAppid: number) {
  insertGcDeckItem(menuItems, resolvePatchedContextMenuAppId(menuItems, cachedAppid, latestAppid));
}

export function contextMenuPatch(LibraryContextMenu: any) {
  const patches: { outer?: Patch; inner?: Patch; unpatch: () => void } = {
    unpatch: () => undefined,
  };
  let latestAppid = 0;

  patches.outer = afterPatch(LibraryContextMenu.prototype, "render", (_args: unknown[], component: any) => {
    const appid = appidFromMenu(component, 0);
    latestAppid = resolveContextMenuAppId(Array.isArray(component?.props?.children) ? component.props.children : [], appid);

    if (!patches.inner) {
      patches.inner = afterPatch(component, "type", (_typeArgs: unknown[], ret: any) => {
        afterPatch(ret.type.prototype, "render", (_renderArgs: unknown[], ret2: any) => {
          const menuItems = ret2?.props?.children?.[0];
          if (!isAppContextMenu(menuItems)) return ret2;
          patchMenuItems(menuItems, appid, latestAppid);
          return ret2;
        });

        afterPatch(ret.type.prototype, "shouldComponentUpdate", ([nextProps]: any[], shouldUpdate: boolean) => {
          if (shouldUpdate === true && Array.isArray(nextProps?.children)) {
            patchMenuItems(nextProps.children, appid, latestAppid);
          }
          return shouldUpdate;
        });

        return ret;
      });
    } else if (Array.isArray(component?.props?.children)) {
      patchMenuItems(component.props.children, appid, latestAppid);
    }

    return component;
  });

  patches.unpatch = () => {
    patches.outer?.unpatch();
    patches.inner?.unpatch();
  };
  return patches;
}

export const LibraryContextMenu = fakeRenderComponent(
  Object.values(
    findModuleByExport((exported: Export) =>
      !!exported?.toString?.().includes("().LibraryContextMenu"),
    ),
  ).find((sibling: any) => sibling?.toString?.().includes("navigator:")) as FC,
).type;
