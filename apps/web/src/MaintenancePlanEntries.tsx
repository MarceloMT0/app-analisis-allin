import { ArrowUpRight, ChevronDown, ChevronRight, Package, Wrench } from 'lucide-react';
import { number } from './api';
import { kilometers } from './distanceFormat';
import { PartsLink } from './FleetPartsNavigation';
import { planRoles, type Activity, type Entry, type Part } from './MaintenancePlanQuery';
import { PlanSubstituteEditor } from './MaintenancePlanShared';
import { Empty } from './ui';

const series = {
  parts: {
    label: 'Repuestos del plan',
    title: 'Repuestos',
    empty: 'Sin repuestos para esta consulta',
    icon: <Package size={20} />,
    titleColumn: 'Componente controlado',
    amountColumn: 'Cantidad',
  },
  tasks: {
    label: 'Inspecciones y otros trabajos',
    title: 'Inspecciones y otros trabajos',
    empty: 'Sin trabajos para esta consulta',
    icon: <Wrench size={20} />,
    titleColumn: 'Actividad',
    amountColumn: 'Tipo de trabajo',
  },
};

type PlanSeries = keyof typeof series;
const pageSize = 25;

function formattedQuantity(part: Part, value: number) {
  return `${number(value)} ${part.unit || '· sin unidad'}`;
}

function allMpQuantity(part: Part) {
  const values = new Set(Object.values(part.quantity_by_mp ?? {}));
  if (!values.size) return 'Sin cantidad';
  const value = values.values().next().value;
  return values.size === 1 && value != null ? formattedQuantity(part, value) : 'Según MP';
}

function quantity(part: Part | undefined, mp: string) {
  if (!part) return 'Sin cantidad';
  if (mp === 'all') return allMpQuantity(part);
  const value = part.quantity_by_mp?.[mp];
  return value == null ? 'Sin cantidad' : formattedQuantity(part, value);
}

function quantityBreakdown(part: Part, mp: string) {
  if (mp !== 'all') return quantity(part, mp);
  return Object.entries(part.quantity_by_mp ?? {})
    .map(([key, value]) => `${key}: ${value == null ? 'Sin cantidad' : number(value)} ${part.unit}`)
    .join(' · ');
}

function frequencyLabel(km: Activity['frequency_km']) {
  return km == null ? 'Sin frecuencia definida' : kilometers(km) + ' km';
}

function PlanEntryContext({ item }: { item: Activity }) {
  const frequency =
    item.frequency_role === 'sequence_interval'
      ? 'Intervalo de la secuencia'
      : 'Referencia del componente';
  return (
    <div className="plan-entry-context">
      <div>
        <small>Actividad</small>
        <strong>{item.activity || 'Actividad no informada'}</strong>
      </div>
      <div>
        <small>Aplica en</small>
        <span>{item.maintenance_types.join(' · ') || 'Sin MP informado'}</span>
      </div>
      <div>
        <small>{frequency}</small>
        <span>{frequencyLabel(item.frequency_km)}</span>
      </div>
    </div>
  );
}

function PlanReference({ part, mp }: { part: Part; mp: string }) {
  return (
    <article className="plan-reference">
      <small>Referencia del plan</small>
      <strong>{part.description || 'Descripción no disponible'}</strong>
      <span className="plan-reference-code">{part.code}</span>
      {part.is_active === false && <span className="plan-inactive">Producto inactivo</span>}
      <p className="plan-reference-quantity">{quantityBreakdown(part, mp)}</p>
      <details className="plan-substitutes">
        <summary>Sustitutos del plan</summary>
        <PlanSubstituteEditor part={part} showIdentity={false} />
      </details>
    </article>
  );
}

function PlanReferences({ entry, mp }: { entry: Entry; mp: string }) {
  const { activity, part } = entry;
  const references = part ? [part] : (activity.parts ?? []);
  if (references.length) {
    return references.map((value, index) => (
      <PlanReference
        key={JSON.stringify([value.code, value.source_row, index])}
        part={value}
        mp={mp}
      />
    ));
  }
  if (!activity.codes.length) return null;
  return (
    <div className="plan-reference">
      <small>Referencias sin descripción disponible</small>
      <span>{activity.codes.join(' · ')}</span>
    </div>
  );
}

function PlanEntryDetail({ entry, mp, returnTo }: { entry: Entry; mp: string; returnTo: string }) {
  const item = entry.activity;
  const params = new URLSearchParams({
    entity_component: item.component,
    entity_system: item.system,
    planReturn: returnTo,
  });
  return (
    <div className="plan-entry-detail">
      <PlanEntryContext item={item} />
      {item.conflicting && (
        <p className="notice" role="status">
          El plan tiene datos en conflicto. Revisa sus referencias.
        </p>
      )}
      <PlanReferences entry={entry} mp={mp} />
      <PartsLink
        className="text-button plan-catalog-link"
        href={'/app/catalogo/componentes/detalle?' + params}
      >
        Abrir componente <ArrowUpRight size={15} />
      </PartsLink>
    </div>
  );
}

function entryHeading(activity: Activity, kind: PlanSeries) {
  if (kind === 'parts')
    return {
      caption: activity.component,
      title: activity.component || 'Sin componente',
      sub: activity.system || 'Sin sistema',
    };
  return {
    caption: activity.activity,
    title: activity.activity || 'Sin actividad',
    sub: [activity.component, activity.system].filter(Boolean).join(' · '),
  };
}

type TableProps = {
  kind: PlanSeries;
  mp: string;
  returnTo: string;
  selectedId?: string;
  fetching: boolean;
  onToggle: (id: string, open: boolean) => void;
};

function PlanEntryHeading({
  entry,
  kind,
  open,
  fetching,
  toggle,
}: {
  entry: Entry;
  kind: PlanSeries;
  open: boolean;
  fetching: boolean;
  toggle: () => void;
}) {
  const { caption, title, sub } = entryHeading(entry.activity, kind);
  return (
    <td>
      <button
        className="plan-row-trigger"
        id={'plan-entry-' + encodeURIComponent(entry.id)}
        aria-expanded={open}
        aria-label={`Abrir ${caption}`}
        disabled={fetching}
        onClick={(event) => {
          event.stopPropagation();
          toggle();
        }}
      >
        <strong>{title}</strong>
      </button>
      <small>{sub}</small>
      {entry.activity.conflicting && <span className="plan-inactive">Revisar datos del plan</span>}
    </td>
  );
}

function PlanEntryRow({
  entry,
  kind,
  mp,
  selectedId,
  fetching,
  returnTo,
  onToggle,
}: TableProps & { entry: Entry }) {
  const open = selectedId === entry.id;
  const toggle = () => {
    if (!fetching) onToggle(entry.id, open);
  };
  return (
    <>
      <tr className={open ? 'is-open' : ''} onClick={toggle}>
        <PlanEntryHeading
          entry={entry}
          kind={kind}
          open={open}
          fetching={fetching}
          toggle={toggle}
        />
        <td data-label={series[kind].amountColumn}>
          {kind === 'parts' ? quantity(entry.part, mp) : planRoles[entry.activity.activity_role]}
        </td>
        <td data-label="Referencia">{frequencyLabel(entry.activity.frequency_km)}</td>
        <td>{open ? <ChevronDown size={18} /> : <ChevronRight size={18} />}</td>
      </tr>
      {open && (
        <tr className="plan-expanded-row">
          <td colSpan={4}>
            <PlanEntryDetail entry={entry} mp={mp} returnTo={returnTo} />
          </td>
        </tr>
      )}
    </>
  );
}

function PlanEntryList({
  rows,
  offset,
  onReset,
  ...props
}: TableProps & {
  rows: Entry[];
  offset: number;
  onReset: () => void;
}) {
  const { kind } = props;
  const { empty, titleColumn, amountColumn } = series[kind];
  if (!rows.length) return <Empty title={empty} />;
  const visible = rows.slice(offset, offset + pageSize);
  if (!visible.length)
    return (
      <button className="button secondary" onClick={onReset}>
        Volver a la primera página
      </button>
    );
  return (
    <div className="table-scroll">
      <table className={`plan-content-table plan-${kind}-table`}>
        <thead>
          <tr>
            <th>{titleColumn}</th>
            <th>{amountColumn}</th>
            <th>Referencia</th>
            <th aria-label="Detalle" />
          </tr>
        </thead>
        <tbody>
          {visible.map((entry) => (
            <PlanEntryRow key={entry.id} entry={entry} {...props} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PlanPages({
  offset,
  total,
  onChange,
}: {
  offset: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  return (
    <nav className="plan-pages" aria-label="Páginas del contenido del plan">
      <span>
        {total
          ? `${Math.min(offset + 1, total)}–${Math.min(offset + pageSize, total)} de ${total}`
          : '0 resultados'}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={!offset}
          onClick={() => onChange(Math.max(0, offset - pageSize))}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={offset + pageSize >= total}
          onClick={() => onChange(offset + pageSize)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

export function PlanEntries(
  props: TableProps & {
    rows: Entry[];
    offset: number;
    onPage: (offset: number) => void;
    onReset: () => void;
  },
) {
  const { kind, rows, offset, onPage } = props;
  const { label, title, icon } = series[kind];
  return (
    <section className="plan-content-section" aria-label={label}>
      <div className="plan-section-title">
        {icon}
        <h2>{title}</h2>
        <span>{rows.length}</span>
      </div>
      <PlanEntryList {...props} />
      <PlanPages offset={offset} total={rows.length} onChange={onPage} />
    </section>
  );
}
