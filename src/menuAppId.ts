function asFiniteAppId(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : null;
}

function appidFromOwner(node: any): number | null {
  return asFiniteAppId(node?._owner?.pendingProps?.overview?.appid);
}

function appidFromTree(node: unknown): number | null {
  if (Array.isArray(node)) {
    for (const child of node) {
      const childAppid = appidFromTree(child);
      if (childAppid !== null) return childAppid;
    }
    return null;
  }

  if (!node || typeof node !== "object") return null;
  const appid = asFiniteAppId((node as any)?.app?.appid);
  if (appid !== null) return appid;

  const propsChildren = (node as any)?.props?.children;
  if (Array.isArray(propsChildren)) {
    for (const child of propsChildren) {
      const childAppid = appidFromTree(child);
      if (childAppid !== null) return childAppid;
    }
  } else {
    const childAppid = appidFromTree(propsChildren);
    if (childAppid !== null) return childAppid;
  }

  return null;
}

export function resolveContextMenuAppId(menuItems: unknown[], fallbackAppid: number): number {
  for (const item of menuItems) {
    const ownerAppid = appidFromOwner(item);
    if (ownerAppid !== null) return ownerAppid;
  }

  const treeAppid = appidFromTree(menuItems);
  return treeAppid ?? fallbackAppid;
}

export function resolvePatchedContextMenuAppId(
  menuItems: unknown[],
  cachedFallbackAppid: number,
  latestFallbackAppid: number,
): number {
  const fallbackAppid = asFiniteAppId(latestFallbackAppid) ?? cachedFallbackAppid;
  return resolveContextMenuAppId(menuItems, fallbackAppid);
}
