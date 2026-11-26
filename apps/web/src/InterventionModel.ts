export type Work = {
  component: string;
  system: string;
  code: string;
  condition: 'new' | 'repair';
  quantity: number;
  life_km: number | null;
  notes: string;
};
export type Campaign = { id: string; name: string; notes: string; items: Work[]; version: number };
export type RecordRow = Work & {
  id: string;
  campaign_name: string;
  campaign_id?: string | null;
  padron: string;
  performed_on: string;
  odometer_km: number;
  is_active: boolean;
  version: number;
  base_frequency_km?: number | null;
  updated_at?: string;
};
export type Vehicle = { padron: string; performed_on: string; odometer_km: string | null };
export type OdometerReference = { odometer_km: number | null; reading_date: string | null };
export type FrequencyRow = { padron: string; new_km: number | null; repair_km: number | null };
type Scope = {
  component: string;
  system: string;
  codes: string[];
  products?: { code: string; description: string }[];
};
export type Initial = {
  padron?: string;
  component?: string;
  system?: string;
  baseFrequency?: number | null;
};
export type InterventionOptions = {
  components: Scope[];
  vehicles: { padron: string; family: string }[];
};
export type PickerOptions = { value: string; label: string; detail?: string }[];

export const interventionPath = '/ficha/intervenciones';
const dateFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Lima',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});
export const interventionToday = () => dateFormatter.format(new Date());
export const odometerKey = (vehicle: Vehicle) => [
  'intervention-odometer',
  vehicle.padron,
  vehicle.performed_on,
];
export const blankVehicle = (padron = ''): Vehicle => ({
  padron,
  performed_on: interventionToday(),
  odometer_km: null,
});
export const blankWork = (): Work => ({
  component: '',
  system: '',
  code: '',
  condition: 'repair',
  quantity: 1,
  life_km: null,
  notes: '',
});

export const interventionScopeKey = ({ component, system }: Pick<Work, 'component' | 'system'>) =>
  JSON.stringify([component, system]);

export function indexInterventionOptions(input?: InterventionOptions) {
  const scopes = new Map<string, Scope>();
  const componentOptions = (input?.components ?? []).map((row) => {
    const value = interventionScopeKey(row);
    if (!scopes.has(value)) scopes.set(value, row);
    return { value, label: row.component, detail: row.system || 'Sistema por definir' };
  });
  const padrons = new Set<string>();
  const vehicleOptions = (input?.vehicles ?? []).map((row) => {
    padrons.add(row.padron);
    return { value: row.padron, label: row.padron, detail: row.family };
  });
  return { scopes, componentOptions, padrons, vehicleOptions };
}
export type IndexedOptions = ReturnType<typeof indexInterventionOptions>;

export function interventionProductAvailable(item: Work, index: IndexedOptions) {
  if (!item.code) return true;
  return Boolean(index.scopes.get(interventionScopeKey(item))?.codes.includes(item.code));
}

export function interventionProductOptions(scope: Scope | undefined): PickerOptions {
  const products = scope?.products ?? scope?.codes.map((code) => ({ code, description: '' })) ?? [];
  return [
    { value: '', label: 'Sin producto identificado' },
    ...products.map((item) => ({
      value: item.code,
      label: item.description || 'Descripción no disponible',
      detail: item.code,
    })),
  ];
}

const absentFrequency = { uniform: null, missing: false };
const noFrequencies = { new: absentFrequency, repair: absentFrequency };
export function interventionFrequencies(rows: FrequencyRow[]) {
  const first = rows[0];
  if (!first) return noFrequencies;
  const { new_km: firstNew, repair_km: firstRepair } = first;
  let equalNew = true;
  let equalRepair = true;
  let anyNew = false;
  let anyRepair = false;
  for (const { new_km: newKm, repair_km: repairKm } of rows) {
    if (newKm !== firstNew) equalNew = false;
    if (repairKm !== firstRepair) equalRepair = false;
    if (newKm != null) anyNew = true;
    if (repairKm != null) anyRepair = true;
  }
  return {
    new: { uniform: equalNew ? firstNew : null, missing: !anyNew },
    repair: { uniform: equalRepair ? firstRepair : null, missing: !anyRepair },
  };
}
