import { number } from './api';

export type StockRow = {
  code: string;
  unit: string;
  description: string;
  component?: string;
  system?: string;
  stock?: string | null;
  prepare?: string;
  shortage?: string | null;
  remaining?: string | null;
  state?: string;
  partial?: boolean;
  issues?: string[];
  condition?: string;
  active?: boolean;
  has_demand?: boolean;
  warehouses?: string[];
  recent_movement?: boolean | null;
  reason?: string;
  row_number?: number;
  warehouse?: string;
  sector?: string;
  quantity?: string;
  source_unit?: string;
  source_code?: string;
  padron?: string;
  family?: string;
  maintenance?: string;
  preventive_quantity?: string;
  additional_quantity?: string | null;
  total_quantity?: string;
  origin?: string;
  compatible_buses?: string[];
  shortage_cost?: string | null;
};
export type StockOptions = {
  calculation_id: string | null;
  latest_calculation_id: string | null;
  status: string;
  error?: string;
  job_id?: string;
  captured_at?: string;
  cutoff?: string;
  different_dates?: boolean;
  preventive_calculation_id?: string;
  history_available?: boolean;
  scope?: { kind: string; warehouse?: string };
  sites?: { value: string; label: string }[];
  warehouse_sites?: Record<string, string[]>;
  warehouses: string[];
  sectors: Record<string, string[]>;
  components: [string, string][];
  families: string[];
};
export type StockPage = { items: StockRow[]; total: number; offset: number; limit: number };
export const stockStateLabels: Record<string, string> = {
  shortage: 'Con faltante',
  covered: 'Cubierto',
  review: 'Por revisar',
  unknown: 'Sin dato de stock',
};
export const stockReviewReasons: Record<string, string> = {
  duplicate: 'Posición ambigua',
  negative: 'Cantidad negativa',
  unit: 'Unidad por resolver',
  quantity: 'Cantidad inválida',
  unresolved: 'Necesidad sin resolver',
  partial: 'Demanda parcial',
};
export const stockNumber = (value: string | null | undefined) =>
  value == null ? 'Sin dato' : number(Number(value));
export type StockTab = 'coverage' | 'inventory' | 'review';
export function stockTab(value: string | null): StockTab {
  return value === 'inventory' || value === 'review' ? value : 'coverage';
}
