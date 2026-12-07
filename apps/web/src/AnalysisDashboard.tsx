import { lazy, Suspense, useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRightLeft, ChartNoAxesCombined, RefreshCw, SlidersHorizontal } from 'lucide-react';
import { appApi } from './api';
import { useLocation, updateDetailQuery } from './navigation';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import { usePublicationState } from './publicationState';
import { HistoricalPicker } from './HistoricalPicker';
import { ErrorBox, Modal } from './ui';
import { initial, titles, parseLayout, type Tile, type Kind } from './analysisDashboardLayout';
import { containerType, containerTypes } from './analysisContainers';
import type { ContainerSelection, ContainerSaveError } from './AnalysisContainerPicker';
import { catalog, type CardFilters } from './analysisCardCatalog';
import { AnalysisDashboardGrid } from './AnalysisDashboardGrid';
import { DashboardCardFilterFields, type CardFilterOptions } from './DashboardCardFilterFields';
import { DashboardGlobalFilters, type DashboardFilterOptions } from './DashboardGlobalFilters';
import { AnalysisCardControls } from './AnalysisCardControls';
import { AnalysisDashboardCard, type DashboardContext } from './AnalysisDashboardCard';
import { dashboardViews } from './analysisDashboardViews';
import { outputDatesValid } from './dataOutputsRead';
import {
  activeDashboardFilters,
  bulkDashboardFilters,
  compatibleDashboardTiles,
  dashboardContainerChange,
  dashboardDates,
  dashboardFilterQuery,
  dashboardMetric,
  dashboardMetricKey,
  localDashboardFilter,
  patchDashboardFilter,
  readDashboardBookmark,
  readDashboardFilters,
  type DashboardBookmark,
} from './dashboardWorkspaceModel';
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
function useDashboardFilters(bookmark: DashboardBookmark) {
  const { params, legacyScope } = bookmark;
  const { locals, error } = useMemo(
    () => readDashboardFilters(params, legacyScope),
    [params, legacyScope],
  );
  return { locals, filterError: error };
}

function useDashboardPublication(calculation: string) {
  const publication = usePublicationState();
  const client = useQueryClient();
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
  const incoming = options.data;
  const { dataUpdatedAt } = options;
  useEffect(() => {
    if (calculation || !incoming?.calculation_id) return;
    client.setQueryData(['analysis-dashboard-options', incoming.calculation_id], incoming, {
      updatedAt: dataUpdatedAt,
    });
    updateDetailQuery({ analysisCalculation: incoming.calculation_id });
  }, [calculation, incoming, dataUpdatedAt, client]);
  const latest = publication.data?.publications.preventive_status.calculation_id;
  return { latest, options, client };
}

function refreshDashboard(
  calculation: string,
  { latest, options, client }: ReturnType<typeof useDashboardPublication>,
) {
  if (latest && latest !== calculation) {
    updateDetailQuery({ analysisCalculation: latest });
    return;
  }
  void options.refetch();
  void client.invalidateQueries({ queryKey: ['analysis-dashboard'] });
}

type DashboardFilterDraft = { locals: CardFilters; legacyScope: string | null };

function useDashboardLayoutState(
  locals: CardFilters,
  preset: DashboardBookmark['preset'],
  legacyScope: string | null,
) {
  const [loaded] = useState(loadLayout);
  const [notice, setNotice] = useState(loaded.notice);
  const [saved, setSaved] = useState(loaded.tiles);
  const [draft, setDraft] = useState(saved);
  const [editing, setEditing] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [picker, setPicker] = useState<ContainerSelection | null>(null);
  const [draftFilters, setDraftFilters] = useState<DashboardFilterDraft | null>(null);
  const baseTiles = preset?.tiles || saved;
  const tiles = editing ? draft : baseTiles;
  const savedFilters = { locals, legacyScope };
  const current = draftFilters ?? savedFilters;
  const dirty =
    editing &&
    (JSON.stringify(draft) !== JSON.stringify(baseTiles) ||
      JSON.stringify(current) !== JSON.stringify(savedFilters));
  const release = useDraft(dirty);
  const localFor = (id: Kind) => localDashboardFilter(id, current.locals, current.legacyScope);
  return {
    notice,
    setNotice,
    saved,
    setSaved,
    draft,
    setDraft,
    editing,
    setEditing,
    saveError,
    setSaveError,
    picker,
    setPicker,
    draftFilters,
    setDraftFilters,
    tiles,
    currentFilters: current.locals,
    legacyScope: current.legacyScope,
    release,
    localFor,
    preset,
  };
}

type DashboardLayoutState = ReturnType<typeof useDashboardLayoutState>;

function applyDashboardFilters(
  layout: DashboardLayoutState,
  filters: CardFilters,
  legacyScope = layout.legacyScope,
) {
  if (layout.editing) layout.setDraftFilters({ locals: filters, legacyScope });
  else updateDetailQuery(dashboardFilterQuery(filters, legacyScope));
}

function rememberDashboardLayout(tiles: Tile[], sessionOnly: boolean) {
  if (!sessionOnly)
    localStorage.setItem(storageKey, JSON.stringify({ version: 1, widgets: tiles }));
}

function saveDashboardLayout(layout: DashboardLayoutState, sessionOnly = false) {
  try {
    rememberDashboardLayout(layout.draft, sessionOnly);
    layout.setSaved(structuredClone(layout.draft));
    updateDetailQuery({
      dashboardView: null,
      ...(layout.draftFilters &&
        dashboardFilterQuery(layout.draftFilters.locals, layout.draftFilters.legacyScope)),
    });
    layout.setDraftFilters(null);
    layout.setEditing(false);
    layout.release();
    layout.setSaveError('');
    layout.setNotice(
      sessionOnly ? 'Distribución aplicada durante esta sesión.' : 'Distribución guardada.',
    );
  } catch {
    layout.setSaveError('No se pudo guardar en este navegador.');
  }
}

function startDashboardEditor(layout: DashboardLayoutState, blank: boolean) {
  layout.setDraft(blank ? [] : structuredClone(layout.tiles));
  layout.setDraftFilters(blank ? { locals: {}, legacyScope: null } : null);
  layout.setSaveError('');
  layout.setEditing(true);
  layout.setNotice('');
}

function cancelDashboardEditor(layout: DashboardLayoutState) {
  requestNavigation(() => {
    layout.release();
    layout.setEditing(false);
    layout.setDraft(layout.saved);
    layout.setDraftFilters(null);
  });
}

function switchDashboardView(layout: DashboardLayoutState, value: string) {
  requestNavigation(() => {
    layout.release();
    layout.setEditing(false);
    layout.setDraftFilters(null);
    layout.setSaveError('');
    layout.setNotice('');
    updateDetailQuery({ dashboardView: value === 'personal' ? null : value });
  });
}

function selectDashboardContainer(layout: DashboardLayoutState, id: Kind) {
  layout.setPicker({ from: id, type: containerType(id) });
}

function prepareContainerChange(
  layout: DashboardLayoutState,
  selection: ContainerSelection,
  to: Kind,
  allowTypeChange: boolean,
) {
  try {
    const { from } = selection;
    const local = from ? layout.localFor(from) : {};
    return {
      accepted: true,
      value: dashboardContainerChange(
        layout.tiles,
        layout.currentFilters,
        local,
        from,
        to,
        allowTypeChange,
      ),
    } as const;
  } catch (error) {
    return {
      accepted: false,
      error: { message: (error as Error).message, sessionAllowed: false },
    } as const;
  }
}

type DashboardContainerChange = ReturnType<typeof dashboardContainerChange>;

function storeContainerChange(
  layout: DashboardLayoutState,
  change: DashboardContainerChange,
  sessionOnly: boolean,
): ContainerSaveError | void {
  try {
    rememberDashboardLayout(change.next, sessionOnly);
  } catch {
    return { message: 'No se pudo guardar el cambio en este navegador.', sessionAllowed: true };
  }
  layout.setSaved(change.next);
  applyDashboardFilters(layout, change.updated);
  const availability = sessionOnly
    ? 'Contenido aplicado solo durante esta sesión.'
    : 'Contenido y distribución guardados.';
  const removed = change.removed.length
    ? ' Filtros no aplicables: ' + change.removed.join(', ') + '.'
    : '';
  layout.setNotice(availability + removed);
}

function stageContainerChange(layout: DashboardLayoutState, change: DashboardContainerChange) {
  layout.setDraft(change.next);
  if (!layout.editing) layout.setEditing(true);
  layout.setDraftFilters({ locals: change.updated, legacyScope: layout.legacyScope });
  layout.setNotice(
    'Contenido cambiado en el borrador. Guarda la distribución para conservarlo en Mi distribución.',
  );
}

function applyDashboardContainer(
  layout: DashboardLayoutState,
  filterError: string,
  to: Kind,
  allowTypeChange: boolean,
  sessionOnly: boolean,
): ContainerSaveError | void {
  if (!layout.picker) return;
  if (filterError)
    return {
      message: 'Revisa los filtros inválidos del enlace antes de cambiar el contenido.',
      sessionAllowed: false,
    };
  const selection = prepareContainerChange(layout, layout.picker, to, allowTypeChange);
  if (!selection.accepted) return selection.error;
  if (layout.editing || layout.preset) stageContainerChange(layout, selection.value);
  else {
    const error = storeContainerChange(layout, selection.value, sessionOnly);
    if (error) return error;
  }
  layout.setPicker(null);
  requestAnimationFrame(() =>
    document
      .querySelector<HTMLButtonElement>(`[data-widget="${to}"] .dashboard-container-choice`)
      ?.focus(),
  );
}

function DashboardHeader({
  layout,
  refresh,
}: {
  layout: DashboardLayoutState;
  refresh: () => void;
}) {
  return (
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
        <button className="button secondary" onClick={refresh}>
          <RefreshCw size={17} /> Actualizar datos
        </button>
        {!layout.editing && (
          <>
            {layout.tiles.length > 0 && (
              <button
                className="button secondary"
                onClick={() => startDashboardEditor(layout, false)}
              >
                Editar distribución
              </button>
            )}
            <button className="button primary" onClick={() => startDashboardEditor(layout, true)}>
              Personalizar
            </button>
          </>
        )}
      </div>
    </header>
  );
}

function DashboardViewSelector({
  bookmark,
  layout,
}: {
  bookmark: DashboardBookmark;
  layout: DashboardLayoutState;
}) {
  const { preset, viewId } = bookmark;
  return (
    <div className="dashboard-view-selector">
      <label>
        Vista
        <select
          value={viewId || 'personal'}
          onChange={(event) => switchDashboardView(layout, event.target.value)}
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
            {layout.editing
              ? 'Al guardar, se conservará como Mi distribución.'
              : 'Puedes editar esta plantilla y guardarla como Mi distribución.'}
          </small>
        )}
      </div>
    </div>
  );
}

type DashboardPublication = ReturnType<typeof useDashboardPublication>;
type OptionsQuery = DashboardPublication['options'];

function DashboardPublicationStatus({
  calculation,
  latest,
  options,
  validDates,
}: {
  calculation: string;
  latest?: string | null;
  options: OptionsQuery;
  validDates: boolean;
}) {
  return (
    <>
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
    </>
  );
}

function LocalFilterStatus({
  layout,
  filterError,
}: {
  layout: DashboardLayoutState;
  filterError: string;
}) {
  const localCount = activeDashboardFilters(layout.localFor);
  return (
    <>
      {localCount > 0 && (
        <div className="dashboard-local-summary">
          Hay filtros en {localCount} tarjetas{' '}
          <button className="text-button" onClick={() => applyDashboardFilters(layout, {}, null)}>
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
    </>
  );
}

function DashboardEditor({ layout }: { layout: DashboardLayoutState }) {
  if (!layout.editing) return null;
  return (
    <section className="dashboard-editor">
      <div className="header-actions">
        <button className="button primary" onClick={() => saveDashboardLayout(layout)}>
          Guardar distribución
        </button>
        <button className="button secondary" onClick={() => cancelDashboardEditor(layout)}>
          Cancelar
        </button>
        <button
          className="text-button"
          onClick={() => {
            layout.setDraft(structuredClone(initial));
            layout.setDraftFilters(null);
          }}
        >
          Restaurar diseño inicial
        </button>
      </div>
      {layout.saveError && (
        <p role="alert">
          {layout.saveError}{' '}
          <button onClick={() => saveDashboardLayout(layout, true)}>Aplicar esta sesión</button>
        </p>
      )}
    </section>
  );
}

function DashboardTileControls({
  id,
  layout,
  params,
  evolutionView,
  edit,
}: {
  id: Kind;
  layout: DashboardLayoutState;
  params: URLSearchParams;
  evolutionView: 'bars' | 'line';
  edit: (id: Kind) => void;
}) {
  const showMetrics = catalog[id].source === 'ranking' || id === 'evolution';
  return (
    <div className="dashboard-tile-tools" onPointerDown={(event) => event.stopPropagation()}>
      {!layout.editing && (
        <button
          className="icon-button dashboard-container-choice"
          aria-label={'Cambiar contenido de ' + titles[id]}
          title={'Cambiar contenido · ' + containerTypes[containerType(id)].singular}
          onClick={() => selectDashboardContainer(layout, id)}
        >
          <ArrowRightLeft size={16} />
        </button>
      )}
      {showMetrics && (
        <AnalysisCardControls
          title={titles[id]}
          metric={dashboardMetric(params, id)}
          view={id === 'evolution' ? evolutionView : undefined}
          onMetric={(value) => updateDetailQuery({ [dashboardMetricKey(id)]: value })}
          onView={(value) => updateDetailQuery({ evolutionView: value })}
        />
      )}
      <button
        className="icon-button dashboard-filter-button"
        title={'Filtros de ' + titles[id]}
        aria-label={'Filtros de ' + titles[id]}
        onClick={() => edit(id)}
      >
        <SlidersHorizontal size={16} />
      </button>
    </div>
  );
}

function DashboardWorkspaceGrid({
  layout,
  context,
  params,
  edit,
}: {
  layout: DashboardLayoutState;
  context: DashboardContext;
  params: URLSearchParams;
  edit: (id: Kind) => void;
}) {
  const evolutionView = params.get('evolutionView') === 'line' ? 'line' : 'bars';
  return (
    <AnalysisDashboardGrid
      tiles={layout.tiles}
      editing={layout.editing}
      onChange={layout.setDraft}
      onAddContainer={() => layout.setPicker({ from: null, type: 'indicator' })}
      onReplaceContainer={(id) => selectDashboardContainer(layout, id)}
      content={(tile, height) => (
        <AnalysisDashboardCard
          id={tile.id}
          height={height}
          context={context}
          filter={layout.localFor(tile.id)}
          metric={dashboardMetric(params, tile.id)}
          view={evolutionView}
          editFilters={() => edit(tile.id)}
        />
      )}
      controls={(tile) => (
        <DashboardTileControls
          id={tile.id}
          layout={layout}
          params={params}
          evolutionView={evolutionView}
          edit={edit}
        />
      )}
    />
  );
}

function DashboardContainerDialog({
  layout,
  filterError,
}: {
  layout: DashboardLayoutState;
  filterError: string;
}) {
  const { picker } = layout;
  if (!picker) return null;
  return (
    <Suspense fallback={<p role="status">Abriendo selector de contenido…</p>}>
      <AnalysisContainerPicker
        selection={picker}
        tiles={layout.tiles}
        filter={picker.from ? layout.localFor(picker.from) : {}}
        onClose={() => layout.setPicker(null)}
        onApply={(to, allowTypeChange, sessionOnly) =>
          applyDashboardContainer(layout, filterError, to, allowTypeChange, sessionOnly)
        }
      />
    </Suspense>
  );
}

type BulkScope = { component: string; system: string };

function DashboardLocalDialog({
  filterCard,
  onClose,
  onBulk,
  options,
  context,
  layout,
}: {
  filterCard: Kind | null;
  onClose: () => void;
  onBulk: (scope: BulkScope) => void;
  options: OptionsQuery;
  context: DashboardContext;
  layout: DashboardLayoutState;
}) {
  return (
    <Modal
      open={filterCard !== null}
      title={filterCard ? 'Filtros de ' + titles[filterCard] : ''}
      description="Alcance de esta tarjeta"
      onClose={onClose}
      closeOnOutside
    >
      {filterCard && (
        <DashboardCardFilterFields
          id={filterCard}
          selected={layout.localFor(filterCard)}
          options={options.data}
          pending={options.isPending}
          context={context}
          change={(patch) =>
            applyDashboardFilters(
              layout,
              patchDashboardFilter(
                layout.currentFilters,
                filterCard,
                layout.localFor(filterCard),
                patch,
                layout.legacyScope,
              ),
            )
          }
          onBulk={onBulk}
          onClose={onClose}
        />
      )}
    </Modal>
  );
}

function DashboardBulkDialog({
  open,
  onClose,
  scope,
  onChange,
  options,
  layout,
}: {
  open: boolean;
  onClose: () => void;
  scope: BulkScope;
  onChange: (value: BulkScope) => void;
  options: OptionsQuery;
  layout: DashboardLayoutState;
}) {
  const { tiles, currentFilters, localFor } = layout;
  const available = options.data?.components;
  const choices = useMemo(() => [{ component: '', system: '' }, ...(available || [])], [available]);
  const compatible = useMemo(() => compatibleDashboardTiles(tiles), [tiles]);
  function apply() {
    applyDashboardFilters(
      layout,
      bulkDashboardFilters(compatible, currentFilters, localFor, scope),
    );
    onClose();
  }
  return (
    <Modal
      open={open}
      title="Aplicar componente a tarjetas compatibles"
      description="Revisa las tarjetas que recibirán el filtro"
      onClose={onClose}
      closeOnOutside
    >
      <div className="dashboard-local-editor">
        <HistoricalPicker
          value={scope}
          options={choices}
          disabled={options.isPending}
          emptyLabel="Todos los componentes"
          searchLabel="Buscar componente"
          onChange={onChange}
        />
        <p>
          Se aplicará a estas {compatible.length} tarjetas. Los estados de MP y la composición de
          flota conservan su alcance.
        </p>
        <ul>
          {compatible.map(({ id }) => (
            <li key={id}>{titles[id]}</li>
          ))}
        </ul>
        <button className="button primary" onClick={apply}>
          Aplicar a estas tarjetas
        </button>
      </div>
    </Modal>
  );
}

export default function AnalysisDashboard() {
  const location = useLocation();
  const bookmark = useMemo(
    () => readDashboardBookmark(new URL(location, window.location.origin).searchParams),
    [location],
  );
  const { calculation, site, family, padron, preset, params, period, legacyScope } = bookmark;
  const { locals, filterError } = useDashboardFilters(bookmark);
  const layout = useDashboardLayoutState(locals, preset, legacyScope);
  const publication = useDashboardPublication(calculation);
  const { options } = publication;
  const { from, to } = dashboardDates(bookmark, options.data);
  const validDates = outputDatesValid(from, to);
  const ready = !!calculation && !!options.data && !options.error && validDates && !filterError;
  const context: DashboardContext = {
    calculation,
    site,
    family,
    padron,
    from,
    to,
    location,
    ready,
  };
  const [filterCard, setFilterCard] = useState<Kind | null>(null);
  const [bulk, setBulk] = useState(false);
  const [bulkScope, setBulkScope] = useState({ component: '', system: '' });
  function openBulk(scope: BulkScope) {
    setBulkScope(scope);
    setFilterCard(null);
    setBulk(true);
  }
  return (
    <section className="analysis-dashboard">
      <DashboardHeader layout={layout} refresh={() => refreshDashboard(calculation, publication)} />
      <DashboardViewSelector bookmark={bookmark} layout={layout} />
      <DashboardPublicationStatus
        calculation={calculation}
        latest={publication.latest}
        options={options}
        validDates={validDates}
      />
      <DashboardGlobalFilters
        context={context}
        period={period}
        options={options.data}
        onApplyComponent={() => setBulk(true)}
      />
      <LocalFilterStatus layout={layout} filterError={filterError} />
      {layout.notice && <p role="status">{layout.notice}</p>}
      <DashboardEditor layout={layout} />
      <DashboardWorkspaceGrid
        layout={layout}
        context={context}
        params={params}
        edit={setFilterCard}
      />
      <DashboardContainerDialog layout={layout} filterError={filterError} />
      <DashboardLocalDialog
        filterCard={filterCard}
        onClose={() => setFilterCard(null)}
        onBulk={openBulk}
        options={options}
        context={context}
        layout={layout}
      />
      <DashboardBulkDialog
        open={bulk}
        onClose={() => setBulk(false)}
        scope={bulkScope}
        onChange={setBulkScope}
        options={options}
        layout={layout}
      />
    </section>
  );
}
