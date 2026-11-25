import { Plus, ShieldCheck } from 'lucide-react';
import { date, type Detail, type PreventiveStatus } from './api';
import { kilometers } from './distanceFormat';
import { Badge } from './ui';

type VehicleSpecial = Detail['vehicle']['overdue_special'];

function maintenanceDistance(value: number | null | undefined, special: boolean) {
  if (value == null) return { text: special ? 'Sin kilometraje del último MP' : 'Sin dato' };
  if (value === 0 && !special) return { text: 'Corresponde ahora' };
  return { text: kilometers(Math.abs(value)), unit: ' km' };
}

function VehicleMaintenanceDistance({
  status,
  special,
  register,
}: {
  status: PreventiveStatus | null;
  special: VehicleSpecial;
  register: () => void;
}) {
  const remaining = status?.remaining_km;
  const overdue = Number(remaining) < 0;
  const value = special ? special.distance_since_last_mp_km : remaining;
  const distance = maintenanceDistance(value, Boolean(special));
  const title = special
    ? 'Recorrido desde el último MP'
    : overdue
      ? 'Exceso de recorrido'
      : 'Recorrido hasta el próximo MP';
  return (
    <div className="vehicle-mp-primary">
      <div>
        <h2>{title}</h2>
        <p className={overdue ? 'is-overdue' : ''}>
          {distance.text}
          {distance.unit && <small>{distance.unit}</small>}
        </p>
        {status && <span className="vehicle-mp-type">Próximo {status.next_maintenance_type}</span>}
      </div>
      <button className="button primary" onClick={register}>
        <Plus size={18} /> Registrar MP
      </button>
    </div>
  );
}

function VehicleMaintenanceMetrics({
  status,
  special,
}: {
  status: PreventiveStatus | null;
  special: boolean;
}) {
  return (
    <div className="vehicle-mp-metrics">
      <div>
        <span>Kilometraje acumulado</span>
        <strong>{status ? `${kilometers(status.current_odometer_km)} km` : '—'}</strong>
      </div>
      <div>
        <span>{special ? 'Hito del MP' : 'Objetivo del MP'}</span>
        <strong>
          {status?.target_odometer_km == null ? '—' : `${kilometers(status.target_odometer_km)} km`}
        </strong>
      </div>
      <div>
        <span>Último MP</span>
        <strong>
          {status ? `${status.last_maintenance_type} · ${date(status.last_maintenance_date)}` : '—'}
        </strong>
      </div>
    </div>
  );
}

const maintenanceSources = new Map<string | null, string>([
  ['app', 'Registrado en Allin'],
  ['excel', 'Importado de Excel'],
]);

function VehicleCalculationTrace({ status }: { status: PreventiveStatus }) {
  return (
    <details className="provenance vehicle-calculation-details">
      <summary>
        <ShieldCheck size={16} /> Detalle del cálculo
      </summary>
      <dl className="facts">
        <div>
          <dt>Última lectura disponible</dt>
          <dd>{date(status.last_odometer_date)}</dd>
        </div>
        <div>
          <dt>Intervalo del plan</dt>
          <dd>{kilometers(status.interval_km)} km</dd>
        </div>
        <div>
          <dt>Cálculo publicado</dt>
          <dd>{date(status.calculated_at, true)}</dd>
        </div>
        <div>
          <dt>Versión de reglas</dt>
          <dd>{status.rules_version}</dd>
        </div>
        <div>
          <dt>Fuente del último MP</dt>
          <dd>{maintenanceSources.get(status.last_maintenance_source) || '—'}</dd>
        </div>
        <div>
          <dt>OT del último MP</dt>
          <dd>{status.last_work_order || '—'}</dd>
        </div>
        <div>
          <dt>Kilometraje anclado al MP</dt>
          <dd>{kilometers(status.last_maintenance_odometer_km)} km</dd>
        </div>
        <div>
          <dt>Fecha / fuente del anclaje</dt>
          <dd>
            {date(status.odometer_anchor_date)} · {status.odometer_anchor_source || '—'}
          </dd>
        </div>
      </dl>
    </details>
  );
}

export function VehicleMaintenanceOverview({
  detail,
  busy,
  register,
}: {
  detail: Detail;
  busy: boolean;
  register: () => void;
}) {
  const { vehicle, preventive_status: status } = detail;
  const issues = status?.issues;
  return (
    <section className="vehicle-mp-overview" aria-label="Estado del mantenimiento">
      <div className="vehicle-mp-status">
        <Badge>{status ? status.state : 'Sin cálculo'}</Badge>
        {vehicle.operational_status && <span className="muted">{vehicle.operational_status}</span>}
      </div>
      <VehicleMaintenanceDistance
        status={status}
        special={vehicle.overdue_special}
        register={register}
      />
      <VehicleMaintenanceMetrics status={status} special={Boolean(vehicle.overdue_special)} />
      {busy && (
        <div className="notice" role="status">
          El cálculo está actualizándose. Se mantiene visible la última publicación disponible.
        </div>
      )}
      {issues?.length ? (
        <div className="notice">
          <strong>Datos por revisar</strong>
          <ul>
            {issues.map((issue) => (
              <li key={issue.code}>{issue.message}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {status && <VehicleCalculationTrace status={status} />}
    </section>
  );
}
