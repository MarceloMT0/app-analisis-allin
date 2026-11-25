import { kilometers } from './distanceFormat';

export function currentFrequency(value: {
  frequency_km: number | null;
  frequency_min_km?: number | null;
  frequency_max_km?: number | null;
  frequency_state?: string;
}) {
  if (value.frequency_km) return `${kilometers(value.frequency_km)} km`;
  if (value.frequency_state === 'variable')
    return `${kilometers(value.frequency_min_km ?? 0)}–${kilometers(value.frequency_max_km ?? 0)} km`;
  return 'Sin frecuencia definida';
}
