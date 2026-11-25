export interface LiquidReference {
  value: number | null;
  sample_count: number;
  minimum_samples: number;
}
export interface LiquidRow {
  sites?: string[];
  window_start?: string | null;
  window_end?: string | null;
  padron: string;
  family: string;
  unit: string;
  quantity: number;
  distance_km: number;
  rate_per_15000_km: number | null;
  issues: string[];
  status: 'review' | 'comparable';
  rank: number | null;
  family_rate: LiquidReference;
  fleet_rate: LiquidReference;
  family_quantity: LiquidReference;
  fleet_quantity: LiquidReference;
  family_difference_percent: number | null;
  fleet_difference_percent: number | null;
}
export interface LiquidOptions {
  conversion_version?: string;
  calculation_id: string | null;
  available: boolean;
  coverage_start: string | null;
  coverage_end: string | null;
  liquids: { id: string; component: string; system: string; units: string[] }[];
  families: string[];
}
export interface LiquidRanking {
  conversion_version?: string;
  calculation_id: string;
  date_from: string;
  date_to: string;
  activity_from: string;
  items: LiquidRow[];
  total: number;
  comparable_count: number;
  review_count: number;
  offset: number;
  limit: number;
}
export interface LiquidHistory {
  conversion_version?: string;
  calculation_id: string;
  padron: string;
  items: {
    date_from: string;
    date_to: string;
    partial: boolean;
    no_distance_in_month: boolean;
    consumption: LiquidRow;
  }[];
}
export interface LiquidRecentVehicle {
  padron: string;
  family: string;
}
export interface LiquidRecentRanking {
  calculation_id: string;
  date_from: string;
  date_to: string;
  items: (LiquidRecentVehicle & { quantity: number | null; rank: number | null })[];
  total: number;
  offset: number;
  limit: number;
}
export interface LiquidRecentTotals {
  quantity: number | null;
  family_quantity: LiquidReference;
  fleet_quantity: LiquidReference;
  distance_km: number | null;
}
export interface LiquidRecent extends LiquidRecentVehicle {
  calculation_id: string;
  date_from: string;
  date_to: string;
  total: LiquidRecentTotals;
  items: (LiquidRecentTotals & { day: string })[];
}
export interface LiquidOutputs {
  conversion_version?: string;
  calculation_id: string;
  items: {
    site?: string | null;
    day: string;
    work_order: string;
    code: string;
    description: string;
    quantity: number | null;
    original_quantity?: number;
    original_unit?: string;
    assumed_unit?: string | null;
    unit: string;
    issue: string;
    source_row: number;
  }[];
  total: number;
  offset: number;
  limit: number;
}
