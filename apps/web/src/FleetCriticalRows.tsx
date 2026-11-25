import { ArrowUpRight, ChevronDown, ChevronRight } from 'lucide-react';
import {
  date,
  number,
  type FichaCriticalComparison,
  type FichaCriticalComponentItem,
  type FichaCriticalVehicle,
} from './api';
import { kilometers } from './distanceFormat';
import { fichaStateLabel } from './fichaLabels';
import { PartsLink } from './FleetPartsNavigation';
import { criticalSelectionId, updateCriticalQuery } from './fleetCriticalQuery';
import { Badge } from './ui';

const km = (value: number | null | undefined) => (value == null ? '—' : `${kilometers(value)} km`);
type Descriptions = FichaCriticalComparison['code_descriptions'];

function CriticalVehicleState({ vehicle }: { vehicle: FichaCriticalVehicle }) {
  const { overdue_count, upcoming_count, review_count } = vehicle;
  const counts = [
    upcoming_count ? `${number(upcoming_count)} próximos` : '',
    review_count ? `${number(review_count)} por revisar` : '',
  ].filter(Boolean);
  return (
    <td>
      <strong className={overdue_count ? 'critical-overdue' : ''}>
        {number(overdue_count)} {overdue_count === 1 ? 'vencido' : 'vencidos'}
      </strong>
      {!!counts.length && <small>{counts.join(' · ')}</small>}
    </td>
  );
}

function CriticalPieceBalance({ item }: { item: FichaCriticalComponentItem }) {
  const { remaining_km, over_plan } = item.progress;
  return (
    <td>
      <div className="critical-piece-end">
        <span className={over_plan ? 'critical-overdue' : ''}>
          {remaining_km == null
            ? '—'
            : `${km(Math.abs(remaining_km))} ${over_plan ? 'de exceso' : 'restantes'}`}
        </span>
        <ChevronRight size={16} />
      </div>
    </td>
  );
}

function CriticalPieceName({
  item,
  padron,
  descriptions,
  busy,
}: {
  item: FichaCriticalComponentItem;
  padron: string;
  descriptions: Descriptions;
  busy: boolean;
}) {
  const { evidence } = item.progress;
  const system = item.system || 'Sin sistema';
  return (
    <td>
      <button
        className="critical-row-open"
        aria-label={`Abrir ${item.component} · ${system} del padrón ${padron}`}
        disabled={busy}
      >
        {item.component}
      </button>
      <small>{system}</small>
      {evidence?.codes.map((code) => (
        <span className="critical-product" key={code}>
          {descriptions?.[code] || 'Descripción no disponible'}
        </span>
      ))}
      {evidence && <small>{date(evidence.date)}</small>}
    </td>
  );
}

function CriticalPieceRow(props: Parameters<typeof CriticalPieceName>[0]) {
  const { item, padron, busy } = props;
  const { distance_km, frequency_km, percent } = item.progress;
  return (
    <tr
      onClick={(event) => {
        if (busy) return;
        event.stopPropagation();
        event.currentTarget.querySelector('button')?.focus({ preventScroll: true });
        updateCriticalQuery(
          {
            criticalPadron: padron,
            criticalComponent: item.component,
            criticalSystem: item.system,
          },
          false,
          true,
        );
      }}
    >
      <CriticalPieceName {...props} />
      <td>
        <Badge>{fichaStateLabel(item.state)}</Badge>
      </td>
      <td>
        {km(distance_km)}
        <small>
          {frequency_km == null ? 'Sin frecuencia definida' : `Referencia: ${km(frequency_km)}`}
        </small>
      </td>
      <td>{percent == null ? '—' : `${number(percent)} %`}</td>
      <CriticalPieceBalance item={item} />
    </tr>
  );
}

function CriticalVehiclePieces({
  vehicle,
  data,
  href,
  busy,
}: {
  vehicle: FichaCriticalVehicle;
  data: FichaCriticalComparison;
  href: string;
  busy: boolean;
}) {
  return (
    <td colSpan={4}>
      <div className="critical-bus-actions">
        <span>
          {vehicle.matched_count} de {data.selection_count} componentes relacionados
        </span>
        <PartsLink className="text-button" href={href}>
          Abrir ficha del bus <ArrowUpRight size={14} />
        </PartsLink>
      </div>
      <table className="critical-pieces" aria-label={`Componentes del padrón ${vehicle.padron}`}>
        <thead>
          <tr>
            <th scope="col">Componente / producto</th>
            <th scope="col">Estado</th>
            <th scope="col">Recorrido / frecuencia</th>
            <th scope="col">Vida consumida</th>
            <th scope="col">Saldo</th>
          </tr>
        </thead>
        <tbody>
          {vehicle.components.map((item) => (
            <CriticalPieceRow
              key={criticalSelectionId(item)}
              item={item}
              padron={vehicle.padron}
              descriptions={data.code_descriptions}
              busy={busy}
            />
          ))}
        </tbody>
      </table>
    </td>
  );
}

function CriticalVehicleMetrics({
  vehicle,
  open,
}: {
  vehicle: FichaCriticalVehicle;
  open: boolean;
}) {
  const { worst_overdue_km, worst_excess_percent } = vehicle;
  return (
    <>
      <td className={Number(worst_overdue_km) > 0 ? 'critical-overdue' : ''}>
        {km(worst_overdue_km)}
      </td>
      <td>
        <div className="critical-bus-end">
          <span>{worst_excess_percent == null ? '—' : `+${number(worst_excess_percent)} %`}</span>
          <ChevronDown size={17} className={open ? 'is-open' : ''} aria-hidden="true" />
        </div>
      </td>
    </>
  );
}

function CriticalVehicleRows({
  vehicle,
  data,
  vehicleLink,
  expanded,
  busy,
}: {
  vehicle: FichaCriticalVehicle;
  data: FichaCriticalComparison;
  vehicleLink: (padron: string) => string;
  expanded: string[];
  busy: boolean;
}) {
  const { padron } = vehicle;
  const open = expanded.includes(padron);
  const target = `critical-bus-${padron}`;
  return (
    <>
      <tr
        className={`critical-bus-row${open ? ' is-expanded' : ''}`}
        onClick={(event) => {
          if (busy) return;
          event.currentTarget.querySelector('button')?.focus({ preventScroll: true });
          const next = open ? expanded.filter((value) => value !== padron) : [...expanded, padron];
          updateCriticalQuery({ criticalVehicle: next }, false, true);
        }}
      >
        <td>
          <button
            className="critical-row-open"
            aria-expanded={open}
            aria-controls={target}
            disabled={busy}
          >
            Padrón {padron}
          </button>
          <small>
            {vehicle.family || 'Sin familia'} ·{' '}
            {vehicle.operational_status || 'Sin estado operativo'}
          </small>
        </td>
        <CriticalVehicleState vehicle={vehicle} />
        <CriticalVehicleMetrics vehicle={vehicle} open={open} />
      </tr>
      <tr hidden={!open} id={target} className="critical-expanded">
        {open && (
          <CriticalVehiclePieces
            vehicle={vehicle}
            data={data}
            href={vehicleLink(padron)}
            busy={busy}
          />
        )}
      </tr>
    </>
  );
}

export function FleetCriticalRows({
  data,
  busy,
  expanded,
  vehicleLink,
}: {
  data: FichaCriticalComparison;
  busy: boolean;
  expanded: string[];
  vehicleLink: (padron: string) => string;
}) {
  return (
    <div className="table-scroll">
      <table className="critical-table" aria-label="Comparación de buses" aria-busy={busy}>
        <thead>
          <tr>
            <th scope="col">Bus</th>
            <th scope="col">Situación</th>
            <th scope="col">Mayor exceso</th>
            <th scope="col">Mayor desfase</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((vehicle) => (
            <CriticalVehicleRows
              key={vehicle.padron}
              vehicle={vehicle}
              data={data}
              vehicleLink={vehicleLink}
              expanded={expanded}
              busy={busy}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
