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

type CompatiblePartsScope = {
  padron: string;
  component: string;
  system: string;
  calculationId: string;
};

function CompatiblePartsResults({
  padron,
  component,
  system,
  calculationId,
}: CompatiblePartsScope) {
  const query = useQuery({
    queryKey: ['compatible-parts', calculationId, padron, component, system],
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
  if (query.isPending || query.isFetching)
    return (
      <p className="muted" role="status">
        Consultando repuestos…
      </p>
    );
  if (query.isError) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.data.status === 'pending')
    return (
      <div className="notice" role="status">
        <p>{query.data.message}</p>
        <button className="text-button" onClick={() => void query.refetch()}>
          Actualizar compatibilidad
        </button>
      </div>
    );
  if (!query.data.items.length)
    return (
      <p className="muted">No hay repuestos activos con compatibilidad confirmada para este bus.</p>
    );
  return (
    <ul className="part-compatible-list">
      {query.data.items.map((item) => (
        <li key={item.code} className="part-record-products">
          <strong>{item.description || 'Descripción no disponible'}</strong>
          <small>{item.code}</small>
        </li>
      ))}
    </ul>
  );
}

export function CompatibleParts(scope: CompatiblePartsScope) {
  return (
    <section
      className="part-evidence-record part-compatible-products"
      aria-label="Repuestos compatibles vigentes"
    >
      <h3>Repuestos compatibles vigentes</h3>
      {!scope.component ? (
        <p className="muted">Asigna un componente para consultar sus repuestos compatibles.</p>
      ) : !scope.calculationId ? (
        <p className="muted">No hay un cálculo publicado para consultar repuestos compatibles.</p>
      ) : (
        <CompatiblePartsResults {...scope} />
      )}
    </section>
  );
}
