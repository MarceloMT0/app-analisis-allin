import { ChevronRight, Cog } from 'lucide-react';
import {
  date,
  number,
  type FichaComponentDetail,
  type FichaComponentPanel,
  type FichaComponentSummary,
  type FichaComponentVehicle,
} from './api';
import { kilometers } from './distanceFormat';
import { fichaStateLabel as stateLabel } from './fichaLabels';
import { codeUsageLabel } from './ComponentEvidence';
import { Badge } from './ui';

const km = (value: number | null | undefined) => (value == null ? '—' : `${kilometers(value)} km`);
type Descriptions = FichaComponentDetail['code_descriptions'];
type Progress = FichaComponentVehicle['progress'];

function unknownLife(progress: Progress) {
  if (progress.frequency_km == null) return 'Sin frecuencia definida';
  return progress.evidence ? 'Recorrido no calculable' : 'Sin cambio registrado';
}

function Life({ item }: { item: FichaComponentVehicle }) {
  if (item.progress.percent == null) {
    return <span className="parts-unknown">{unknownLife(item.progress)}</span>;
  }
  return (
    <div className="parts-life">
      <strong>{number(item.progress.percent)} %</strong>
    </div>
  );
}

function RecordProducts({ codes, descriptions }: { codes?: string[]; descriptions: Descriptions }) {
  if (!codes?.length) return <strong>Producto sin identificar</strong>;
  return [...new Set(codes)].map((code) => (
    <div className="parts-record-product" key={code}>
      <strong>{descriptions?.[code] || 'Descripción no disponible'}</strong>
    </div>
  ));
}

function RecordDate({ evidence }: { evidence: Progress['evidence'] }) {
  if (!evidence) return <small className="parts-record-date">Sin cambio registrado</small>;
  const label = evidence.kind === 'manual_intervention' ? 'Intervención' : 'Último cambio';
  return (
    <small className="parts-record-date">
      {label}: {date(evidence.date)}
      {evidence.work_order && ` · OT ${evidence.work_order}`}
    </small>
  );
}

function ConsultedCode({
  item,
  code,
  description,
}: {
  item: FichaComponentVehicle;
  code: string;
  description?: string;
}) {
  const { code_usage: usage, progress } = item;
  if (!usage) return null;
  const separatelyListed = !progress.evidence?.codes.includes(code) && description;
  return (
    <small className="parts-code-use">
      {separatelyListed && (
        <>
          {description}
          <br />
        </>
      )}
      {codeUsageLabel(usage.status)}
      <br />
      {km(usage.distance_km)} {usage.end ? 'de duración final' : 'acumulados'}
    </small>
  );
}

function VehicleDistance({
  item,
  code,
  descriptions,
}: {
  item: FichaComponentVehicle;
  code: string;
  descriptions: Descriptions;
}) {
  const { frequency_km, distance_km } = item.progress;
  return (
    <td className="parts-number">
      <strong className="parts-distance">{km(distance_km)}</strong>
      {frequency_km != null && <small>Frecuencia: {km(frequency_km)}</small>}
      <ConsultedCode item={item} code={code} description={descriptions?.[code]} />
    </td>
  );
}

function BalanceNumber({ remaining }: { remaining: number | null }) {
  if (remaining == null) return <strong className="">—</strong>;
  const excess = remaining < 0;
  return (
    <>
      <strong className={excess ? 'parts-excess' : ''}>{km(Math.abs(remaining))}</strong>
      <small>{excess ? 'de exceso' : 'restantes'}</small>
    </>
  );
}

function RowBus({ item, busy }: { item: FichaComponentVehicle; busy: boolean }) {
  return (
    <td className="parts-bus-cell">
      <button
        className="parts-bus parts-row-open"
        disabled={busy}
        aria-label={`Abrir detalle del padrón ${item.padron}`}
      >
        Padrón {item.padron}
      </button>
      <small>{item.family || 'Sin familia'}</small>
      <Badge>{stateLabel(item.state)}</Badge>
      {item.progress.reason && <small className="parts-reason">{item.progress.reason}</small>}
    </td>
  );
}

type VehicleRowsProps = {
  code: string;
  busy: boolean;
  onOpen: (padron: string) => void;
};

function VehicleRow({
  item,
  code,
  busy,
  descriptions,
  onOpen,
}: VehicleRowsProps & {
  item: FichaComponentVehicle;
  descriptions: Descriptions;
}) {
  return (
    <tr
      className="parts-vehicle-row"
      onClick={(event) => {
        if (busy) return;
        event.currentTarget
          .querySelector<HTMLButtonElement>('.parts-row-open')
          ?.focus({ preventScroll: true });
        onOpen(item.padron);
      }}
    >
      <RowBus item={item} busy={busy} />
      <td className="parts-record-cell">
        <RecordProducts codes={item.progress.evidence?.codes} descriptions={descriptions} />
        <RecordDate evidence={item.progress.evidence} />
      </td>
      <VehicleDistance item={item} code={code} descriptions={descriptions} />
      <td>
        <Life item={item} />
      </td>
      <td className="parts-number parts-balance-cell">
        <div className="parts-balance">
          <div>
            <BalanceNumber remaining={item.progress.remaining_km} />
          </div>
          <ChevronRight size={17} aria-hidden="true" />
        </div>
      </td>
    </tr>
  );
}

export function PartsVehicleTable({
  data,
  ...props
}: VehicleRowsProps & { data: FichaComponentDetail }) {
  return (
    <div className="table-scroll parts-table">
      <table
        className="parts-vehicles-table"
        aria-label="Estado del componente por bus"
        aria-busy={props.busy}
      >
        <thead>
          <tr>
            <th>Bus</th>
            <th>Producto / último cambio</th>
            <th>Recorrido / referencia</th>
            <th>Vida consumida</th>
            <th>Restante / exceso</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((item) => (
            <VehicleRow
              key={item.padron}
              item={item}
              descriptions={data.code_descriptions}
              {...props}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function publishedFrequency({
  frequency_min_km: minimum,
  frequency_max_km: maximum,
}: FichaComponentSummary) {
  if (minimum == null) return 'Sin frecuencia definida';
  if (minimum === maximum) return km(minimum);
  return `${kilometers(minimum)}–${kilometers(maximum)} km`;
}

function MatchedCodes({ codes }: { codes?: string[] }) {
  if (!codes?.length) return null;
  return (
    <small>
      Códigos coincidentes: {codes.slice(0, 3).join(' · ')}
      {codes.length > 3 ? ` y ${codes.length - 3} más` : ''}
    </small>
  );
}

function PartStates({ counts }: { counts: FichaComponentSummary['state_counts'] }) {
  return (
    <span className="ficha-system-counts parts-card-states" aria-label="Estados del componente">
      {Object.entries(counts).map(([value, count]) => (
        <span key={value} className={`state-${value.toLowerCase().replace(/\s/g, '-')}`}>
          {stateLabel(value)} <strong>{number(count)}</strong>
        </span>
      ))}
    </span>
  );
}

type ComponentListProps = {
  busy: boolean;
  onSelect: (item: FichaComponentSummary) => void;
};

function PartCard({
  item,
  id,
  busy,
  onSelect,
}: ComponentListProps & { item: FichaComponentSummary; id: string }) {
  return (
    <button
      type="button"
      id={'part-' + id}
      className="parts-component-card"
      aria-label={item.component}
      aria-describedby={'part-system-' + id}
      disabled={busy}
      onClick={() => onSelect(item)}
    >
      <span className="parts-card-icon">
        <Cog size={23} aria-hidden="true" />
      </span>
      <span className="parts-card-title">
        <strong>{item.component}</strong>
        <small id={'part-system-' + id}>{item.system || 'Sin sistema'}</small>
        <MatchedCodes codes={item.matched_codes} />
      </span>
      <span className="parts-card-metric">
        <strong>{number(item.vehicle_count)}</strong>
        <small>padrones</small>
      </span>
      <span className={`parts-card-metric${item.attention_count ? ' attention' : ''}`}>
        <strong>{number(item.attention_count)}</strong>
        <small>por atender</small>
      </span>
      <span className="parts-card-frequency">
        <small>Frecuencia publicada</small>
        <strong>{publishedFrequency(item)}</strong>
      </span>
      <PartStates counts={item.state_counts} />
      <ChevronRight size={18} className="parts-card-arrow" aria-hidden="true" />
    </button>
  );
}

export function PartsComponentList({
  data,
  ...props
}: ComponentListProps & { data: FichaComponentPanel }) {
  return (
    <ul
      className="parts-component-list"
      aria-label="Componentes de Estado de piezas"
      aria-busy={props.busy}
    >
      {data.items.map((item) => {
        const id = encodeURIComponent(JSON.stringify([item.component, item.system]));
        return (
          <li key={id}>
            <PartCard item={item} id={id} {...props} />
          </li>
        );
      })}
    </ul>
  );
}
