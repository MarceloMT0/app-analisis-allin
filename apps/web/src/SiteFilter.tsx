import registry from '../../../packages/allin_contracts/src/allin_contracts/site_registry.json';
import './styles/site-filter.css';
import { useQuery } from '@tanstack/react-query';
import { appApi } from './api';
import { MultiSelectFilter, type FilterOption } from './MultiSelectFilter';
import { describeSites } from './siteDisplay';

type SiteFilterViewProps = {
  selected: string[];
  onChange: (values: string[]) => void;
  available?: boolean;
  label?: string;
};

function SiteFilterView({
  selected,
  onChange,
  options,
  available,
  label = 'Sede de la salida',
  retry,
}: SiteFilterViewProps & { options: FilterOption[]; retry?: () => void }) {
  return (
    <div className="site-filter">
      <MultiSelectFilter
        label={label}
        emptyLabel="Todas"
        options={options}
        selected={selected}
        onChange={onChange}
      />
      {available === false && <small>Sede no disponible en esta publicación</small>}
      {retry && (
        <button className="text-button" onClick={retry}>
          Reintentar sedes
        </button>
      )}
    </div>
  );
}

function RemoteSiteFilter({
  calculation,
  available,
  ...view
}: SiteFilterViewProps & { calculation: string }) {
  const query = useQuery({
    queryKey: ['historical-site-options', calculation],
    enabled: !!calculation,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) =>
      appApi<{ sites?: FilterOption[]; sites_available?: boolean }>(
        '/analisis/sedes?' + new URLSearchParams({ calculation_id: calculation }),
        { signal },
      ),
  });
  return (
    <SiteFilterView
      {...view}
      options={query.data?.sites ?? []}
      available={available ?? query.data?.sites_available}
      retry={query.error ? () => void query.refetch() : undefined}
    />
  );
}

export function SiteFilter({
  calculation,
  options,
  ...view
}: SiteFilterViewProps & { calculation: string; options?: FilterOption[] }) {
  return options === undefined ? (
    <RemoteSiteFilter {...view} calculation={calculation} />
  ) : (
    <SiteFilterView {...view} options={options} />
  );
}

export function SiteLabels({ sites }: { sites?: string[] }) {
  const description = describeSites(sites);
  return description && <small title={description.title}>{description.label}</small>;
}

export const siteDomainApplies = (domain: string) => domain in registry.scope_by_domain;
export const siteReaderApplies = (source: string) => registry.legacy_readers.includes(source);
