import { appApi, type AlertStatus } from './api';
export type AlertKind = 'incompatibility' | 'overdue' | 'liquid' | 'repeated';
export const alertKinds: Record<AlertKind, string> = {
  incompatibility: 'Incompatibilidades',
  overdue: 'Vencimientos severos',
  liquid: 'Consumo elevado',
  repeated: 'Salidas duplicadas o próximas',
};
export interface AlertThresholds {
  enabled: Record<AlertKind, boolean>;
  liquid_multiple: number;
  repeated_life_percent: number;
  installed_multiple: number;
  overdue_percent: number;
}
export interface AlertSubject {
  id: string;
  component: string;
  system: string;
}
export interface AlertSummary {
  available: boolean;
  calculation_id: string | null;
  batch_key: string;
  status?: string;
  cutoff: string;
  counts: Record<AlertKind, number>;
  total: number;
  indeterminate: number;
  pending_update: boolean;
  components: AlertSubject[];
  compatibility_from: string;
  repeated_from: string;
}
export interface SevereAlert {
  id: string;
  version: number;
  episode: number;
  kind: AlertKind;
  padron: string;
  subject_id: string | null;
  component: string;
  system: string;
  family: string;
  codes: string[];
  title: string;
  event_date: string;
  metrics: Record<string, string | number | null | object>;
  condition_state: string;
  status: AlertStatus;
  persists: boolean;
}
export interface SevereAlertDetail extends SevereAlert {
  calculation_id: string;
  history: {
    id: string;
    status: AlertStatus;
    comment: string | null;
    actor: string;
    occurred_at: string;
  }[];
}
export interface AlertSettings {
  version: number;
  thresholds: AlertThresholds;
  compatibility_from: string;
  components: (AlertSubject & {
    version: number | null;
    own: boolean;
    thresholds: AlertThresholds;
  })[];
}
export interface AlertSimulation {
  id: string;
  status: string;
  result?: {
    total: number;
    counts: Record<AlertKind, number>;
    cutoff: string;
    added?: number;
    removed?: number;
    unchanged?: number;
  };
  error?: string;
}
export const alertsApi = <T>(path: string, options?: RequestInit) =>
  appApi<T>(`/alertas${path}`, options);
