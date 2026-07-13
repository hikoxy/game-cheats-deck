import { definePlugin, routerHook, toaster } from "@decky/api";
import {
  Button,
  ButtonItem,
  Field,
  Focusable,
  PanelSection,
  PanelSectionRow,
  ProgressBar,
  SidebarNavigation,
  TextField,
  useParams,
} from "@decky/ui";
import type { CSSProperties } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  autoSearchFailureState,
  autoSearchQueryFromAppDetails,
  refreshIndexResultState,
  resolveActiveAppId,
  shouldAutoSearchApp,
} from "./appSearch";
import { protonBindingWarning } from "./appSupport";
import { backend } from "./backend";
import { createBindingActions, ownedBoundPath } from "./bindingActions";
import type { BindingLifecycleDependencies } from "./bindingLifecycle";
import { showTrainerDeleteConfirmation } from "./deleteConfirmation";
import { resultSummary } from "./displayText";
import { downloadAndBindTrainer } from "./downloadActions";
import {
  findDownloadedTrainerForResult,
  relevantInstalledTrainers,
  trainerBindingState,
} from "./gameTrainer";
import { contextMenuPatch, LibraryContextMenu } from "./patch";
import type { FlingIndexRefreshResult, FuzzyCandidate, InstalledTrainer, MirrorEntry } from "./types";
import { withTimeout } from "./utils/promiseTimeout";

type Status = "idle" | "busy" | "error";
type Locale = "en" | "zh-CN";
type IndexInitializationState = "initializing" | "ready" | "error";

const localeStorageKey = "game-cheats-deck-locale";
const gameRoute = "/game-cheats-deck/:appid";
const pluginTitle = "GC Deck";

const copy = {
  en: {
    mainSettings: "Settings",
    language: "Language",
    english: "English",
    simplifiedChinese: "简体中文",
    openFromGameTitle: "Open from a game",
    openFromGameDescription: `Open a game's settings menu in Steam, then choose ${pluginTitle}.`,
    openFromGameMenu: "Open from a game menu",
    downloadedBound: "Downloaded · Bound to this game",
    downloaded: "Downloaded",
    notDownloaded: "Not downloaded",
    downloadTrainer: "Download trainer",
    bindToThisGame: "Bind to this game",
    bound: "Bound",
    boundToThisGame: "Bound to this game",
    deleteTrainer: "Delete trainer",
    unbindTrainer: "Unbind trainer",
    unbindingTrainer: "Removing trainer from this game's launch options...",
    trainerUnbound: "Trainer unbound from game.",
    failedUnbindTrainer: "Failed to unbind trainer.",
    confirmDeleteTrainer: "Delete trainer and remove bindings?",
    confirmDeleteTrainerDescription: (name: string) =>
      `${name} will be unbound from every Steam app before its files are deleted.`,
    confirmDelete: "Delete",
    cancel: "Cancel",
    readingGameDetails: "Reading game details...",
    failedLoadLibrary: "Failed to load trainer library.",
    noGameTitle: "No game title was available. Use the Search page for manual search.",
    searchingFlingFor: (query: string) => `Searching FLiNG for ${query}...`,
    flingSearchTimeout: "FLiNG search timed out after 20 seconds.",
    trainerResultsForGame: (count: number) => `${count} trainer result(s) for this game.`,
    noTrainerResultsForGame: "No trainer results found for this game.",
    searchFailed: "Search failed.",
    refreshTrainerList: "Sync cached trainer index",
    refreshingTrainerList: "Synchronizing the cached trainer index...",
    initializingTrainerList: "Preparing trainer list",
    initializingTrainerListDescription: "Syncing the trainer list for the first time. This can take a moment.",
    trainerListInitializationFailed: "Could not prepare the trainer list. Use Refresh trainer list in Settings to try again.",
    trainerListRefreshed: (count: number) => `Cached trainer index synchronized with ${count} FLiNG entries.`,
    localTrainerListReady: "Local trainer list is ready.",
    usingLocalTrainerList: "Trainer list refresh is unavailable. Using the local trainer list.",
    refreshTrainerListFailed: "Trainer list refresh failed.",
    failedReadGameDetails: "Failed to read current game details.",
    downloadingAndInstalling: (name: string) => `Downloading and installing ${name}...`,
    downloadFailed: "Download failed.",
    openBeforeBinding: "Open this from a Steam game page before binding a trainer.",
    bindingTrainer: "Binding trainer to this game's launch options...",
    trainerBoundStart: "Trainer is bound.",
    trainerBound: "Trainer bound to game.",
    failedBindTrainer: "Failed to bind trainer.",
    bindingRecordFailed: (appid: number) => `Trainer was rolled back because its binding record could not be saved for app ${appid}.`,
    bindingRollbackFailed: (appid: number) => `Binding record and rollback both failed for app ${appid}. Check its launch options.`,
    appUnbindFailed: (appid: number) => `Failed to unbind trainer from app ${appid}.`,
    trainerDeleteFailed: "Trainer files were not deleted.",
    launchOptionsDidNotPersist: (appid: number) =>
      `Launch options did not persist for app ${appid}. Open ${pluginTitle} from the game's context menu and try again.`,
    launchOptionsConflict: (appid: number) => `App ${appid} has CheatDeck or manual trainer launch options. Remove them manually before binding with ${pluginTitle}.`,
    launchOptionsRollbackFailed: (appid: number) => `App ${appid} launch options could not be confirmed or restored. Check them manually.`,
    trainerUntracked: `This trainer is not tracked by this ${pluginTitle} installation. Remove its Steam launch options manually before deleting it.`,
    game: "Game",
    trainerResults: "Trainer results",
    noResultsYet: "No results yet",
    gamePageOnly: "This page only shows trainer information for the current game.",
    downloadedForThisGame: "Downloaded for this game",
    downloadFromResults: "Download a trainer from the results above.",
    manualSearch: "Manual search",
    searchFlingManually: "Search trainer manually.",
    enterTwoCharacters: "Enter at least two characters.",
    searchingFling: "Searching FLiNG...",
    trainerResultCount: (count: number) => `${count} trainer result(s).`,
    noResultsFound: "No results found.",
    noExactResults: "No exact matches.",
    possibleMatches: "Possible matches",
    possibleMatchCount: (count: number) => `No exact matches. Showing ${count} possible match(es).`,
    keyword: "Keyword",
    search: "Search",
    searchResults: "Search results",
    noSearchResults: "No search results",
    enterGameTitle: "Enter a game title or trainer keyword.",
    library: "Library",
    manageDownloadedTrainers: "Manage downloaded trainers.",
    trainerBoundToThisGame: "Trainer is bound to this game.",
    deletingTrainer: (name: string) => `Deleting ${name}...`,
    trainerDeleted: "Trainer deleted.",
    failedDeleteTrainer: "Failed to delete trainer.",
    noTrainersInstalled: "No trainers installed",
    downloadFromGameOrSearch: "Download a trainer from the Game or Search page.",
  },
  "zh-CN": {
    mainSettings: "设置",
    language: "语言",
    english: "English",
    simplifiedChinese: "简体中文",
    openFromGameTitle: "请从游戏进入",
    openFromGameDescription: `在 Steam 的游戏设置菜单中打开 ${pluginTitle}。`,
    openFromGameMenu: "请从游戏菜单打开",
    downloadedBound: "已下载 · 已绑定到本游戏",
    downloaded: "已下载",
    notDownloaded: "未下载",
    downloadTrainer: "下载修改器",
    bindToThisGame: "绑定到本游戏",
    bound: "已绑定",
    boundToThisGame: "已绑定到本游戏",
    deleteTrainer: "删除修改器",
    unbindTrainer: "解除修改器绑定",
    unbindingTrainer: "正在从本游戏启动项解除修改器绑定...",
    trainerUnbound: "已解除本游戏的修改器绑定。",
    failedUnbindTrainer: "解除修改器绑定失败。",
    confirmDeleteTrainer: "删除修改器并解除绑定？",
    confirmDeleteTrainerDescription: (name: string) => `删除 ${name} 文件前，将先从所有 Steam 应用中解除绑定。`,
    confirmDelete: "删除",
    cancel: "取消",
    readingGameDetails: "正在读取游戏信息...",
    failedLoadLibrary: "无法加载本地修改器库。",
    noGameTitle: "没有可用的游戏标题。请到搜索页手动搜索。",
    searchingFlingFor: (query: string) => `正在搜索 FLiNG：${query}...`,
    flingSearchTimeout: "FLiNG 搜索超过 20 秒。",
    trainerResultsForGame: (count: number) => `本游戏找到 ${count} 个修改器结果。`,
    noTrainerResultsForGame: "没有找到本游戏的修改器。",
    searchFailed: "搜索失败。",
    refreshTrainerList: "同步缓存的修改器索引",
    refreshingTrainerList: "正在同步缓存的修改器索引...",
    initializingTrainerList: "正在准备修改器列表",
    initializingTrainerListDescription: "首次同步修改器列表，可能需要一点时间。",
    trainerListInitializationFailed: "无法准备修改器列表。请在设置中使用“刷新修改器列表”重试。",
    trainerListRefreshed: (count: number) => `缓存的修改器索引已同步，共 ${count} 条 FLiNG 记录。`,
    localTrainerListReady: "本地修改器列表已就绪。",
    usingLocalTrainerList: "无法刷新修改器列表，正在使用本地列表。",
    refreshTrainerListFailed: "刷新修改器列表失败。",
    failedReadGameDetails: "无法读取当前游戏信息。",
    downloadingAndInstalling: (name: string) => `正在下载并安装 ${name}...`,
    downloadFailed: "下载失败。",
    openBeforeBinding: "绑定修改器前，请先从 Steam 游戏页面打开本插件。",
    bindingTrainer: "正在绑定修改器到本游戏启动项...",
    trainerBoundStart: "修改器已绑定。",
    trainerBound: "修改器已绑定到游戏。",
    failedBindTrainer: "绑定修改器失败。",
    bindingRecordFailed: (appid: number) => `应用 ${appid} 的绑定记录无法保存，已恢复原启动项。`,
    bindingRollbackFailed: (appid: number) => `应用 ${appid} 的绑定记录与启动项恢复均失败，请检查启动项。`,
    appUnbindFailed: (appid: number) => `无法解除应用 ${appid} 的修改器绑定。`,
    trainerDeleteFailed: "修改器文件未删除。",
    launchOptionsDidNotPersist: (appid: number) =>
      `应用 ${appid} 的启动项没有保存。请从该游戏的上下文菜单重新打开 ${pluginTitle} 后再试。`,
    launchOptionsConflict: (appid: number) => `应用 ${appid} 已有 CheatDeck 或手动修改器启动项。请先手动移除，再用 ${pluginTitle} 绑定。`,
    launchOptionsRollbackFailed: (appid: number) => `应用 ${appid} 的启动项无法确认或恢复，请手动检查。`,
    trainerUntracked: `当前 ${pluginTitle} 安装未跟踪此修改器。删除前请先手动移除其 Steam 启动项。`,
    game: "游戏",
    trainerResults: "修改器结果",
    noResultsYet: "暂无结果",
    gamePageOnly: "此页面只显示当前游戏的修改器信息。",
    downloadedForThisGame: "本游戏已下载",
    downloadFromResults: "请从上方结果下载修改器。",
    manualSearch: "手动搜索",
    searchFlingManually: "手动搜索修改器。",
    enterTwoCharacters: "至少输入两个字符。",
    searchingFling: "正在搜索 FLiNG...",
    trainerResultCount: (count: number) => `找到 ${count} 个修改器结果。`,
    noResultsFound: "没有找到结果。",
    noExactResults: "没有精确结果。",
    possibleMatches: "可能匹配",
    possibleMatchCount: (count: number) => `没有精确结果，显示 ${count} 个可能匹配。`,
    keyword: "关键词",
    search: "搜索",
    searchResults: "搜索结果",
    noSearchResults: "没有搜索结果",
    enterGameTitle: "输入游戏名或修改器关键词。",
    library: "库",
    manageDownloadedTrainers: "管理已下载修改器。",
    trainerBoundToThisGame: "修改器已绑定到本游戏。",
    deletingTrainer: (name: string) => `正在删除 ${name}...`,
    trainerDeleted: "修改器已删除。",
    failedDeleteTrainer: "删除修改器失败。",
    noTrainersInstalled: "没有已安装修改器",
    downloadFromGameOrSearch: "请从游戏页或搜索页下载修改器。",
  },
} as const;

type Copy = (typeof copy)[Locale];

interface AppDetails {
  strLaunchOptions?: string;
  strDisplayName?: string;
  strShortcutExe?: string;
}

const stackStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: 8,
};

const searchFormStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "minmax(0, 1fr) 176px",
  gap: 8,
  alignItems: "center",
  width: "100%",
};

const searchInputStyle: CSSProperties = {
  minWidth: 0,
};

const searchButtonStyle: CSSProperties = {
  width: "100%",
  minWidth: 0,
};

const statusStyle: CSSProperties = {
  border: "1px solid rgba(255,255,255,0.14)",
  borderRadius: 6,
  padding: "8px 10px",
  background: "rgba(255,255,255,0.045)",
  overflow: "hidden",
};

const mutedStyle: CSSProperties = {
  opacity: 0.72,
  fontSize: 12,
  lineHeight: 1.35,
  overflowWrap: "anywhere",
};

const titleStyle: CSSProperties = {
  fontSize: 14,
  lineHeight: 1.25,
  overflowWrap: "anywhere",
};

const rowInfoStyle: CSSProperties = {
  minWidth: 0,
  width: "100%",
  overflow: "hidden",
};

const heroStyle: CSSProperties = {
  border: "1px solid rgba(255,255,255,0.16)",
  borderRadius: 6,
  padding: "10px 12px",
  background: "rgba(255,255,255,0.055)",
};

const gameTitleStyle: CSSProperties = {
  fontSize: 17,
  lineHeight: 1.2,
  fontWeight: 700,
  overflowWrap: "anywhere",
};

const languageOptionStyle: CSSProperties = {
  width: "100%",
  boxSizing: "border-box",
  padding: "10px 12px",
  borderRadius: 4,
  textAlign: "left",
};

function languageOptionVisualStyle(optionLocale: Locale, locale: Locale, focusedLocale: Locale | null): CSSProperties {
  const isFocused = focusedLocale === optionLocale;
  const isSelected = locale === optionLocale;
  return {
    ...languageOptionStyle,
    background: isFocused ? "rgba(255,255,255,0.24)" : isSelected ? "rgba(255,255,255,0.16)" : "rgba(255,255,255,0.06)",
    outline: isFocused ? "2px solid rgba(255,255,255,0.92)" : "1px solid rgba(255,255,255,0.08)",
    boxShadow: isFocused ? "0 0 0 3px rgba(102,192,244,0.36)" : "none",
  };
}

function readInitialLocale(): Locale {
  if (typeof window === "undefined") return "en";
  return window.localStorage.getItem(localeStorageKey) === "zh-CN" ? "zh-CN" : "en";
}

function useLocale() {
  const [locale, setLocaleState] = useState<Locale>(() => readInitialLocale());

  function setLocale(nextLocale: Locale) {
    setLocaleState(nextLocale);
    window.localStorage.setItem(localeStorageKey, nextLocale);
  }

  return { locale, setLocale, text: copy[locale] };
}

function currentAppId(): number | null {
  const appid = typeof appDetailsStore !== "undefined" ? appDetailsStore?.GetAppID?.() : undefined;
  return typeof appid === "number" && Number.isFinite(appid) ? appid : null;
}

function useActiveAppId(routeAppid?: number): number | null {
  const [liveAppid, setLiveAppid] = useState<number | null>(() => currentAppId());

  useEffect(() => {
    if (routeAppid !== undefined) {
      setLiveAppid(null);
      return;
    }

    function updateLiveAppid() {
      const nextAppid = currentAppId();
      setLiveAppid((previous) => (previous === nextAppid ? previous : nextAppid));
    }

    updateLiveAppid();
    const timer = window.setInterval(updateLiveAppid, 1000);
    return () => window.clearInterval(timer);
  }, [routeAppid]);

  return useMemo(() => resolveActiveAppId(routeAppid, liveAppid), [routeAppid, liveAppid]);
}

function readAppDetails(appid: number): Promise<AppDetails> {
  return new Promise((resolve, reject) => {
    if (typeof SteamClient === "undefined") {
      reject(new Error("SteamClient is not available"));
      return;
    }

    const registration = SteamClient.Apps.RegisterForAppDetails(appid, (details) => {
      resolve(details);
    });
    setTimeout(() => registration.unregister(), 1000);
  });
}

function readAppDetailsWithTimeout(appid: number): Promise<AppDetails> {
  return withTimeout(
    readAppDetails(appid),
    3_000,
    `Steam app ${appid} details timed out. Reopen ${pluginTitle} from the current game's context menu.`,
  );
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function bindingLifecycleDependencies(): BindingLifecycleDependencies {
  return {
    readAppDetails: readAppDetailsWithTimeout,
    setLaunchOptions(appid, launchOptions) {
      if (typeof SteamClient === "undefined") throw new Error("SteamClient is not available");
      SteamClient.Apps.SetAppLaunchOptions(appid, launchOptions);
    },
    waitForReadback: (delayMs) => wait(delayMs),
    now: () => Date.now(),
    bindLaunchOptions: backend.bindLaunchOptions,
    unbindLaunchOptions: backend.unbindLaunchOptions,
    listBindings: backend.listBindings,
    recordBinding: backend.recordBinding,
    forgetBinding: backend.forgetBinding,
    isTrainerSafelyTracked: backend.isTrainerSafelyTracked,
    deleteTrainer: backend.deleteTrainer,
  };
}

function validateTrainerBinding(appid: number, details: AppDetails) {
  const warning = protonBindingWarning({
    appid,
    displayName: details.strDisplayName,
    shortcutExe: details.strShortcutExe,
  });
  if (warning) throw new Error(warning);
}

function confirmTrainerDeletion(trainer: InstalledTrainer, text: Copy): Promise<boolean> {
  return showTrainerDeleteConfirmation({
    title: text.confirmDeleteTrainer,
    description: text.confirmDeleteTrainerDescription(trainer.trainer_name),
    confirm: text.confirmDelete,
    cancel: text.cancel,
  });
}

function notify(body: string) {
  toaster.toast({ title: pluginTitle, body, duration: 2500, showToast: true });
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

async function ownedStatusFromLaunchOptions(appid: number, launchOptions?: string): Promise<string | null> {
  return ownedBoundPath(appid, launchOptions, await backend.listBindings());
}

function StatusPanel({ status, message }: { status: Status; message: string }) {
  const color = status === "error" ? "#ffb4a8" : status === "busy" ? "#9bd7ff" : "#d7e7ff";
  return (
    <PanelSectionRow>
      <div style={{ ...statusStyle, borderColor: color }}>
        <div style={{ ...mutedStyle, color, opacity: 0.9 }}>{message}</div>
      </div>
    </PanelSectionRow>
  );
}

function IndexInitializationNotice({ state, text }: { state: IndexInitializationState; text: Copy }) {
  if (state === "ready") return null;

  const isInitializing = state === "initializing";
  return (
    <PanelSectionRow>
      <div style={{ ...statusStyle, borderColor: isInitializing ? "#9bd7ff" : "#ffb4a8" }}>
        {isInitializing && (
          <div style={{ color: "#9bd7ff", fontSize: 12, marginBottom: 3 }}>{text.initializingTrainerList}</div>
        )}
        <div style={{ ...mutedStyle, color: isInitializing ? undefined : "#ffb4a8", opacity: 0.9 }}>
          {isInitializing ? text.initializingTrainerListDescription : text.trainerListInitializationFailed}
        </div>
        {isInitializing && (
          <div style={{ marginTop: 8 }}>
            <ProgressBar indeterminate />
          </div>
        )}
      </div>
    </PanelSectionRow>
  );
}

function GameHeader({
  appid,
  gameName,
  text,
}: {
  appid: number | null;
  gameName: string;
  text: Copy;
}) {
  return (
    <PanelSectionRow>
      <div style={heroStyle}>
        <div style={mutedStyle}>{appid ? `Steam app ${appid}` : text.openFromGameMenu}</div>
        <div style={gameTitleStyle}>{gameName || pluginTitle}</div>
      </div>
    </PanelSectionRow>
  );
}

function ResultRow({
  entry,
  disabled,
  downloadedTrainer,
  boundTrainerPath,
  onDownload,
  onBind,
  text,
}: {
  entry: MirrorEntry;
  disabled: boolean;
  downloadedTrainer?: InstalledTrainer | null;
  boundTrainerPath?: string | null;
  onDownload: () => void;
  onBind?: (trainer: InstalledTrainer) => void;
  text: Copy;
}) {
  const state = trainerBindingState(downloadedTrainer ?? null, boundTrainerPath ?? null);
  const stateLabel = state === "bound" ? text.downloadedBound : text.downloaded;

  return (
    <>
      <PanelSectionRow>
        <div style={rowInfoStyle}>
          <div style={titleStyle}>{entry.trainer_name}</div>
          <div style={mutedStyle}>{resultSummary(entry)}</div>
          {state !== "not_downloaded" && <div style={{ ...mutedStyle, opacity: 0.9 }}>{stateLabel}</div>}
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        {state === "not_downloaded" && (
          <ButtonItem disabled={disabled} onClick={onDownload}>
            {text.downloadTrainer}
          </ButtonItem>
        )}
        {state === "downloaded" && downloadedTrainer && onBind && (
          <ButtonItem disabled={disabled} onClick={() => onBind(downloadedTrainer)}>
            {text.bindToThisGame}
          </ButtonItem>
        )}
        {state === "bound" && <ButtonItem disabled>{text.bound}</ButtonItem>}
      </PanelSectionRow>
    </>
  );
}

function TrainerRow({
  trainer,
  disabled,
  boundTrainerPath,
  onBind,
  onDelete,
  text,
}: {
  trainer: InstalledTrainer;
  disabled: boolean;
  boundTrainerPath?: string | null;
  onBind?: () => void;
  onDelete?: () => void;
  text: Copy;
}) {
  const state = trainerBindingState(trainer, boundTrainerPath ?? null);
  return (
    <>
      <PanelSectionRow>
        <div style={rowInfoStyle}>
          <div style={titleStyle}>{trainer.trainer_name}</div>
          <div style={{ ...mutedStyle, opacity: 0.9 }}>{state === "bound" ? text.boundToThisGame : text.downloaded}</div>
        </div>
      </PanelSectionRow>
      {(onBind || onDelete) && (
        <PanelSectionRow>
          {state !== "bound" && onBind && (
            <ButtonItem disabled={disabled} onClick={onBind}>
              {text.bindToThisGame}
            </ButtonItem>
          )}
          {onDelete && (
            <ButtonItem disabled={disabled} onClick={onDelete}>
              {text.deleteTrainer}
            </ButtonItem>
          )}
        </PanelSectionRow>
      )}
    </>
  );
}

function useTrainerLibrary() {
  const [library, setLibrary] = useState<InstalledTrainer[]>([]);

  async function refreshLibrary() {
    const trainers = await backend.listTrainers();
    setLibrary(trainers);
    return trainers;
  }

  return { library, refreshLibrary };
}

function refreshStatus(result: FlingIndexRefreshResult, text: Copy) {
  return refreshIndexResultState(
    result,
    text.trainerListRefreshed(result.entries),
    text.usingLocalTrainerList,
    text.refreshTrainerListFailed,
  );
}

function GamePage({
  appidOverride,
  indexInitialization,
  text,
}: {
  appidOverride?: number;
  indexInitialization: IndexInitializationState;
  text: Copy;
}) {
  const { library, refreshLibrary } = useTrainerLibrary();
  const [results, setResults] = useState<MirrorEntry[]>([]);
  const [candidates, setCandidates] = useState<FuzzyCandidate[]>([]);
  const [status, setStatus] = useState<Status>("idle");
  const [message, setMessage] = useState<string>(text.readingGameDetails);
  const [gameName, setGameName] = useState("");
  const [boundTrainerPath, setBoundTrainerPath] = useState<string | null>(null);
  const searchedAppidRef = useRef<number | null>(null);

  const appid = useActiveAppId(appidOverride);
  const relevantLibrary = useMemo(() => relevantInstalledTrainers(gameName, library), [gameName, library]);

  useEffect(() => {
    refreshLibrary().catch((error: unknown) => {
      setStatus("error");
      setMessage(errorMessage(error, text.failedLoadLibrary));
    });
  }, []);

  useEffect(() => {
    if (indexInitialization === "initializing") return;
    const targetAppid = appid;
    if (targetAppid === null || !shouldAutoSearchApp(targetAppid, searchedAppidRef.current)) return;
    let cancelled = false;
    searchedAppidRef.current = targetAppid;
    setResults([]);
    setCandidates([]);
    setGameName("");
    setBoundTrainerPath(null);
    setStatus("busy");
    setMessage(text.readingGameDetails);
    readAppDetailsWithTimeout(targetAppid)
      .then(async (details) => {
        if (cancelled) return;
        setGameName(details.strDisplayName ?? "");
        setBoundTrainerPath(await ownedStatusFromLaunchOptions(targetAppid, details.strLaunchOptions));
        const nextLibrary = await refreshLibrary().catch(() => [] as InstalledTrainer[]);
        if (cancelled) return;
        const hasLocalTrainerForGame = relevantInstalledTrainers(details.strDisplayName ?? "", nextLibrary).length > 0;
        const initialQuery = autoSearchQueryFromAppDetails(details);
        if (!initialQuery) {
          setStatus("error");
          setMessage(text.noGameTitle);
          return;
        }
        setStatus("busy");
        setMessage(text.searchingFlingFor(initialQuery));
        try {
          const outcome = await withTimeout(
            backend.searchWithCandidates(initialQuery),
            20_000,
            text.flingSearchTimeout,
          );
          if (cancelled) return;
          setResults(outcome.results);
          setCandidates(outcome.candidates);
          setStatus("idle");
          setMessage(
            outcome.results.length
              ? text.trainerResultsForGame(outcome.results.length)
              : outcome.candidates.length
                ? text.possibleMatchCount(outcome.candidates.length)
                : text.noTrainerResultsForGame,
          );
        } catch (error) {
          if (cancelled) return;
          const nextState = autoSearchFailureState(hasLocalTrainerForGame, errorMessage(error, text.searchFailed));
          setStatus(nextState.status);
          setMessage(nextState.message);
        }
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setStatus("error");
        setMessage(errorMessage(error, text.failedReadGameDetails));
      });

    return () => {
      cancelled = true;
    };
  }, [appid, indexInitialization, text]);

  async function download(entry: MirrorEntry) {
    setStatus("busy");
    setMessage(text.downloadingAndInstalling(entry.trainer_name));
    try {
      await downloadAndBindTrainer(entry, {
        download: backend.download,
        refreshLibrary,
        bind,
      });
    } catch (error) {
      setStatus("error");
      setMessage(errorMessage(error, text.downloadFailed));
    }
  }

  const { bind, unbind, deleteTrainer } = createBindingActions({
    appid,
    text,
    dependencies: bindingLifecycleDependencies(),
    refreshLibrary,
    confirmDelete: (trainer) => confirmTrainerDeletion(trainer, text),
    notify,
    validateBinding: validateTrainerBinding,
    setStatus,
    setMessage,
    setBoundTrainerPath,
    boundMessage: text.trainerBoundStart,
  });

  return (
    <Focusable style={stackStyle}>
      <PanelSection title={text.game}>
        <GameHeader appid={appid} gameName={gameName} text={text} />
        <IndexInitializationNotice state={indexInitialization} text={text} />
        {indexInitialization !== "initializing" && <StatusPanel status={status} message={message} />}
        {boundTrainerPath && (
          <PanelSectionRow>
            <ButtonItem disabled={status === "busy"} onClick={() => void unbind()}>
              {text.unbindTrainer}
            </ButtonItem>
          </PanelSectionRow>
        )}
      </PanelSection>

      <PanelSection title={text.trainerResults}>
        {results.length === 0 && (
          <PanelSectionRow>
            <Field label={text.noResultsYet} description={text.gamePageOnly} />
          </PanelSectionRow>
        )}
        {results.map((entry) => {
          const downloadedTrainer = findDownloadedTrainerForResult(entry, library);
          return (
            <ResultRow
              key={entry.id}
              entry={entry}
              disabled={status === "busy"}
              downloadedTrainer={downloadedTrainer}
              boundTrainerPath={boundTrainerPath}
              onDownload={() => void download(entry)}
              onBind={(trainer) => void bind(trainer)}
              text={text}
            />
          );
        })}
      </PanelSection>

      {candidates.length > 0 && (
        <PanelSection title={text.possibleMatches}>
          {candidates.map((entry) => {
            const downloadedTrainer = findDownloadedTrainerForResult(entry, library);
            return (
              <ResultRow
                key={entry.id}
                entry={entry}
                disabled={status === "busy"}
                downloadedTrainer={downloadedTrainer}
                boundTrainerPath={boundTrainerPath}
                onDownload={() => void download(entry)}
                onBind={(trainer) => void bind(trainer)}
                text={text}
              />
            );
          })}
        </PanelSection>
      )}

      <PanelSection title={text.downloadedForThisGame}>
        {relevantLibrary.length === 0 && (
          <PanelSectionRow>
            <Field label={text.notDownloaded} description={text.downloadFromResults} />
          </PanelSectionRow>
        )}
        {relevantLibrary.map((trainer) => (
          <TrainerRow
            key={trainer.id}
            trainer={trainer}
            disabled={status === "busy"}
            boundTrainerPath={boundTrainerPath}
            onBind={() => void bind(trainer)}
            onDelete={() => void deleteTrainer(trainer)}
            text={text}
          />
        ))}
      </PanelSection>
    </Focusable>
  );
}

function SearchPage({
  appidOverride,
  indexInitialization,
  text,
}: {
  appidOverride?: number;
  indexInitialization: IndexInitializationState;
  text: Copy;
}) {
  const { library, refreshLibrary } = useTrainerLibrary();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<MirrorEntry[]>([]);
  const [candidates, setCandidates] = useState<FuzzyCandidate[]>([]);
  const [status, setStatus] = useState<Status>("idle");
  const [message, setMessage] = useState<string>(text.searchFlingManually);
  const [boundTrainerPath, setBoundTrainerPath] = useState<string | null>(null);
  const appid = useActiveAppId(appidOverride);

  useEffect(() => {
    refreshLibrary().catch((error: unknown) => {
      setStatus("error");
      setMessage(errorMessage(error, text.failedLoadLibrary));
    });
    if (appid !== null) {
      readAppDetailsWithTimeout(appid)
        .then(async (details) => setBoundTrainerPath(await ownedStatusFromLaunchOptions(appid, details.strLaunchOptions)))
        .catch(() => setBoundTrainerPath(null));
    }
  }, [appid, text]);

  async function search() {
    if (indexInitialization === "initializing") {
      setStatus("idle");
      setMessage(text.initializingTrainerListDescription);
      return;
    }
    const normalized = query.trim();
    if (normalized.length < 2) {
      setMessage(text.enterTwoCharacters);
      return;
    }
    setStatus("busy");
    setMessage(text.searchingFling);
    setCandidates([]);
    try {
      const outcome = await withTimeout(
        backend.searchWithCandidates(normalized),
        20_000,
        text.flingSearchTimeout,
      );
      setResults(outcome.results);
      setCandidates(outcome.candidates);
      setStatus("idle");
      setMessage(
        outcome.results.length
          ? text.trainerResultCount(outcome.results.length)
          : outcome.candidates.length
            ? text.possibleMatchCount(outcome.candidates.length)
            : text.noResultsFound,
      );
    } catch (error) {
      setStatus("error");
      setMessage(errorMessage(error, text.searchFailed));
    }
  }

  async function download(entry: MirrorEntry) {
    setStatus("busy");
    setMessage(text.downloadingAndInstalling(entry.trainer_name));
    try {
      await downloadAndBindTrainer(entry, {
        download: backend.download,
        refreshLibrary,
        bind,
      });
    } catch (error) {
      setStatus("error");
      setMessage(errorMessage(error, text.downloadFailed));
    }
  }

  const { bind, unbind } = createBindingActions({
    appid,
    text,
    dependencies: bindingLifecycleDependencies(),
    refreshLibrary,
    confirmDelete: (trainer) => confirmTrainerDeletion(trainer, text),
    notify,
    validateBinding: validateTrainerBinding,
    setStatus,
    setMessage,
    setBoundTrainerPath,
    boundMessage: text.trainerBoundStart,
  });

  return (
    <Focusable style={stackStyle}>
      <PanelSection title={text.manualSearch}>
        <IndexInitializationNotice state={indexInitialization} text={text} />
        {indexInitialization !== "initializing" && <StatusPanel status={status} message={message} />}
        {boundTrainerPath && (
          <PanelSectionRow>
            <ButtonItem disabled={status === "busy"} onClick={() => void unbind()}>
              {text.unbindTrainer}
            </ButtonItem>
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <div style={searchFormStyle}>
            <div style={searchInputStyle}>
              <TextField
                placeholder={text.keyword}
                value={query}
                onChange={(event: { target: { value: string } }) => setQuery(event.target.value)}
                onKeyDown={(event: { key: string }) => {
                  if (event.key === "Enter") void search();
                }}
              />
            </div>
            <Button
              style={searchButtonStyle}
              disabled={status === "busy" || indexInitialization === "initializing"}
              onClick={() => void search()}
            >
              {text.search}
            </Button>
          </div>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title={text.searchResults}>
        {results.length === 0 && (
          <PanelSectionRow>
            <Field label={candidates.length ? text.noExactResults : text.noSearchResults} description={text.enterGameTitle} />
          </PanelSectionRow>
        )}
        {results.map((entry) => (
          <ResultRow
            key={entry.id}
            entry={entry}
            disabled={status === "busy"}
            downloadedTrainer={findDownloadedTrainerForResult(entry, library)}
            boundTrainerPath={boundTrainerPath}
            onDownload={() => void download(entry)}
            onBind={(trainer) => void bind(trainer)}
            text={text}
          />
        ))}
      </PanelSection>

      {candidates.length > 0 && (
        <PanelSection title={text.possibleMatches}>
          {candidates.map((entry) => (
            <ResultRow
              key={entry.id}
              entry={entry}
              disabled={status === "busy"}
              downloadedTrainer={findDownloadedTrainerForResult(entry, library)}
              boundTrainerPath={boundTrainerPath}
              onDownload={() => void download(entry)}
              onBind={(trainer) => void bind(trainer)}
              text={text}
            />
          ))}
        </PanelSection>
      )}
    </Focusable>
  );
}

function SettingsPage({
  indexInitialization,
  locale,
  setLocale,
  text,
}: {
  indexInitialization: IndexInitializationState;
  locale: Locale;
  setLocale: (locale: Locale) => void;
  text: Copy;
}) {
  const [status, setStatus] = useState<Status>("idle");
  const [message, setMessage] = useState<string>(text.localTrainerListReady);

  async function refreshTrainerList() {
    setStatus("busy");
    setMessage(text.refreshingTrainerList);
    try {
      const result = await backend.refreshFlingIndex();
      const nextStatus = refreshStatus(result, text);
      setStatus(nextStatus.status);
      setMessage(nextStatus.message);
    } catch (error) {
      setStatus("error");
      setMessage(errorMessage(error, text.refreshTrainerListFailed));
    }
  }

  return (
    <Focusable style={stackStyle}>
      <PanelSection title={text.language}>
        <LanguageButtons locale={locale} setLocale={setLocale} text={text} />
      </PanelSection>
      <PanelSection>
        <IndexInitializationNotice state={indexInitialization} text={text} />
        {indexInitialization !== "initializing" && <StatusPanel status={status} message={message} />}
        <PanelSectionRow>
          <ButtonItem
            disabled={status === "busy" || indexInitialization === "initializing"}
            onClick={() => void refreshTrainerList()}
          >
            {text.refreshTrainerList}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </Focusable>
  );
}

function LibraryPage({ appidOverride, text }: { appidOverride?: number; text: Copy }) {
  const { library, refreshLibrary } = useTrainerLibrary();
  const [status, setStatus] = useState<Status>("idle");
  const [message, setMessage] = useState<string>(text.manageDownloadedTrainers);
  const [boundTrainerPath, setBoundTrainerPath] = useState<string | null>(null);
  const appid = useActiveAppId(appidOverride);

  useEffect(() => {
    refreshLibrary().catch((error: unknown) => {
      setStatus("error");
      setMessage(errorMessage(error, text.failedLoadLibrary));
    });
    if (appid !== null) {
      readAppDetailsWithTimeout(appid)
        .then(async (details) => setBoundTrainerPath(await ownedStatusFromLaunchOptions(appid, details.strLaunchOptions)))
        .catch(() => setBoundTrainerPath(null));
    }
  }, [appid, text]);

  const { bind, unbind, deleteTrainer } = createBindingActions({
    appid,
    text,
    dependencies: bindingLifecycleDependencies(),
    refreshLibrary,
    confirmDelete: (trainer) => confirmTrainerDeletion(trainer, text),
    notify,
    validateBinding: validateTrainerBinding,
    setStatus,
    setMessage,
    setBoundTrainerPath,
    boundMessage: text.trainerBoundToThisGame,
  });

  return (
    <Focusable style={stackStyle}>
      <PanelSection>
        <StatusPanel status={status} message={message} />
        {boundTrainerPath && (
          <PanelSectionRow>
            <ButtonItem disabled={status === "busy"} onClick={() => void unbind()}>
              {text.unbindTrainer}
            </ButtonItem>
          </PanelSectionRow>
        )}
        {library.length === 0 && (
          <PanelSectionRow>
            <Field label={text.noTrainersInstalled} description={text.downloadFromGameOrSearch} />
          </PanelSectionRow>
        )}
        {library.map((trainer) => (
          <TrainerRow
            key={trainer.id}
            trainer={trainer}
            disabled={status === "busy"}
            boundTrainerPath={boundTrainerPath}
            onBind={() => void bind(trainer)}
            onDelete={() => void deleteTrainer(trainer)}
            text={text}
          />
        ))}
      </PanelSection>
    </Focusable>
  );
}

function LanguageButtons({
  locale,
  setLocale,
  text,
}: {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  text: Copy;
}) {
  const [focusedLocale, setFocusedLocale] = useState<Locale | null>(locale);

  return (
    <>
      <PanelSectionRow>
        <Focusable
          style={languageOptionVisualStyle("en", locale, focusedLocale)}
          onClick={() => setLocale("en")}
          onOKButton={() => setLocale("en")}
          onGamepadFocus={() => setFocusedLocale("en")}
          onGamepadBlur={() => setFocusedLocale(null)}
        >
          {text.english}
        </Focusable>
      </PanelSectionRow>
      <PanelSectionRow>
        <Focusable
          style={languageOptionVisualStyle("zh-CN", locale, focusedLocale)}
          onClick={() => setLocale("zh-CN")}
          onOKButton={() => setLocale("zh-CN")}
          onGamepadFocus={() => setFocusedLocale("zh-CN")}
          onGamepadBlur={() => setFocusedLocale(null)}
        >
          {text.simplifiedChinese}
        </Focusable>
      </PanelSectionRow>
    </>
  );
}

function MainEntryPage() {
  const { locale, setLocale, text } = useLocale();

  return (
    <Focusable style={stackStyle}>
      <PanelSection title={text.language}>
        <LanguageButtons locale={locale} setLocale={setLocale} text={text} />
      </PanelSection>
      <PanelSection title={text.openFromGameTitle}>
        <PanelSectionRow>
          <Field label={pluginTitle} description={text.openFromGameDescription} />
        </PanelSectionRow>
      </PanelSection>
    </Focusable>
  );
}

function PageRouter({ appidOverride }: { appidOverride?: number } = {}) {
  const { locale, setLocale, text } = useLocale();
  const [indexInitialization, setIndexInitialization] = useState<IndexInitializationState>("initializing");

  useEffect(() => {
    let cancelled = false;
    const indexInitializationRequest = backend.ensureFlingIndex();
    indexInitializationRequest
      .then((result) => {
        if (!cancelled) setIndexInitialization(result.ok || result.cached ? "ready" : "error");
      })
      .catch(() => {
        if (!cancelled) setIndexInitialization("error");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <SidebarNavigation
      title={pluginTitle}
      showTitle={true}
      pages={[
        {
          title: text.game,
          content: (
            <GamePage
              key={`game-${appidOverride ?? "current"}`}
              appidOverride={appidOverride}
              indexInitialization={indexInitialization}
              text={text}
            />
          ),
          hideTitle: false,
        },
        {
          title: text.search,
          content: (
            <SearchPage
              key={`search-${appidOverride ?? "current"}`}
              appidOverride={appidOverride}
              indexInitialization={indexInitialization}
              text={text}
            />
          ),
          hideTitle: false,
        },
        {
          title: text.library,
          content: <LibraryPage key={`library-${appidOverride ?? "current"}`} appidOverride={appidOverride} text={text} />,
          hideTitle: false,
        },
        {
          title: text.mainSettings,
          content: (
            <SettingsPage
              indexInitialization={indexInitialization}
              locale={locale}
              setLocale={setLocale}
              text={text}
            />
          ),
          hideTitle: false,
        },
      ]}
    />
  );
}

function GameRoute() {
  const { appid } = useParams<{ appid: string | number }>();
  const numericAppid = typeof appid === "string" ? Number.parseInt(appid, 10) : appid;
  const resolvedAppid = Number.isFinite(numericAppid) ? numericAppid : undefined;
  return <PageRouter key={resolvedAppid ?? "no-app"} appidOverride={resolvedAppid} />;
}

export default definePlugin(() => {
  const menuPatches = contextMenuPatch(LibraryContextMenu);
  routerHook.addRoute(gameRoute, GameRoute, { exact: true });

  return {
    name: pluginTitle,
    titleView: <div>{pluginTitle}</div>,
    content: <MainEntryPage />,
    icon: <span>GC</span>,
    onDismount() {
      routerHook.removeRoute(gameRoute);
      menuPatches?.unpatch();
    },
  };
});
