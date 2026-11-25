import { skipToken, useQuery, type QueryFunctionContext } from '@tanstack/react-query';
import { appApi, date } from './api';
import { ErrorBox } from './ui';

type ProjectedProduct = {
  need_id: string;
  code: string;
  component: string;
  description: string;
  selection_origin: string;
  selection_evidence: { date?: string | null; work_order?: string; padron?: string };
  issues: string[];
};

export function useVehicleProjectedProducts(
  padron: string,
  calculationId: string | null,
  visible: boolean,
) {
  return useQuery({
    queryKey: ['schedule-projection-selection', padron, calculationId],
    queryFn:
      visible && calculationId
        ? ({ signal }: QueryFunctionContext) =>
            appApi<{ items: ProjectedProduct[] }>(
              `/proyeccion/preventiva/vehiculos/${encodeURIComponent(padron)}?` +
                new URLSearchParams({ calculation_id: calculationId, limit: '100' }),
              { signal },
            )
        : skipToken,
    staleTime: Infinity,
  });
}

const historicalSelection = new Set(['padron', 'flota']);

function ProjectedProductReference({ item }: { item: ProjectedProduct }) {
  const evidence = item.selection_evidence;
  return (
    <article>
      <div>
        <strong>{item.component || 'Componente'}</strong>
        <small>
          {item.description || 'Descripción no disponible'} · {item.code}
        </small>
      </div>
      <span>
        {item.selection_origin === 'padron' ? 'Historial del padrón' : 'Historial de la flota'}
      </span>
      <small>
        {evidence.date ? date(evidence.date) : 'Salida sin fecha'}
        {' · '}
        OT {evidence.work_order || '—'} · Padrón {evidence.padron || '—'}
      </small>
      {item.issues.length ? (
        <small>Revisar cantidad/unidad: {item.issues.join(' · ')}</small>
      ) : null}
    </article>
  );
}

function ProjectedProductList({ items }: { items: ProjectedProduct[] }) {
  const historical = items.filter((item) => historicalSelection.has(item.selection_origin));
  if (!historical.length)
    return <p>Sin un producto nuevo compatible seleccionado en esta publicación.</p>;
  return historical.map((item) => <ProjectedProductReference key={item.need_id} item={item} />);
}

type ProjectionRead = ReturnType<typeof useVehicleProjectedProducts>;
function VehicleProjectionResults({ projection }: { projection: ProjectionRead }) {
  return (
    <>
      {projection.error && (
        <ErrorBox error={projection.error} retry={() => void projection.refetch()} />
      )}
      {!projection.data && !projection.error && <p role="status">Consultando selección…</p>}
      {projection.data && <ProjectedProductList items={projection.data.items} />}
    </>
  );
}

export function VehicleProjectedProducts({
  calculationId,
  projection,
}: {
  calculationId: string | null;
  projection: ProjectionRead;
}) {
  return (
    <section className="schedule-selected-products" aria-label="Productos previstos por historial">
      <h3>Producto previsto según historial compatible</h3>
      <p className="schedule-selected-products-note">
        Referencia de cálculo; no confirma instalación ni cambia el paquete operativo.
      </p>
      {calculationId ? (
        <VehicleProjectionResults projection={projection} />
      ) : (
        <p>No hay un cálculo publicado para consultar esta selección.</p>
      )}
    </section>
  );
}
