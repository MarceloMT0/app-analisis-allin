import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, ListTree, RefreshCw } from 'lucide-react';
import { CatalogTools } from './TechnicalCompatibility';
import { technicalCatalog, type TechnicalCatalog } from './technicalApi';
import { ErrorBox } from './ui';
import { PartsLink } from './FleetPartsNavigation';
import { useLocation, useViewState } from './navigation';
import { textSearch } from './textSearch';
import { canWrite } from './session';
import './styles/technical-catalog.css';

const pageSize = 50;

function technicalReturn(location: string) {
  const back = new URL(location, window.location.origin).searchParams.get('technicalReturn');
  if (!back || back.includes('://') || back.includes('\\')) return null;
  return /^\/app\/(?:flota\/vehiculos|ficha\/vehiculos)(?:[/?]|$)/.test(back) ? back : null;
}

function CatalogHeader({ pending, refresh }: { pending: boolean; refresh: () => void }) {
  return (
    <header className="page-heading">
      <div className="page-title-group">
        <span className="page-title-icon">
          <ListTree />
        </span>
        <div>
          <h1>Catálogos técnicos</h1>
          <p>Valores y equivalencias compartidos por la flota.</p>
        </div>
      </div>
      <button className="button secondary" onClick={refresh} disabled={pending}>
        <RefreshCw size={18} /> Actualizar
      </button>
    </header>
  );
}

function catalogIndex(catalog: TechnicalCatalog) {
  const aliases = new Map<string, string[]>();
  for (const alias of catalog.aliases) {
    const labels = aliases.get(alias.value_id);
    if (labels) labels.push(alias.label);
    else aliases.set(alias.value_id, [alias.label]);
  }
  return {
    aliases,
    labels: new Map(catalog.attributes.map(({ key, label }) => [key, label])),
  };
}

type CatalogIndex = ReturnType<typeof catalogIndex>;

function filteredCatalogValues(
  values: TechnicalCatalog['values'],
  aliasLabels: CatalogIndex['aliases'],
  query: string,
  attribute: string,
) {
  const matches = textSearch(query);
  return values.filter((value) => {
    if (attribute && value.attribute !== attribute) return false;
    return matches.fields([value.label, ...(aliasLabels.get(value.id) ?? [])]);
  });
}

function catalogOffset(rawOffset: number, total: number) {
  const requested = Math.floor(rawOffset / pageSize);
  const last = Math.floor(Math.max(total - 1, 0) / pageSize);
  return Math.min(requested, last) * pageSize;
}

function CatalogFilters({
  attributes,
  query,
  attribute,
  setQuery,
  setAttribute,
}: {
  attributes: TechnicalCatalog['attributes'];
  query: string;
  attribute: string;
  setQuery: (query: string) => void;
  setAttribute: (attribute: string) => void;
}) {
  return (
    <div className="technical-filters">
      <label>
        Buscar
        <input
          value={query}
          placeholder="Valor o alias…"
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>
      <label>
        Atributo
        <select value={attribute} onChange={(event) => setAttribute(event.target.value)}>
          <option value="">Todos</option>
          {attributes.map((item) => (
            <option key={item.key} value={item.key}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

function CatalogValueTable({
  values,
  index,
}: {
  values: TechnicalCatalog['values'];
  index: CatalogIndex;
}) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Atributo</th>
            <th>Valor</th>
            <th>Equivalencias de escritura</th>
          </tr>
        </thead>
        <tbody>
          {values.map((value) => (
            <tr key={value.id}>
              <td>{index.labels.get(value.attribute) ?? value.attribute}</td>
              <td>
                <strong>{value.label}</strong>
              </td>
              <td>{index.aliases.get(value.id)?.join(' · ') || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CatalogValuePagination({
  offset,
  total,
  setOffset,
}: {
  offset: number;
  total: number;
  setOffset: (offset: number) => void;
}) {
  const end = offset + pageSize;
  return (
    <nav className="pagination" aria-label="Valores técnicos">
      <span>{total ? `${offset + 1}–${Math.min(end, total)} de ${total}` : '0 valores'}</span>
      <button
        className="button secondary"
        disabled={!offset}
        onClick={() => setOffset(Math.max(0, offset - pageSize))}
      >
        Anterior
      </button>
      <button className="button secondary" disabled={end >= total} onClick={() => setOffset(end)}>
        Siguiente
      </button>
    </nav>
  );
}

function CatalogValues({ catalog }: { catalog: TechnicalCatalog }) {
  const [query, setQuery] = useViewState('query', '');
  const [attribute, setAttribute] = useViewState('attribute', '');
  const [rawOffset, setOffset] = useViewState('offset', 0);
  const index = useMemo(() => catalogIndex(catalog), [catalog]);
  const values = useMemo(
    () => filteredCatalogValues(catalog.values, index.aliases, query, attribute),
    [catalog.values, index.aliases, query, attribute],
  );
  const offset = catalogOffset(rawOffset, values.length);
  return (
    <section className="technical-catalog-card">
      <h2>Valores y alias</h2>
      <CatalogFilters
        attributes={catalog.attributes}
        query={query}
        attribute={attribute}
        setQuery={setQuery}
        setAttribute={setAttribute}
      />
      <CatalogValueTable values={values.slice(offset, offset + pageSize)} index={index} />
      {!values.length && <p>Sin valores para esta búsqueda.</p>}
      <CatalogValuePagination offset={offset} total={values.length} setOffset={setOffset} />
    </section>
  );
}

function CatalogContent({ catalog }: { catalog: TechnicalCatalog }) {
  return (
    <>
      {canWrite() && (
        <details className="technical-catalog-card">
          <summary>Añadir valor o equivalencia</summary>
          <CatalogTools catalog={catalog} />
        </details>
      )}
      <CatalogValues catalog={catalog} />
    </>
  );
}

export default function TechnicalCatalogPage() {
  const back = technicalReturn(useLocation());
  const catalog = useQuery({
    queryKey: ['technical-catalog'],
    queryFn: ({ signal }) => technicalCatalog(signal),
  });
  const refresh = () => void catalog.refetch();
  return (
    <section className="technical-workspace technical-catalog-page">
      {back && (
        <PartsLink className="text-button" href={back}>
          <ArrowLeft size={16} /> Volver al bus
        </PartsLink>
      )}
      <CatalogHeader pending={catalog.isFetching} refresh={refresh} />
      {catalog.error && <ErrorBox error={catalog.error} retry={refresh} />}
      {!catalog.data && catalog.isPending && <p role="status">Cargando catálogo…</p>}
      {catalog.data && <CatalogContent catalog={catalog.data} />}
    </section>
  );
}
