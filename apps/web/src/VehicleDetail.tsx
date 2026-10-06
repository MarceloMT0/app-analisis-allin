import { useQuery } from '@tanstack/react-query';
import { Plus, History, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import {
  api,
  date,
  number,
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

export function VehicleDetail({
  padron,
  calculationId,
  busy,
  onClose,
  onSaved,
}: {
  padron: string;
  calculationId: string | null;
  busy: boolean;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const detail = useQuery({
    queryKey: ['detail', padron, calculationId],
    queryFn: ({ signal }) => api<Detail>(`/padrones/${encodeURIComponent(padron)}`, { signal }),
  });
  const alerts = useQuery({
    queryKey: ['alerts', padron, calculationId],
    queryFn: ({ signal }) =>
      api<Alert[]>(`/padrones/${encodeURIComponent(padron)}/alertas`, { signal }),
  });
  const [register, setRegister] = useState(false);
  const [transition, setTransition] = useState<{ item: Maintenance; target: MPStatus } | null>(
    null,
  );
  const data = detail.data;
  const status = data?.preventive_status;
  return (
    <>
      <Modal
        open
        wide
        title={`Padrón ${padron}`}
        description={
          data
            ? `${data.vehicle.plate || 'Sin placa'} · ${data.vehicle.family || 'Sin familia'}`
            : 'Consultando información del vehículo'
        }
        onClose={onClose}
      >
        {detail.isPending && <Empty title="Cargando vehículo…" />}
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        {data && (
          <div className="detail-body">
            <div className="detail-status">
              <div>
                <Badge>{status?.state}</Badge>
                <span className="muted">{data.vehicle.operational_status}</span>
              </div>
              <button className="button primary" onClick={() => setRegister(true)}>
                <Plus size={17} />
                Registrar MP
              </button>
            </div>
            {busy && (
              <div className="notice" role="status">
                Hay un recálculo pendiente. Por ahora se muestra la última versión publicada.
              </div>
            )}
            {status ? (
              <>
                <div className="detail-metrics">
                  <div>
                    <span>Próximo mantenimiento</span>
                    <strong>{status.next_maintenance_type}</strong>
                  </div>
                  <div>
                    <span>Kilómetros restantes</span>
                    <strong>
                      {number(status.remaining_km)} <small>km</small>
                    </strong>
                  </div>
                  <div>
                    <span>Kilometraje objetivo</span>
                    <strong>
                      {number(status.target_odometer_km)} <small>km</small>
                    </strong>
                  </div>
                </div>
                <dl className="facts">
                  <div>
                    <dt>Kilometraje acumulado</dt>
                    <dd>{number(status.current_odometer_km)} km</dd>
                  </div>
                  <div>
                    <dt>Última lectura disponible</dt>
                    <dd>{date(status.last_odometer_date)}</dd>
                  </div>
                  <div>
                    <dt>Último MP del cálculo</dt>
                    <dd>
                      {status.last_maintenance_type} · {date(status.last_maintenance_date)}
                    </dd>
                  </div>
                  <div>
                    <dt>Intervalo del plan</dt>
                    <dd>{number(status.interval_km)} km</dd>
                  </div>
                </dl>
                {status.issues.length > 0 && (
                  <div className="notice">
                    <div>
                      <strong>Datos que requieren revisión</strong>
                      <ul>
                        {status.issues.map((issue) => (
                          <li key={issue.code}>{issue.message}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}
                <details className="provenance">
                  <summary>
                    <ShieldCheck size={16} />
                    Origen y cálculo
                  </summary>
                  <dl className="facts">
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
                      <dd>{number(status.last_maintenance_odometer_km)} km</dd>
                    </div>
                    <div>
                      <dt>Fecha / fuente del anclaje</dt>
                      <dd>
                        {date(status.odometer_anchor_date)} · {status.odometer_anchor_source || '—'}
                      </dd>
                    </div>
                  </dl>
                </details>
              </>
            ) : (
              <Empty title="Todavía no hay un cálculo publicado">
                El historial está disponible; falta ejecutar el cálculo de este lote.
              </Empty>
            )}
            <NextMaintenancePackage data={data.next_maintenance_package} padron={padron} />
            <section>
              <div className="section-heading">
                <h3>
                  <History size={18} />
                  Historial de mantenimientos
                </h3>
                <span>{data.maintenance_history.length} registros</span>
              </div>
              {data.maintenance_history.length === 0 ? (
                <Empty title="Sin mantenimientos registrados" />
              ) : (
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
                      {data.maintenance_history.map((item) => (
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
                                  {item.execution_items.filter((entry) => entry.completed).length}{' '}
                                  de {item.execution_items.length} elementos realizados
                                </summary>
                                <div className="execution-history">
                                  {item.execution_items.every((entry) => entry.completed) ? (
                                    <p>
                                      Todos los repuestos y trabajos quedaron registrados como
                                      realizados.
                                    </p>
                                  ) : (
                                    item.execution_items
                                      .filter((entry) => !entry.completed)
                                      .map((entry) => (
                                        <p key={entry.id}>
                                          <strong>
                                            {entry.description || entry.activity || entry.code}
                                          </strong>
                                          {entry.observation}
                                        </p>
                                      ))
                                  )}
                                </div>
                              </details>
                            )}
                          </td>
                          <td>{item.work_order || '—'}</td>
                          <td className="numeric">{number(item.odometer_km)}</td>
                          <td>
                            <small>
                              {item.source === 'app' ? 'Allin' : 'Excel · solo lectura'}
                            </small>
                            <Badge>{mpLabels[item.status]}</Badge>
                          </td>
                          <td>
                            <div className="row-actions">
                              {item.allowed_statuses.map((target) => (
                                <button
                                  key={target}
                                  className={`text-button ${target === 'voided' ? 'text-danger' : ''}`}
                                  onClick={() => setTransition({ item, target })}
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
              )}
            </section>
            <section>
              <div className="section-heading">
                <h3>Alertas de este padrón</h3>
              </div>
              {alerts.error ? (
                <ErrorBox error={alerts.error} retry={() => void alerts.refetch()} />
              ) : alerts.isPending ? (
                <Empty title="Cargando alertas…" />
              ) : (
                <AlertList alerts={alerts.data} onSaved={onSaved} compact />
              )}
            </section>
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
