export type HistoricalCondition = 'GLOBAL' | 'NUEVO' | 'REPARADO' | 'GENERAL' | 'NO RESUELTA';
export type HistoricalGrouping = 'family' | 'code' | 'family_code';

export interface HistoricalQuantityRate {
  unit: string;
  total_quantity: number;
  total_distance_km: number;
  intervals: number;
  affected_vehicles: number;
  rate_per_15000_km: number | null;
}

export interface HistoricalSummary {
  family: string;
  code: string;
  condition: HistoricalCondition;
  metric_kind: 'observed_life' | 'output_interval';
  quantity_rates: HistoricalQuantityRate[];
  quantity_missing_intervals: number;
  valid_intervals: number;
  excluded_intervals: number;
  affected_vehicles: number;
  unattributed_intervals: number;
  median_km: number | null;
  p25_km: number | null;
  p75_km: number | null;
  minimum_km: number | null;
  maximum_km: number | null;
  frequency_min_km: number | null;
  frequency_max_km: number | null;
  missing_references: number;
}

export interface HistoricalLifePanel {
  rules_version: string;
  selection_required: boolean;
  component: string;
  system: string;
  summary: HistoricalSummary;
  comparisons: HistoricalSummary[];
  items: HistoricalSummary[];
  total: number;
  offset: number;
  limit: number;
  minimum_intervals: number;
  component_options: { component: string; system: string }[];
  families: string[];
  codes: string[];
  code_descriptions?: Record<string, string>;
  condition: HistoricalCondition;
  group_by: HistoricalGrouping;
  cutoff_date: string;
  batch_key: string;
  calculation_id: string;
  calculated_at: string;
}

export interface HistoricalInterval {
  sites?: string[];
  start_sites?: string[];
  end_sites?: string[];
  id: number;
  padron: string;
  family: string;
  code: string;
  condition: HistoricalCondition;
  start_date: string;
  end_date: string;
  start_km: number | null;
  end_km: number | null;
  distance_km: number | null;
  valid: boolean;
  issue: string;
  start_work_order: string;
  end_work_order: string;
  start_codes: string[];
  end_codes: string[];
  start_description: string;
  end_description: string;
  event_resolution: string;
  quantity_applicable: boolean;
  start_quantities: { unit: string; quantity: number; issue: string }[];
}

export interface HistoricalIntervals {
  items: HistoricalInterval[];
  total: number;
  offset: number;
  limit: number;
  calculation_id: string;
}
