import { kilometers } from './distanceFormat';
import { useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, ChevronLeft, ChevronRight, Gauge } from 'lucide-react';
import {
  appApi,
  date,
  number,
  type FichaCodeUsage,
  type FichaInsufficientOutputs,
  type VehicleSheetComponent,
} from './api';
import { fichaStateLabel as stateLabel } from './fichaLabels';
import { Badge, ErrorBox, Modal } from './ui';
import { InterventionForm } from './Interventions';
import { PartEvidenceView, RecordedProducts } from './PartEvidenceView';
import { RecentOutputs, type RecentOutputsContext } from './RecentComponentOutputs';

const quantityFormatter = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });

function PartEvidence({
  padron,
  item,
  calculationId,
  codeDescriptions,
  actions,
  onClose,
}: {
  padron: string;
  item: VehicleSheetComponent;
  calculationId: string | null;
  codeDescriptions: Record<string, string>;
  actions?: ReactNode;
  onClose: () => void;
}) {
  return (
    <PartEvidenceView
      title={item.component}
      description={`Padrón ${padron} · ${item.system || 'Sin sistema'}`}
      progress={item.progress}
      statusLabel={stateLabel(item.state)}
      codeDescriptions={codeDescriptions}
      actions={actions}
      onClose={onClose}
    >
      <RecentOutputs
        padron={padron}
        component={item.component}
        system={item.system}
        calculationId={calculationId}
      />
      <InsufficientOutputs
        compact
        key={`${calculationId}|${padron}|${item.component}|${item.system}`}
        padron={padron}
        component={item.component}
        system={item.system}
        calculationId={calculationId}
      />
    </PartEvidenceView>
  );
}

export function codeUsageLabel(status: FichaCodeUsage['status']) {
  return {
    en_uso: 'En uso',
    reemplazado: 'Reemplazado',
    sin_registro: 'Sin cambio registrado',
    revisar: 'Revisar',
  }[status];
}

export function CodeUsageDetail({
  padron,
  usage,
  description,
  onClose,
  actions,
  productFirst = false,
  codeDescriptions = {},
  recentContext,
}: {
  padron: string;
  usage: FichaCodeUsage;
  description?: string;
  onClose: () => void;
  actions?: ReactNode;
  productFirst?: boolean;
  codeDescriptions?: Record<string, string>;
  recentContext?: RecentOutputsContext;
}) {
  return (
    <Modal
      title={productFirst ? description || 'Descripción no disponible' : usage.code}
      description={
        productFirst
          ? `Padrón ${padron} · Código ERP ${usage.code}`
          : description
            ? `Padrón ${padron} · ${description}`
            : `Padrón ${padron}`
      }
      open
      onClose={onClose}
      className={productFirst ? 'part-code-evidence-dialog' : ''}
    >
      <div className="ficha-code-detail">
        <Badge>{codeUsageLabel(usage.status)}</Badge>
        <dl>
          <div>
            <dt>Último cambio con este código</dt>
            <dd>{date(usage.start?.date)}</dd>
          </div>
          <div>
            <dt>Orden de trabajo</dt>
            <dd>{usage.start?.work_order || '—'}</dd>
          </div>
          <div>
            <dt>Kilometraje al cambio</dt>
            <dd>
              {usage.start?.odometer_km == null ? '—' : `${kilometers(usage.start.odometer_km)} km`}
            </dd>
          </div>
          <div>
            <dt>{usage.end ? 'Duración final' : 'Km acumulados'}</dt>
            <dd>{usage.distance_km == null ? '—' : `${kilometers(usage.distance_km)} km`}</dd>
          </div>
          {usage.end && (
            <>
              <div>
                <dt>Reemplazado el</dt>
                <dd>{date(usage.end.date)}</dd>
              </div>
              <div>
                <dt>Código del siguiente cambio</dt>
                <dd>
                  {productFirst ? (
                    <RecordedProducts codes={usage.end.codes} descriptions={codeDescriptions} />
                  ) : (
                    usage.end.codes.join(', ') || 'Sin identificar'
                  )}
                </dd>
              </div>
              <div>
                <dt>Kilometraje al reemplazo</dt>
                <dd>
                  {usage.end.odometer_km == null ? '—' : `${kilometers(usage.end.odometer_km)} km`}
                </dd>
              </div>
              <div>
                <dt>OT del reemplazo</dt>
                <dd>{usage.end.work_order || '—'}</dd>
              </div>
            </>
          )}
        </dl>
        {usage.issues.length > 0 && (
          <ul className="ficha-issues">
            {usage.issues.map((issue) => (
              <li key={issue}>{issue}</li>
            ))}
          </ul>
        )}
        {usage.start && (
          <small>
            {usage.start.kind === 'app_confirmation'
              ? 'Cambio confirmado en Allin'
              : usage.start.kind === 'manual_intervention'
                ? 'Intervención registrada en Allin'
                : 'Cambio reconocido desde Salidas ERP'}
          </small>
        )}
        {recentContext && <RecentOutputs padron={padron} {...recentContext} />}
        {actions}
      </div>
    </Modal>
  );
}

export function ComponentSheetDetail({
  padron,
  item,
  calculationId,
  onClose,
  readOnly = false,
  actions,
  codeDescriptions = {},
}: {
  padron: string;
  item: VehicleSheetComponent;
  calculationId: string | null;
  onClose: () => void;
  readOnly?: boolean;
  actions?: ReactNode;
  codeDescriptions?: Record<string, string>;
}) {
  const [interventionOpen, setInterventionOpen] = useState(false);
  const evidence = item.progress.evidence;
  if (readOnly)
    return (
      <PartEvidence
        padron={padron}
        item={item}
        calculationId={calculationId}
        codeDescriptions={codeDescriptions}
        actions={actions}
        onClose={onClose}
      />
    );
  return (
    <Modal
      open
      title={item.component}
      description={`Padrón ${padron} · ${item.system || 'Sin sistema'}`}
      onClose={onClose}
      layer={1}
    >
      <div className="ficha-component-detail">
        <div className="detail-status">
          <Badge>{stateLabel(item.state)}</Badge>
          <span className="muted">
            {readOnly
              ? 'Estado publicado del componente'
              : item.planned
                ? 'Incluido en el plan de la familia'
                : 'Movimiento registrado'}
          </span>
        </div>
        <div className="detail-metrics ficha-component-metrics">
          <div>
            <span>Km recorridos</span>
            <strong>
              {kilometers(item.progress.distance_km)} <small>km</small>
            </strong>
          </div>
          <div>
            <span>Frecuencia</span>
            <strong>
              {kilometers(item.progress.frequency_km)} <small>km</small>
            </strong>
          </div>
          <div>
            <span>{item.progress.over_plan ? 'Exceso' : 'Km restantes'}</span>
            <strong>
              {kilometers(
                item.progress.remaining_km == null ? null : Math.abs(item.progress.remaining_km),
              )}{' '}
              <small>km</small>
            </strong>
          </div>
        </div>
        {item.progress.percent != null && (
          <div className="ficha-progress">
            <span>
              <Gauge size={16} /> Recorrido respecto de la referencia
            </span>
            <strong>
              {number(item.progress.percent)} % · {kilometers(item.progress.distance_km)} km
              recorridos
            </strong>
            <div>
              <i style={{ width: `${item.progress.bar_percent ?? 0}%` }} />
            </div>
          </div>
        )}
        <dl className="facts">
          <div>
            <dt>
              {evidence?.kind === 'manual_intervention'
                ? 'Fecha de la intervención'
                : 'Fecha del último cambio registrado'}
            </dt>
            <dd>{date(evidence?.date)}</dd>
          </div>
          <div>
            <dt>Orden de trabajo</dt>
            <dd>{evidence?.work_order || '—'}</dd>
          </div>
          <div>
            <dt>Kilometraje al registro</dt>
            <dd>{kilometers(evidence?.odometer_km)} km</dd>
          </div>
          <div>
            <dt>Código registrado</dt>
            <dd>{evidence?.codes.join(', ') || '—'}</dd>
          </div>
          <div>
            <dt>Condición</dt>
            <dd>{evidence?.condition || '—'}</dd>
          </div>
          <div>
            <dt>Frecuencia usada</dt>
            <dd>{item.progress.frequency_source || '—'}</dd>
          </div>
        </dl>
        {item.progress.reason && (
          <div className="notice">
            <strong>Requiere revisión</strong>
            <p>{item.progress.reason}</p>
          </div>
        )}
        <InsufficientOutputs
          key={`${calculationId}|${padron}|${item.component}|${item.system}`}
          padron={padron}
          component={item.component}
          system={item.system}
          calculationId={calculationId}
        />
        {!readOnly && (
          <div className="list-toolbar">
            <button className="button secondary" onClick={() => setInterventionOpen(true)}>
              Registrar reparación o reemplazo
            </button>
            <a className="text-button" href="/app/mantenimiento/campanas">
              Campañas ↗
            </a>
          </div>
        )}
        {actions}
        {evidence?.observation && (
          <p>
            <strong>Observación:</strong> {evidence.observation}
          </p>
        )}
        {interventionOpen && (
          <InterventionForm
            initial={{
              padron,
              component: item.component,
              system: item.system,
              baseFrequency: item.progress.frequency_km,
            }}
            onClose={() => setInterventionOpen(false)}
          />
        )}
        {!readOnly && (
          <a
            className="text-button ficha-compatibility-shortcut"
            href={`/app/componentes/controlados?${new URLSearchParams({ edit_component: item.component })}`}
          >
            Componente <ArrowUpRight size={14} aria-hidden="true" />
          </a>
        )}
      </div>
    </Modal>
  );
}

function InsufficientOutputs({
  padron,
  component,
  system,
  calculationId,
  compact = false,
}: {
  padron: string;
  component: string;
  system: string;
  calculationId: string | null;
  compact?: boolean;
}) {
  const [offset, setOffset] = useState(0);
  const limit = 10;
  const query = useQuery({
    queryKey: ['ficha', 'small-outputs', calculationId, padron, component, system, offset],
    enabled: Boolean(calculationId),
    queryFn: ({ signal }) =>
      appApi<FichaInsufficientOutputs>(
        `/ficha/padrones/${encodeURIComponent(padron)}/salidas-bajo-minimo?${new URLSearchParams({
          calculation_id: calculationId!,
          component,
          system,
          offset: String(offset),
          limit: String(limit),
        })}`,
        { signal },
      ),
  });
  const data = query.data;
  if (compact && data?.available && data.total === 0) return null;
  const contents = (
    <section className="ficha-small-outputs" aria-label="Salidas por debajo del mínimo">
      {!compact && (
        <h3>Salidas por debajo del mínimo{data?.available ? ` (${number(data.total)})` : ''}</h3>
      )}
      {query.isLoading && (
        <p className="muted" role="status">
          Consultando salidas…
        </p>
      )}
      {query.isError && (
        <>
          <ErrorBox error={query.error} />
          <button className="button secondary" onClick={() => query.refetch()}>
            Reintentar
          </button>
        </>
      )}
      {(!calculationId || (data && !data.available)) && (
        <p className="muted">El detalle de salidas no está disponible para esta publicación.</p>
      )}
      {data?.available &&
        (data.total === 0 ? (
          <p className="muted">No hay salidas por debajo del mínimo en esta publicación.</p>
        ) : (
          <>
            <p className="muted">Estas salidas no cuentan como cambio ni reinician el recorrido.</p>
            <div className="table-scroll">
              <table aria-label="Salidas que no alcanzaron la cantidad mínima de cambio">
                <thead>
                  <tr>
                    <th>Fecha / OT</th>
                    <th>Código / Producto</th>
                    <th>Cantidad</th>
                    <th>Mínimo</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row, index) => {
                    const unit =
                      row.units.length === 1 ? row.units[0] || 'Sin unidad' : 'Unidades mixtas';
                    return (
                      <tr key={`${offset}-${index}`}>
                        <td>
                          {date(row.date)}
                          <small className="muted">OT {row.work_order || '—'}</small>
                        </td>
                        <td>
                          <strong>{row.code}</strong>
                          <small className="muted">{row.description}</small>
                        </td>
                        <td>
                          {quantityFormatter.format(row.quantity)} <small>{unit}</small>
                        </td>
                        <td>
                          {quantityFormatter.format(row.minimum_quantity)} <small>{unit}</small>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {data.total > limit && (
              <div className="pagination">
                <span>
                  {offset + 1}–{Math.min(offset + limit, data.total)} de {number(data.total)}
                </span>
                <div>
                  <button
                    className="button secondary"
                    disabled={offset === 0}
                    onClick={() => setOffset(offset - limit)}
                  >
                    <ChevronLeft size={16} /> Anterior
                  </button>
                  <button
                    className="button secondary"
                    disabled={offset + limit >= data.total}
                    onClick={() => setOffset(offset + limit)}
                  >
                    Siguiente <ChevronRight size={16} />
                  </button>
                </div>
              </div>
            )}
          </>
        ))}
    </section>
  );
  return compact ? (
    <details className="part-evidence-outputs">
      <summary>
        Salidas por debajo del mínimo{data?.available ? ` (${number(data.total)})` : ''}
      </summary>
      {contents}
    </details>
  ) : (
    contents
  );
}
