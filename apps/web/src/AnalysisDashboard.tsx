import { lazy, Suspense, useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRightLeft, ChartNoAxesCombined, RefreshCw, SlidersHorizontal } from 'lucide-react';
import { appApi } from './api';
import { useLocation, updateDetailQuery } from './navigation';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import { usePublicationState } from './publicationState';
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
  extended,
  kinds,
  hasComponent,
  isHistorical,
  parseCardFilters,
  type CardFilters,
  type CardFilter,
} from './analysisCardCatalog';
import { AnalysisDashboardGrid } from './AnalysisDashboardGrid';
import { DashboardCardFilterFields, type CardFilterOptions } from './DashboardCardFilterFields';
import { DashboardGlobalFilters, type DashboardFilterOptions } from './DashboardGlobalFilters';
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
type Options = CardFilterOptions &
  DashboardFilterOptions & {
    calculation_id: string;
    min_date: string | null;
    max_date: string | null;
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
  const [draftFilters, setDraftFilters] = useState<CardFilters | null>(null);
  const baseTiles = preset?.tiles || saved;
  const tiles = editing ? draft : baseTiles;
  const currentFilters = draftFilters ?? locals;
  const dirty =
    editing &&
    (JSON.stringify(draft) !== JSON.stringify(baseTiles) ||
      JSON.stringify(currentFilters) !== JSON.stringify(locals));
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
    currentFilters[id] ||
    (draftFilters === null && legacyScope && isHistorical(id)
      ? { componentScope: legacyScope }
      : {});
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
  function filterQuery(filters: CardFilters) {
    return {
      cardFilters: Object.keys(filters).length ? JSON.stringify(filters) : null,
      componentScope: null,
    };
  }
  function applyFilters(filters: CardFilters) {
    if (editing) setDraftFilters(filters);
    else updateDetailQuery(filterQuery(filters));
  }
  function changeLocal(id: Kind, patch: CardFilter | null) {
    const next = { ...currentFilters };
    if (patch === null) delete next[id];
    else {
      next[id] = {
        ...localFor(id),
        ...patch,
        ...(extended(id) && !('offset' in patch) ? { offset: 0 } : {}),
      };
    }
    applyFilters(next);
  }
  function save(sessionOnly = false) {
    try {
      if (!sessionOnly)
        localStorage.setItem(storageKey, JSON.stringify({ version: 1, widgets: draft }));
      setSaved(structuredClone(draft));
      updateDetailQuery({ dashboardView: null, ...(draftFilters && filterQuery(draftFilters)) });
      setDraftFilters(null);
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
    const updated = { ...currentFilters };
    if (picker.from) delete updated[picker.from];
    // A previously removed card must not silently revive hidden filters.
    delete updated[to];
    if (Object.keys(transferred).length) updated[to] = transferred;
    if (editing || preset) {
      setDraft(next);
      if (!editing) setEditing(true);
      setDraftFilters(updated);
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
      setSaved(next);
      applyFilters(updated);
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
                setDraftFilters(null);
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
                setDraftFilters(null);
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
      <DashboardGlobalFilters
        context={context}
        period={period}
        options={options.data}
        onApplyComponent={() => setBulk(true)}
      />
      {localCount > 0 && (
        <div className="dashboard-local-summary">
          Hay filtros en {localCount} tarjetas{' '}
          <button className="text-button" onClick={() => applyFilters({})}>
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
                  setDraftFilters(null);
                })
              }
            >
              Cancelar
            </button>
            <button
              className="text-button"
              onClick={() => {
                setDraft(structuredClone(initial));
                setDraftFilters(null);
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
          <DashboardCardFilterFields
            id={filterCard}
            selected={localFor(filterCard)}
            options={options.data}
            pending={options.isPending}
            context={context}
            change={(patch) => changeLocal(filterCard, patch)}
            onBulk={(scope) => {
              setBulkScope(scope);
              setFilterCard(null);
              setBulk(true);
            }}
            onClose={() => setFilterCard(null)}
          />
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
              const next = { ...currentFilters };
              const componentScope = bulkScope.component
                ? JSON.stringify([bulkScope.component, bulkScope.system])
                : undefined;
              tiles
                .filter((t) => hasComponent(t.id))
                .forEach((t) => {
                  next[t.id] = { ...localFor(t.id), componentScope };
                });
              applyFilters(next);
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
