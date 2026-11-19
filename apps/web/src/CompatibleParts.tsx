import { useQuery } from '@tanstack/react-query';
import { api } from './api';
import { ErrorBox } from './ui';

interface CompatiblePartsRead {
  items: { code: string; description: string }[];
  status: 'ready' | 'pending';
  message: string;
  calculation_id: string;
  compatibility_calculation_id: string | null;
}

export function CompatibleParts({
  padron,
  component,
  system,
  calculationId,
}: {
  padron: string;
  component: string;
  system: string;
  calculationId: string;
}) {
  const query = useQuery({
    queryKey: ['compatible-parts', calculationId, padron, component, system],
    enabled: Boolean(component && calculationId),
    staleTime: 0,
    queryFn: ({ signal }) =>
      api<CompatiblePartsRead>(
        `/padrones/${encodeURIComponent(padron)}/repuestos-compatibles?${new URLSearchParams({
          calculation_id: calculationId,
          component,
          system,
        })}`,
        { signal },
      ),
  });
  return (
    <section
      className="part-evidence-record part-compatible-products"
      aria-label="Repuestos compatibles vigentes"
    >
      <h3>Repuestos compatibles vigentes</h3>
      {!component ? (
        <p className="muted">Asigna un componente para consultar sus repuestos compatibles.</p>
      ) : query.isPending || query.isFetching ? (
        <p className="muted" role="status">
          Consultando repuestos…
        </p>
      ) : query.error ? (
        <ErrorBox error={query.error} retry={() => void query.refetch()} />
      ) : query.data?.status === 'pending' ? (
        <div className="notice" role="status">
          <p>{query.data.message}</p>
          <button className="text-button" onClick={() => void query.refetch()}>
            Actualizar compatibilidad
          </button>
        </div>
      ) : query.data?.items.length ? (
        <ul className="part-compatible-list">
          {query.data.items.map((item) => (
            <li key={item.code} className="part-record-products">
              <strong>{item.description || 'Descripción no disponible'}</strong>
              <small>{item.code}</small>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">
          No hay repuestos activos con compatibilidad confirmada para este bus.
        </p>
      )}
    </section>
  );
}
