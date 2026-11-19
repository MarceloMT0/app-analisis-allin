import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, ListTree, RefreshCw } from 'lucide-react';
import { CatalogTools } from './TechnicalCompatibility';
import { technicalCatalog } from './technicalApi';
import { ErrorBox } from './ui';
import { PartsLink } from './FleetPartsNavigation';
import { useLocation, useViewState } from './navigation';
import { textSearch } from './textSearch';
import { canWrite } from './session';
import './styles/technical-catalog.css';

export default function TechnicalCatalogPage() {
  const location = useLocation();
  const [query, setQuery] = useViewState('query', '');
  const [attribute, setAttribute] = useViewState('attribute', '');
  const [rawOffset, setOffset] = useViewState('offset', 0);
  const offset = Math.floor(rawOffset / 50) * 50;
  const catalog = useQuery({
    queryKey: ['technical-catalog'],
    queryFn: ({ signal }) => technicalCatalog(signal),
  });
  const back = new URL(location, window.location.origin).searchParams.get('technicalReturn');
  const safeBack =
    back &&
    /^\/app\/(?:flota\/vehiculos|ficha\/vehiculos)(?:[/?]|$)/.test(back) &&
    !back.includes('://') &&
    !back.includes('\\')
      ? back
      : null;
  const matches = textSearch(query);
  const aliases = new Map<string, string[]>();
  for (const alias of catalog.data?.aliases ?? []) {
    aliases.set(alias.value_id, [...(aliases.get(alias.value_id) ?? []), alias.label]);
  }
  const values =
    catalog.data?.values.filter(
      (value) =>
        (!attribute || value.attribute === attribute) &&
        matches.fields([value.label, ...(aliases.get(value.id) ?? [])]),
    ) ?? [];
  return (
    <section className="technical-workspace technical-catalog-page">
      {safeBack && (
        <PartsLink className="text-button" href={safeBack}>
          <ArrowLeft size={16} /> Volver al bus
        </PartsLink>
      )}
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
        <button
          className="button secondary"
          onClick={() => void catalog.refetch()}
          disabled={catalog.isFetching}
        >
          <RefreshCw size={18} /> Actualizar
        </button>
      </header>
      {catalog.error && <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />}
      {!catalog.data && catalog.isPending && <p role="status">Cargando catálogo…</p>}
      {catalog.data && (
        <>
          {canWrite() && (
            <details className="technical-catalog-card">
              <summary>Añadir valor o equivalencia</summary>
              <CatalogTools catalog={catalog.data} />
            </details>
          )}
          <section className="technical-catalog-card">
            <h2>Valores y alias</h2>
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
                  {catalog.data.attributes.map((item) => (
                    <option key={item.key} value={item.key}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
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
                  {values.slice(offset, offset + 50).map((value) => (
                    <tr key={value.id}>
                      <td>
                        {catalog.data!.attributes.find((item) => item.key === value.attribute)
                          ?.label ?? value.attribute}
                      </td>
                      <td>
                        <strong>{value.label}</strong>
                      </td>
                      <td>{aliases.get(value.id)?.join(' · ') || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!values.length && <p>Sin valores para esta búsqueda.</p>}
            <nav className="pagination" aria-label="Valores técnicos">
              <span>
                {values.length
                  ? `${Math.min(offset + 1, values.length)}–${Math.min(offset + 50, values.length)} de ${values.length}`
                  : '0 valores'}
              </span>
              <button
                className="button secondary"
                disabled={!offset}
                onClick={() => setOffset(Math.max(0, offset - 50))}
              >
                Anterior
              </button>
              <button
                className="button secondary"
                disabled={offset + 50 >= values.length}
                onClick={() => setOffset(offset + 50)}
              >
                Siguiente
              </button>
            </nav>
          </section>
        </>
      )}
    </section>
  );
}
