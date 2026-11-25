import { canWrite, sessionHeaders } from './session';

export type MPStatus = 'draft' | 'confirmed' | 'voided';
export type AlertStatus = 'pending' | 'reviewed' | 'in_progress' | 'resolved' | 'dismissed';
interface OverdueSpecial {
  distance_since_last_mp_km: number | null;
}
export interface Vehicle {
  padron: string;
  plate: string | null;
  family: string | null;
  operational_status: string | null;
  preventive_state: string | null;
  next_maintenance_type: string | null;
  remaining_km: number | null;
  overdue_special?: OverdueSpecial | null;
  projected_date?: string | null;
  projection_issues?: string[];
}
export interface Panel {
  items: Vehicle[];
  total: number;
  fleet_total: number;
  alert_total: number;
  attention_total?: number;
  offset: number;
  limit: number;
  families: string[];
  states: string[];
  state_options: { value: string; label: string }[];
  next_mps: string[];
  sort_options: { value: string; label: string }[];
  batch_key: string;
  calculated_at: string | null;
  calculation_id: string | null;
  pending_jobs: number;
  running_jobs: number;
  latest_job_status: string | null;
}
export interface Maintenance {
  id: string;
  source: string;
  performed_on: string;
  maintenance_type: string;
  work_order: string | null;
  odometer_km: number | null;
  notes: string | null;
  status: MPStatus;
  version: number | null;
  allowed_statuses: MPStatus[];
  execution_items?: MaintenanceExecutionItem[];
}
export interface MaintenanceExecutionItem {
  id: string;
  plan_source_row: number;
  item_kind: 'change' | 'task' | 'pending';
  code: string;
  description: string;
  component: string;
  system: string;
  activity: string;
  activity_types: string[];
  quantity: number | null;
  unit: string;
  completed: boolean;
  observation: string | null;
}
export interface PreventiveStatus {
  calculated_at: string;
  rules_version: string;
  current_odometer_km: number;
  last_odometer_date: string | null;
  last_maintenance_type: string;
  last_maintenance_date: string | null;
  last_work_order: string | null;
  last_maintenance_source: string | null;
  last_maintenance_odometer_km: number | null;
  odometer_anchor_date: string | null;
  odometer_anchor_source: string | null;
  next_maintenance_type: string;
  interval_km: number | null;
  target_odometer_km: number | null;
  remaining_km: number | null;
  state: string;
  crossing_date: string | null;
  issues: { code: string; message: string; severity: string }[];
}
export interface Detail {
  vehicle: Vehicle;
  current_odometer_km: number | null;
  last_odometer_date: string | null;
  maintenance_history: Maintenance[];
  preventive_status: PreventiveStatus | null;
  next_maintenance_package: MaintenancePackage | null;
}
export interface FichaVehicle {
  padron: string;
  plate: string | null;
  operational_status: string | null;
  family: string | null;
  brand: string | null;
  manufacture_year: number | null;
  fuel: string | null;
  preventive_state: string | null;
  next_maintenance_type: string | null;
  remaining_km: number | null;
  overdue_special?: OverdueSpecial | null;
  component_attention_count: number;
}
export interface FichaPanel {
  items: FichaVehicle[];
  total: number;
  offset: number;
  limit: number;
  families: string[];
  operational_statuses: string[];
  batch_key: string;
  calculated_at: string | null;
  calculation_id: string | null;
}
export interface VehicleSheetComponent {
  component: string;
  system: string;
  state:
    | 'Vencido'
    | 'Proximo'
    | 'Revisar'
    | 'Sin registro'
    | 'Sin referencia'
    | 'Vigente'
    | 'Inoperativo';
  planned: boolean;
  catalog_codes: string[];
  plan_codes: string[];
  last_codes: string[];
  progress: ComponentProgress;
}
export interface VehicleComponentSheet {
  rules_version: string;
  cutoff_date: string;
  current_odometer_km: number | null;
  last_reading_date: string | null;
  upcoming_threshold: number;
  state_counts: Record<string, number>;
  components: VehicleSheetComponent[];
}
export interface FichaDetail {
  code_descriptions?: Record<string, string>;
  vehicle: FichaVehicle;
  preventive_status: PreventiveStatus | null;
  component_sheet: VehicleComponentSheet | null;
  batch_key: string;
  calculation_id: string | null;
  calculated_at: string | null;
}
export interface FichaInsufficientOutputs {
  items: {
    date: string;
    work_order: string;
    code: string;
    description: string;
    quantity: number;
    minimum_quantity: number;
    units: string[];
    movement_count: number;
    source_rows: number[];
  }[];
  total: number;
  offset: number;
  limit: number;
  available: boolean;
  batch_key: string;
  calculation_id: string;
  calculated_at: string | null;
}
export interface FichaRecentOutputs {
  items: {
    sites?: string[];
    id: number;
    date: string;
    work_order: string;
    code: string;
    description: string;
    quantity: number;
    unit: string;
  }[];
  batch_key: string;
  calculation_id: string;
  source_calculation_id: string;
  calculated_at: string | null;
}
export interface FichaComponentSummary {
  matched_codes?: string[];
  component: string;
  system: string;
  vehicle_count: number;
  attention_count: number;
  planned_vehicle_count: number;
  state_counts: Record<string, number>;
  families: string[];
  frequency_min_km: number | null;
  frequency_max_km: number | null;
}
export interface FichaComponentPanel {
  code_search_available?: boolean;
  items: FichaComponentSummary[];
  total: number;
  offset: number;
  limit: number;
  systems: string[];
  batch_key: string;
  calculated_at: string | null;
  calculation_id: string | null;
}
export interface FichaCodeEvidence {
  date: string;
  work_order: string | null;
  odometer_km: number | null;
  codes: string[];
  kind: 'erp_evidence' | 'app_confirmation' | 'manual_intervention';
  intervention_id?: string;
  observation?: string;
  source_rows: number[];
  maintenance_record_ids: string[];
}
export interface FichaCodeUsage {
  code: string;
  status: 'en_uso' | 'reemplazado' | 'sin_registro' | 'revisar';
  distance_km: number | null;
  start: FichaCodeEvidence | null;
  end: FichaCodeEvidence | null;
  issues: string[];
}
export interface FichaComponentVehicle {
  padron: string;
  plate: string | null;
  family: string | null;
  operational_status: string | null;
  current_odometer_km: number | null;
  last_reading_date: string | null;
  cutoff_date: string;
  state: VehicleSheetComponent['state'];
  planned: boolean;
  catalog_codes: string[];
  plan_codes: string[];
  last_codes: string[];
  progress: ComponentProgress;
  code_usage?: FichaCodeUsage | null;
}
export interface FichaComponentDetail {
  rules_version: string;
  component: string;
  system: string;
  vehicle_count: number;
  attention_count: number;
  state_counts: Record<string, number>;
  families: string[];
  code_options: string[];
  code_descriptions?: Record<string, string>;
  selected_code: string | null;
  code_usage_available: boolean;
  items: FichaComponentVehicle[];
  total: number;
  offset: number;
  limit: number;
  batch_key: string;
  calculated_at: string | null;
  calculation_id: string | null;
}
export interface FichaCriticalComponentItem extends VehicleSheetComponent {
  excess_percent: number | null;
  overdue_km: number | null;
}
export interface FichaCriticalVehicle {
  padron: string;
  plate: string | null;
  family: string | null;
  operational_status: string | null;
  current_odometer_km: number | null;
  last_reading_date: string | null;
  cutoff_date: string;
  matched_count: number;
  overdue_count: number;
  upcoming_count: number;
  review_count: number;
  worst_percent: number | null;
  worst_excess_percent: number | null;
  worst_overdue_km: number | null;
  components: FichaCriticalComponentItem[];
}
export interface FichaCriticalComparison {
  code_descriptions?: Record<string, string>;
  rules_version: string;
  selection_count: number;
  included_states: string[];
  sort: string;
  items: FichaCriticalVehicle[];
  total: number;
  offset: number;
  limit: number;
  families: string[];
  operational_statuses: string[];
  state_options: { value: string; label: string }[];
  sort_options: { value: string; label: string }[];
  batch_key: string;
  calculated_at: string | null;
  calculation_id: string | null;
}
export type AnalysisRankingDimension = 'component' | 'system' | 'family' | 'padron';
export type AnalysisRankingMetric = 'outputs' | 'quantity' | 'cost';
export interface AnalysisGeneral {
  rules_version: string;
  kpis: {
    outputs: number;
    quantity: number;
    estimated_cost: number | null;
    priced_outputs: number;
    unpriced_outputs: number;
    affected_vehicles: number;
    affected_families: number;
    affected_systems: number;
    affected_components: number;
    erp_codes: number;
    latest_movement_date: string | null;
  };
  evolution: {
    month: string;
    outputs: number;
    quantity: number;
    estimated_cost: number | null;
  }[];
  ranking: {
    label: string;
    outputs: number;
    quantity: number;
    estimated_cost: number | null;
    affected_vehicles: number;
    latest_movement_date: string | null;
  }[];
  ranking_dimension: AnalysisRankingDimension;
  ranking_metric: AnalysisRankingMetric;
  ranking_dimensions: { value: AnalysisRankingDimension; label: string }[];
  ranking_metrics: { value: AnalysisRankingMetric; label: string }[];
  options: {
    sites?: { value: string; label: string }[];
    sites_available?: boolean;
    families: string[];
    systems: string[];
    components: string[];
    padrones: string[];
    min_date: string | null;
    max_date: string | null;
  };
  batch_key: string;
  calculation_id: string;
  calculated_at: string;
}
export type AnalysisComponentRankingDimension = 'padron' | 'family' | 'code';
export interface AnalysisOutput {
  site_attributions?: {
    site: string;
    quantity: string;
    source_rows: { row: number; site_raw?: string }[];
  }[];
  sites?: string[];
  id: number;
  movement_date: string;
  work_order: string;
  padron: string;
  family: string;
  code: string;
  description: string;
  quantity: number;
  unit: string;
  component: string;
  system: string;
  condition: string;
  odometer_km: number | null;
}
export interface AnalysisOutputs {
  items: AnalysisOutput[];
  total: number;
  offset: number;
  limit: number;
  options: AnalysisGeneral['options'];
  batch_key: string;
  calculation_id: string;
  source_calculation_id: string;
  calculated_at: string;
}
export interface AnalysisOutputDetail extends Omit<
  AnalysisOutputs,
  'items' | 'total' | 'offset' | 'limit' | 'options'
> {
  item: AnalysisOutput;
}
export type AnalysisComponentRankingMetric = 'outputs' | 'cost';
export interface AnalysisComponent {
  rules_version: string;
  selection_required: boolean;
  component: string;
  system: string;
  kpis: {
    outputs: number;
    estimated_cost: number | null;
    priced_outputs: number;
    unpriced_outputs: number;
    affected_vehicles: number;
    affected_families: number;
    erp_codes: number;
    latest_movement_date: string | null;
  };
  quantities_by_unit: { unit: string; quantity: number; outputs: number }[];
  evolution: AnalysisGeneral['evolution'];
  ranking: AnalysisGeneral['ranking'];
  ranking_dimension: AnalysisComponentRankingDimension;
  ranking_metric: AnalysisComponentRankingMetric;
  ranking_dimensions: { value: AnalysisComponentRankingDimension; label: string }[];
  ranking_metrics: { value: AnalysisComponentRankingMetric; label: string }[];
  recent_movements: {
    id: number;
    movement_date: string;
    work_order: string;
    padron: string;
    family: string;
    code: string;
    description: string;
    quantity: number;
    unit: string;
    condition: string;
    estimated_cost: number | null;
    odometer_km: number | null;
  }[];
  recent_total: number;
  component_options: { component: string; system: string }[];
  families: string[];
  padrones: string[];
  conditions: { value: string; label: string }[];
  units: string[];
  min_date: string | null;
  max_date: string | null;
  batch_key: string;
  calculation_id: string;
  calculated_at: string;
}
export interface RepeatedOutputEvent {
  sites?: string[];
  date: string;
  work_order: string;
  padron: string;
  family: string;
  component: string;
  system: string;
  codes: string[];
  descriptions: string[];
  quantity: number | null;
  unit: string;
  odometer_km: number | null;
  frequency_km: number | null;
  condition: string;
}
export interface RepeatedOutputCase {
  sites?: string[];
  id: number;
  case_type: string;
  reason_code: string;
  severity: string;
  padron: string;
  family: string;
  component: string;
  system: string;
  start_date: string;
  end_date: string;
  start_km: number | null;
  end_km: number | null;
  quantity_total: number | null;
  unit: string;
  event_count: number;
  codes: string[];
  median_quantity: number | null;
  median_scope: string;
  median_sample_count: number;
  days_between: number | null;
  km_between: number | null;
  frequency_km: number | null;
  life_percent: number | null;
  quota_quantity: number | null;
  tolerance_percent: number | null;
  effective_limit: number | null;
  window_km: number | null;
  excess_quantity: number | null;
  usage_percent: number | null;
  incomplete: boolean;
  issues: string[];
  events: RepeatedOutputEvent[];
}
export interface RepeatedOutputPanel {
  rules_version: string;
  items: RepeatedOutputCase[];
  total: number;
  offset: number;
  limit: number;
  counts: Record<string, number>;
  families: string[];
  components: string[];
  padrones: string[];
  case_types: { value: string; label: string }[];
  severities: { value: string; label: string }[];
  batch_key: string;
  calculation_id: string;
  calculated_at: string;
  source_calculation_id?: string;
}
export interface RepeatedOutputDetail {
  item: RepeatedOutputCase;
  calculation_id: string;
  source_calculation_id: string;
  batch_key: string;
  calculated_at: string;
}
export interface ComponentProgress {
  frequency_km: number | null;
  frequency_source: string;
  frequency_source_rows: number[];
  distance_km: number | null;
  percent: number | null;
  bar_percent: number | null;
  remaining_km: number | null;
  over_plan: boolean;
  distance_label: string;
  reason: string;
  evidence: {
    date: string;
    work_order: string | null;
    odometer_km: number;
    quantity: number | null;
    unit: string | null;
    codes: string[];
    condition: string;
    resolution: string;
    kind: 'erp_evidence' | 'app_confirmation' | 'manual_intervention';
    intervention_id?: string;
    observation?: string;
  } | null;
}
export interface PlannedItem {
  source_row: number;
  master_source_rows: number[];
  kind: 'change' | 'task' | 'pending';
  code: string;
  description: string;
  component: string;
  system: string;
  activity: string;
  activity_types: string[];
  quantity: number | null;
  unit: string;
  warnings: string[];
  progress?: ComponentProgress | null;
}
export interface MaintenancePlan {
  batch_id: string;
  batch_key: string;
  padron: string;
  family: string;
  maintenance_type: string;
  available_mps: string[];
  status: string;
  message: string;
  items: PlannedItem[];
  part_groups: { activity: string; items: PlannedItem[] }[];
  independent_tasks: PlannedItem[];
}
export interface MaintenancePackage {
  code_descriptions?: Record<string, string>;
  rules_version: string;
  family: string;
  maintenance_type: string;
  status: 'ready' | 'review' | 'no_next_mp' | 'no_family_plan' | 'no_package';
  message: string;
  changes: PlannedItem[];
  tasks: PlannedItem[];
  pending: PlannedItem[];
  sources: { file_name: string; table_name: string; sha256: string | null }[];
  batch_key: string;
  calculation_id: string;
  calculated_at: string;
  progress_version?: string | null;
  cutoff_date?: string | null;
  cutoff_odometer_km?: number | null;
  last_reading_date?: string | null;
  inspection_groups?: { title: string; references: PlannedItem[] }[] | null;
}
export interface Alert {
  id: string;
  padron: string;
  alert_code: string;
  title: string;
  detail: string | null;
  severity: string | null;
  current_status: AlertStatus;
  last_action_at: string | null;
}
export interface Batch {
  id: string;
  batch_key: string;
  status: string;
  row_count: number;
  source_created_at: string;
  published_at: string | null;
}
export type ComponentStatus = 'correct' | 'pending' | 'conflict' | 'unclassified' | 'corrected';
export interface ComponentPlanUsage {
  source_row: number;
  family: string;
  activity: string;
  activity_types: string[];
  maintenance_types: string[];
  frequency_km: number | null;
}
export interface FamilyPlanComponentActivity {
  family: string;
  activity: string;
  component: string;
  system: string;
  activity_role: 'change' | 'review' | 'other';
  activity_types: string[];
  maintenance_types: string[];
  codes: string[];
  frequency_km: number | null;
  frequency_role: 'sequence_interval' | 'component_interval' | 'unresolved';
  conflicting: boolean;
  source_rows: number[];
  parts: {
    code: string;
    is_active?: boolean;
    inactive_associated_codes?: string[];
    associated_codes: string[];
    substitution_version: number | null;
    description: string;
    component: string;
    quantity_by_mp: Record<string, number | null>;
    unit: string;
    source_row: number;
  }[];
}
export interface FamilyPlanSequenceStep {
  current_maintenance: string;
  next_maintenance: string;
  interval_km: number;
  imported_interval_km: number;
  override_version: number | null;
}
export interface FamilyPlanSpecialMaintenance {
  base_maintenance: string;
  special_maintenance: string;
  milestone_km: number;
  repetition_km: number;
  tolerance_km: number;
}
export interface FamilyPlanPanel {
  family: string;
  families: string[];
  maintenance_types: string[];
  vehicle_count: number;
  sequence_steps: FamilyPlanSequenceStep[];
  special_maintenances: FamilyPlanSpecialMaintenance[];
  activities: FamilyPlanComponentActivity[];
  batch_key: string;
}
export interface CatalogObservation {
  kind:
    | 'unclassified'
    | 'classification_conflict'
    | 'frequency_conflict'
    | 'frequency_missing'
    | 'association_conflict'
    | 'compatibility_missing_data'
    | 'frequency_technical_missing'
    | 'frequency_current_missing'
    | 'frequency_current_conflict'
    | 'configuration_conflict';
  message: string;
  family: string;
  activity: string;
  source_row: number | null;
  padrons?: string[];
}
export interface ComponentItem {
  code: string;
  erp_name: string;
  erp_description: string | null;
  erp_movement_count: number;
  erp_last_movement_date: string | null;
  erp_description_variants: number;
  imported_component: string;
  imported_system: string;
  effective_component: string;
  effective_system: string;
  equivalent_codes: string[];
  families: string[];
  activities: string[];
  plan_usages: ComponentPlanUsage[];
  frequency_km: number | null;
  status: ComponentStatus;
  frequency_state?: 'uniform' | 'variable' | 'missing' | 'undefined';
  frequency_min_km?: number | null;
  frequency_max_km?: number | null;
  issues: string[];
  observations?: CatalogObservation[];
  classification_version: number | null;
  is_active?: boolean;
  activity_version?: number | null;
  affected_vehicle_count: number;
}
export interface ComponentPanel {
  items: ComponentItem[];
  total: number;
  offset: number;
  limit: number;
  review_total: number;
  observation_total?: number;
  unclassified_total: number;
  conflict_total: number;
  corrected_total: number;
  components: string[];
  component_systems: Record<string, string[]>;
  systems: string[];
  families: string[];
  statuses: { value: ComponentStatus; label: string }[];
  batch_key: string;
}
export interface ComponentFrequencyOverride {
  id: string;
  component: string;
  family: string;
  frequency_km: number;
  reason: string;
  version: number;
}
export interface ErpDescriptionEvidence {
  description: string;
  movement_count: number;
  last_movement_date: string | null;
}
export interface ComponentDetail {
  item: ComponentItem;
  classification_id: string | null;
  classification_reason: string | null;
  frequency_overrides: ComponentFrequencyOverride[];
  erp_descriptions: ErpDescriptionEvidence[];
  current_configuration?: CurrentComponentConfiguration | null;
}
export interface CurrentComponentConfiguration {
  frequency_km: number | null;
  frequency_min_km: number | null;
  frequency_max_km: number | null;
  frequency_state: 'uniform' | 'variable' | 'missing' | 'undefined';
  frequency_source: string;
  variant_name: string | null;
  compatibility_defined: boolean;
  alternatives: string[];
  exclusions: string[];
  policy_version: number | null;
  variant_version: number | null;
  batch_key: string;
  revisions: Record<string, number>;
  families: {
    family: string;
    vehicles: number;
    compatibility: Record<string, number>;
    frequency_km: number | null;
    frequency_min_km: number | null;
    frequency_max_km: number | null;
    frequency_state: 'uniform' | 'variable' | 'missing' | 'undefined';
    frequency_source: string;
  }[];
}
export interface ControlledComponentGroup {
  component: string;
  system: string;
  systems: string[];
  codes: string[];
  families: string[];
  issues: string[];
  affected_vehicle_count: number;
}
export interface ControlledComponentPanel {
  items: ControlledComponentGroup[];
  total: number;
  offset: number;
  limit: number;
  systems: string[];
  families: string[];
  batch_key: string;
}
export interface ControlledComponentCode {
  item: ComponentItem;
  erp_descriptions: ErpDescriptionEvidence[];
}
export interface ControlledComponentFamilyFrequency {
  family: string;
  frequency_km: number | null;
  conflicting: boolean;
  override_version: number | null;
}
export interface IndependentFrequencyRule {
  code: string;
  family: string;
  frequency_km: number;
}
export interface ComponentCodeFamilies {
  code: string;
  families: string[];
}
export interface IndependentComponentPolicy {
  default_frequency_km: number;
  vary_by_code: boolean;
  vary_by_family: boolean;
  restrict_codes_by_family: boolean;
  frequency_rules: IndependentFrequencyRule[];
  code_families: ComponentCodeFamilies[];
  reason: string;
  version: number;
}
export interface ControlledComponentDetail {
  group: ControlledComponentGroup;
  codes: ControlledComponentCode[];
  frequencies: ControlledComponentFamilyFrequency[];
  classification_versions: Record<string, number | null>;
  is_in_plan: boolean;
  available_families: string[];
  independent_policy: IndependentComponentPolicy | null;
  output_quota_policies: RepeatedOutputQuotaPolicy[];
}
export interface RepeatedOutputQuotaPolicy {
  family: string;
  policy_type: 'liquid' | 'installed_units';
  unit: string;
  quota_quantity: number | null;
  window_km: number;
  tolerance_percent: number;
  minimum_samples: number;
  effective_limit: number | null;
  reason: string;
  version: number;
}
export interface ComponentHistory {
  id: string;
  entity_kind:
    | 'classification'
    | 'frequency'
    | 'independent_policy'
    | 'output_quota'
    | 'vehicle_technical'
    | 'compatibility'
    | 'technical_catalog'
    | 'code_state'
    | 'variant_keywords'
    | 'component_workspace'
    | 'minimum_quantity'
    | 'component_plan';
  entity_id: string;
  action: string;
  actor: string;
  occurred_at: string;
  previous_values: Record<string, unknown> | null;
  new_values: Record<string, unknown> | null;
}
export class ApiError extends Error {
  constructor(
    message: string,
    public uncertain = false,
  ) {
    super(message);
  }
}

function combineSignals(signal: AbortSignal | null | undefined, timeout: AbortSignal): AbortSignal {
  if (!signal) return timeout;
  if (typeof AbortSignal.any === 'function') return AbortSignal.any([signal, timeout]);
  if (signal.aborted) return signal;
  if (timeout.aborted) return timeout;
  const controller = new AbortController();
  const abort = (event: Event) => controller.abort((event.target as AbortSignal).reason);
  signal.addEventListener('abort', abort, { signal: controller.signal });
  timeout.addEventListener('abort', abort, { signal: controller.signal });
  return controller.signal;
}

function requestHeaders(overrides: HeadersInit | undefined) {
  const headers = new Headers({ 'Content-Type': 'application/json', ...sessionHeaders() });
  if (overrides) new Headers(overrides).forEach((value, name) => headers.set(name, value));
  return headers;
}

function requestFailure(error: unknown, writing: boolean, caller?: AbortSignal | null) {
  if (writing) {
    return new ApiError(
      'No pudimos confirmar si se guardó. Cierra este formulario y revisa el historial antes de intentarlo otra vez.',
      true,
    );
  }
  if (caller?.aborted) return error;
  if (error instanceof DOMException && error.name === 'TimeoutError') {
    return new ApiError('La consulta tardó más de lo esperado. Vuelve a intentarlo.');
  }
  return new ApiError(
    'No se pudo conectar con Allin. Comprueba que la aplicación esté encendida y vuelve a intentar.',
  );
}

function responseMessage(detail: unknown) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: { msg?: unknown } | null) => item?.msg)
      .filter((message) => typeof message === 'string');
    if (messages.length) return messages.join(' · ');
  }
  return 'El servidor no pudo completar la solicitud.';
}

async function responseFailure(response: Response, writing: boolean) {
  const body: { detail?: unknown } | null = await response.json().catch(() => null);
  return new ApiError(responseMessage(body?.detail), writing && response.status >= 500);
}

// Mutations are never retried automatically: a lost response may already have committed.
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const writing = Boolean(options.method && options.method !== 'GET');
  if (writing && !canWrite())
    throw new ApiError('Tu cuenta es de consulta. Solicita el cambio al administrador.');
  let response: Response;
  try {
    response = await fetch(path, {
      ...options,
      headers: requestHeaders(options.headers),
      signal: combineSignals(options.signal, AbortSignal.timeout(20_000)),
    });
  } catch (error) {
    throw requestFailure(error, writing, options.signal);
  }
  if (!response.ok) throw await responseFailure(response, writing);
  if (writing) window.dispatchEvent(new Event('allin:operation'));
  return response.json() as Promise<T>;
}
export const api = <T>(path: string, options: RequestInit = {}) =>
  request<T>(`/preventivos${path}`, options);
export const appApi = <T>(path: string, options: RequestInit = {}) => request<T>(path, options);
export const mpLabels: Record<MPStatus, string> = {
  draft: 'Borrador',
  confirmed: 'Confirmado',
  voided: 'Anulado',
};
export const alertLabels: Record<AlertStatus, string> = {
  pending: 'Pendiente',
  reviewed: 'Revisada',
  in_progress: 'Acción en curso',
  resolved: 'Resuelta',
  dismissed: 'Descartada',
};
const numberFormatter = new Intl.NumberFormat('es-PE');
const dayFormatter = new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium' });
const instantFormatter = new Intl.DateTimeFormat('es-PE', {
  dateStyle: 'medium',
  timeStyle: 'short',
});
export const number = (value: number | null | undefined) =>
  value == null ? '—' : numberFormatter.format(value);
export const date = (value: string | null | undefined, time = false) => {
  if (!value) return '—';
  // Calendar dates are not UTC instants; preserve the source day in Peru.
  const parsed = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return (time ? instantFormatter : dayFormatter).format(parsed);
};

export interface CodeVariantOptions {
  variants: { id: string; name: string; version: number }[];
  current_variant_id: string | null;
  policy_version: number | null;
}
