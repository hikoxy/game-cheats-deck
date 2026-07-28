export type Locale = "en" | "zh-CN";

export interface MirrorEntry {
  id: string;
  game_name: string;
  trainer_name: string;
  origin: string;
  author?: string;
  version?: string;
  source_url?: string;
  url?: string;
  object_key?: string;
  sha256?: string;
  size?: number;
  mirrored_at?: string;
  extension?: string;
  live?: boolean;
  trainer_path?: string;
  original_trainer_name?: string;
  display_locale?: Locale;
}

export interface FuzzyCandidate extends MirrorEntry {
  match_score: number;
}

export interface SearchWithCandidatesResult {
  results: MirrorEntry[];
  candidates: FuzzyCandidate[];
}

export interface InstalledTrainer extends MirrorEntry {
  trainer_path: string;
  trainer_dir?: string;
  installed_at?: string;
  game_aliases?: string[];
}

export interface BindingRecord {
  appid: number;
  trainer_id: string;
  trainer_path: string;
  bound_at: string;
}

export interface DiagnosticsResult {
  base_url?: string;
  base_url_configured: boolean;
  timeout_seconds: number;
  fling_ping_ok?: boolean;
  fling_ping_results?: number;
  fling_ping_error?: string;
}

export interface FlingIndexRefreshResult {
  ok: boolean;
  cached: boolean;
  entries: number;
  fetched_at?: string;
  error?: string;
}
