import { callable } from "@decky/api";

import type {
  BindingRecord,
  DiagnosticsResult,
  FlingIndexRefreshResult,
  InstalledTrainer,
  Locale,
  MirrorEntry,
  SearchWithCandidatesResult,
} from "./types";

const diagnosticsBackend = callable<[], DiagnosticsResult>("diagnostics");
const searchBackend = callable<[string, Locale], MirrorEntry[]>("search");
const searchWithCandidatesBackend = callable<[string, Locale], SearchWithCandidatesResult>("search_with_candidates");
const ensureFlingIndexBackend = callable<[], FlingIndexRefreshResult>("ensure_fling_index");
const refreshFlingIndexBackend = callable<[], FlingIndexRefreshResult>("refresh_fling_index");
const downloadBackend = callable<[MirrorEntry, Locale], InstalledTrainer>("download");
const listBackend = callable<[], InstalledTrainer[]>("list_trainers");
const deleteBackend = callable<[string], boolean>("delete_trainer");
const bindBackend = callable<[number, string, string], string>("bind_trainer_launch_options");
const unbindBackend = callable<[number, string], string>("unbind_trainer_launch_options");
const listBindingsBackend = callable<[], BindingRecord[]>("list_bindings");
const recordBindingBackend = callable<[number, string, string], void>("record_binding");
const forgetBindingBackend = callable<[number], void>("forget_binding");
const isTrainerSafelyTrackedBackend = callable<[string], boolean>("is_trainer_safely_tracked");

export const backend = {
  diagnostics: diagnosticsBackend,
  search: searchBackend,
  searchWithCandidates: searchWithCandidatesBackend,
  ensureFlingIndex: ensureFlingIndexBackend,
  refreshFlingIndex: refreshFlingIndexBackend,
  download: downloadBackend,
  listTrainers: listBackend,
  deleteTrainer: deleteBackend,
  bindLaunchOptions: bindBackend,
  unbindLaunchOptions: unbindBackend,
  listBindings: listBindingsBackend,
  recordBinding: recordBindingBackend,
  forgetBinding: forgetBindingBackend,
  isTrainerSafelyTracked: isTrainerSafelyTrackedBackend,
};
