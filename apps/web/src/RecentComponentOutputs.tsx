import { SiteLabels } from './SiteFilter';
import { useQuery } from '@tanstack/react-query';
import { appApi, date, type FichaRecentOutputs } from './api';
import { ErrorBox } from './ui';
import './styles/part-evidence.css';

const quantityFormatter = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });

export interface RecentOutputsContext {
  component: string;
  system: string;
  calculationId: string | null;
}

export function RecentOutputs({
  padron,
  component,
  system,
  calculationId,
}: RecentOutputsContext & { padron: string }) {
  const query = useQuery({
    queryKey: ['ficha', 'recent-outputs', calculationId, padron, component, system],
    enabled: Boolean(calculationId && component),
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaRecentOutputs>(
        `/ficha/padrones/${encodeURIComponent(padron)}/ultimas-salidas?${new URLSearchParams({ calculation_id: calculationId!, component, system })}`,
        { signal },
      ),
  });
  if (!calculationId || !component || (query.isSuccess && !query.data.items.length)) return null;
  return (
    <section className="part-recent-outputs" aria-label="Últimas salidas del componente">
      <h3>Últimas salidas del componente</h3>
      {query.isPending && (
        <p className="muted" role="status">
          Consultando salidas…
        </p>
      )}
      {query.error && <ErrorBox error={query.error} retry={() => void query.refetch()} />}
      {!!query.data?.items.length && (
        <>
          <p className="part-recent-caption">Salidas ERP · más recientes primero</p>
          <ol>
            {query.data.items.map((row) => (
              <li key={row.id}>
                <div>
                  <SiteLabels sites={row.sites} />
                  <strong>{row.description || 'Descripción no disponible'}</strong>
                  <small>
                    <time dateTime={row.date}>{date(row.date)}</time> ·{' '}
                    {row.work_order ? `OT ${row.work_order}` : 'Sin OT'}
                  </small>
                </div>
                <span className="part-output-quantity">
                  {quantityFormatter.format(row.quantity)} <small>{row.unit || 'Sin unidad'}</small>
                </span>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
