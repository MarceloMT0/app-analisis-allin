import { ArrowUpRight, ChevronRight } from 'lucide-react';
import type { ReactNode } from 'react';
import { date, number } from './api';
import { kilometers } from './distanceFormat';
import { PartsLink } from './FleetPartsNavigation';
import type { RecordRow } from './Interventions';
import { SiteLabels } from './SiteFilter';
import { Badge, Modal } from './ui';
import {
  vehicleOutputDescription,
  type VehicleHistoryMode,
  type VehicleHistoryOutput,
} from './vehicleHistoryState';

const quantity = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });
export const formatFleetKilometers = (value: number | null | undefined) =>
  value == null ? '—' : `${kilometers(value)} km`;

const historyHeadings: Record<VehicleHistoryMode, string[]> = {
  outputs: ['Fecha / OT', 'Producto', 'Cantidad'],
  interventions: ['Fecha', 'Trabajo', 'Vida asignada', 'Estado'],
};

export function FleetHistoryTable({
  mode,
  busy,
  children,
}: {
  mode: VehicleHistoryMode;
  busy: boolean;
  children: ReactNode;
}) {
  return (
    <div className="table-scroll">
      <table
        className={`fleet-history-table ${mode === 'outputs' ? 'fleet-output-table' : ''}`}
        aria-label="Historial del bus"
        aria-busy={busy}
      >
        <thead>
          <tr>
            {historyHeadings[mode].map((heading) => (
              <th scope="col" key={heading}>
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function FleetHistoryRow({
  busy,
  open,
  children,
}: {
  busy: boolean;
  open: () => void;
  children: ReactNode;
}) {
  return (
    <tr
      onClick={(event) => {
        if (busy) return;
        event.currentTarget.querySelector('button')?.focus({ preventScroll: true });
        open();
      }}
    >
      {children}
    </tr>
  );
}

export function FleetOutputRow({
  row,
  busy,
  open,
}: {
  row: VehicleHistoryOutput;
  busy: boolean;
  open: () => void;
}) {
  const description = vehicleOutputDescription(row.description);
  return (
    <FleetHistoryRow busy={busy} open={open}>
      <td>
        {date(row.date)}
        <small>{row.work_order ? 'OT ' + row.work_order : 'Sin OT'}</small>
        <SiteLabels sites={row.sites} />
      </td>
      <td>
        <button
          className="fleet-part-open"
          aria-label={row.description || 'Descripción no disponible'}
          disabled={busy}
        >
          {description.title}
          {description.detail !== null && <small>{description.detail}</small>}
        </button>
      </td>
      <td>
        <div className="fleet-output-quantity">
          <span>
            {quantity.format(row.quantity)} {row.unit || 'Sin unidad'}
          </span>
          <ChevronRight size={17} aria-hidden="true" />
        </div>
      </td>
    </FleetHistoryRow>
  );
}

export function FleetWorkRow({
  row,
  busy,
  open,
}: {
  row: RecordRow;
  busy: boolean;
  open: () => void;
}) {
  return (
    <FleetHistoryRow busy={busy} open={open}>
      <td>
        {date(row.performed_on)}
        <small>{row.campaign_name || 'Trabajo individual'}</small>
      </td>
      <td>
        <button className="fleet-part-open" disabled={busy}>
          {row.component}
        </button>
        <small>
          {row.condition === 'repair' ? 'Reparación' : 'Reemplazo externo'} · Cantidad:{' '}
          {number(row.quantity ?? 1)}
        </small>
      </td>
      <td>{formatFleetKilometers(row.life_km)}</td>
      <td>
        <Badge>{row.is_active ? 'Vigente' : 'Anulada'}</Badge>
      </td>
    </FleetHistoryRow>
  );
}

function FleetHistoryFacts({ fields }: { fields: [string, string][] }) {
  return (
    <dl className="facts">
      {fields.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function FleetOutputEvidence({
  record,
  padron,
  close,
}: {
  record: VehicleHistoryOutput;
  padron: string;
  close: () => void;
}) {
  return (
    <Modal
      open
      title={record.description || 'Salida ERP'}
      description={`Padrón ${padron} · Salida publicada`}
      onClose={close}
    >
      <div className="fleet-record-evidence">
        <FleetHistoryFacts
          fields={[
            ['Fecha', date(record.date)],
            ['Kilometraje al registro', formatFleetKilometers(record.odometer_km)],
            ['Cantidad', quantity.format(record.quantity) + ' ' + (record.unit || 'Sin unidad')],
            ['OT', record.work_order || 'Sin OT'],
            ['Código ERP', record.code],
            ['Componente', record.component || 'Sin componente'],
            ['Sistema', record.system || 'Sin sistema'],
          ]}
        />
      </div>
    </Modal>
  );
}

export function FleetWorkEvidence({
  record,
  padron,
  location,
  close,
}: {
  record: RecordRow;
  padron: string;
  location: string;
  close: () => void;
}) {
  const vehicleReturn = encodeURIComponent(location);
  return (
    <Modal
      open
      title={record.component}
      description={`Padrón ${padron} · Intervención actual`}
      onClose={close}
    >
      <div className="fleet-record-evidence">
        <FleetHistoryFacts
          fields={[
            ['Fecha', date(record.performed_on)],
            ['Kilometraje al registro', formatFleetKilometers(record.odometer_km)],
            ['Cantidad', quantity.format(record.quantity) + ' piezas'],
            ['Vida asignada', formatFleetKilometers(record.life_km)],
            ['Estado', record.is_active ? 'Vigente' : 'Anulada'],
            ['Observación', record.notes || 'Sin observación'],
          ]}
        />
        <PartsLink
          className="text-button"
          href={`/app/mantenimiento/trabajos?work=${encodeURIComponent(record.id)}&vehicleReturn=${vehicleReturn}`}
        >
          Abrir trabajo <ArrowUpRight size={16} />
        </PartsLink>
        {record.campaign_id && (
          <PartsLink
            className="text-button"
            href={`/app/mantenimiento/campanas?campaign=${encodeURIComponent(record.campaign_id)}&vehicleReturn=${vehicleReturn}`}
          >
            Abrir campaña <ArrowUpRight size={16} />
          </PartsLink>
        )}
      </div>
    </Modal>
  );
}
