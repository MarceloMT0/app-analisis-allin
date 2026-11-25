import { api } from './api';
import type { TechnicalCondition, Publication } from './technicalApi';

export interface WorkspaceSettings {
  ficha_tracking?: boolean | null;
  version: number | null;
  keywords: string[];
  dismissed_codes: string[];
  default_alternatives: TechnicalCondition[][];
  /** @deprecated Retired legacy field; never used for current frequencies. */
  family_frequencies?: Record<string, Record<string, number | null>>;
  default_frequency_km: number | null;
  variant_frequencies: Record<string, number>;
  code_frequencies: Record<string, number>;
  frequency_exceptions?: Record<string, FrequencyException[]>;
}
export interface FrequencyException {
  id: string;
  conditions: TechnicalCondition[];
  frequency_km: number;
}
export interface WorkspaceCode {
  code: string;
  description: string;
  is_active: boolean;
  activity_version: number | null;
  classification_version: number | null;
  policy_version: number | null;
  destinations: string[];
  dismissed: boolean;
}
export interface WorkspaceInbox {
  items: WorkspaceCode[];
  total: number;
  counts: { all: number; suggested: number; discarded: number };
  batch_key: string;
  offset: number;
  limit: number;
}
export interface WorkspaceData extends WorkspaceInbox {
  tracking?: { enabled: boolean; imported_enabled: boolean; source: 'imported' | 'configuration' };
  publication?: Publication;
  settings: WorkspaceSettings;
  frequency_results: Record<
    string,
    {
      km: number | null;
      origin: 'component' | 'variant' | 'code' | 'existing' | 'undefined';
      inherited_km: number | null;
      inherited_origin: string;
    }
  >;
}
export type WorkspacePatch = {
  action:
    'keywords' | 'dismiss' | 'frequency' | 'compatibility' | 'frequency_exceptions' | 'tracking';
  ficha_tracking?: boolean | null;
  family?: string;
  codes?: string[];
  inherit?: boolean;
  patterns?: string[];
  code?: string;
  dismissed?: boolean;
  scope?: 'component' | 'variant' | 'code';
  variant_id?: string;
  variant_expected_version?: number;
  frequency_km?: number | null;
  alternatives?: TechnicalCondition[][];
  frequency_exceptions?: FrequencyException[];
};
export const workspaceApi = <T>(path: string, init?: RequestInit) =>
  api<T>('/componentes/mesa' + path, init);
