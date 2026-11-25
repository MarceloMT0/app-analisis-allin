import { kilometers } from './distanceFormat';
import { useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight } from 'lucide-react';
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
import { PartEvidenceView, RecordedProducts } from './PartEvidenceView';
import { RecentOutputs, type RecentOutputsContext } from './RecentComponentOutputs';

const quantityFormatter = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });
const pageSize = 10;

export function ComponentSheetDetail({
  padron,
  item,
  calculationId,
  codeDescriptions = {},
  actions,
  onClose,
}: {
  padron: string;
  item: VehicleSheetComponent;
  calculationId: string | null;
  codeDescriptions?: Record<string, string>;
  readOnly?: true;
  actions?: ReactNode;
  onClose: () => void;
}) {
  const { component, system } = item;
  return (
    <PartEvidenceView
      title={component}
      description={`Padrón ${padron} · ${system || 'Sin sistema'}`}
      progress={item.progress}
      statusLabel={stateLabel(item.state)}
      codeDescriptions={codeDescriptions}
      actions={actions}
      onClose={onClose}
    >
      <RecentOutputs
        padron={padron}
        component={component}
        system={system}
        calculationId={calculationId}
      />
      <InsufficientOutputs
        key={`${calculationId}|${padron}|${component}|${system}`}
        padron={padron}
        component={component}
        system={system}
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

function recordedKm(value: number | null | undefined) {
  return value == null ? '—' : `${kilometers(value)} km`;
}

function UsageStart({ usage }: { usage: FichaCodeUsage }) {
  const { start, end, distance_km } = usage;
  return (
    <>
      <div>
        <dt>Último cambio con este código</dt>
        <dd>{date(start?.date)}</dd>
      </div>
      <div>
        <dt>Orden de trabajo</dt>
        <dd>{start?.work_order || '—'}</dd>
      </div>
      <div>
        <dt>Kilometraje al cambio</dt>
        <dd>{recordedKm(start?.odometer_km)}</dd>
      </div>
      <div>
        <dt>{end ? 'Duración final' : 'Km acumulados'}</dt>
        <dd>{recordedKm(distance_km)}</dd>
      </div>
    </>
  );
}

function UsageReplacement({
  end,
  descriptions,
}: {
  end: FichaCodeUsage['end'];
  descriptions: Record<string, string>;
}) {
  if (!end) return null;
  return (
    <>
      <div>
        <dt>Reemplazado el</dt>
        <dd>{date(end.date)}</dd>
      </div>
      <div>
        <dt>Código del siguiente cambio</dt>
        <dd>
          <RecordedProducts codes={end.codes} descriptions={descriptions} />
        </dd>
      </div>
      <div>
        <dt>Kilometraje al reemplazo</dt>
        <dd>{recordedKm(end.odometer_km)}</dd>
      </div>
      <div>
        <dt>OT del reemplazo</dt>
        <dd>{end.work_order || '—'}</dd>
      </div>
    </>
  );
}

function usageEvidenceSource(start: FichaCodeUsage['start']) {
  if (!start) return null;
  if (start.kind === 'app_confirmation') return 'Cambio confirmado en Allin';
  if (start.kind === 'manual_intervention') return 'Intervención registrada en Allin';
  return 'Cambio reconocido desde Salidas ERP';
}

function UsageNotes({ usage }: { usage: FichaCodeUsage }) {
  const source = usageEvidenceSource(usage.start);
  return (
    <>
      {usage.issues.length > 0 && (
        <ul className="ficha-issues">
          {usage.issues.map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
      )}
      {source && <small>{source}</small>}
    </>
  );
}

export function CodeUsageDetail({
  padron,
  usage,
  description,
  onClose,
  actions,
  codeDescriptions = {},
  recentContext,
}: {
  padron: string;
  usage: FichaCodeUsage;
  description?: string;
  onClose: () => void;
  actions?: ReactNode;
  productFirst?: true;
  codeDescriptions?: Record<string, string>;
  recentContext?: RecentOutputsContext;
}) {
  return (
    <Modal
      title={description || 'Descripción no disponible'}
      description={`Padrón ${padron} · Código ERP ${usage.code}`}
      open
      onClose={onClose}
      className="part-code-evidence-dialog"
    >
      <div className="ficha-code-detail">
        <Badge>{codeUsageLabel(usage.status)}</Badge>
        <dl>
          <UsageStart usage={usage} />
          <UsageReplacement end={usage.end} descriptions={codeDescriptions} />
        </dl>
        <UsageNotes usage={usage} />
        {recentContext && <RecentOutputs padron={padron} {...recentContext} />}
        {actions}
      </div>
    </Modal>
  );
}

type OutputScope = RecentOutputsContext & { padron: string };

function useSmallOutputs(
  { padron, component, system, calculationId }: OutputScope & { calculationId: string },
  offset: number,
) {
  return useQuery({
    queryKey: ['ficha', 'small-outputs', calculationId, padron, component, system, offset],
    queryFn: ({ signal }) =>
      appApi<FichaInsufficientOutputs>(
        `/ficha/padrones/${encodeURIComponent(padron)}/salidas-bajo-minimo?${new URLSearchParams({
          calculation_id: calculationId,
          component,
          system,
          offset: String(offset),
          limit: String(pageSize),
        })}`,
        { signal },
      ),
  });
}

function InsufficientExplanation() {
  return <p className="muted">El detalle de salidas no está disponible para esta publicación.</p>;
}

function InsufficientPager({
  total,
  offset,
  setOffset,
}: {
  total: number;
  offset: number;
  setOffset: (value: number) => void;
}) {
  if (total <= pageSize) return null;
  const end = offset + pageSize;
  return (
    <div className="pagination">
      <span>
        {offset + 1}–{Math.min(end, total)} de {number(total)}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={offset === 0}
          onClick={() => setOffset(offset - pageSize)}
        >
          <ChevronLeft size={16} /> Anterior
        </button>
        <button className="button secondary" disabled={end >= total} onClick={() => setOffset(end)}>
          Siguiente <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}

function InsufficientRows({
  rows,
  offset,
}: {
  rows: FichaInsufficientOutputs['items'];
  offset: number;
}) {
  return (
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
          {rows.map((row, index) => {
            const unit = row.units.length === 1 ? row.units[0] || 'Sin unidad' : 'Unidades mixtas';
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
  );
}

function InsufficientDetails({ total, children }: { total?: number; children: ReactNode }) {
  return (
    <details className="part-evidence-outputs">
      <summary>
        Salidas por debajo del mínimo{total === undefined ? '' : ` (${number(total)})`}
      </summary>
      <section className="ficha-small-outputs" aria-label="Salidas por debajo del mínimo">
        {children}
      </section>
    </details>
  );
}

function InsufficientRequest({ query }: { query: ReturnType<typeof useSmallOutputs> }) {
  return (
    <>
      {query.isLoading && (
        <p className="muted" role="status">
          Consultando salidas…
        </p>
      )}
      {query.isError && (
        <>
          <ErrorBox error={query.error} />
          <button className="button secondary" onClick={() => void query.refetch()}>
            Reintentar
          </button>
        </>
      )}
    </>
  );
}

function PublishedInsufficientOutputs(scope: OutputScope & { calculationId: string }) {
  const [offset, setOffset] = useState(0);
  const query = useSmallOutputs(scope, offset);
  const data = query.data;
  const available = data?.available ? data : null;
  if (available?.total === 0) return null;
  return (
    <InsufficientDetails total={available?.total}>
      <InsufficientRequest query={query} />
      {data && !data.available && <InsufficientExplanation />}
      {available && (
        <>
          <p className="muted">Estas salidas no cuentan como cambio ni reinician el recorrido.</p>
          <InsufficientRows rows={available.items} offset={offset} />
          <InsufficientPager total={available.total} offset={offset} setOffset={setOffset} />
        </>
      )}
    </InsufficientDetails>
  );
}

function InsufficientOutputs(scope: OutputScope) {
  if (scope.calculationId)
    return <PublishedInsufficientOutputs {...scope} calculationId={scope.calculationId} />;
  return (
    <InsufficientDetails>
      <InsufficientExplanation />
    </InsufficientDetails>
  );
}
