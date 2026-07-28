import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

describe("MVP UI surface", () => {
  it("does not ship the in-plugin debug module", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).not.toContain("DebugPanel");
    expect(frontendSource).not.toContain("debugLog");
    expect(frontendSource).not.toContain("debugEntries");
  });

  it("keeps the default Decky entry as a settings-only surface", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain("function MainEntryPage");
    expect(frontendSource).toContain("content: <MainEntryPage />");
    expect(frontendSource).not.toContain("content: <PageRouter />");
  });

  it("offers Simplified Chinese from the default Decky entry", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain("简体中文");
    expect(frontendSource).toContain("English");
  });

  it("removes visual clutter called out from Steam Deck screenshots", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).not.toContain("icon: <span>G</span>");
    expect(frontendSource).not.toContain("icon: <span>S</span>");
    expect(frontendSource).not.toContain("icon: <span>L</span>");
    expect(frontendSource).not.toContain("text.flingResultsFor(autoQuery)");
    expect(frontendSource).not.toContain("<PanelSection title={text.library}>");
    expect(frontendSource).not.toContain("trainerSummary(trainer)");
    expect(frontendSource).not.toContain("Check connection");
  });

  it("keeps status cards to their useful message without a status heading", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const statusPanelSource = frontendSource.slice(
      frontendSource.indexOf("function StatusPanel"),
      frontendSource.indexOf("function IndexInitializationNotice"),
    );
    const initializationSource = frontendSource.slice(
      frontendSource.indexOf("function IndexInitializationNotice"),
      frontendSource.indexOf("function GameHeader"),
    );

    expect(statusPanelSource).toContain("{message}");
    expect(statusPanelSource).not.toContain("text.status");
    expect(statusPanelSource).not.toContain("text.working");
    expect(statusPanelSource).not.toContain("text.error");
    expect(initializationSource).not.toContain("text.error");
  });

  it("uses modifier wording for Simplified Chinese UI", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain("修改器");
    expect(frontendSource).not.toContain("训练器");
    expect(frontendSource).toContain('trainerBoundStart: "修改器已绑定。"');
    expect(frontendSource).not.toContain("请使用 Proton 启动游戏");
    expect(frontendSource).toContain("Search trainer manually.");
    expect(frontendSource).not.toContain("Search FLiNG manually.");
  });

  it("lets language rows be selected with the Steam Deck A button", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain('onOKButton={() => setLocale("en")}');
    expect(frontendSource).toContain('onOKButton={() => setLocale("zh-CN")}');
  });

  it("keeps trainer list refresh in the Settings page only", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain("function SettingsPage");
    expect(frontendSource).toContain("title: text.mainSettings");
    expect(frontendSource).toMatch(/content:\s*\(?\s*<SettingsPage/);
    expect(frontendSource.match(/function refreshTrainerList/g)).toHaveLength(1);
  });

  it("does not start a network index refresh while opening a game page", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const pageRouterSource = frontendSource.slice(
      frontendSource.indexOf("function PageRouter"),
      frontendSource.indexOf("function GameRoute"),
    );

    expect(pageRouterSource).toContain("backend.ensureFlingIndex()");
    expect(pageRouterSource).not.toContain("backend.refreshFlingIndex(");
  });

  it("shows first-time trainer list preparation before searches begin", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const pageRouterSource = frontendSource.slice(
      frontendSource.indexOf("function PageRouter"),
      frontendSource.indexOf("function GameRoute"),
    );
    const gamePageSource = frontendSource.slice(
      frontendSource.indexOf("function GamePage"),
      frontendSource.indexOf("function SearchPage"),
    );

    expect(frontendSource).toContain("function IndexInitializationNotice");
    expect(frontendSource).toContain("<ProgressBar indeterminate");
    expect(frontendSource).toContain("text.initializingTrainerList");
    expect(pageRouterSource).toContain('useState<IndexInitializationState>("initializing")');
    expect(gamePageSource).toContain('if (indexInitialization === "initializing") return;');
  });

  it("puts language switching in the Settings page", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain('refreshTrainerList: "刷新列表"');
    expect(frontendSource).not.toContain('refreshTrainerList: "同步缓存的修改器索引"');
    expect(frontendSource).toContain("function SettingsPage({");
    expect(frontendSource).toMatch(
      /function SettingsPage[\s\S]*?<PanelSection title=\{text\.language\}>[\s\S]*?<LanguageButtons locale=\{locale\} setLocale=\{setLocale\} text=\{text\} \/>/,
    );
    expect(frontendSource).toMatch(
      /<SettingsPage[\s\S]*?indexInitialization=\{indexInitialization\}[\s\S]*?locale=\{locale\}[\s\S]*?setLocale=\{setLocale\}[\s\S]*?text=\{text\}/,
    );
  });

  it("allows deleting downloaded trainers from the current game page", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toMatch(
      /relevantLibrary\.map\(\(trainer\) => \([\s\S]*?onDelete=\{\(\) => void deleteTrainer\(trainer\)\}/,
    );
  });

  it("does not show a redundant not-downloaded label on result rows", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const resultRowSource = frontendSource.slice(
      frontendSource.indexOf("function ResultRow"),
      frontendSource.indexOf("function TrainerRow"),
    );

    expect(resultRowSource).not.toContain("text.notDownloaded");
    expect(resultRowSource).toMatch(
      /state !== "not_downloaded"[\s\S]*?<div style=\{\{ \.\.\.mutedStyle, opacity: 0\.9 \}\}>\{stateLabel\}<\/div>/,
    );
  });

  it("keeps manual search focused on search and binding results", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const searchPageSource = frontendSource.slice(
      frontendSource.indexOf("function SearchPage"),
      frontendSource.indexOf("function SettingsPage"),
    );

    expect(searchPageSource).toContain('placeholder={text.keyword}');
    expect(searchPageSource).toMatch(
      /<TextField[\s\S]*?<ButtonItem[\s\S]*?layout="below"[\s\S]*?childrenContainerWidth="max"[\s\S]*?\{text\.search\}/,
    );
    expect(searchPageSource.match(/layout="below"/g)).toHaveLength(1);
    expect(searchPageSource).not.toContain("text.unbindTrainer");
    expect(searchPageSource).not.toMatch(/onClick=\{\(\) => void unbind\(\)\}/);
    expect(searchPageSource).not.toMatch(/<Button(?:\s|>)/);
    expect(frontendSource).not.toContain("searchFormStyle");
    expect(frontendSource).not.toContain("searchButtonStyle");
    expect(searchPageSource).not.toContain('<Field label={text.keyword}>');
  });

  it("declares the Decky row controls used by manual search", () => {
    const shimSource = readFileSync("src/decky-shims.d.ts", "utf8");

    expect(shimSource).toContain("export const ButtonItem:");
    expect(shimSource).toContain("export const TextField:");
  });

  it("keeps fuzzy trainer candidates separate from exact results", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain("backend.searchWithCandidates");
    expect(frontendSource).toContain("text.possibleMatches");
    expect(frontendSource.match(/<PanelSection title=\{text\.possibleMatches\}>/g)).toHaveLength(2);
  });

  it("shows a distinct focus state for language rows", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain("function languageOptionVisualStyle");
    expect(frontendSource).toContain('onGamepadFocus={() => setFocusedLocale("en")}');
    expect(frontendSource).toContain('onGamepadFocus={() => setFocusedLocale("zh-CN")}');
    expect(frontendSource).toContain("onGamepadBlur={() => setFocusedLocale(null)}");
    expect(frontendSource).toContain("boxShadow");
    expect(frontendSource).toContain("outline");
  });

  it("shows an explicit unbind action when the current launch options contain a trainer", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource).toContain("text.unbindTrainer");
    expect(frontendSource).toMatch(/boundTrainerPath &&[\s\S]*?onClick=\{\(\) => void unbind\(\)\}/);
    expect(frontendSource).toContain('unbindTrainer: "Unbind trainer"');
    expect(frontendSource).toContain('unbindTrainer: "解除修改器绑定"');
  });

  it("uses a Decky confirmation modal with bilingual destructive-delete copy", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const confirmationSource = readFileSync("src/deleteConfirmation.tsx", "utf8");

    expect(confirmationSource).toContain("ConfirmModal");
    expect(confirmationSource).toContain("showModal");
    expect(frontendSource).not.toContain("window.confirm");
    expect(frontendSource).toContain('confirmDeleteTrainer: "Delete trainer and remove bindings?"');
    expect(frontendSource).toContain('confirmDeleteTrainer: "删除修改器并解除绑定？"');
    expect(frontendSource).toContain("showTrainerDeleteConfirmation");
  });

  it("routes both game and library binding actions through shared lifecycle helpers", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const actionsSource = readFileSync("src/bindingActions.ts", "utf8");

    expect(frontendSource.match(/createBindingActions\(\{/g)).toHaveLength(3);
    expect(actionsSource).toContain("bindTrainerToApp");
    expect(actionsSource).toContain("unbindTrainerFromApp");
    expect(actionsSource).toContain("deleteTrainerAfterConfirmation");
    expect(frontendSource.match(/SteamClient\.Apps\.SetAppLaunchOptions/g)).toHaveLength(1);
  });
});
describe("current product identity", () => {
  it("uses the new locale key, game route, and plugin title constants everywhere", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const patchSource = readFileSync("src/patch.tsx", "utf8");
    const iconSource = readFileSync("src/pluginIcon.tsx", "utf8");

    expect(frontendSource).toContain('const localeStorageKey = "game-cheats-deck-locale";');
    expect(frontendSource).toContain('const gameRoute = "/game-cheats-deck/:appid";');
    expect(frontendSource).toContain('const pluginTitle = "GC Deck";');
    expect(frontendSource).not.toMatch(new RegExp(["g", "cm(?: deck|-deck)"].join(""), "i"));
    expect(frontendSource).toContain('import { PluginIcon } from "./pluginIcon";');
    expect(frontendSource).toContain("icon: <PluginIcon />");
    expect(iconSource).toContain('stroke="currentColor"');
    expect(iconSource).toContain('viewBox="0 0 24 24"');
    expect(iconSource).toContain('width="1em"');
    expect(iconSource).toContain('height="1em"');
    expect(iconSource).not.toContain('width="28"');
    expect(iconSource).not.toContain("display:");
    expect(iconSource).not.toContain("<text");
    expect(frontendSource).not.toContain("icon: <span>GC</span>");
    expect(frontendSource).not.toContain("<span>GCM</span>");
    expect(patchSource).toContain('const gameRouteBase = "/game-cheats-deck";');
    expect(patchSource).toContain('const pluginTitle = "GC Deck";');
    expect(patchSource).not.toMatch(new RegExp(["g", "cm(?: deck|-deck)"].join(""), "i"));
  });

  it("automatically binds downloads from both game-scoped result pages", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");

    expect(frontendSource.match(/downloadAndBindTrainer\(entry/g)).toHaveLength(2);
    expect(frontendSource).toContain("function SearchPage({");
    expect(frontendSource).toMatch(/<SearchPage[\s\S]*?appidOverride=\{appidOverride\}/);
  });

  it("passes the current locale to both trainer download flows", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const backendSource = readFileSync("src/backend.ts", "utf8");

    expect(frontendSource.match(/backend\.download\(candidate, locale\)/g)).toHaveLength(2);
    expect(frontendSource).toMatch(/<GamePage[\s\S]*?locale=\{locale\}/);
    expect(frontendSource).toMatch(/<SearchPage[\s\S]*?locale=\{locale\}/);
    expect(backendSource).toContain('callable<[MirrorEntry, Locale], InstalledTrainer>("download")');
  });

  it("requests localized trainer names for game and manual search results", () => {
    const frontendSource = readFileSync("src/index.tsx", "utf8");
    const backendSource = readFileSync("src/backend.ts", "utf8");

    expect(frontendSource.match(/backend\.searchWithCandidates\([^,]+, locale\)/g)).toHaveLength(2);
    expect(frontendSource).toContain("searchedLocaleRef.current === locale");
    expect(backendSource).toContain(
      'callable<[string, Locale], SearchWithCandidatesResult>("search_with_candidates")',
    );
  });
});
