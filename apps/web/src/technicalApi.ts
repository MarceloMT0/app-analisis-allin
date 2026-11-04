import { appApi } from './api';

export interface TechnicalCatalog {
  attributes: { key: string; label: string }[];
  values: { id: string; attribute: string; label: string }[];
  aliases: { id: string; attribute: string; label: string; value_id: string; version: number }[];
}
export interface Publication {
  status: 'pending' | 'calculating' | 'updated' | 'failed';
  calculation_id: string | null;
  calculated_at: string | null;
  batch_key: string;
}
export interface TechnicalField {
  attribute: string;
  label: string;
  imported?: string | null;
  value: string | null;
  value_id: string | null;
  state: string;
  corrected?: boolean;
  differs_from_excel?: boolean;
  correction?: {
    version: number;
    reason: string;
    active: boolean;
    actor: string;
    known_since: string;
    updated_at: string;
  } | null;
}
export interface TechnicalProfile {
  padron: string;
  fields: Record<string, TechnicalField>;
  source_observed_at: string;
  publication: Publication;
}
export interface TechnicalCondition {
  attribute: string;
  values: string[];
}
export interface CompatibilityPolicy {
  id: string;
  subject_id: string;
  component: string;
  system: string;
  code: string;
  alternatives: TechnicalCondition[][];
  exclusions: TechnicalCondition[][];
  active: boolean;
  version: number;
  subject_version: number;
  reason: string;
  variant_id?: string | null;
  variant_name?: string | null;
  variant_version?: number | null;
  inherit_variant?: boolean;
  own_alternatives?: TechnicalCondition[][];
  own_active?: boolean;
  association_conflict?: boolean;
  target_subject_version?: number | null;
  target_exclusions?: TechnicalCondition[][];
  inherited_component?: boolean;
  component_alternatives?: TechnicalCondition[][];
}
export interface ComponentVariant {
  id: string;
  subject_id: string;
  component: string;
  system: string;
  name: string;
  alternatives: TechnicalCondition[][];
  exclusions: TechnicalCondition[][];
  active: boolean;
  version: number;
  subject_version: number;
  keywords?: string[];
  keyword_version?: number | null;
  suggestion_count?: number;
}
export interface KeywordSuggestion {
  code: string;
  description: string;
  classification_version: number | null;
  policy_version: number | null;
  matches: { pattern: string; description: string; source: string }[];
  also_variants: { id: string; name: string }[];
}
export interface KeywordSuggestions {
  items: KeywordSuggestion[];
  total: number;
  offset: number;
  limit: number;
  patterns: string[];
  keyword_version: number | null;
  variant_version: number;
  batch_key: string;
}
export interface CompatibilityItem {
  padron: string;
  code: string;
  component?: string;
  plate?: string;
  state: string;
  label: string;
  reason: string;
  policy_version?: number;
  attributes: Record<string, TechnicalField>;
  profile?: Record<string, TechnicalField>;
  alternatives: {
    result: string;
    conditions: { attribute: string; values: string[]; actual: string | null; result: string }[];
  }[];
}
export interface CompatibilityPanel {
  publication: Publication;
  policies: CompatibilityPolicy[];
  variants?: ComponentVariant[];
  candidates: { code: string; description: string }[];
  proposals: {
    code: string;
    grade: string | null;
    reason: string;
    descriptions: string[];
    description_changed: boolean;
  }[];
  items: CompatibilityItem[];
  total: number;
  counts: Record<string, number>;
  states: Record<string, string>;
}
export interface CompatibilityPreview {
  items: CompatibilityItem[];
  total: number;
  counts: Record<string, number>;
  states: Record<string, string>;
}
export const technicalCatalog = (signal?: AbortSignal) =>
  appApi<TechnicalCatalog>('/ficha/catalogo-tecnico', { signal });
