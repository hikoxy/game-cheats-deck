declare module "@decky/api" {
  import type { ReactNode } from "react";

  export function definePlugin(plugin: () => {
    name: string;
    titleView?: ReactNode;
    content: ReactNode;
    icon?: ReactNode;
    onDismount?: () => void;
  }): unknown;

  export const routerHook: {
    addRoute(path: string, component: unknown, options?: Record<string, unknown>): void;
    removeRoute(path: string): void;
  };

  export function callable<Args extends unknown[], Return>(
    name: string,
  ): (...args: Args) => Promise<Return>;

  export const toaster: {
    toast(data: { title: string; body: string; duration?: number; showToast?: boolean }): void;
  };
}

declare module "@decky/ui" {
  import type { ComponentType, ReactNode } from "react";

  export const Button: ComponentType<Record<string, unknown>>;
  export const ButtonItem: ComponentType<Record<string, unknown>>;
  export const ConfirmModal: ComponentType<{
    strTitle?: ReactNode;
    strDescription?: ReactNode;
    strOKButtonText?: ReactNode;
    strCancelButtonText?: ReactNode;
    bDestructiveWarning?: boolean;
    onOK?(): void;
    onCancel?(): void;
    closeModal?(): void;
  }>;
  export const Field: ComponentType<Record<string, unknown>>;
  export const Focusable: ComponentType<Record<string, unknown>>;
  export const MenuItem: ComponentType<Record<string, unknown>>;
  export const Navigation: {
    Navigate(path: string): void;
  };
  export const PanelSection: ComponentType<{ title?: string; children?: ReactNode }>;
  export const PanelSectionRow: ComponentType<{ children?: ReactNode }>;
  export const ProgressBar: ComponentType<Record<string, unknown>>;
  export const SidebarNavigation: ComponentType<Record<string, unknown>>;
  export const TextField: ComponentType<Record<string, unknown>>;
  export function useParams<T>(): T;
  export function showModal(modal: ReactNode): { Close(): void };

  export type Export = unknown;
  export type Patch = { unpatch(): void };
  export function afterPatch(target: unknown, method: string, handler: (...args: any[]) => unknown): Patch;
  export function fakeRenderComponent(component: unknown): { type: unknown };
  export function findInReactTree(node: unknown, filter: (node: any) => boolean): unknown;
  export function findInTree(
    node: unknown,
    filter: (node: any) => boolean,
    options: { walkable?: string[] },
  ): any;
  export function findModuleByExport(filter: (exported: any) => boolean): Record<string, unknown>;
}

declare const SteamClient:
  | undefined
  | {
      Apps: {
        RegisterForAppDetails(
          appid: number,
          callback: (details: { strLaunchOptions?: string; strDisplayName?: string; strShortcutExe?: string }) => void,
        ): { unregister: () => void };
        SetAppLaunchOptions(appid: number, options: string): void;
      };
    };

declare const appDetailsStore:
  | undefined
  | {
      GetAppID(): number | undefined;
    };
