import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { appApi, date } from './api';
import { InterventionPicker } from './InterventionPicker';
import {
  interventionPath,
  interventionToday,
  odometerKey,
  type OdometerReference,
  type PickerOptions,
  type Vehicle,
} from './InterventionModel';
import { ErrorBox } from './ui';

function useVehicleOdometer(vehicle: Vehicle) {
  return useQuery({
    queryKey: odometerKey(vehicle),
    queryFn: ({ signal }) =>
      appApi<OdometerReference>(
        interventionPath +
          '/kilometraje?' +
          new URLSearchParams({ padron: vehicle.padron, performed_on: vehicle.performed_on }),
        { signal },
      ),
    enabled: Boolean(vehicle.padron && vehicle.performed_on),
    staleTime: 30000,
  });
}
type Reading = ReturnType<typeof useVehicleOdometer>;

function odometerFeedback(padron: string, manual: boolean, reading: Reading) {
  if (manual) return 'Kilometraje personalizado';
  if (reading.isFetching) return 'Buscando kilometraje…';
  const dateRead = reading.data?.reading_date;
  if (dateRead) return 'Automático · ' + date(dateRead);
  return padron && !reading.error ? 'Sin lectura para esta fecha. Indica el kilometraje.' : '';
}

function OdometerAction({
  manual,
  canEdit,
  edit,
  restore,
}: {
  manual: boolean;
  canEdit: boolean;
  edit: () => void;
  restore: () => void;
}) {
  if (manual)
    return (
      <button type="button" className="text-button" onClick={restore}>
        Usar km importados
      </button>
    );
  return canEdit ? (
    <button type="button" className="text-button" onClick={edit}>
      Editar
    </button>
  ) : null;
}

function InterventionOdometer({
  vehicle,
  onChange,
}: {
  vehicle: Vehicle;
  onChange: (values: Partial<Vehicle>) => void;
}) {
  const reading = useVehicleOdometer(vehicle);
  const manual = vehicle.odometer_km !== null;
  const imported = reading.data?.odometer_km;
  const [editing, setEditing] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => setEditing(false), [vehicle.padron, vehicle.performed_on]);
  const canEdit = !editing && imported != null;
  const value = vehicle.odometer_km ?? (imported == null ? '' : Math.round(imported));
  function restore() {
    setEditing(false);
    onChange({ odometer_km: null });
  }
  function edit() {
    setEditing(true);
    input.current?.focus();
  }
  return (
    <div className="intervention-odometer">
      <label>
        <span>
          Kilometraje
          <span className="intervention-required" aria-hidden="true" />
        </span>
        <input
          ref={input}
          aria-label="Kilometraje al intervenir"
          type="number"
          min="0"
          max="100000000"
          step="any"
          required
          readOnly={!manual && canEdit}
          value={value}
          onChange={(event) => onChange({ odometer_km: event.target.value })}
        />
      </label>
      <div className="intervention-odometer-status">
        <small className="muted" role="status">
          {odometerFeedback(vehicle.padron, manual, reading)}
        </small>
        <OdometerAction manual={manual} canEdit={canEdit} edit={edit} restore={restore} />
      </div>
      {reading.error && !manual && (
        <ErrorBox error={reading.error} retry={() => void reading.refetch()} />
      )}
    </div>
  );
}

export function InterventionVehicleFields({
  vehicle,
  options,
  onChange,
  onRemove,
}: {
  vehicle: Vehicle;
  options: PickerOptions;
  onChange: (values: Partial<Vehicle>) => void;
  onRemove?: () => void;
}) {
  return (
    <article className="intervention-bus-card">
      <InterventionPicker
        label="Padrón"
        required
        value={vehicle.padron}
        options={options}
        onChange={(padron) => onChange({ padron, odometer_km: null })}
        placeholder="Buscar padrón…"
      />
      <label>
        <span>
          Fecha
          <span className="intervention-required" aria-hidden="true" />
        </span>
        <input
          type="date"
          required
          max={interventionToday()}
          value={vehicle.performed_on}
          onChange={(event) => onChange({ performed_on: event.target.value, odometer_km: null })}
        />
      </label>
      <InterventionOdometer vehicle={vehicle} onChange={onChange} />
      {onRemove && (
        <button className="text-button" type="button" onClick={onRemove}>
          Quitar padrón
        </button>
      )}
    </article>
  );
}
