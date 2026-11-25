export const fleetVehiclePageSize = 25;
export const fleetVehicleOffset = (value: string | null) =>
  Number.isFinite(Number(value)) ? Math.max(0, Math.floor(Number(value))) : 0;

export type VehicleHistoryMode = 'outputs' | 'interventions';

export type VehicleHistoryOutput = {
  sites?: string[];
  id: number;
  date: string;
  description: string;
  code: string;
  component: string;
  system: string;
  work_order: string;
  quantity: number;
  unit: string;
  odometer_km: number | null;
};

export type VehicleHistoryOutputs = {
  items: VehicleHistoryOutput[];
  total: number;
  calculation_id: string;
  calculated_at: string | null;
};

export function vehicleHistoryMode(params: URLSearchParams): VehicleHistoryMode {
  return params.get('busHistory') === 'interventions' ? 'interventions' : 'outputs';
}

export function vehicleHistoryOutputRequest(
  calculation: string,
  query: string,
  offset: number,
  sites: string[],
) {
  return new URLSearchParams([
    ['calculation_id', calculation],
    ['query', query],
    ['offset', String(offset)],
    ['limit', String(fleetVehiclePageSize)],
    ...sites.map((value) => ['site', value]),
  ]).toString();
}

export function selectedVehicleHistoryRecord<T extends { id: number | string }>(
  items: T[] | undefined,
  id: string | null,
  canRead: boolean,
) {
  if (!canRead || id === null) return null;
  return items?.find((item) => String(item.id) === id) || null;
}

export function vehicleOutputDescription(description: string) {
  const [first, ...rest] = description.split('|');
  return {
    title: first.trim() || 'Descripción no disponible',
    detail: rest.length
      ? rest
          .map((part) => part.trim())
          .filter(Boolean)
          .join(' · ')
      : null,
  };
}
