import { useId, useRef, useState, type KeyboardEvent } from 'react';
import { ArrowLeft, ChevronRight, ClipboardList } from 'lucide-react';
import { date, number, type MaintenancePackage, type PlannedItem } from './api';
import { Modal } from './ui';

const km = (value: number | null | undefined) => (value == null ? '—' : number(value) + ' km');
// Short labels are presentation only. Full descriptions remain in the detail.
const name = (item: PlannedItem) =>
  item.description.split('|').slice(0, 2).join(' · ').trim() || item.component || 'Sin descripción';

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
  const p = item.progress;
  const evidence = p?.evidence;
  return (
    <Modal
      open
      wide
      layer={1}
      title={name(item)}
      description={[item.code || 'Sin código', 'Padrón ' + padron, data.family].join(' · ')}
      onClose={onClose}
    >
      <div className="part-detail">
        <button className="text-button" onClick={onClose}>
          <ArrowLeft size={16} />
          Volver a repuestos
        </button>
        <p className="part-description">{item.description}</p>
        <div className="detail-metrics">
          <div>
            <span>Frecuencia del plan</span>
            <strong>{p?.frequency_km == null ? 'Sin frecuencia' : km(p.frequency_km)}</strong>
          </div>
          <div>
            <span>Desde el último cambio</span>
            <strong>
              {p?.distance_km == null ? p?.distance_label || 'No disponible' : km(p.distance_km)}
            </strong>
          </div>
          <div>
            <span>Recorrido / plan</span>
            <strong className={p?.over_plan ? 'text-danger' : ''}>
              {p?.percent == null ? 'No calculable' : number(p.percent) + ' %'}
            </strong>
          </div>
        </div>
        {p?.percent != null && (
          <div className={'part-progress ' + (p.over_plan ? 'over' : '')}>
            <div className="part-bar" aria-hidden="true">
              <span style={{ width: p.bar_percent + '%' }} />
            </div>
            <p>
              {p.remaining_km! < 0
                ? 'Supera el intervalo del plan por ' + km(Math.abs(p.remaining_km!)) + '.'
                : p.remaining_km === 0
                  ? 'Se alcanzó el intervalo del plan.'
                  : 'Faltan ' + km(p.remaining_km) + ' para completar el intervalo del plan.'}
            </p>
          </div>
        )}
        {!p && (
          <p className="notice">El recorrido estará disponible al publicar un nuevo cálculo.</p>
        )}
        {p?.reason && <p className="notice">{p.reason}</p>}
        {item.warnings.map((warning, i) => (
          <p className="notice" key={i}>
            {warning}
          </p>
        ))}
        <h3>Último cambio registrado</h3>
        <dl className="facts">
          <div>
            <dt>Fecha del cambio</dt>
            <dd>{evidence ? date(evidence.date) : 'Sin registro'}</dd>
          </div>
          <div>
            <dt>Orden de trabajo</dt>
            <dd>{evidence?.work_order || 'Sin registro'}</dd>
          </div>
          <div>
            <dt>Km del vehículo al cambio</dt>
            <dd>{evidence ? km(evidence.odometer_km) : 'Sin registro'}</dd>
          </div>
          <div>
            <dt>Km del vehículo al corte</dt>
            <dd>{km(data.cutoff_odometer_km)}</dd>
          </div>
          <div>
            <dt>Cantidad registrada</dt>
            <dd>
              {evidence ? number(evidence.quantity) + ' ' + (evidence.unit || '—') : 'Sin registro'}
            </dd>
          </div>
          <div>
            <dt>Fecha de corte</dt>
            <dd>{date(data.cutoff_date)}</dd>
          </div>
        </dl>
        {data.last_reading_date && data.last_reading_date !== data.cutoff_date && (
          <p className="part-footnote">
            Última lectura disponible: {date(data.last_reading_date)}.
          </p>
        )}
        <p className="part-footnote">
          Avance respecto del plan, no desgaste físico medido ni vida útil garantizada.
        </p>
      </div>
    </Modal>
  );
}

function PackageView({ data, padron }: { data: MaintenancePackage; padron: string }) {
  const [tab, setTab] = useState<'parts' | 'tasks'>('parts');
  const [selected, setSelected] = useState<PlannedItem | null>(null);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const id = useId();
  const inspections =
    data.inspection_groups ??
    data.tasks.map((item) => ({
      title: item.activity || 'Actividad no indicada',
      references: [item],
    }));
  function tabKey(event: KeyboardEvent<HTMLButtonElement>) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? 1 : tab === 'parts' ? 1 : 0;
    setTab(next === 0 ? 'parts' : 'tasks');
    tabs.current[next]?.focus();
  }
  const parts = [...data.changes, ...data.pending];
  return (
    <>
      <div className="part-tabs" role="tablist" aria-label="Secciones del próximo MP">
        {(['parts', 'tasks'] as const).map((key, i) => (
          <button
            key={key}
            id={id + key + '-tab'}
            role="tab"
            ref={(node) => {
              tabs.current[i] = node;
            }}
            aria-selected={tab === key}
            aria-controls={id + key + '-panel'}
            tabIndex={tab === key ? 0 : -1}
            onKeyDown={tabKey}
            onClick={() => setTab(key)}
          >
            {key === 'parts' ? 'Repuestos' : 'Inspecciones y otros trabajos'}{' '}
            <span>{key === 'parts' ? parts.length : inspections.length}</span>
          </button>
        ))}
      </div>
      <div
        id={id + 'parts-panel'}
        role="tabpanel"
        aria-labelledby={id + 'parts-tab'}
        hidden={tab !== 'parts'}
        tabIndex={0}
      >
        {parts.length ? (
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
                    <th>Repuesto</th>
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
                    <tr key={item.source_row + '-' + index} onClick={() => setSelected(item)}>
                      <td>
                        <button
                          className="part-name"
                          onClick={(event) => {
                            event.stopPropagation();
                            setSelected(item);
                          }}
                        >
                          {name(item)}
                        </button>
                        <small>{item.code || 'Sin código'}</small>
                        {item.warnings.length > 0 && (
                          <small className="package-warning">
                            {item.kind === 'pending' ? 'Código pendiente' : 'Revisar datos'}
                          </small>
                        )}
                      </td>
                      <td>
                        {item.quantity == null
                          ? 'No indicada'
                          : number(item.quantity) + ' ' + (item.unit || '—')}
                      </td>
                      <td>
                        {item.progress?.frequency_km == null
                          ? 'Sin frecuencia'
                          : km(item.progress.frequency_km)}
                      </td>
                      <td>
                        {item.progress?.distance_km == null
                          ? item.progress?.distance_label || 'No disponible'
                          : km(item.progress.distance_km)}
                      </td>
                      <td>
                        {item.progress?.percent == null ? (
                          <span className="muted">No calculable</span>
                        ) : (
                          <div
                            className={'part-progress ' + (item.progress.over_plan ? 'over' : '')}
                          >
                            <span>{number(item.progress.percent)} %</span>
                            <div className="part-bar" aria-hidden="true">
                              <span style={{ width: item.progress.bar_percent + '%' }} />
                            </div>
                            {item.progress.over_plan && <small>Supera el intervalo</small>}
                          </div>
                        )}
                      </td>
                      <td>
                        <ChevronRight size={17} aria-hidden="true" />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="part-intro">No hay repuestos de cambio en este paquete.</p>
        )}
      </div>
      <div
        id={id + 'tasks-panel'}
        role="tabpanel"
        aria-labelledby={id + 'tasks-tab'}
        hidden={tab !== 'tasks'}
        tabIndex={0}
      >
        <p className="part-intro">
          Trabajos previstos. Esta lista no acredita que se hayan realizado.
        </p>
        <div className="part-inspections">
          {inspections.map((task, index) => (
            <details key={index}>
              <summary>
                {task.title}
                <ChevronRight size={18} />
              </summary>
              <div>
                <h4>Piezas relacionadas</h4>
                {task.references.map((item, i) => (
                  <p key={item.source_row + '-' + i}>
                    {name(item)} <span className="muted">· {item.code || 'Sin código'}</span>
                  </p>
                ))}
              </div>
            </details>
          ))}
        </div>
        {!inspections.length && (
          <p className="part-intro">No hay otros trabajos en este paquete.</p>
        )}
      </div>
      {selected && (
        <PartDetail item={selected} data={data} padron={padron} onClose={() => setSelected(null)} />
      )}
    </>
  );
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
          <ClipboardList size={18} />
          Detalle del próximo MP
        </h3>
        {data && <span>{data.maintenance_type}</span>}
      </div>
      {!data ? (
        <p className="notice">
          El detalle del plan aún no está calculado. Se incorporará al publicar el siguiente
          recálculo.
        </p>
      ) : data.changes.length || data.tasks.length || data.pending.length ? (
        <PackageView key={padron + '-' + data.calculation_id} data={data} padron={padron} />
      ) : (
        <p className="notice">{data.message}</p>
      )}
    </section>
  );
}
