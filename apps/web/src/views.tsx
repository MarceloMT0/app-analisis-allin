import { useState } from 'react';
import { useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { MessageSquare, ArrowUpRight, FileSpreadsheet } from 'lucide-react';
import { AlertActionForm } from './Operations';
import { type Alert, type Batch, type AlertStatus, alertLabels, date, number } from './api';
import { Badge, Empty } from './ui';

export function AlertList({
  alerts,
  onSaved,
  onVehicle,
  compact = false,
}: {
  alerts: Alert[];
  onSaved: (message: string) => void;
  onVehicle?: (padron: string) => void;
  compact?: boolean;
}) {
  const [filter, setFilter] = useViewState<string[]>('attention_status', []);
  const [pageIndex, setPageIndex] = useViewState<number>('alert_page', 0);
  const [selected, setSelected] = useState<Alert | null>(null);
  const filtered = alerts.filter(
    (alert) => !filter.length || filter.includes(alert.current_status),
  );
  const pageSize = 25;
  const lastPage = Math.max(0, Math.ceil(filtered.length / pageSize) - 1);
  const currentPage = Math.max(0, Math.min(pageIndex, lastPage));
  const visible = compact
    ? filtered
    : filtered.slice(currentPage * pageSize, (currentPage + 1) * pageSize);
  return (
    <>
      {!compact && (
        <div className="list-toolbar">
          <div>
            <strong>{filtered.length} alertas</strong>
            <span className="muted"> de la última versión del cálculo</span>
          </div>
          <MultiSelectFilter
            label="Atención"
            ariaLabel="Filtrar alertas por atención"
            emptyLabel="Todos los estados"
            options={Object.entries(alertLabels).map(([value, label]) => ({ value, label }))}
            selected={filter}
            onChange={(values) => {
              setFilter(values);
              setPageIndex(0);
            }}
          />
        </div>
      )}
      {filtered.length === 0 ? (
        <Empty title="Sin alertas en esta selección">
          No hay alertas calculadas que coincidan con el estado seleccionado.
        </Empty>
      ) : (
        <div className="alert-list">
          {visible.map((alert) => (
            <article className="alert-card" key={alert.id}>
              <div className={`severity severity-${alert.severity}`} aria-hidden="true" />
              <div className="alert-content">
                <div className="alert-heading">
                  <strong>{alert.title}</strong>
                  <Badge>{alertLabels[alert.current_status as AlertStatus]}</Badge>
                </div>
                <p>{alert.detail}</p>
                <div className="alert-meta">
                  {onVehicle ? (
                    <button className="text-button" onClick={() => onVehicle(alert.padron)}>
                      Padrón {alert.padron}
                      <ArrowUpRight size={14} />
                    </button>
                  ) : (
                    <span>Padrón {alert.padron}</span>
                  )}
                  <span>
                    {alert.last_action_at
                      ? `Última atención: ${date(alert.last_action_at, true)}`
                      : 'Sin atención registrada'}
                  </span>
                </div>
              </div>
              <button
                className="button secondary"
                onClick={() => setSelected(alert)}
                aria-label={`Gestionar alerta ${alert.title} del padrón ${alert.padron}`}
              >
                <MessageSquare size={16} />
                Gestionar
              </button>
            </article>
          ))}
        </div>
      )}
      {!compact && filtered.length > pageSize && (
        <nav className="list-toolbar" aria-label="Páginas de alertas">
          <button
            className="button secondary"
            disabled={currentPage === 0}
            onClick={() => setPageIndex(currentPage - 1)}
          >
            Anterior
          </button>
          <span>
            {currentPage * pageSize + 1}–{Math.min((currentPage + 1) * pageSize, filtered.length)}{' '}
            de {filtered.length}
          </span>
          <button
            className="button secondary"
            disabled={currentPage === lastPage}
            onClick={() => setPageIndex(currentPage + 1)}
          >
            Siguiente
          </button>
        </nav>
      )}
      {selected && (
        <AlertActionForm alert={selected} onClose={() => setSelected(null)} onSaved={onSaved} />
      )}
    </>
  );
}

export function BatchList({ batches }: { batches: Batch[] }) {
  return (
    <>
      <div className="notice">
        <FileSpreadsheet size={20} />
        <div>
          Allin trabaja con copias importadas. Estos lotes son de solo lectura; registrar un MP no
          modifica Excel.
        </div>
      </div>
      {batches.length === 0 ? (
        <Empty title="Sin importaciones" />
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Lote</th>
                <th>Estado</th>
                <th>Filas importadas</th>
                <th>Fecha de las fuentes</th>
                <th>Publicación</th>
              </tr>
            </thead>
            <tbody>
              {batches.map((batch) => (
                <tr key={batch.id}>
                  <td className="mono">{batch.batch_key}</td>
                  <td>
                    {batch.status === 'published'
                      ? 'Publicado'
                      : batch.status === 'failed'
                        ? 'Fallido'
                        : batch.status}
                  </td>
                  <td className="numeric">{number(batch.row_count)}</td>
                  <td>{date(batch.source_created_at, true)}</td>
                  <td>{date(batch.published_at, true)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
