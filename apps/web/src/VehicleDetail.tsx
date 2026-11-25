import { kilometers } from './distanceFormat';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, Bell, History, Plus, ShieldCheck, Wrench } from 'lucide-react';
import { useState } from 'react';
import {
  api,
  appApi,
  date,
  mpLabels,
  type Alert,
  type Detail,
  type Maintenance,
  type MPStatus,
} from './api';
import { AlertList } from './views';
import { Badge, Empty, ErrorBox, Modal } from './ui';
import { MaintenanceForm, MaintenanceTransition } from './Operations';
import { NextMaintenancePackage } from './NextMaintenancePackage';
import { useDetailQuery, useLocation } from './navigation';
import { PartsLink } from './FleetPartsNavigation';
import './styles/vehicle-detail-modal.css';

type Tab = 'package' | 'history' | 'alerts';

function MaintenanceHistory({
  items,
  onTransition,
}: {
  items: Detail['maintenance_history'];
  onTransition: (item: Maintenance, target: MPStatus) => void;
}) {
  if (!items.length) return <Empty title="Sin mantenimientos registrados" />;
  return (
    <div className="table-scroll">
      <table className="history-table">
        <thead>
          <tr>
            <th>Fecha / MP</th>
            <th>Orden de trabajo</th>
            <th>Kilometraje</th>
            <th>Origen / estado</th>
            <th>Acciones</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>
                <strong>{item.maintenance_type}</strong>
                <small>{date(item.performed_on)}</small>
                {item.notes && (
                  <details>
                    <summary>Observación</summary>
                    <p className="history-note">{item.notes}</p>
                  </details>
                )}
                {item.execution_items && item.execution_items.length > 0 && (
                  <details>
                    <summary>
                      {item.execution_items.filter((entry) => entry.completed).length} de{' '}
                      {item.execution_items.length} elementos realizados
                    </summary>
                    <div className="execution-history">
                      {item.execution_items.every((entry) => entry.completed) ? (
                        <p>Todos los repuestos y trabajos quedaron registrados como realizados.</p>
                      ) : (
                        item.execution_items
                          .filter((entry) => !entry.completed)
                          .map((entry) => (
                            <p key={entry.id}>
                              <strong>{entry.description || entry.activity || entry.code}</strong>{' '}
                              {entry.observation}
                            </p>
                          ))
                      )}
                    </div>
                  </details>
                )}
              </td>
              <td>{item.work_order || '—'}</td>
              <td className="numeric">{kilometers(item.odometer_km)}</td>
              <td>
                <small>{item.source === 'app' ? 'Allin' : 'Excel · solo lectura'}</small>
                <Badge>{mpLabels[item.status]}</Badge>
              </td>
              <td>
                <div className="row-actions">
                  {item.allowed_statuses.map((target) => (
                    <button
                      key={target}
                      className={`text-button ${target === 'voided' ? 'text-danger' : ''}`}
                      onClick={() => onTransition(item, target)}
                    >
                      {target === 'confirmed' ? 'Confirmar' : 'Anular'}
                    </button>
                  ))}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function VehicleDetail({
  padron,
  calculationId,
  busy,
  showProjectionSelection = false,
  onClose,
  onSaved,
}: {
  padron: string;
  calculationId: string | null;
  busy: boolean;
  showProjectionSelection?: boolean;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const detail = useQuery({
    queryKey: ['detail', padron, calculationId],
    queryFn: ({ signal }) => {
      const params = calculationId ? `?calculation_id=${encodeURIComponent(calculationId)}` : '';
      return api<Detail>(`/padrones/${encodeURIComponent(padron)}${params}`, { signal });
    },
  });
  const location = useLocation();
  const contextual = new URL(location, window.location.origin).pathname.startsWith(
    '/app/mantenimiento/programacion',
  );
  const [localTab, setLocalTab] = useState<Tab>('package');
  const [queryTab, setQueryTab] = useDetailQuery<string>(
    'scheduleDetailTab',
    'package',
    contextual,
  );
  const tab =
    contextual && ['package', 'history', 'alerts'].includes(queryTab) ? queryTab : localTab;
  const setTab = (value: Tab) => (contextual ? setQueryTab(value) : setLocalTab(value));
  const alerts = useQuery({
    queryKey: ['alerts', padron],
    queryFn: ({ signal }) =>
      api<Alert[]>(`/padrones/${encodeURIComponent(padron)}/alertas`, { signal }),
    enabled: tab === 'alerts',
  });
  const projection = useQuery({
    queryKey: ['schedule-projection-selection', padron, calculationId],
    queryFn: ({ signal }) =>
      appApi<{
        items: {
          need_id: string;
          code: string;
          component: string;
          description: string;
          selection_origin: string;
          selection_evidence: {
            date?: string | null;
            work_order?: string;
            padron?: string;
          };
          issues: string[];
        }[];
      }>(
        `/proyeccion/preventiva/vehiculos/${encodeURIComponent(padron)}?` +
          new URLSearchParams({ calculation_id: calculationId!, limit: '100' }),
        { signal },
      ),
    enabled: showProjectionSelection && tab === 'package' && Boolean(calculationId),
    staleTime: Infinity,
  });
  const [register, setRegister] = useState(false);
  const [transition, setTransition] = useState<{ item: Maintenance; target: MPStatus } | null>(
    null,
  );
  const data = detail.data;
  const status = data?.preventive_status;
  const remaining = status?.remaining_km;
  const special = data?.vehicle.overdue_special;
  const distance = special ? special.distance_since_last_mp_km : remaining;
  const tabs: { id: Tab; label: string; icon: typeof Wrench }[] = [
    { id: 'package', label: 'Próximo MP', icon: Wrench },
    { id: 'history', label: 'Historial', icon: History },
    { id: 'alerts', label: 'Alertas', icon: Bell },
  ];
  return (
    <>
      <Modal
        open
        wide
        closeOnOutside
        className="maintenance-vehicle-modal"
        title={`Padrón ${padron}`}
        description={data?.vehicle.family || 'Consultando información del vehículo'}
        onClose={onClose}
      >
        {detail.isPending && <Empty title="Cargando vehículo…" />}
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        {data && (
          <div className="detail-body vehicle-detail-layout">
            <section className="vehicle-mp-overview" aria-label="Estado del mantenimiento">
              <div className="vehicle-mp-status">
                {status ? <Badge>{status.state}</Badge> : <Badge>Sin cálculo</Badge>}
                {data.vehicle.operational_status && (
                  <span className="muted">{data.vehicle.operational_status}</span>
                )}
              </div>
              <div className="vehicle-mp-primary">
                <div>
                  <h2>
                    {special
                      ? 'Recorrido desde el último MP'
                      : remaining != null && remaining < 0
                        ? 'Exceso de recorrido'
                        : 'Recorrido hasta el próximo MP'}
                  </h2>
                  <p className={remaining != null && remaining < 0 ? 'is-overdue' : ''}>
                    {distance == null
                      ? special
                        ? 'Sin kilometraje del último MP'
                        : 'Sin dato'
                      : distance === 0 && !special
                        ? 'Corresponde ahora'
                        : kilometers(Math.abs(distance))}
                    {distance != null && (special || distance !== 0) && <small> km</small>}
                  </p>
                  {status && (
                    <span className="vehicle-mp-type">Próximo {status.next_maintenance_type}</span>
                  )}
                </div>
                <button className="button primary" onClick={() => setRegister(true)}>
                  <Plus size={18} /> Registrar MP
                </button>
              </div>
              <div className="vehicle-mp-metrics">
                <div>
                  <span>Kilometraje acumulado</span>
                  <strong>{status ? `${kilometers(status.current_odometer_km)} km` : '—'}</strong>
                </div>
                <div>
                  <span>{special ? 'Hito del MP' : 'Objetivo del MP'}</span>
                  <strong>
                    {status?.target_odometer_km == null
                      ? '—'
                      : `${kilometers(status.target_odometer_km)} km`}
                  </strong>
                </div>
                <div>
                  <span>Último MP</span>
                  <strong>
                    {status
                      ? `${status.last_maintenance_type} · ${date(status.last_maintenance_date)}`
                      : '—'}
                  </strong>
                </div>
              </div>
              {busy && (
                <div className="notice" role="status">
                  El cálculo está actualizándose. Se mantiene visible la última publicación
                  disponible.
                </div>
              )}
              {status?.issues.length ? (
                <div className="notice">
                  <strong>Datos por revisar</strong>
                  <ul>
                    {status.issues.map((issue) => (
                      <li key={issue.code}>{issue.message}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {status && (
                <details className="provenance vehicle-calculation-details">
                  <summary>
                    <ShieldCheck size={16} />
                    Detalle del cálculo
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
                      <dd>
                        {status.last_maintenance_source === 'app'
                          ? 'Registrado en Allin'
                          : status.last_maintenance_source === 'excel'
                            ? 'Importado de Excel'
                            : '—'}
                      </dd>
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
              )}
            </section>
            <nav className="vehicle-detail-tabs" role="tablist" aria-label="Detalle del padrón">
              {tabs.map(({ id, label, icon: Icon }) => (
                <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>
                  <Icon size={18} />
                  {label}
                  {id === 'history' && <span>{data.maintenance_history.length}</span>}
                </button>
              ))}
            </nav>
            <section className="vehicle-detail-tabpanel" role="tabpanel" key={tab}>
              {tab === 'package' && (
                <>
                  {showProjectionSelection && (
                    <section
                      className="schedule-selected-products"
                      aria-label="Productos previstos por historial"
                    >
                      <h3>Producto previsto según historial compatible</h3>
                      <p className="schedule-selected-products-note">
                        Referencia de cálculo; no confirma instalación ni cambia el paquete
                        operativo.
                      </p>
                      {projection.error && (
                        <ErrorBox
                          error={projection.error}
                          retry={() => void projection.refetch()}
                        />
                      )}
                      {!projection.data && !projection.error && (
                        <p role="status">Consultando selección…</p>
                      )}
                      {projection.data?.items
                        .filter(
                          (item) =>
                            item.selection_origin === 'padron' || item.selection_origin === 'flota',
                        )
                        .map((item) => (
                          <article key={item.need_id}>
                            <div>
                              <strong>{item.component || 'Componente'}</strong>
                              <small>
                                {item.description || 'Descripción no disponible'} · {item.code}
                              </small>
                            </div>
                            <span>
                              {item.selection_origin === 'padron'
                                ? 'Historial del padrón'
                                : 'Historial de la flota'}
                            </span>
                            <small>
                              {item.selection_evidence.date
                                ? date(item.selection_evidence.date)
                                : 'Salida sin fecha'}
                              {' · '}OT {item.selection_evidence.work_order || '—'}
                              {' · '}Padrón {item.selection_evidence.padron || '—'}
                            </small>
                            {item.issues.length > 0 && (
                              <small>Revisar cantidad/unidad: {item.issues.join(' · ')}</small>
                            )}
                          </article>
                        ))}
                      {projection.data &&
                        !projection.data.items.some(
                          (item) =>
                            item.selection_origin === 'padron' || item.selection_origin === 'flota',
                        ) && (
                          <p>Sin un producto nuevo compatible seleccionado en esta publicación.</p>
                        )}
                    </section>
                  )}
                  <NextMaintenancePackage data={data.next_maintenance_package} padron={padron} />
                </>
              )}
              {tab === 'history' && (
                <>
                  <div className="section-heading">
                    <h3>
                      <History size={18} />
                      Historial de mantenimientos
                    </h3>
                    <span>{data.maintenance_history.length} registros</span>
                  </div>
                  <p className="muted">
                    Los registros de Allin pueden ser posteriores al cálculo mostrado.
                  </p>
                  <MaintenanceHistory
                    items={data.maintenance_history}
                    onTransition={(item, target) => setTransition({ item, target })}
                  />
                </>
              )}
              {tab === 'alerts' && (
                <>
                  <div className="section-heading">
                    <h3>
                      <Bell size={18} />
                      Alertas de este padrón
                    </h3>
                  </div>
                  {alerts.error ? (
                    <ErrorBox error={alerts.error} retry={() => void alerts.refetch()} />
                  ) : alerts.isPending ? (
                    <Empty title="Cargando alertas…" />
                  ) : (
                    <AlertList alerts={alerts.data} onSaved={onSaved} compact />
                  )}
                </>
              )}
            </section>
            <PartsLink
              className="text-button"
              href={`/app/flota/vehiculos/${encodeURIComponent(padron)}?${new URLSearchParams({ ...(calculationId ? { vehicleCalculation: calculationId } : {}), scheduleReturn: location })}`}
            >
              Abrir ficha del bus <ArrowUpRight size={16} />
            </PartsLink>
          </div>
        )}
      </Modal>
      {register && (
        <MaintenanceForm padron={padron} onClose={() => setRegister(false)} onSaved={onSaved} />
      )}
      {transition && (
        <MaintenanceTransition
          {...transition}
          onClose={() => setTransition(null)}
          onSaved={onSaved}
        />
      )}
    </>
  );
}
