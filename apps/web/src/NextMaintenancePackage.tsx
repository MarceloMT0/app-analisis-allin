import { useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { ArrowLeft, ChevronRight, ClipboardList } from 'lucide-react';
import { date, number, type MaintenancePackage, type PlannedItem } from './api';
import { CompatibleParts } from './CompatibleParts';
import { kilometers } from './distanceFormat';
import { useDetailQuery, useLocation } from './navigation';
import { PartEvidenceView } from './PartEvidenceView';
import { RecentOutputs } from './RecentComponentOutputs';

const km = (value: number | null | undefined) => (value == null ? '—' : kilometers(value) + ' km');
// Short labels are presentation only. Full descriptions remain in the detail.
const name = (item: PlannedItem) =>
  item.description.split('|').slice(0, 2).join(' · ').trim() || item.component || 'Sin descripción';

function quantity(
  value: number | null | undefined,
  unit: string | null | undefined,
  missing: string,
) {
  return value == null ? missing : number(value) + ' ' + (unit || '—');
}

function PartPlanProduct({ item }: { item: PlannedItem }) {
  if (item.code && item.progress?.evidence?.codes.includes(item.code)) return null;
  return (
    <div className="part-record-products">
      <strong>{item.description || item.component || 'Sin descripción'}</strong>
      {item.code && <small>Código ERP · {item.code}</small>}
    </div>
  );
}

function PartPlanReference({ item, data }: { item: PlannedItem; data: MaintenancePackage }) {
  const evidence = item.progress?.evidence;
  return (
    <details className="part-evidence-outputs">
      <summary>Detalle de la referencia del plan</summary>
      <PartPlanProduct item={item} />
      {item.warnings.map((warning, index) => (
        <p className="notice" key={index}>
          {warning}
        </p>
      ))}
      <dl className="facts">
        <div>
          <dt>Kilometraje del bus al corte</dt>
          <dd>{km(data.cutoff_odometer_km)}</dd>
        </div>
        <div>
          <dt>Fecha de corte</dt>
          <dd>{date(data.cutoff_date)}</dd>
        </div>
        <div>
          <dt>Última lectura disponible</dt>
          <dd>{date(data.last_reading_date)}</dd>
        </div>
        <div>
          <dt>Cantidad registrada</dt>
          <dd>{quantity(evidence?.quantity, evidence?.unit, 'Sin dato')}</dd>
        </div>
      </dl>
      <p className="muted">
        Avance respecto del plan, no desgaste físico medido ni vida útil garantizada.
      </p>
    </details>
  );
}

function PartDetail({
  item,
  data,
  padron,
  onClose,
}: {
  item: PlannedItem;
  data: MaintenancePackage;
  padron: string;
  onClose: () => void;
}) {
  const { progress, code, component, system } = item;
  const scope = { padron, component, system, calculationId: data.calculation_id };
  return (
    <PartEvidenceView
      title={component || name(item)}
      description={['Padrón ' + padron, system || data.family].filter(Boolean).join(' · ')}
      progress={progress}
      frequencyLabel="Frecuencia del plan"
      codeDescriptions={{
        ...(code ? { [code]: item.description } : {}),
        ...data.code_descriptions,
      }}
      onClose={onClose}
      actions={
        <button className="text-button" onClick={onClose}>
          <ArrowLeft size={16} /> Volver a repuestos
        </button>
      }
    >
      <CompatibleParts {...scope} />
      {!progress && (
        <p className="notice">El recorrido estará disponible al publicar un nuevo cálculo.</p>
      )}
      <RecentOutputs {...scope} />
      <PartPlanReference item={item} data={data} />
    </PartEvidenceView>
  );
}

const tabs = [
  { key: 'parts', label: 'Repuestos' },
  { key: 'tasks', label: 'Inspecciones y otros trabajos' },
] as const;
type Tab = (typeof tabs)[number]['key'];

function chooseTab(key: string, tab: Tab) {
  if (key === 'Home') return 0;
  if (key === 'End') return 1;
  if (key === 'ArrowLeft' || key === 'ArrowRight') return tab === 'parts' ? 1 : 0;
  return null;
}

function PackageTabs({
  id,
  tab,
  setTab,
  count,
}: {
  id: string;
  tab: Tab;
  setTab: (value: Tab) => void;
  count: Record<Tab, number>;
}) {
  const nodes = useRef<(HTMLButtonElement | null)[]>([]);
  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const next = chooseTab(event.key, tab);
    if (next === null) return;
    event.preventDefault();
    setTab(tabs[next].key);
    nodes.current[next]?.focus();
  }

  return (
    <div className="part-tabs" role="tablist" aria-label="Secciones del próximo MP">
      {tabs.map(({ key, label }, index) => (
        <button
          key={key}
          id={id + key + '-tab'}
          role="tab"
          ref={(node) => {
            nodes.current[index] = node;
          }}
          aria-selected={tab === key}
          aria-controls={id + key + '-panel'}
          tabIndex={tab === key ? 0 : -1}
          onKeyDown={onKeyDown}
          onClick={() => setTab(key)}
        >
          {label} <span>{count[key]}</span>
        </button>
      ))}
    </div>
  );
}

function PackagePanel({
  id,
  name: key,
  tab,
  children,
}: {
  id: string;
  name: Tab;
  tab: Tab;
  children: ReactNode;
}) {
  return (
    <div
      id={id + key + '-panel'}
      role="tabpanel"
      aria-labelledby={id + key + '-tab'}
      hidden={tab !== key}
      tabIndex={0}
    >
      {children}
    </div>
  );
}

function PartNameCell({ item, open }: { item: PlannedItem; open: () => void }) {
  return (
    <td>
      <button
        className="part-name"
        onClick={(event) => {
          event.stopPropagation();
          open();
        }}
      >
        {item.component.trim() || 'Sin componente asignado'}
      </button>
      <small>{item.code || 'Sin código'}</small>
      {item.warnings.length > 0 && (
        <small className="package-warning">
          {item.kind === 'pending' ? 'Código pendiente' : 'Revisar datos'}
        </small>
      )}
    </td>
  );
}

function partDistance(progress: PlannedItem['progress']) {
  if (progress?.distance_km != null) return km(progress.distance_km);
  return progress?.distance_label || 'No disponible';
}

function PartProgress({ progress }: { progress: PlannedItem['progress'] }) {
  if (progress?.percent == null) return <span className="muted">No calculable</span>;
  return (
    <div className={'part-progress ' + (progress.over_plan ? 'over' : '')}>
      <span>{number(progress.percent)} %</span>
      <div className="part-bar" aria-hidden="true">
        <span style={{ width: progress.bar_percent + '%' }} />
      </div>
      {progress.over_plan && <small>Supera el intervalo</small>}
    </div>
  );
}

function PartRow({ item, open }: { item: PlannedItem; open: () => void }) {
  const { progress } = item;
  return (
    <tr onClick={open}>
      <PartNameCell item={item} open={open} />
      <td>{quantity(item.quantity, item.unit, 'No indicada')}</td>
      <td>{progress?.frequency_km == null ? 'Sin frecuencia' : km(progress.frequency_km)}</td>
      <td>{partDistance(progress)}</td>
      <td>
        <PartProgress progress={progress} />
      </td>
      <td>
        <ChevronRight size={17} aria-hidden="true" />
      </td>
    </tr>
  );
}

function PackageParts({
  parts,
  select,
}: {
  parts: PlannedItem[];
  select: (part: PlannedItem) => void;
}) {
  if (!parts.length)
    return <p className="part-intro">No hay repuestos de cambio en este paquete.</p>;
  return (
    <>
      <p className="part-intro">Abre una pieza para consultar su último cambio.</p>
      <div
        className="table-scroll part-table-scroll"
        role="region"
        aria-label="Repuestos del próximo MP"
        tabIndex={0}
      >
        <table className="part-table">
          <caption className="sr-only">
            Repuestos del plan y recorrido desde el último cambio registrado
          </caption>
          <thead>
            <tr>
              <th>Componente controlado</th>
              <th>Cant.</th>
              <th>Frecuencia del plan</th>
              <th>Km desde el último cambio</th>
              <th>Recorrido / plan</th>
              <th>
                <span className="sr-only">Detalle</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {parts.map((item, index) => (
              <PartRow key={item.source_row + '-' + index} item={item} open={() => select(item)} />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

type InspectionGroups = NonNullable<MaintenancePackage['inspection_groups']>;
function inspectionGroups(
  groups: MaintenancePackage['inspection_groups'],
  tasks: PlannedItem[],
): InspectionGroups {
  return (
    groups ??
    tasks.map((item) => ({
      title: item.activity || 'Actividad no indicada',
      references: [item],
    }))
  );
}

function PackageInspections({ groups }: { groups: InspectionGroups }) {
  return (
    <>
      <p className="part-intro">
        Trabajos previstos. Esta lista no acredita que se hayan realizado.
      </p>
      <div className="part-inspections">
        {groups.map((task, index) => (
          <details key={index}>
            <summary>
              {task.title}
              <ChevronRight size={18} />
            </summary>
            <div>
              <h4>Piezas relacionadas</h4>
              {task.references.map((item, order) => (
                <p key={item.source_row + '-' + order}>
                  {name(item)} <span className="muted">· {item.code || 'Sin código'}</span>
                </p>
              ))}
            </div>
          </details>
        ))}
      </div>
      {!groups.length && <p className="part-intro">No hay otros trabajos en este paquete.</p>}
    </>
  );
}

function packageRow(changes: PlannedItem[], pending: PlannedItem[], row: string | null) {
  if (row === null) return null;
  const matches = (item: PlannedItem) => String(item.source_row) === row;
  return changes.find(matches) ?? pending.find(matches) ?? null;
}

function usePackageSelection(data: MaintenancePackage) {
  const contextual = new URL(useLocation(), window.location.origin).pathname.startsWith(
    '/app/mantenimiento/programacion',
  );
  const [localTab, setLocalTab] = useState<Tab>('parts');
  const [queryTab, setQueryTab] = useDetailQuery<string>('schedulePackageTab', 'parts', contextual);
  const [localSelected, setLocalSelected] = useState<PlannedItem | null>(null);
  const [selectedRow, setSelectedRow] = useDetailQuery<string | null>(
    'schedulePart',
    null,
    contextual,
  );
  const tab = contextual ? (queryTab === 'tasks' ? 'tasks' : 'parts') : localTab;
  const setTab = contextual ? setQueryTab : setLocalTab;
  const selected = contextual ? packageRow(data.changes, data.pending, selectedRow) : localSelected;
  const setSelected = (item: PlannedItem | null) => {
    if (contextual) setSelectedRow(item ? String(item.source_row) : null);
    else setLocalSelected(item);
  };
  return { tab, setTab, selected, setSelected };
}

// Order published progress without assigning new states or changing plan data.
function orderedParts(changes: PlannedItem[], pending: PlannedItem[]) {
  return [...changes, ...pending].sort((a, b) => {
    const left = a.progress?.percent;
    const right = b.progress?.percent;
    if (left == null) return right == null ? 0 : 1;
    if (right == null) return -1;
    return right - left;
  });
}

function PackageView({ data, padron }: { data: MaintenancePackage; padron: string }) {
  const { tab, setTab, selected, setSelected } = usePackageSelection(data);
  const id = useId();
  const { changes, pending, tasks, inspection_groups } = data;
  const parts = useMemo(() => orderedParts(changes, pending), [changes, pending]);
  const inspections = useMemo(
    () => inspectionGroups(inspection_groups, tasks),
    [inspection_groups, tasks],
  );
  return (
    <>
      <PackageTabs
        id={id}
        tab={tab}
        setTab={setTab}
        count={{ parts: parts.length, tasks: inspections.length }}
      />
      <PackagePanel id={id} name="parts" tab={tab}>
        <PackageParts parts={parts} select={setSelected} />
      </PackagePanel>
      <PackagePanel id={id} name="tasks" tab={tab}>
        <PackageInspections groups={inspections} />
      </PackagePanel>
      {selected && (
        <PartDetail item={selected} data={data} padron={padron} onClose={() => setSelected(null)} />
      )}
    </>
  );
}

function PackageContents({
  data,
  padron,
}: {
  data: MaintenancePackage | null | undefined;
  padron: string;
}) {
  if (!data)
    return (
      <p className="notice">
        El detalle del plan aún no está calculado. Se incorporará al publicar el siguiente
        recálculo.
      </p>
    );
  if (!data.changes.length && !data.tasks.length && !data.pending.length)
    return <p className="notice">{data.message}</p>;
  return <PackageView key={padron + '-' + data.calculation_id} data={data} padron={padron} />;
}

export function NextMaintenancePackage({
  data,
  padron = '',
}: {
  data: MaintenancePackage | null | undefined;
  padron?: string;
}) {
  return (
    <section className="maintenance-package">
      <div className="section-heading">
        <h3>
          <ClipboardList size={18} /> Detalle del próximo MP
        </h3>
        {data && <span>{data.maintenance_type}</span>}
      </div>
      <PackageContents data={data} padron={padron} />
    </section>
  );
}
