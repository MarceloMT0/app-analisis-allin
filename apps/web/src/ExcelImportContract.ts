export interface ImportJob {
  id: string;
  status: string;
  selected_files: string[];
  uploaded_files: string[];
  error_message: string | null;
  created_at: string;
  completed_at?: string | null;
  result_batch_id?: string | null;
  report: {
    sites?: {
      column_present: boolean;
      sites: { value: string; label: string }[];
      missing_rows: number;
      unmapped_sites: string[];
    };
    base_batch_key?: string;
    files?: { file_name: string; origin: string }[];
    errors?: string[];
    warnings?: string[];
    tables?: {
      source: string;
      row_count: number;
      previous_row_count: number | null;
      last_date: string | null;
      last_valid_date: string | null;
      invalid_rows: number;
    }[];
  };
}
export interface ImportCatalog {
  file_names: string[];
  max_file_bytes: number;
  jobs: ImportJob[];
}
export const statusLabels: Record<string, string> = {
  receiving: 'Cargando archivos',
  queued: 'En espera de revisión',
  validating: 'Revisando Excel',
  ready: 'Listo para tu confirmación',
  approved: 'En espera de importación',
  importing: 'Importando y recalculando',
  completed: 'Actualización completada',
  unchanged: 'Sin cambios: estos archivos ya están en la app',
  failed: 'No se aplicó la importación',
  cancelled: 'Importación descartada',
};

export const sourceLabels: Record<string, string> = {
  'BD_Flota_Allin.xlsx': 'Flota',
  'BD_Kilometraje_Allin.xlsx': 'Kilometraje',
  'BD_SalidasERP.xlsx': 'Salidas ERP',
  'BD_Maestro_Componentes.xlsx': 'Maestro de componentes',
  'BD_Plan_Componentes_Familia.xlsx': 'Planes preventivos',
  'BD_Historico_Preventivo_Allin.xlsx': 'Histórico preventivo',
  'Parametros.xlsx': 'Parámetros',
};
const processingStates = new Set(['queued', 'validating', 'approved', 'importing']);
const activeStates = new Set(['receiving', 'ready', ...processingStates]);
const completedStates = new Set(['completed', 'unchanged']);
const applyingStates = new Set(['approved', 'importing']);

export const processingImport = (status = '') => processingStates.has(status);
export const activeImport = (status = '') => activeStates.has(status);
export const completedImport = (status = '') => completedStates.has(status);

export function excelImportStep(status = '', haveFiles: boolean) {
  if (completedImport(status)) return haveFiles ? 0 : 3;
  if (applyingStates.has(status)) return 2;
  return status && status !== 'receiving' ? 1 : 0;
}
export const tableLabels: Record<string, string> = {
  Salidas: 'Salidas ERP',
  Maestro: 'Maestro de componentes',
  PlanComponentes: 'Repuestos y trabajos del plan',
  PlanSecuencia: 'Secuencia de MP',
  PlanEspeciales: 'MP especiales',
  PlanEngrase: 'Plan de engrase',
  HistoricoPreventivo: 'Histórico preventivo',
  Parametros: 'Parámetros',
};
