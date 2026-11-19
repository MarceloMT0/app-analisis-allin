import registry from '../../../packages/allin_contracts/src/allin_contracts/site_registry.json';
import './styles/site-filter.css';
import { useQuery } from '@tanstack/react-query';
import { appApi } from './api';
import { MultiSelectFilter, type FilterOption } from './MultiSelectFilter';

export function SiteFilter({
  calculation,
  selected,
  onChange,
  options,
  available,
  label = 'Sede de la salida',
}: {
  calculation: string;
  selected: string[];
  onChange: (values: string[]) => void;
  options?: FilterOption[];
  available?: boolean;
  label?: string;
}) {
  const query = useQuery({
    queryKey: ['historical-site-options', calculation],
    enabled: !!calculation && options === undefined,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) =>
      appApi<{ sites?: FilterOption[]; sites_available?: boolean }>(
        '/analisis/sedes?' + new URLSearchParams({ calculation_id: calculation }),
        { signal },
      ),
  });
  const choices = options ?? query.data?.sites ?? [];
  const supported = available ?? query.data?.sites_available;
  return (
    <div className="site-filter">
      <MultiSelectFilter
        label={label}
        emptyLabel="Todas"
        options={choices}
        selected={selected}
        onChange={onChange}
      />
      {supported === false && <small>Sede no disponible en esta publicación</small>}
      {query.error && (
        <button className="text-button" onClick={() => void query.refetch()}>
          Reintentar sedes
        </button>
      )}
    </div>
  );
}

export function SiteLabels({ sites }: { sites?: string[] }) {
  if (!sites?.length) return null;
  const names = sites.map((s) => (s === '__none__' ? 'Sin sede' : s));
  return (
    <small title={names.join(' · ')}>
      {names.length > 1 ? 'Varias sedes · ' : ''}
      {names.join(' · ')}
    </small>
  );
}

export const siteDomainApplies = (domain: string) => domain in registry.scope_by_domain;
export const siteReaderApplies = (source: string) => registry.legacy_readers.includes(source);
