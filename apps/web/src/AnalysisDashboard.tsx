import { lazy, Suspense, useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRightLeft, ChartNoAxesCombined, RefreshCw, SlidersHorizontal } from 'lucide-react';
import { appApi } from './api';
import { useLocation, updateDetailQuery } from './navigation';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import { usePublicationState } from './publicationState';
import { SiteFilter } from './SiteFilter';
import { MultiSelectFilter } from './MultiSelectFilter';
import { HistoricalPicker } from './HistoricalPicker';
import { ErrorBox, Modal } from './ui';
import {
  defaultTile,
  initial,
  titles,
  parseLayout,
  type Tile,
  type Kind,
} from './analysisDashboardLayout';
import {
  containerType,
  containerTypes,
  replaceContainer,
  transferFilters,
  type ContainerType,
} from './analysisContainers';
import type { ContainerSelection, ContainerSaveError } from './AnalysisContainerPicker';
import {
  catalog,
  sourceOf,
  extended,
  kinds,
  hasComponent,
  hasCondition,
  isHistorical,
  parseCardFilters,
  stateOptions,
  type CardFilters,
  type CardFilter,
} from './analysisCardCatalog';
import { AnalysisDashboardGrid } from './AnalysisDashboardGrid';
import { DashboardExtraFilters } from './DashboardExtraFilters';
import { AnalysisCardControls } from './AnalysisCardControls';
import { AnalysisDashboardCard } from './AnalysisDashboardCard';
import { dashboardView, dashboardViews } from './analysisDashboardViews';
import './styles/analysis-dashboard.css';
import './styles/analysis-containers.css';
import './styles/fleet-historical.css';
const storageKey = 'allin.analysis.layout.v1';
const AnalysisContainerPicker = lazy(() => import('./AnalysisContainerPicker'));
function loadLayout() {
  try {
    return { tiles: parseLayout(localStorage.getItem(storageKey)), notice: '' };
  } catch {
    return {
      tiles: structuredClone(initial),
      notice: 'No se pudo recuperar la distribución. Se muestra el diseño inicial.',
    };
  }
}
type Scope = { component: string; system: string };
type Options = {
  calculation_id: string;
  min_date: string | null;
  max_date: string | null;
  families: string[];
  components: Scope[];
  sites?: { value: string; label: string }[];
  sites_available?: boolean;
  padrones?: { padron: string; family: string }[];
  systems?: string[];
  conditions?: string[];
  part_states?: string[];
  projection_units?: string[];
  output_units?: string[];
  case_units?: string[];
  maintenance_types?: string[];
  case_types?: string[];
  severities?: string[];
};
export default function AnalysisDashboard() {
  const location = useLocation();
  const params = new URL(location, window.location.origin).searchParams;
  const calculation = params.get('analysisCalculation') || '';
  const viewId = dashboardView(params.get('dashboardView'));
  const preset = viewId ? dashboardViews[viewId] : null;
  const period = ['12m', '6m', 'all', 'custom'].includes(params.get('period') || '')
    ? params.get('period')!
    : '12m';
  const site = params.getAll('site');
  const family = params.getAll('family');
  const legacyScope = params.get('componentScope');
  const padron = params.getAll('padron');
  const [filterCard, setFilterCard] = useState<Kind | null>(null);
  const [bulk, setBulk] = useState(false);
  const [bulkScope, setBulkScope] = useState({ component: '', system: '' });
  let locals: CardFilters = {},
    filterError = '';
  try {
    locals = parseCardFilters(params.get('cardFilters'));
    if (legacyScope) parseCardFilters(JSON.stringify({ outputs: { componentScope: legacyScope } }));
  } catch {
    filterError = 'Hay filtros de tarjeta inválidos en el enlace.';
  }
  useEffect(() => {
    if (legacyScope && !filterError) {
      try {
        const next = { ...locals };
        kinds.filter(isHistorical).forEach((id) => {
          next[id] = { ...next[id], componentScope: legacyScope };
        });
        parseCardFilters(JSON.stringify(next));
        updateDetailQuery({ componentScope: null, cardFilters: JSON.stringify(next) });
      } catch {
        /* Keep invalid bookmarks visible; never broaden their scope. */
      }
    }
  }, [legacyScope]);
  const [loaded] = useState(loadLayout);
  const [notice, setNotice] = useState(loaded.notice);
  const [saved, setSaved] = useState<Tile[]>(loaded.tiles);
  const [draft, setDraft] = useState(saved);
  const [editing, setEditing] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [picker, setPicker] = useState<ContainerSelection | null>(null);
  const [pendingFilters, setPendingFilters] = useState<CardFilters>({});
  const [retiredFilters, setRetiredFilters] = useState<Kind[]>([]);
  const tiles = editing ? draft : preset?.tiles || saved;
  const dirty =
    editing &&
    (JSON.stringify(draft) !== JSON.stringify(saved) || Object.keys(pendingFilters).length > 0);
  const release = useDraft(dirty);
  const publication = usePublicationState();
  const queryClient = useQueryClient();
  const options = useQuery({
    queryKey: ['analysis-dashboard-options', calculation],
    queryFn: ({ signal }) =>
      appApi<Options>(
        '/analisis/panel/opciones' +
          (calculation ? '?' + new URLSearchParams({ calculation_id: calculation }) : ''),
        { signal },
      ),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
  });
  useEffect(() => {
    if (!calculation && options.data?.calculation_id) {
      // This response already belongs to the resolved publication. Pinning the URL
      // must not download the same options again under their explicit cache key.
      queryClient.setQueryData(
        ['analysis-dashboard-options', options.data.calculation_id],
        options.data,
        { updatedAt: options.dataUpdatedAt },
      );
      updateDetailQuery({ analysisCalculation: options.data.calculation_id });
    }
  }, [calculation, options.data, options.dataUpdatedAt, queryClient]);
  const latest = publication.data?.publications.preventive_status.calculation_id;
  const maximum = options.data?.max_date;
  let from = '',
    to = '';
  if (period === 'custom') {
    from = params.get('dateFrom') || '';
    to = params.get('dateTo') || '';
  } else if (maximum) {
    to = maximum;
    if (period !== 'all') {
      const [year, month] = maximum.split('-').map(Number);
      const start = new Date(Date.UTC(year, month - (period === '6m' ? 6 : 12), 1));
      from = start.toISOString().slice(0, 10);
    } else from = options.data?.min_date || '';
  }
  const validDates =
    (!from || /^\d{4}-\d{2}-\d{2}$/.test(from)) &&
    (!to || /^\d{4}-\d{2}-\d{2}$/.test(to)) &&
    (!from || !to || from <= to);
  const localFor = (id: Kind): CardFilter =>
    (editing ? pendingFilters[id] : undefined) ||
    locals[id] ||
    (legacyScope && isHistorical(id) ? { componentScope: legacyScope } : {});
  const localCount = kinds.filter((id) =>
    Object.values(localFor(id)).some((v) =>
      Array.isArray(v) ? v.length > 0 : v !== undefined && v !== '',
    ),
  ).length;
  const ready = !!calculation && !!options.data && !options.error && validDates && !filterError;
  const metricKey = (id: Kind) =>
    id === 'evolution'
      ? 'evolutionMetric'
      : id === 'components'
        ? 'componentMetric'
        : id === 'vehicles'
          ? 'vehicleMetric'
          : id + 'Metric';
  const metric = (id: Kind) =>
    params.get(metricKey(id)) === 'cost' ? ('cost' as const) : ('outputs' as const);
  const context = { calculation, site, family, padron, from, to, location, ready };
  function changeLocal(id: Kind, patch: CardFilter | null) {
    if (editing && Object.hasOwn(pendingFilters, id)) {
      setPendingFilters((previous) => ({
        ...previous,
        [id]:
          patch === null
            ? {}
            : Object.fromEntries(
                Object.entries({
                  ...localFor(id),
                  ...patch,
                  ...(extended(id) && !('offset' in patch) ? { offset: 0 } : {}),
                }).filter(([, v]) => v !== undefined),
              ),
      }));
      return;
    }
    const next = { ...locals };
    if (patch === null) delete next[id];
    else
      next[id] = Object.fromEntries(
        Object.entries({
          ...localFor(id),
          ...patch,
          ...(extended(id) && !('offset' in patch) ? { offset: 0 } : {}),
        }).filter(([, v]) => v !== undefined),
      );
    updateDetailQuery({ cardFilters: Object.keys(next).length ? JSON.stringify(next) : null });
  }
  const selected = filterCard ? localFor(filterCard) : {};
  let component = { component: '', system: '' };
  try {
    if (selected.componentScope) {
      const pair = JSON.parse(selected.componentScope);
      component = { component: pair[0], system: pair[1] };
    }
  } catch {
    /* Invalid URLs are shown above. */
  }
  function save(sessionOnly = false) {
    try {
      if (!sessionOnly)
        localStorage.setItem(storageKey, JSON.stringify({ version: 1, widgets: draft }));
      setSaved(structuredClone(draft));
      const viewPatch: Record<string, string | null> = { dashboardView: null };
      if (retiredFilters.length || Object.keys(pendingFilters).length) {
        const next = { ...locals };
        retiredFilters.forEach((id) => {
          if (!draft.some((tile) => tile.id === id)) delete next[id];
        });
        draft.forEach((t) => {
          if (pendingFilters[t.id]) next[t.id] = pendingFilters[t.id];
        });
        viewPatch.cardFilters = Object.keys(next).length ? JSON.stringify(next) : null;
      }
      updateDetailQuery(viewPatch);
      setPendingFilters({});
      setRetiredFilters([]);
      setEditing(false);
      release();
      setSaveError('');
      setNotice(
        sessionOnly ? 'Distribución aplicada durante esta sesión.' : 'Distribución guardada.',
      );
    } catch {
      setSaveError('No se pudo guardar en este navegador.');
    }
  }
  function applyContainer(
    to: Kind,
    allowTypeChange: boolean,
    sessionOnly: boolean,
  ): ContainerSaveError | void {
    if (!picker) return;
    if (filterError)
      return {
        message: 'Revisa los filtros inválidos del enlace antes de cambiar el contenido.',
        sessionAllowed: false,
      };
    let next: Tile[],
      transferred: CardFilter = {},
      removed: string[] = [];
    try {
      if (picker.from) {
        next = replaceContainer(tiles, picker.from, to, allowTypeChange);
        const result = transferFilters(picker.from, to, localFor(picker.from));
        transferred = result.filter;
        removed = result.removed;
      } else {
        if (tiles.some((t) => t.id === to)) throw Error('Este contenido ya está visible.');
        next = [
          ...tiles,
          { ...defaultTile(to), x: 0, y: Math.max(0, ...tiles.map((t) => t.y + t.h)) },
        ];
      }
      // Validate the same persisted schema, including minimums and collisions.
      parseLayout(JSON.stringify({ version: 1, widgets: next }));
    } catch (error) {
      return { message: (error as Error).message, sessionAllowed: false };
    }
    if (editing || preset) {
      setDraft(next);
      if (!editing) setEditing(true);
      setPendingFilters((previous) => {
        const update = { ...previous };
        if (picker.from) delete update[picker.from];
        update[to] = transferred;
        return update;
      });
      if (picker.from) setRetiredFilters((previous) => [...new Set([...previous, picker.from!])]);
      setNotice(
        'Contenido cambiado en el borrador. Guarda la distribución para conservarlo en Mi distribución.',
      );
    } else {
      try {
        if (!sessionOnly)
          localStorage.setItem(storageKey, JSON.stringify({ version: 1, widgets: next }));
      } catch {
        return { message: 'No se pudo guardar el cambio en este navegador.', sessionAllowed: true };
      }
      const updated = { ...locals };
      if (picker.from) delete updated[picker.from];
      // A previously removed card must not silently revive hidden filters.
      delete updated[to];
      if (Object.keys(transferred).length) updated[to] = transferred;
      setSaved(next);
      updateDetailQuery({
        cardFilters: Object.keys(updated).length ? JSON.stringify(updated) : null,
      });
      setNotice(
        (sessionOnly
          ? 'Contenido aplicado solo durante esta sesión.'
          : 'Contenido y distribución guardados.') +
          (removed.length ? ' Filtros no aplicables: ' + removed.join(', ') + '.' : ''),
      );
    }
    setPicker(null);
    requestAnimationFrame(() =>
      document
        .querySelector<HTMLButtonElement>(`[data-widget="${to}"] .dashboard-container-choice`)
        ?.focus(),
    );
  }
  return (
    <section className="analysis-dashboard">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <ChartNoAxesCombined />
          </span>
          <div>
            <h1>Panel de análisis</h1>
            <p>Explora salidas, estado de la flota y necesidades previstas.</p>
          </div>
        </div>
        <div className="header-actions">
          <button
            className="button secondary"
            onClick={() => {
              if (latest && latest !== calculation)
                updateDetailQuery({ analysisCalculation: latest });
              else {
                void options.refetch();
                void queryClient.invalidateQueries({ queryKey: ['analysis-dashboard'] });
              }
            }}
          >
            <RefreshCw size={17} /> Actualizar datos
          </button>
          {!editing && (
            <button
              className="button primary"
              onClick={() => {
                setDraft(structuredClone(tiles));
                setPendingFilters({});
                setRetiredFilters([]);
                setEditing(true);
                setNotice('');
              }}
            >
              Personalizar
            </button>
          )}
        </div>
      </header>
      <div className="dashboard-view-selector">
        <label>
          Vista
          <select
            value={viewId || 'personal'}
            onChange={(event) => {
              const value = event.target.value;
              requestNavigation(() => {
                release();
                setEditing(false);
                setPendingFilters({});
                setRetiredFilters([]);
                setSaveError('');
                setNotice('');
                updateDetailQuery({ dashboardView: value === 'personal' ? null : value });
              });
            }}
          >
            <option value="personal">Mi distribución</option>
            {Object.entries(dashboardViews).map(([id, view]) => (
              <option key={id} value={id}>
                {view.title}
              </option>
            ))}
          </select>
        </label>
        <div>
          <strong>{preset?.title || 'Mi distribución'}</strong>
          <p>
            {preset?.description ||
              'Tu selección de tarjetas y distribución guardada en este navegador.'}
          </p>
          {preset && (
            <small>
              {editing
                ? 'Al guardar, se conservará como Mi distribución.'
                : 'Puedes personalizarla. Tu distribución guardada se conserva hasta que decidas guardar cambios.'}
            </small>
          )}
        </div>
      </div>
      {latest && calculation && latest !== calculation && (
        <p className="notice">
          Hay una publicación más reciente. Actualiza los datos para consultarla.
        </p>
      )}
      {options.error && (
        <>
          <ErrorBox error={options.error} retry={() => void options.refetch()} />
          <button
            className="button secondary"
            onClick={() => updateDetailQuery({ analysisCalculation: null })}
          >
            Abrir versión actual
          </button>
        </>
      )}
      {!validDates && <p role="alert">Revisa las fechas del período.</p>}
      <div className="dashboard-filters">
        <label>
          Período
          <select
            value={period}
            onChange={(e) =>
              updateDetailQuery(
                e.target.value === 'custom'
                  ? { period: 'custom', dateFrom: from, dateTo: to }
                  : { period: e.target.value },
              )
            }
          >
            <option value="12m">Últimos 12 meses</option>
            <option value="6m">Últimos 6 meses</option>
            <option value="all">Todo el histórico</option>
            <option value="custom">Personalizado</option>
          </select>
        </label>
        {period === 'custom' && (
          <>
            <label>
              Desde
              <input
                type="date"
                value={from}
                onChange={(e) => updateDetailQuery({ dateFrom: e.target.value })}
              />
            </label>
            <label>
              Hasta
              <input
                type="date"
                value={to}
                onChange={(e) => updateDetailQuery({ dateTo: e.target.value })}
              />
            </label>
          </>
        )}
        <SiteFilter
          calculation={calculation}
          selected={site}
          options={options.data?.sites || []}
          available={options.data?.sites_available}
          onChange={(values) => updateDetailQuery({ site: values })}
        />
        <MultiSelectFilter
          label="Familia"
          emptyLabel="Todas"
          options={(options.data?.families || []).map((value) => ({ value, label: value }))}
          selected={family}
          onChange={(values) => updateDetailQuery({ family: values })}
        />
        <MultiSelectFilter
          label="Padrón"
          emptyLabel="Todos"
          options={(options.data?.padrones || [])
            .filter((p) => !family.length || family.includes(p.family) || padron.includes(p.padron))
            .map((p) => ({ value: p.padron, label: `${p.padron} · ${p.family}` }))}
          selected={padron}
          onChange={(values) => updateDetailQuery({ padron: values })}
        />
        <button className="button secondary" onClick={() => setBulk(true)}>
          Aplicar componente
        </button>
        <button
          className="text-button"
          onClick={() => {
            updateDetailQuery({
              period: '12m',
              site: null,
              family: null,
              padron: null,
              dateFrom: null,
              dateTo: null,
            });
          }}
        >
          Limpiar
        </button>
      </div>
      <p className="dashboard-context-note">
        Familia y padrón: todas las tarjetas. Período: solo historial. Los estados muestran el corte
        y la demanda su horizonte.
      </p>
      {localCount > 0 && (
        <div className="dashboard-local-summary">
          Hay filtros en {localCount} tarjetas{' '}
          <button
            className="text-button"
            onClick={() => {
              setPendingFilters((previous) =>
                Object.fromEntries(Object.keys(previous).map((id) => [id, {}])),
              );
              updateDetailQuery({ cardFilters: null, componentScope: null });
            }}
          >
            Quitar todos los filtros locales
          </button>
        </div>
      )}
      {filterError && (
        <p role="alert">
          {filterError}{' '}
          <button onClick={() => updateDetailQuery({ cardFilters: null, componentScope: null })}>
            Restablecer filtros de tarjetas
          </button>
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      {editing && (
        <section className="dashboard-editor">
          <div className="header-actions">
            <button className="button primary" onClick={() => save()}>
              Guardar distribución
            </button>
            <button
              className="button secondary"
              onClick={() =>
                requestNavigation(() => {
                  release();
                  setEditing(false);
                  setDraft(saved);
                  setPendingFilters({});
                  setRetiredFilters([]);
                })
              }
            >
              Cancelar
            </button>
            <button
              className="text-button"
              onClick={() => {
                setDraft(structuredClone(initial));
                setPendingFilters({});
                setRetiredFilters([]);
              }}
            >
              Restaurar diseño inicial
            </button>
          </div>
          {saveError && (
            <p role="alert">
              {saveError} <button onClick={() => save(true)}>Aplicar esta sesión</button>
            </p>
          )}
        </section>
      )}
      <AnalysisDashboardGrid
        tiles={tiles}
        editing={editing}
        onChange={setDraft}
        onAddContainer={(type: ContainerType) => setPicker({ from: null, type })}
        onReplaceContainer={(id) => setPicker({ from: id, type: containerType(id) })}
        content={(tile, height) => (
          <AnalysisDashboardCard
            id={tile.id}
            height={height}
            context={context}
            filter={localFor(tile.id)}
            metric={metric(tile.id)}
            view={params.get('evolutionView') === 'line' ? 'line' : 'bars'}
            editFilters={() => setFilterCard(tile.id)}
          />
        )}
        controls={(tile) => (
          <div className="dashboard-tile-tools" onPointerDown={(event) => event.stopPropagation()}>
            {!editing && (
              <button
                className="icon-button dashboard-container-choice"
                aria-label={'Cambiar contenido de ' + titles[tile.id]}
                title={'Cambiar contenido · ' + containerTypes[containerType(tile.id)].singular}
                onClick={() => setPicker({ from: tile.id, type: containerType(tile.id) })}
              >
                <ArrowRightLeft size={16} />
              </button>
            )}
            {['ranking'].includes(catalog[tile.id].source) || tile.id === 'evolution' ? (
              <AnalysisCardControls
                title={titles[tile.id]}
                metric={metric(tile.id)}
                view={
                  tile.id === 'evolution'
                    ? params.get('evolutionView') === 'line'
                      ? 'line'
                      : 'bars'
                    : undefined
                }
                onMetric={(value) => updateDetailQuery({ [metricKey(tile.id)]: value })}
                onView={(value) => updateDetailQuery({ evolutionView: value })}
              />
            ) : null}
            <button
              className="icon-button dashboard-filter-button"
              title={'Filtros de ' + titles[tile.id]}
              aria-label={'Filtros de ' + titles[tile.id]}
              onClick={() => setFilterCard(tile.id)}
            >
              <SlidersHorizontal size={16} />
            </button>
          </div>
        )}
      />
      {picker && (
        <Suspense fallback={<p role="status">Abriendo selector de contenido…</p>}>
          <AnalysisContainerPicker
            selection={picker}
            tiles={tiles}
            filter={picker.from ? localFor(picker.from) : {}}
            onClose={() => setPicker(null)}
            onApply={applyContainer}
          />
        </Suspense>
      )}
      <Modal
        open={filterCard !== null}
        title={filterCard ? 'Filtros de ' + titles[filterCard] : ''}
        description="Alcance de esta tarjeta"
        onClose={() => setFilterCard(null)}
        closeOnOutside
      >
        {filterCard && (
          <div className="dashboard-local-editor">
            <p>Se aplican dentro de las familias y padrones seleccionados.</p>
            {hasComponent(filterCard) && (
              <>
                <HistoricalPicker
                  value={component}
                  options={[{ component: '', system: '' }, ...(options.data?.components || [])]}
                  disabled={options.isPending}
                  emptyLabel="Todos los componentes"
                  searchLabel="Buscar componente"
                  onChange={(item) =>
                    changeLocal(filterCard, {
                      componentScope: item.component
                        ? JSON.stringify([item.component, item.system])
                        : undefined,
                    })
                  }
                />
                <label>
                  Sistema
                  <select
                    value={selected.system === undefined ? '__all' : selected.system}
                    onChange={(e) =>
                      changeLocal(filterCard, {
                        system: e.target.value === '__all' ? undefined : e.target.value,
                      })
                    }
                  >
                    <option value="__all">Todos los sistemas</option>
                    {(options.data?.systems || []).map((s) => (
                      <option key={s} value={s}>
                        {s || 'Sin sistema'}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            )}
            {hasCondition(filterCard) && (
              <label>
                Condición
                <select
                  aria-label="Condición"
                  value={selected.condition || ''}
                  onChange={(e) =>
                    changeLocal(filterCard, { condition: e.target.value || undefined })
                  }
                >
                  <option value="">Todas</option>
                  {(options.data?.conditions || []).filter(Boolean).map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
            )}
            {sourceOf(filterCard) === 'preventive' && (
              <MultiSelectFilter
                label="Estado de MP"
                emptyLabel="Todos"
                options={stateOptions}
                selected={selected.states || []}
                onChange={(states) => changeLocal(filterCard, { states })}
              />
            )}
            {sourceOf(filterCard) === 'parts' && (
              <MultiSelectFilter
                label="Estado del componente"
                emptyLabel="Todos"
                options={(options.data?.part_states || []).map((s) => ({ value: s, label: s }))}
                selected={selected.states || []}
                onChange={(states) => changeLocal(filterCard, { states })}
              />
            )}
            {['repeated', 'cases', 'liquids'].includes(sourceOf(filterCard)) && (
              <>
                <MultiSelectFilter
                  label="Tipo de caso"
                  emptyLabel="Todos"
                  options={(options.data?.case_types || []).map((s) => ({ value: s, label: s }))}
                  selected={selected.caseTypes || []}
                  onChange={(caseTypes) => changeLocal(filterCard, { caseTypes })}
                />
                <MultiSelectFilter
                  label="Severidad"
                  emptyLabel="Todas"
                  options={(options.data?.severities || []).map((s) => ({ value: s, label: s }))}
                  selected={selected.severities || []}
                  onChange={(severities) => changeLocal(filterCard, { severities })}
                />
              </>
            )}
            {['projection', 'demand', 'historical_demand', 'cross', 'cross_parts'].includes(
              sourceOf(filterCard),
            ) && (
              <>
                <label>
                  Horizonte
                  <select
                    aria-label="Horizonte"
                    value={selected.horizon || 90}
                    onChange={(e) =>
                      changeLocal(filterCard, { horizon: Number(e.target.value) as 30 | 60 | 90 })
                    }
                  >
                    {[30, 60, 90].map((d) => (
                      <option value={d} key={d}>
                        Próximos {d} días
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {sourceOf(filterCard) === 'historical_demand' &&
                  filterCard.startsWith('doc_13_') &&
                  !['doc_13_product', 'doc_13_associations'].includes(filterCard)
                    ? 'Unidad del respaldo'
                    : 'Unidad'}
                  <select
                    value={selected.unit === undefined ? '__all' : selected.unit}
                    onChange={(e) =>
                      changeLocal(filterCard, {
                        unit: e.target.value === '__all' ? undefined : e.target.value,
                      })
                    }
                  >
                    <option value="__all">Todas las unidades</option>
                    {[
                      ...new Set([
                        ...(selected.unit ? [selected.unit] : []),
                        ...(sourceOf(filterCard) === 'historical_demand'
                          ? ['UN', 'L', 'GLN', ...(options.data?.output_units || [])]
                          : []),
                        ...(options.data?.projection_units || []),
                      ]),
                    ].map((s) => (
                      <option key={s} value={s}>
                        {s || 'Sin unidad'}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Origen de selección
                  <select
                    value={selected.origin || ''}
                    onChange={(e) =>
                      changeLocal(filterCard, {
                        origin: (e.target.value as CardFilter['origin']) || undefined,
                      })
                    }
                  >
                    <option value="">Todos</option>
                    <option value="padron">Historial del padrón</option>
                    <option value="flota">Historial de la flota</option>
                    <option value="unresolved">Sin selección</option>
                  </select>
                </label>
              </>
            )}
            {extended(filterCard) && (
              <DashboardExtraFilters
                id={filterCard}
                filter={selected}
                calculation={calculation}
                context={context}
                maintenanceTypes={options.data?.maintenance_types || []}
                units={
                  ['cases', 'liquids'].includes(sourceOf(filterCard))
                    ? options.data?.case_units || []
                    : options.data?.output_units || []
                }
                change={(patch) => changeLocal(filterCard, patch)}
              />
            )}
            {catalog[filterCard].source === 'composition' && (
              <p>Esta tarjeta usa únicamente los filtros globales de flota.</p>
            )}
            <div className="header-actions">
              <button className="button secondary" onClick={() => changeLocal(filterCard, null)}>
                Restablecer filtros
              </button>
              {hasComponent(filterCard) && selected.componentScope && (
                <button
                  className="button secondary"
                  onClick={() => {
                    setBulkScope(component);
                    setFilterCard(null);
                    setBulk(true);
                  }}
                >
                  Aplicar a tarjetas compatibles
                </button>
              )}
              <button className="button primary" onClick={() => setFilterCard(null)}>
                Listo
              </button>
            </div>
          </div>
        )}
      </Modal>
      <Modal
        open={bulk}
        title="Aplicar componente a tarjetas compatibles"
        description="Revisa las tarjetas que recibirán el filtro"
        onClose={() => setBulk(false)}
        closeOnOutside
      >
        <div className="dashboard-local-editor">
          <HistoricalPicker
            value={bulkScope}
            options={[{ component: '', system: '' }, ...(options.data?.components || [])]}
            disabled={options.isPending}
            emptyLabel="Todos los componentes"
            searchLabel="Buscar componente"
            onChange={setBulkScope}
          />
          <p>
            Se aplicará a estas {tiles.filter((t) => hasComponent(t.id)).length} tarjetas. Los
            estados de MP y la composición de flota conservan su alcance.
          </p>
          <ul>
            {tiles
              .filter((t) => hasComponent(t.id))
              .map((t) => (
                <li key={t.id}>{titles[t.id]}</li>
              ))}
          </ul>
          <button
            className="button primary"
            onClick={() => {
              const next = { ...locals };
              const pending = { ...pendingFilters };
              tiles
                .filter((t) => hasComponent(t.id))
                .forEach((t) => {
                  const filter = {
                    ...localFor(t.id),
                    componentScope: bulkScope.component
                      ? JSON.stringify([bulkScope.component, bulkScope.system])
                      : undefined,
                  };
                  if (editing && Object.hasOwn(pending, t.id)) pending[t.id] = filter;
                  else next[t.id] = filter;
                });
              setPendingFilters(pending);
              updateDetailQuery({ cardFilters: JSON.stringify(next), componentScope: null });
              setBulk(false);
            }}
          >
            Aplicar a estas tarjetas
          </button>
        </div>
      </Modal>
    </section>
  );
}
