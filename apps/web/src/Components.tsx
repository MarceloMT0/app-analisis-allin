import './styles/component-workspace.css';
import { CurrentCodeConfiguration, currentFrequency } from './CurrentCodeConfiguration';
import { FilterToolbar } from './FilterToolbar';
import { ComponentWorkspace } from './ComponentWorkspace';
import { CodeActivityDialog } from './CodeActivity';
import {
  CodeCompatibilityDialog,
  CodeCompatibilitySummary,
  useComponentCompatibility,
} from './TechnicalCompatibility';
import { SummaryStrip } from './Visuals';
import { clearViewState, resolveRoute, useLocation, useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams } from './queryFilters';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowLeftRight,
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock3,
  History,
  Info,
  LoaderCircle,
  Plus,
  RotateCcw,
  Search,
  Tag,
  X,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import {
  ApiError,
  api,
  date,
  number,
  type ComponentDetail,
  type ComponentHistory,
  type ComponentItem,
  type ComponentPanel,
  type ComponentStatus,
  type ControlledComponentPanel,
  type FamilyPlanComponentActivity,
  type FamilyPlanPanel,
  type FamilyPlanSequenceStep,
} from './api';
import { DetailTabs, Empty, ErrorBox, Modal } from './ui';

type View = 'components' | 'plans' | 'pending' | 'history';
type ComponentMode = 'controlled' | 'catalog';

const statusLabels: Record<ComponentStatus, string> = {
  correct: 'Correcto',
  pending: 'Pendiente',
  conflict: 'Conflicto',
  unclassified: 'Sin clasificar',
  corrected: 'Corregido',
};

function sentenceCase(value: string) {
  const normalized = value.trim();
  return normalized
    ? normalized.charAt(0).toLocaleUpperCase('es') + normalized.slice(1).toLocaleLowerCase('es')
    : '';
}

function StatusPill({ status }: { status: ComponentStatus }) {
  return <span className={`component-status ${status}`}>{statusLabels[status]}</span>;
}

type FamilyPlanActivityRole = FamilyPlanComponentActivity['activity_role'];

interface FamilyPlanActivityGroup {
  id: string;
  activity: string;
  role: FamilyPlanActivityRole;
  items: FamilyPlanComponentActivity[];
  maintenanceTypes: string[];
}

function groupFamilyPlanActivities(items: FamilyPlanComponentActivity[]) {
  const grouped = new Map<string, FamilyPlanActivityGroup>();
  for (const item of items) {
    const normalizedActivity = item.activity.trim().toLocaleUpperCase('es');
    const id = normalizedActivity;
    const group = grouped.get(id);
    if (group) {
      group.items.push(item);
      if (
        item.activity_role === 'change' ||
        (item.activity_role === 'review' && group.role === 'other')
      ) {
        group.role = item.activity_role;
      }
      group.maintenanceTypes = Array.from(
        new Set([...group.maintenanceTypes, ...item.maintenance_types]),
      );
    } else {
      grouped.set(id, {
        id,
        activity: item.activity,
        role: item.activity_role,
        items: [item],
        maintenanceTypes: [...item.maintenance_types],
      });
    }
  }
  const roleOrder: Record<FamilyPlanActivityRole, number> = { change: 0, review: 1, other: 2 };
  return Array.from(grouped.values()).sort(
    (left, right) =>
      roleOrder[left.role] - roleOrder[right.role] ||
      right.items.length - left.items.length ||
      left.activity.localeCompare(right.activity, 'es'),
  );
}

export function Components({ onSaved }: { onSaved: (message: string) => void }) {
  const client = useQueryClient();
  const route = resolveRoute(useLocation());
  const view: View =
    route.view?.[0] === 'planes'
      ? 'plans'
      : route.view?.[0] === 'pendientes'
        ? 'pending'
        : route.view?.[0] === 'historial'
          ? 'history'
          : 'components';
  const mode: ComponentMode = route.view?.[0] === 'codigos' ? 'catalog' : 'controlled';
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [component, setComponent] = useViewState<string[]>('component', []);
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [status, setStatus] = useViewState<string[]>('status', []);
  const [activity, setActivity] = useViewState('activity', 'active');
  const [sort, setSort] = useViewState(
    'sort',
    view === 'pending' ? 'status' : mode === 'catalog' ? 'code_asc' : 'component_asc',
  );
  const [offset, setOffset] = useViewState('offset', 0);
  const [planFamily, setPlanFamily] = useViewState('planFamily', '');
  const [planMp, setPlanMp] = useViewState('planMp', '');
  const [selectedCode, setSelectedCode] = useViewState<string | null>('edit_code', null);
  const [selectedComponent, setSelectedComponent] = useViewState<string | null>(
    'edit_component',
    null,
  );
  const [selectedSequence, setSelectedSequence] = useState<{
    family: string;
    vehicleCount: number;
    step: FamilyPlanSequenceStep;
  } | null>(null);

  useEffect(() => {
    setSelectedSequence(null);
  }, [route.base]);

  useEffect(() => {
    const timeout = window.setTimeout(() => setDebouncedQuery(query), 300);
    return () => window.clearTimeout(timeout);
  }, [query]);

  const params = queryParams({
    sort,
    offset: String(offset),
    limit: view === 'pending' ? '30' : '50',
  });
  if (debouncedQuery) params.set('query', debouncedQuery);
  params.set('activity', activity);
  component.forEach((value) => params.append('component', value));
  system.forEach((value) => params.append('system', value));
  family.forEach((value) => params.append('family', value));
  const pendingStatuses = ['pending', 'conflict', 'unclassified'];
  const selectedPendingStatuses = status.filter((value) => pendingStatuses.includes(value));
  const requestedStatuses =
    view === 'pending'
      ? selectedPendingStatuses.length
        ? selectedPendingStatuses
        : pendingStatuses
      : status;
  requestedStatuses.forEach((value) => params.append('status', value));
  const panel = useQuery({
    queryKey: [
      'components',
      debouncedQuery,
      component,
      system,
      family,
      status,
      activity,
      sort,
      offset,
      view,
    ],
    queryFn: ({ signal }) => api<ComponentPanel>(`/componentes?${params}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled: view === 'pending' || (view === 'components' && mode === 'catalog'),
  });
  const controlledParams = queryParams({
    sort: sort.startsWith('component') || sort === 'codes_desc' ? sort : 'component_asc',
    offset: String(offset),
    limit: '50',
  });
  if (debouncedQuery) controlledParams.set('query', debouncedQuery);
  system.forEach((value) => controlledParams.append('system', value));
  family.forEach((value) => controlledParams.append('family', value));
  const controlledPanel = useQuery({
    queryKey: ['controlled-components', debouncedQuery, system, family, sort, offset],
    queryFn: ({ signal }) =>
      api<ControlledComponentPanel>(`/componentes/agrupados?${controlledParams}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled: view === 'components' && mode === 'controlled',
  });
  const planParams = queryParams();
  if (planFamily) planParams.set('family', planFamily);
  const planPanel = useQuery({
    queryKey: ['component-family-plans', planFamily],
    queryFn: ({ signal }) =>
      api<FamilyPlanPanel>(`/componentes/planes?${planParams.toString()}`, { signal }),
    enabled: view === 'plans',
  });
  const history = useQuery({
    queryKey: ['components-history'],
    queryFn: ({ signal }) => api<ComponentHistory[]>('/componentes/historial', { signal }),
    enabled: view === 'history',
  });

  function clearFilters() {
    setQuery('');
    setActivity('active');
    setComponent([]);
    setSystem([]);
    setFamily([]);
    setStatus([]);
    setSort(view === 'pending' ? 'status' : mode === 'controlled' ? 'component_asc' : 'code_asc');
    setOffset(0);
  }

  const visibleItems =
    view === 'pending'
      ? panel.data?.items.filter((item) =>
          ['pending', 'conflict', 'unclassified'].includes(item.status),
        )
      : panel.data?.items;
  const controlledSearching = query !== debouncedQuery || controlledPanel.isFetching;
  const catalogSearching = query !== debouncedQuery || panel.isFetching;
  const activeSearching = mode === 'controlled' ? controlledSearching : catalogSearching;

  return (
    <section className="components-view" aria-label="Gestión de componentes">
      {view === 'components' && (
        <div className="component-section">
          {mode === 'controlled' ? (
            <>
              <ControlledComponentFilters
                data={controlledPanel.data}
                query={query}
                setQuery={setQuery}
                system={system}
                setSystem={setSystem}
                family={family}
                setFamily={setFamily}
                sort={sort}
                setSort={setSort}
                clear={clearFilters}
                resetOffset={() => setOffset(0)}
                searching={controlledSearching}
              />
              <ComponentSearchRegion searching={controlledSearching}>
                <ControlledComponentResults panel={controlledPanel} open={setSelectedComponent} />
              </ComponentSearchRegion>
            </>
          ) : (
            <>
              <ComponentFilters
                data={panel.data}
                query={query}
                setQuery={setQuery}
                component={component}
                setComponent={setComponent}
                system={system}
                setSystem={setSystem}
                family={family}
                setFamily={setFamily}
                status={status}
                setStatus={setStatus}
                sort={sort}
                setSort={setSort}
                clear={clearFilters}
                resetOffset={() => setOffset(0)}
                searching={catalogSearching}
              />
              <ComponentSearchRegion searching={catalogSearching}>
                <label className="cw-inactive-filter">
                  <input
                    type="checkbox"
                    checked={activity === 'all'}
                    onChange={(e) => {
                      setActivity(e.target.checked ? 'all' : 'active');
                      setOffset(0);
                    }}
                  />
                  Ver inactivos
                </label>
                <ComponentResults
                  panel={panel}
                  items={visibleItems}
                  open={setSelectedCode}
                  emptyTitle="No encontramos componentes"
                />
              </ComponentSearchRegion>
            </>
          )}
          {(mode === 'controlled' ? controlledPanel.data : panel.data) && (
            <div className="pagination component-pagination">
              <span>
                {activeSearching
                  ? 'Buscando…'
                  : (mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)
                    ? `${offset + 1}–${Math.min(offset + 50, mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)} de ${number(mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)}`
                    : '0 resultados'}
              </span>
              <div>
                <button
                  className="button secondary"
                  disabled={activeSearching || offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - 50))}
                >
                  <ChevronLeft size={16} /> Anterior
                </button>
                <button
                  className="button secondary"
                  disabled={
                    activeSearching ||
                    offset + 50 >=
                      (mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)
                  }
                  onClick={() => setOffset(offset + 50)}
                >
                  Siguiente <ChevronRight size={16} />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {view === 'plans' && (
        <FamilyPlanView
          panel={planPanel}
          selectedFamily={planFamily}
          selectedMp={planMp}
          setFamily={(value) => {
            setPlanFamily(value);
            setPlanMp('');
            clearViewState(['activitySearch', 'activityRole', 'activityMp', 'activity']);
          }}
          setMp={setPlanMp}
          editInterval={(step) =>
            setSelectedSequence({
              family: planPanel.data?.family ?? '',
              vehicleCount: planPanel.data?.vehicle_count ?? 0,
              step,
            })
          }
        />
      )}

      {view === 'pending' && (
        <div className="component-section">
          <div className="component-section-heading">
            <div>
              <h2>Pendientes por revisar</h2>
              <p>Casos que necesitan clasificación o una frecuencia válida.</p>
            </div>
          </div>
          {panel.data && (
            <SummaryStrip
              label="Resumen de componentes"
              items={[
                {
                  label: 'por revisar',
                  icon: AlertTriangle,
                  value: number(panel.data.review_total),
                  tone: 'attention',
                },
                {
                  label: 'sin clasificar',
                  icon: Tag,
                  value: number(panel.data.unclassified_total),
                },
                {
                  label: 'con conflicto',
                  icon: ArrowLeftRight,
                  value: number(panel.data.conflict_total),
                  tone: 'attention',
                },
                { label: 'corregidos', icon: Check, value: number(panel.data.corrected_total) },
              ]}
            />
          )}
          <ComponentFilters
            data={panel.data}
            query={query}
            setQuery={setQuery}
            component={component}
            setComponent={setComponent}
            system={system}
            setSystem={setSystem}
            family={family}
            setFamily={setFamily}
            status={status}
            setStatus={setStatus}
            sort={sort}
            setSort={setSort}
            clear={clearFilters}
            resetOffset={() => setOffset(0)}
            pendingOnly
            searching={catalogSearching}
          />
          <ComponentSearchRegion searching={catalogSearching} label="Cargando pendientes…">
            <ComponentResults
              panel={panel}
              items={visibleItems}
              open={setSelectedCode}
              emptyTitle="No hay pendientes con estos filtros"
            />
          </ComponentSearchRegion>
        </div>
      )}

      {view === 'history' && (
        <ComponentHistoryView
          history={history.data}
          error={history.error}
          pending={history.isPending}
          retry={() => void history.refetch()}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
          }}
        />
      )}

      {selectedCode && (
        <ComponentEditor
          code={selectedCode}
          panel={panel.data}
          onClose={() => setSelectedCode(null)}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
            void client.invalidateQueries({ queryKey: ['components-history'] });
            void client.invalidateQueries({ queryKey: ['component-detail', selectedCode] });
            void client.invalidateQueries({ queryKey: ['controlled-component-detail'] });
            void client.invalidateQueries({ queryKey: ['controlled-components'] });
            void client.invalidateQueries({ queryKey: ['compatibility'] });
          }}
        />
      )}
      {selectedComponent && (
        <ComponentWorkspace
          component={selectedComponent}
          onRenamed={setSelectedComponent}
          onCode={setSelectedCode}
          panel={controlledPanel.data}
          onClose={() => setSelectedComponent(null)}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
            void client.invalidateQueries({ queryKey: ['controlled-components'] });
            void client.invalidateQueries({ queryKey: ['component-family-plans'] });
            void client.invalidateQueries({ queryKey: ['components-history'] });
          }}
        />
      )}
      {selectedSequence && (
        <SequenceIntervalEditor
          {...selectedSequence}
          onClose={() => setSelectedSequence(null)}
          onSaved={(message) => {
            onSaved(message);
            setSelectedSequence(null);
            void client.invalidateQueries({ queryKey: ['component-family-plans'] });
          }}
        />
      )}
    </section>
  );
}

function PlanSubstituteEditor({ part }: { part: FamilyPlanComponentActivity['parts'][number] }) {
  const client = useQueryClient();
  const [codes, setCodes] = useState<string[]>(part.associated_codes ?? []);
  const [newCode, setNewCode] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [saved, setSaved] = useState(false);
  const currentCodes = part.associated_codes ?? [];
  const changed = [...codes].sort().join('|') !== [...currentCodes].sort().join('|');

  useEffect(() => {
    setCodes(part.associated_codes ?? []);
    setSaved(false);
  }, [part.associated_codes, part.substitution_version]);

  const save = useMutation({
    mutationFn: () =>
      api(`/componentes/planes/sustitutos`, {
        method: 'POST',
        body: JSON.stringify({
          primary_code: part.code,
          substitute_codes: codes,
          expected_version: part.substitution_version ?? null,
        }),
      }),
    onSuccess: () => {
      setError(null);
      setSaved(true);
      void client.invalidateQueries({ queryKey: ['component-family-plans'] });
    },
    onError: (value) => setError(value as Error),
  });

  function addCode() {
    const value = newCode.trim().toUpperCase();
    if (!value || value === part.code || codes.includes(value)) {
      setError(
        new ApiError('Indica un código distinto del principal y de los sustitutos existentes.'),
      );
      return;
    }
    setCodes((current) => [...current, value].sort());
    setNewCode('');
    setError(null);
    setSaved(false);
  }

  return (
    <div className="family-plan-substitute-editor">
      <strong>{sentenceCase(part.component)}</strong>
      <div className="family-plan-primary-code">
        <small>Código principal</small>
        <span>{part.code}</span>
        {part.is_active === false && <span className="cw-use-badge">Inactivo</span>}
      </div>
      <span className="family-plan-substitute-label">Sustitutos compatibles</span>
      {codes.length ? (
        <div className="family-plan-substitute-list">
          {codes.map((code) => (
            <span key={code} className="family-plan-substitute-code">
              {code}
              {part.inactive_associated_codes?.includes(code) && <small>Inactivo</small>}
              <button
                type="button"
                aria-label={`Quitar sustituto ${code}`}
                onClick={() => {
                  setCodes((current) => current.filter((value) => value !== code));
                  setSaved(false);
                }}
                disabled={save.isPending}
              >
                <X size={13} />
              </button>
            </span>
          ))}
        </div>
      ) : (
        <small>Sin sustitutos registrados.</small>
      )}
      <div className="family-plan-substitute-add">
        <input
          aria-label={`Código ERP sustituto de ${part.code}`}
          value={newCode}
          onChange={(event) => setNewCode(event.target.value.toUpperCase())}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              addCode();
            }
          }}
          placeholder="Código ERP"
        />
        <button
          className="button secondary"
          type="button"
          onClick={addCode}
          disabled={save.isPending}
        >
          <Plus size={14} /> Agregar
        </button>
      </div>
      {error && <ErrorBox error={error} />}
      {saved && <small className="family-plan-substitute-saved">Sustitutos guardados.</small>}
      {changed && (
        <button
          className="button primary family-plan-substitute-save"
          type="button"
          onClick={() => save.mutate()}
          disabled={save.isPending}
        >
          {save.isPending ? 'Guardando…' : 'Guardar sustitutos'}
        </button>
      )}
    </div>
  );
}

function FamilyPlanView({
  panel,
  selectedFamily,
  selectedMp,
  setFamily,
  setMp,
  editInterval,
}: {
  panel: UseQueryResult<FamilyPlanPanel, Error>;
  selectedFamily: string;
  selectedMp: string;
  setFamily: (value: string) => void;
  setMp: (value: string) => void;
  editInterval: (step: FamilyPlanSequenceStep) => void;
}) {
  const [search, setSearch] = useViewState('activitySearch', '');
  const [roleFilter, setRoleFilter] = useViewState<string[]>('activityRole', []);
  const [mpFilter, setMpFilter] = useViewState<string[]>('activityMp', []);
  const [selectedActivityId, setSelectedActivityId] = useViewState('activity', '');

  if (panel.error)
    return (
      <div className="component-section">
        <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
      </div>
    );
  if (panel.isPending)
    return (
      <div className="component-section">
        <Empty title="Cargando plan por familia…" />
      </div>
    );
  if (!panel.data?.families.length)
    return (
      <div className="component-section">
        <Empty title="No hay componentes de cambio en el plan activo" />
      </div>
    );

  const activeMp =
    selectedMp ||
    panel.data.sequence_steps[0]?.current_maintenance ||
    panel.data.special_maintenances[0]?.special_maintenance ||
    panel.data.maintenance_types.find((mp) => mp !== 'MP0') ||
    '';
  const groupedActivities = groupFamilyPlanActivities(panel.data.activities);
  const normalizedSearch = search.trim().toLocaleLowerCase('es');
  const visibleActivities = groupedActivities.filter(
    (group) =>
      (!roleFilter.length || roleFilter.includes(group.role)) &&
      (!mpFilter.length || mpFilter.some((mp) => group.maintenanceTypes.includes(mp))) &&
      (!normalizedSearch ||
        [
          group.activity,
          ...group.items.flatMap((item) => [
            item.component,
            ...item.codes,
            ...(item.parts ?? []).flatMap((part) => [
              part.description,
              ...(part.associated_codes ?? []),
            ]),
          ]),
        ].some((value) => value.toLocaleLowerCase('es').includes(normalizedSearch))),
  );
  const selectedActivity = visibleActivities.find((group) => group.id === selectedActivityId);
  const roleLabels: Record<FamilyPlanActivityRole, string> = {
    change: 'Cambio',
    review: 'Inspección',
    other: 'Otro trabajo',
  };
  const lastSequenceStep = panel.data.sequence_steps.at(-1);
  return (
    <div className="component-section family-plan-view">
      <div className="component-section-heading family-plan-heading">
        <div>
          <span className="section-eyebrow">PLAN PREVENTIVO</span>
          <h2>Plan de mantenimiento por kilometraje</h2>
          <p>
            Familia: <strong>{panel.data.family}</strong>
            <span> · {number(panel.data.vehicle_count)} vehículos</span>
          </p>
        </div>
        <label>
          Familia
          <select
            value={selectedFamily || panel.data.family}
            onChange={(event) => setFamily(event.target.value)}
          >
            {panel.data.families.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
      </div>

      <section className="family-plan-flow" aria-labelledby="family-plan-flow-title">
        <div className="family-plan-block-heading">
          <h3 id="family-plan-flow-title">Cómo avanza el plan</h3>
        </div>
        {panel.data.sequence_steps.length ? (
          <div className="family-plan-sequence" aria-label="Secuencia ordinaria de mantenimientos">
            {panel.data.sequence_steps.map((step) => (
              <div
                className="family-plan-sequence-step"
                key={`${step.current_maintenance}-${step.next_maintenance}`}
              >
                <button
                  className={`family-plan-node ${activeMp === step.current_maintenance ? 'selected' : ''}`}
                  onClick={() => setMp(step.current_maintenance)}
                >
                  {step.current_maintenance}
                </button>
                <span className="family-plan-transition">
                  <button
                    className={`family-plan-interval-button ${step.override_version ? 'overridden' : ''}`}
                    type="button"
                    aria-label={`Editar recorrido de ${step.current_maintenance} a ${step.next_maintenance}`}
                    onClick={() => editInterval(step)}
                  >
                    <strong>{number(step.interval_km)} km</strong>
                    <small>{step.override_version ? 'Modificado' : 'Editar'}</small>
                  </button>
                  <i aria-hidden="true">→</i>
                </span>
              </div>
            ))}
            {lastSequenceStep && (
              <button
                className="family-plan-node family-plan-cycle-return"
                aria-label={`El ciclo vuelve a ${lastSequenceStep.next_maintenance}`}
                onClick={() => setMp(lastSequenceStep.next_maintenance)}
              >
                {lastSequenceStep.next_maintenance}
              </button>
            )}
          </div>
        ) : (
          <p className="family-plan-missing">
            Esta familia no tiene una secuencia ordinaria válida.
          </p>
        )}
        {!!panel.data.sequence_steps.length && (
          <p className="family-plan-cycle-help">
            El ciclo vuelve a {lastSequenceStep?.next_maintenance} y continúa siguiendo el
            kilometraje indicado entre mantenimientos.
          </p>
        )}
      </section>

      {!!panel.data.special_maintenances.length && (
        <section className="family-plan-specials" aria-labelledby="family-plan-specials-title">
          <h3 id="family-plan-specials-title">Mantenimientos extraordinarios</h3>
          <div className="family-plan-special-list">
            {panel.data.special_maintenances.map((item) => (
              <button
                key={`${item.base_maintenance}-${item.special_maintenance}`}
                className={activeMp === item.special_maintenance ? 'selected' : ''}
                onClick={() => setMp(item.special_maintenance)}
              >
                <CalendarDays size={18} aria-hidden="true" />
                <span>
                  <strong>{item.special_maintenance}</strong> · objetivo {number(item.milestone_km)}{' '}
                  km
                </span>
              </button>
            ))}
          </div>
          <div className="family-plan-special-note">
            <Info size={17} aria-hidden="true" />
            <span>Se programan al acercarse o superar su kilometraje objetivo.</span>
          </div>
        </section>
      )}

      <section className="family-plan-workspace" aria-label="Actividades del plan">
        <FilterToolbar className="family-plan-toolbar">
          <label className="family-plan-search">
            <Search size={17} aria-hidden="true" />
            <span className="sr-only">Buscar actividad, componente o código ERP</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Buscar actividad, componente o código ERP"
            />
          </label>
          <MultiSelectFilter
            label="Tipo de trabajo"
            emptyLabel="Todos"
            options={[
              { value: 'change', label: 'Cambio' },
              { value: 'review', label: 'Inspección' },
              { value: 'other', label: 'Otro trabajo' },
            ]}
            selected={roleFilter}
            onChange={(values) => {
              setRoleFilter(values);
            }}
          />
          <MultiSelectFilter
            label="MP"
            ariaLabel="Filtrar por MP"
            emptyLabel="Todos"
            options={(panel.data.maintenance_types.filter((mp) => mp !== 'MP0') ?? []).map(
              (mp) => ({ value: mp, label: mp }),
            )}
            selected={mpFilter}
            onChange={(values) => {
              setMpFilter(values);
            }}
          />
          <span className="family-plan-result-count">{visibleActivities.length} actividades</span>
        </FilterToolbar>
        <div className={`family-plan-workspace-grid ${selectedActivity ? 'has-detail' : ''}`}>
          <div className="family-plan-table-wrap">
            <table className="family-plan-table">
              <thead>
                <tr>
                  <th scope="col">Actividad</th>
                  <th scope="col">Componentes</th>
                  <th scope="col">Tipo de trabajo</th>
                  {panel.data.maintenance_types
                    .filter((mp) => mp !== 'MP0')
                    .map((mp) => (
                      <th key={mp} scope="col" className={mp === activeMp ? 'active-mp' : ''}>
                        {mp}
                      </th>
                    ))}
                </tr>
              </thead>
              <tbody>
                {visibleActivities.map((group) => {
                  const components = Array.from(
                    new Set(group.items.map((item) => sentenceCase(item.component))),
                  );
                  return (
                    <tr
                      key={group.id}
                      className={`${selectedActivity?.id === group.id ? 'selected' : ''} ${group.maintenanceTypes.includes(activeMp) ? 'in-active-mp' : ''}`}
                      tabIndex={0}
                      onClick={() => setSelectedActivityId(group.id)}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          setSelectedActivityId(group.id);
                        }
                      }}
                    >
                      <td>
                        <strong className="family-plan-select-activity">
                          {sentenceCase(group.activity)}
                        </strong>
                      </td>
                      <td>
                        <span
                          className="family-plan-component-summary"
                          title={components.join(', ')}
                        >
                          {components.join(', ') || 'Sin componente'}
                        </span>
                      </td>
                      <td>
                        <span className={`family-plan-type ${group.role}`}>
                          {roleLabels[group.role]}
                        </span>
                      </td>
                      {panel.data.maintenance_types
                        .filter((mp) => mp !== 'MP0')
                        .map((mp) => (
                          <td
                            key={mp}
                            className={`family-plan-mp-cell ${mp === activeMp ? 'active-mp' : ''}`}
                          >
                            {group.maintenanceTypes.includes(mp) ? (
                              <span className="family-plan-dot" aria-label={`Aplica en ${mp}`}>
                                ●
                              </span>
                            ) : (
                              <span aria-hidden="true">–</span>
                            )}
                          </td>
                        ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {!visibleActivities.length && (
              <p className="family-plan-activity-empty">No hay actividades con estos filtros.</p>
            )}
          </div>
          {selectedActivity && (
            <aside className="family-plan-detail" aria-label="Detalle de actividad">
              <div className="family-plan-detail-heading">
                <span className="section-eyebrow">DETALLE DE ACTIVIDAD</span>
                <button
                  type="button"
                  onClick={() => setSelectedActivityId('')}
                  aria-label="Cerrar detalle"
                >
                  <X size={16} aria-hidden="true" /> Cerrar
                </button>
              </div>
              <h3>{sentenceCase(selectedActivity.activity)}</h3>
              <p>
                {roleLabels[selectedActivity.role]} · {selectedActivity.maintenanceTypes.join(', ')}
              </p>
              <h4>Códigos del plan y sustitutos</h4>
              <div className="family-plan-detail-items">
                {Array.from(
                  new Map(
                    selectedActivity.items
                      .flatMap((item) =>
                        item.parts?.length
                          ? item.parts
                          : item.codes.map((code) => ({
                              code,
                              associated_codes: [],
                              substitution_version: null,
                              description: '',
                              component: item.component,
                              quantity_by_mp: {} as Record<string, number | null>,
                              unit: '',
                              source_row: 0,
                            })),
                      )
                      .map((part) => [part.code, part]),
                  ).values(),
                ).map((part) => (
                  <PlanSubstituteEditor key={part.code} part={part} />
                ))}
              </div>
            </aside>
          )}
        </div>
      </section>
    </div>
  );
}

function SequenceIntervalEditor({
  family,
  vehicleCount,
  step,
  onClose,
  onSaved,
}: {
  family: string;
  vehicleCount: number;
  step: FamilyPlanSequenceStep;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [intervalKm, setIntervalKm] = useState(String(step.interval_km));
  const [reason, setReason] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const parsedInterval = Number(intervalKm);

  const save = useMutation({
    mutationFn: () =>
      api<FamilyPlanSequenceStep>('/componentes/planes/secuencia/intervalo', {
        method: 'POST',
        body: JSON.stringify({
          family,
          current_maintenance: step.current_maintenance,
          next_maintenance: step.next_maintenance,
          interval_km: parsedInterval,
          reason,
          expected_version: step.override_version,
          recalculate: true,
        }),
      }),
    onSuccess: () => onSaved('Kilometraje del plan actualizado. Se inició el recálculo.'),
    onError: (value) => setError(value as Error),
  });
  const restore = useMutation({
    mutationFn: () =>
      api<FamilyPlanSequenceStep>('/componentes/planes/secuencia/intervalo/restaurar', {
        method: 'POST',
        body: JSON.stringify({
          family,
          current_maintenance: step.current_maintenance,
          next_maintenance: step.next_maintenance,
          reason,
          expected_version: step.override_version,
          recalculate: true,
        }),
      }),
    onSuccess: () => onSaved('Se restauró el kilometraje original y se inició el recálculo.'),
    onError: (value) => setError(value as Error),
  });
  const busy = save.isPending || restore.isPending;
  const canSave =
    Number.isFinite(parsedInterval) &&
    parsedInterval > 0 &&
    parsedInterval !== step.interval_km &&
    parsedInterval !== step.imported_interval_km &&
    reason.trim().length >= 3;

  return (
    <Modal
      title={`Recorrido ${step.current_maintenance} → ${step.next_maintenance}`}
      description="Kilómetros que debe recorrer el vehículo para pasar al siguiente MP"
      open
      onClose={onClose}
      busy={busy}
    >
      <div className="sequence-interval-editor">
        <section className="sequence-interval-context">
          <div>
            <span>Familia</span>
            <strong>{family}</strong>
          </div>
          <div>
            <span>Vehículos afectados</span>
            <strong>{number(vehicleCount)}</strong>
          </div>
        </section>
        <div className="sequence-interval-values">
          <div>
            <span>Valor vigente</span>
            <strong>{number(step.interval_km)} km</strong>
          </div>
          <div>
            <span>Valor original del Excel</span>
            <strong>{number(step.imported_interval_km)} km</strong>
          </div>
        </div>
        <label>
          Nuevo recorrido en km
          <input
            type="number"
            min="1"
            max="10000000"
            step="1"
            value={intervalKm}
            onChange={(event) => {
              setIntervalKm(event.target.value);
              setError(null);
            }}
            autoFocus
          />
          {parsedInterval === step.imported_interval_km && step.override_version && (
            <small>Para volver al original, usa “Restaurar valor original”.</small>
          )}
        </label>
        <label>
          Motivo del cambio
          <textarea
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
              setError(null);
            }}
            placeholder="Ej.: ajuste aprobado del plan preventivo"
          />
        </label>
        <p className="sequence-interval-warning">
          Al guardar, el nuevo recorrido se aplicará al cálculo de esta familia. El Excel original
          no se modificará.
        </p>
        {error && <ErrorBox error={error} />}
        <div className="form-actions component-actions sequence-interval-actions">
          {step.override_version && (
            <button
              className="button secondary restore-interval"
              type="button"
              disabled={busy || reason.trim().length < 3}
              onClick={() => restore.mutate()}
            >
              <RotateCcw size={16} /> Restaurar valor original
            </button>
          )}
          <span />
          <button className="button secondary" type="button" onClick={onClose} disabled={busy}>
            Cancelar
          </button>
          <button
            className="button primary"
            type="button"
            disabled={!canSave || busy}
            onClick={() => save.mutate()}
          >
            {save.isPending ? 'Guardando…' : 'Guardar y recalcular'}
          </button>
        </div>
      </div>
    </Modal>
  );
}

function ComponentFilters({
  data,
  query,
  setQuery,
  component,
  setComponent,
  system,
  setSystem,
  family,
  setFamily,
  status,
  setStatus,
  sort,
  setSort,
  clear,
  resetOffset,
  searching,
  pendingOnly = false,
}: {
  data?: ComponentPanel;
  query: string;
  setQuery: (value: string) => void;
  component: string[];
  setComponent: (value: string[]) => void;
  system: string[];
  setSystem: (value: string[]) => void;
  family: string[];
  setFamily: (value: string[]) => void;
  status: string[];
  setStatus: (value: string[]) => void;
  sort: string;
  setSort: (value: string) => void;
  clear: () => void;
  resetOffset: () => void;
  searching?: boolean;
  pendingOnly?: boolean;
}) {
  function update(setter: (value: string) => void, value: string) {
    setter(value);
    resetOffset();
  }
  return (
    <FilterToolbar className="component-filters">
      <label className="component-search">
        Buscar
        <span className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar componente por código o descripción ERP"
            placeholder="Código o descripción ERP…"
            value={query}
            onChange={(event) => update(setQuery, event.target.value)}
          />
          {searching && <LoaderCircle className="component-search-spinner" aria-hidden="true" />}
        </span>
      </label>
      <MultiSelectFilter
        label="Componente"
        emptyLabel="Todos"
        options={(data?.components ?? []).map((value) => ({ value: value, label: value }))}
        selected={component}
        onChange={(values) => {
          setComponent(values);
          resetOffset();
        }}
      />
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={(data?.systems ?? []).map((value) => ({ value: value, label: value }))}
        selected={system}
        onChange={(values) => {
          setSystem(values);
          resetOffset();
        }}
      />
      {!pendingOnly && (
        <MultiSelectFilter
          label="Familia"
          emptyLabel="Todas"
          options={(data?.families ?? []).map((value) => ({ value: value, label: value }))}
          selected={family}
          onChange={(values) => {
            setFamily(values);
            resetOffset();
          }}
        />
      )}
      <MultiSelectFilter
        label="Estado"
        emptyLabel="Todos"
        options={(data?.statuses ?? []).filter(
          (option) =>
            !pendingOnly || ['pending', 'conflict', 'unclassified'].includes(option.value),
        )}
        selected={status}
        onChange={(values) => {
          setStatus(values);
          resetOffset();
        }}
      />
      <label>
        Ordenar
        <select value={sort} onChange={(event) => update(setSort, event.target.value)}>
          <option value="status">Prioridad de revisión</option>
          <option value="code_asc">Código: A a Z</option>
          <option value="code_desc">Código: Z a A</option>
        </select>
      </label>
      <button className="text-button component-clear" onClick={clear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function ControlledComponentFilters({
  data,
  query,
  setQuery,
  system,
  setSystem,
  family,
  setFamily,
  sort,
  setSort,
  clear,
  resetOffset,
  searching,
}: {
  data?: ControlledComponentPanel;
  query: string;
  setQuery: (value: string) => void;
  system: string[];
  setSystem: (value: string[]) => void;
  family: string[];
  setFamily: (value: string[]) => void;
  sort: string;
  setSort: (value: string) => void;
  clear: () => void;
  resetOffset: () => void;
  searching: boolean;
}) {
  function update(setter: (value: string) => void, value: string) {
    setter(value);
    resetOffset();
  }
  return (
    <FilterToolbar className="component-filters controlled-component-filters">
      <label className="component-search">
        Buscar
        <span className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar componente controlado o código"
            placeholder="Componente o código…"
            value={query}
            onChange={(event) => update(setQuery, event.target.value)}
          />
          {searching && <LoaderCircle className="component-search-spinner" aria-hidden="true" />}
        </span>
      </label>
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={(data?.systems ?? []).map((value) => ({ value: value, label: value }))}
        selected={system}
        onChange={(values) => {
          setSystem(values);
          resetOffset();
        }}
      />
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        options={(data?.families ?? []).map((value) => ({ value: value, label: value }))}
        selected={family}
        onChange={(values) => {
          setFamily(values);
          resetOffset();
        }}
      />
      <label>
        Ordenar
        <select value={sort} onChange={(event) => update(setSort, event.target.value)}>
          <option value="component_asc">Componente: A a Z</option>
          <option value="component_desc">Componente: Z a A</option>
          <option value="codes_desc">Mayor cantidad de códigos</option>
        </select>
      </label>
      <button className="text-button component-clear" onClick={clear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function ComponentSearchRegion({
  searching,
  label = 'Buscando componentes…',
  children,
}: {
  searching: boolean;
  label?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="component-search-region">
      {searching && (
        <div className="component-search-progress" role="status" aria-live="polite">
          <LoaderCircle size={16} aria-hidden="true" />
          {label}
        </div>
      )}
      <div
        className={searching ? 'component-search-results is-searching' : 'component-search-results'}
        aria-busy={searching}
      >
        {children}
      </div>
    </div>
  );
}

function ControlledComponentResults({
  panel,
  open,
}: {
  panel: UseQueryResult<ControlledComponentPanel, Error>;
  open: (component: string) => void;
}) {
  if (panel.error) return <ErrorBox error={panel.error} retry={() => void panel.refetch()} />;
  if (panel.isPending) return <Empty title="Cargando componentes controlados…" />;
  if (!panel.data?.items.length) {
    return (
      <Empty title="No encontramos componentes controlados">Prueba cambiando los filtros.</Empty>
    );
  }
  return (
    <div className="table-scroll component-table-wrap">
      <table className="component-table controlled-component-table">
        <thead>
          <tr>
            <th>Componente controlado</th>
            <th>Sistema</th>
            <th>Códigos asociados</th>
            <th>Familias</th>
            <th>
              <span className="sr-only">Abrir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {panel.data.items.map((group) => (
            <tr
              key={group.component}
              className="clickable-row"
              onClick={() => open(group.component)}
            >
              <td>
                <button className="component-code" type="button">
                  {group.component}
                </button>
                {group.issues[0] && <em>{group.issues[0]}</em>}
              </td>
              <td>{group.system || `${group.systems.length} sistemas`}</td>
              <td>
                <strong>{number(group.codes.length)}</strong>
                <small>{group.codes.slice(0, 3).join(' · ')}</small>
              </td>
              <td>
                {group.families.length ? (
                  <>
                    <strong>{group.families.slice(0, 2).join(' · ')}</strong>
                    {group.families.length > 2 && (
                      <small>+{group.families.length - 2} familias</small>
                    )}
                  </>
                ) : (
                  'Sin uso en plan'
                )}
              </td>
              <td>
                <button
                  className="icon-button"
                  type="button"
                  aria-label={`Abrir componente ${group.component}`}
                >
                  <ChevronRight size={18} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ComponentResults({
  panel,
  items,
  open,
  emptyTitle,
}: {
  panel: UseQueryResult<ComponentPanel, Error>;
  items?: ComponentItem[];
  open: (code: string) => void;
  emptyTitle: string;
}) {
  if (panel.error) return <ErrorBox error={panel.error} retry={() => void panel.refetch()} />;
  if (panel.isPending) return <Empty title="Cargando componentes…" />;
  if (!items?.length) return <Empty title={emptyTitle}>Prueba cambiando los filtros.</Empty>;
  return (
    <div className="table-scroll component-table-wrap">
      <table className="component-table">
        <thead>
          <tr>
            <th>Descripción / código ERP</th>
            <th>Componente controlado</th>
            <th>Sistema</th>
            <th>Familias</th>
            <th>Frecuencia</th>
            <th>Estado</th>
            <th>
              <span className="sr-only">Abrir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.code} className="clickable-row" onClick={() => open(item.code)}>
              <td>
                <button className="component-code component-description-title" type="button">
                  {item.erp_description || item.erp_name || 'Sin descripción'}
                </button>
                <small className="component-erp-code">{item.code}</small>
                {item.erp_description && (
                  <small className="component-erp-evidence">
                    {number(item.erp_movement_count)} movimientos
                    {item.erp_last_movement_date
                      ? ` · última salida ${date(item.erp_last_movement_date)}`
                      : ''}
                    {item.erp_description_variants > 1
                      ? ` · ${number(item.erp_description_variants)} descripciones`
                      : ''}
                  </small>
                )}
                {item.issues[0] && <em>{item.issues[0]}</em>}
              </td>
              <td>{item.effective_component || 'Sin clasificar'}</td>
              <td>{item.effective_system || '—'}</td>
              <td>
                {item.families.length ? `${item.families.length} familias` : 'Sin uso en plan'}
              </td>
              <td>{currentFrequency(item)}</td>
              <td>
                {item.is_active === false ? (
                  <span className="cw-use-badge">Inactivo</span>
                ) : (
                  <StatusPill status={item.status} />
                )}
              </td>
              <td>
                <button
                  className="icon-button"
                  type="button"
                  aria-label={`Revisar código ${item.code}`}
                >
                  <ChevronRight size={18} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ComponentEditor({
  code,
  panel,
  onClose,
  onSaved,
}: {
  code: string;
  panel?: ComponentPanel;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const [codeTab, setCodeTab] = useState('data');
  const [activityOpen, setActivityOpen] = useState(false);
  const [compatibilityOpen, setCompatibilityOpen] = useState(false);
  const [compatibilityView, setCompatibilityView] = useState('rule');
  const detail = useQuery({
    queryKey: ['component-detail', code],
    queryFn: ({ signal }) =>
      api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}`, { signal }),
  });
  const [catalogField, setCatalogField] = useState<'component' | 'system' | null>(null);
  const [component, setComponent] = useState('');
  const [system, setSystem] = useState('');
  const [equivalents, setEquivalents] = useState<string[]>([]);
  const [equivalentDraft, setEquivalentDraft] = useState('');
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    if (!detail.data) return;
    const item = detail.data.item;
    setComponent(item.effective_component || '');
    setSystem(item.effective_system || '');
    setEquivalents(item.equivalent_codes);
    setEquivalentDraft('');
  }, [
    code,
    detail.data?.classification_id,
    detail.data?.item.classification_version,
    detail.data?.item.effective_component,
    detail.data?.item.effective_system,
  ]);

  const draftCodes = equivalentDraft
    .split(/[,;\n]/)
    .map((value) => value.trim().toUpperCase())
    .filter((value) => value && value !== code.toUpperCase());
  const equivalentCodes = [...new Set([...equivalents, ...draftCodes])];
  const addEquivalent = () => {
    setEquivalents(equivalentCodes);
    setEquivalentDraft('');
  };
  const save = useMutation({
    mutationFn: () => {
      setError(null);
      return api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}/correccion`, {
        method: 'POST',
        body: JSON.stringify({
          component,
          system,
          equivalent_codes: equivalentCodes,
          expected_version: detail.data?.item.classification_version,
          recalculate: true,
        }),
      });
    },
    onSuccess: (value) => {
      client.setQueryData(['component-detail', code], value);
      onSaved('Corrección guardada.');
      onClose();
    },
    onError: (value) => setError(value as Error),
  });

  const item = detail.data?.item;
  const codeCompatibility = useComponentCompatibility(
    item?.effective_component || '',
    codeTab === 'use' || compatibilityOpen,
  );
  const erpDescriptions = detail.data?.erp_descriptions ?? [];
  const canSave = Boolean(component.trim() && system.trim());
  return (
    <Modal
      layer={1}
      title={
        item?.erp_description || erpDescriptions[0]?.description || item?.erp_name || 'Código ERP'
      }
      description={code}
      open
      onClose={onClose}
      wide
      busy={save.isPending}
    >
      <div className="component-workspace">
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        {detail.isPending ? (
          <Empty title="Cargando código…" />
        ) : (
          item && (
            <>
              <div className="cw-toolbar">
                <span className="cw-use-badge">
                  {item.is_active === false ? 'Inactivo' : 'Activo'}
                </span>
                <button className="text-button" onClick={() => setActivityOpen(true)}>
                  {item.is_active === false ? 'Reactivar' : 'Dejar de usar'}
                </button>
              </div>
              <DetailTabs
                id="component-code"
                label="Código ERP"
                value={codeTab}
                onChange={setCodeTab}
                options={[
                  { value: 'data', label: 'Datos' },
                  { value: 'use', label: 'Uso' },
                  { value: 'frequency', label: 'Frecuencia' },
                ]}
              />
              {codeTab === 'data' && (
                <section
                  role="tabpanel"
                  id="component-code-data-panel"
                  aria-labelledby="component-code-data"
                >
                  <div className="cw-fields">
                    <label>
                      Componente controlado
                      <input
                        list="component-options"
                        onFocus={() => setCatalogField('component')}
                        onBlur={() => setCatalogField(null)}
                        value={component}
                        onChange={(event) => setComponent(event.target.value.toUpperCase())}
                      />
                      <datalist id="component-options">
                        {catalogField === 'component' &&
                          panel?.components
                            .filter((value) => value.includes(component.trim().toUpperCase()))
                            .map((value) => <option key={value} value={value} />)}
                      </datalist>
                    </label>
                    <label>
                      Sistema
                      <input
                        list="system-options"
                        onFocus={() => setCatalogField('system')}
                        onBlur={() => setCatalogField(null)}
                        value={system}
                        onChange={(event) => setSystem(event.target.value.toUpperCase())}
                      />
                      <datalist id="system-options">
                        {catalogField === 'system' &&
                          panel?.systems
                            .filter((value) => value.includes(system.trim().toUpperCase()))
                            .map((value) => <option key={value} value={value} />)}
                      </datalist>
                    </label>
                  </div>
                  <div className="cw-code-details">
                    {item.issues.length > 0 && (
                      <section className="cw-code-review" aria-label="Por revisar">
                        <h3>
                          <AlertTriangle size={17} aria-hidden="true" />
                          Por revisar
                        </h3>
                        <ul>
                          {item.issues.map((issue) => (
                            <li key={issue}>{issue}</li>
                          ))}
                        </ul>
                      </section>
                    )}
                    {item.effective_component && (
                      <CurrentCodeConfiguration
                        item={item}
                        configuration={detail.data?.current_configuration}
                      />
                    )}
                    <details className="cw-code-panel cw-code-disclosure">
                      <summary>
                        Códigos equivalentes <span>{equivalents.length}</span>
                      </summary>
                      <div className="cw-code-disclosure-content">
                        <div className="cw-equivalent-entry">
                          <label>
                            Añadir código equivalente
                            <input
                              value={equivalentDraft}
                              onChange={(event) =>
                                setEquivalentDraft(event.target.value.toUpperCase())
                              }
                              placeholder="Código ERP"
                              onKeyDown={(event) => {
                                if (event.key === 'Enter') {
                                  event.preventDefault();
                                  addEquivalent();
                                }
                              }}
                            />
                          </label>
                          <button
                            type="button"
                            className="button secondary"
                            disabled={!draftCodes.length || save.isPending}
                            onClick={addEquivalent}
                          >
                            <Plus size={16} aria-hidden="true" />
                            Añadir
                          </button>
                        </div>
                        {equivalents.length ? (
                          <ul
                            className="cw-equivalent-list"
                            aria-label="Códigos equivalentes añadidos"
                          >
                            {equivalents.map((value) => (
                              <li key={value}>
                                <span>{value}</span>
                                <button
                                  type="button"
                                  className="icon-button"
                                  aria-label={`Quitar equivalente ${value}`}
                                  onClick={() =>
                                    setEquivalents((current) =>
                                      current.filter((entry) => entry !== value),
                                    )
                                  }
                                >
                                  <X size={14} aria-hidden="true" />
                                </button>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="cw-caption">Sin códigos equivalentes</p>
                        )}
                      </div>
                    </details>
                    <details className="cw-code-panel cw-code-disclosure">
                      <summary>Datos de origen</summary>
                      <div className="cw-code-disclosure-content">
                        <dl className="cw-code-origin-grid">
                          <div className="cw-code-origin-description">
                            <dt>Descripción importada</dt>
                            <dd>{item.erp_name || '—'}</dd>
                          </div>
                          <div>
                            <dt>Componente importado</dt>
                            <dd>{item.imported_component || '—'}</dd>
                          </div>
                          <div>
                            <dt>Sistema importado</dt>
                            <dd>{item.imported_system || '—'}</dd>
                          </div>
                        </dl>
                        {item.plan_usages.length > 0 && (
                          <section
                            className="cw-code-evidence"
                            aria-label="Referencias del plan importado"
                          >
                            <h4>Referencias del plan importado</h4>
                            <ul>
                              {item.plan_usages.map((usage) => (
                                <li key={usage.source_row}>
                                  <p>
                                    {usage.family} · {usage.activity}
                                  </p>
                                  <small>
                                    {usage.frequency_km
                                      ? `${number(usage.frequency_km)} km`
                                      : 'Sin frecuencia en origen'}
                                  </small>
                                </li>
                              ))}
                            </ul>
                          </section>
                        )}
                        {erpDescriptions.length > 0 && (
                          <section
                            className="cw-code-evidence"
                            aria-label="Descripciones en Salidas ERP"
                          >
                            <h4>Descripciones en Salidas ERP</h4>
                            <ul>
                              {erpDescriptions.map((evidence) => (
                                <li key={evidence.description}>
                                  <p>{evidence.description}</p>
                                  <small>
                                    {number(evidence.movement_count)} movimientos
                                    {evidence.last_movement_date
                                      ? ` · última salida ${date(evidence.last_movement_date)}`
                                      : ''}
                                  </small>
                                </li>
                              ))}
                            </ul>
                          </section>
                        )}
                      </div>
                    </details>
                  </div>
                </section>
              )}
              {codeTab === 'use' && (
                <section
                  role="tabpanel"
                  id="component-code-use-panel"
                  aria-labelledby="component-code-use"
                >
                  {codeCompatibility.panel.error && (
                    <ErrorBox
                      error={codeCompatibility.panel.error}
                      retry={() => void codeCompatibility.panel.refetch()}
                    />
                  )}
                  <CodeCompatibilitySummary
                    policy={codeCompatibility.panel.data?.policies.find(
                      (value) => value.code === code,
                    )}
                    catalog={codeCompatibility.catalog.data}
                    loading={
                      codeCompatibility.panel.isPending || codeCompatibility.catalog.isPending
                    }
                    failed={Boolean(
                      codeCompatibility.panel.error || codeCompatibility.catalog.error,
                    )}
                  />
                  <div className="cw-save-bar">
                    <button
                      className="button secondary"
                      disabled={!item.effective_component}
                      onClick={() => {
                        setCompatibilityView('vehicles');
                        setCompatibilityOpen(true);
                      }}
                    >
                      Ver vehículos
                    </button>
                    <button
                      className="button primary"
                      disabled={!item.effective_component}
                      onClick={() => {
                        setCompatibilityView('rule');
                        setCompatibilityOpen(true);
                      }}
                    >
                      Editar uso
                    </button>
                  </div>
                </section>
              )}
              {codeTab === 'frequency' && (
                <section
                  role="tabpanel"
                  id="component-code-frequency-panel"
                  aria-labelledby="component-code-frequency"
                >
                  {item.effective_component ? (
                    <a
                      className="button secondary"
                      href={`/app/componentes/controlados?edit_component=${encodeURIComponent(item.effective_component)}&frequencyCode=${encodeURIComponent(item.code)}`}
                    >
                      Ver frecuencia del código en su componente
                    </a>
                  ) : (
                    <span className="cw-caption">Sin componente asignado</span>
                  )}
                </section>
              )}
              {error && <ErrorBox error={error} />}
              {codeTab === 'data' && (
                <div className="cw-save-bar">
                  <button className="button secondary" disabled={save.isPending} onClick={onClose}>
                    Cancelar
                  </button>
                  <button
                    className="button primary"
                    disabled={!canSave || save.isPending}
                    onClick={() => save.mutate()}
                  >
                    {save.isPending ? 'Guardando…' : 'Guardar'}
                  </button>
                </div>
              )}
            </>
          )
        )}
        {activityOpen && item && (
          <CodeActivityDialog
            item={item}
            layer={2}
            onClose={() => setActivityOpen(false)}
            onSaved={onSaved}
          />
        )}
        {compatibilityOpen && item && (
          <CodeCompatibilityDialog
            component={item.effective_component}
            system={item.effective_system}
            codes={[code]}
            code={code}
            description={erpDescriptions[0]?.description || item.erp_name}
            initialView={compatibilityView}
            layer={2}
            onClose={() => setCompatibilityOpen(false)}
            onSaved={() => {
              setCompatibilityOpen(false);
              onSaved('Compatibilidad guardada.');
            }}
          />
        )}
      </div>
    </Modal>
  );
}

function ComponentHistoryView({
  history,
  error,
  pending,
  retry,
  onSaved,
}: {
  history?: ComponentHistory[];
  error: Error | null;
  pending: boolean;
  retry: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const undo = useMutation({
    mutationFn: ({ entry, reason }: { entry: ComponentHistory; reason: string }) => {
      const version = Number(entry.new_values?.version || 0);
      if (!version)
        throw new ApiError('Esta entrada no contiene una versión que pueda deshacerse.');
      return api<{ ok: boolean }>(
        `/componentes/correcciones/${entry.entity_kind}/${entry.entity_id}/deshacer`,
        {
          method: 'POST',
          body: JSON.stringify({ expected_version: version, reason, recalculate: true }),
        },
      );
    },
    onSuccess: () => {
      onSaved('Corrección deshecha.');
      void client.invalidateQueries({ queryKey: ['components-history'] });
    },
  });
  if (error)
    return (
      <div className="component-section">
        <ErrorBox error={error} retry={retry} />
      </div>
    );
  if (pending)
    return (
      <div className="component-section">
        <Empty title="Cargando historial…" />
      </div>
    );
  return (
    <div className="component-section component-history">
      <div className="component-section-heading">
        <div>
          <h2>Historial de cambios</h2>
          <p>Consulta qué se cambió, por qué y cuándo se solicitó recalcular.</p>
        </div>
      </div>
      {!history?.length ? (
        <Empty title="Todavía no hay correcciones" />
      ) : (
        history.map((entry, index) => {
          const values = entry.new_values || entry.previous_values || {};
          const active = entry.new_values?.active === true;
          const latestForEntity =
            history.findIndex(
              (candidate) =>
                candidate.entity_kind === entry.entity_kind &&
                candidate.entity_id === entry.entity_id,
            ) === index;
          const title =
            entry.entity_kind === 'minimum_quantity'
              ? 'Cantidad mínima de cambio'
              : entry.entity_kind === 'component_workspace'
                ? 'Configuración del componente'
                : entry.entity_kind === 'variant_keywords'
                  ? 'Palabras clave de variante'
                  : entry.entity_kind === 'code_state'
                    ? values.active
                      ? 'Código reactivado'
                      : 'Código inactivo'
                    : entry.entity_kind === 'vehicle_technical'
                      ? 'Datos técnicos del vehículo'
                      : entry.entity_kind === 'compatibility'
                        ? 'Compatibilidad de componente'
                        : entry.entity_kind === 'technical_catalog'
                          ? 'Catálogo técnico'
                          : entry.entity_kind === 'classification'
                            ? 'Clasificación de componente'
                            : entry.entity_kind === 'frequency'
                              ? 'Frecuencia vigente'
                              : entry.entity_kind === 'output_quota'
                                ? 'Cupo por kilometraje'
                                : 'Control independiente';
          return (
            <article className="component-history-row" key={entry.id}>
              <div className="history-time">
                <Clock3 />
                <span>{date(entry.occurred_at, true)}</span>
                <small>{entry.actor}</small>
              </div>
              <div className="history-change">
                <History />
                <div>
                  <strong>{title}</strong>
                  <span>
                    {String(values.padron || values.code || values.component || values.label || '')}
                    {values.family ? ` · ${String(values.family)}` : ''}
                  </span>
                  <small>{String(values.reason || '')}</small>
                </div>
              </div>
              <div className="history-value">
                {entry.entity_kind === 'code_state' ? (
                  <strong>{values.active ? 'Activo' : 'Inactivo'}</strong>
                ) : entry.entity_kind === 'classification' ? (
                  <>
                    <strong>{String(values.component || '—')}</strong>
                    <span>{String(values.system || '—')}</span>
                  </>
                ) : entry.entity_kind === 'frequency' ? (
                  <>
                    <strong>{number(Number(values.frequency_km))} km</strong>
                    <span>{String(values.family || '')}</span>
                  </>
                ) : entry.entity_kind === 'output_quota' ? (
                  <>
                    <strong>
                      {values.policy_type === 'liquid'
                        ? `Mediana familiar + ${number(Number(values.tolerance_percent || 0))} %`
                        : `${number(Number(values.quota_quantity))} ${String(values.unit || '')}`}
                    </strong>
                    <span>
                      {number(Number(values.window_km))} km · {String(values.family || '')}
                    </span>
                  </>
                ) : entry.entity_kind === 'independent_policy' ? (
                  <>
                    <strong>{number(Number(values.default_frequency_km))} km</strong>
                    <span>Frecuencia base</span>
                  </>
                ) : (
                  <>
                    <strong>
                      {String(
                        values.attribute || values.code || values.component || 'Configuración',
                      )}
                    </strong>
                    <span>Versión {String(values.version || '1')}</span>
                    <details>
                      <summary>Ver valores anteriores y nuevos</summary>
                      <pre className="technical-audit-values">
                        {JSON.stringify(
                          { anterior: entry.previous_values, nuevo: entry.new_values },
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  </>
                )}
              </div>
              {(entry.entity_kind === 'classification' || entry.entity_kind === 'frequency') &&
                active &&
                latestForEntity &&
                entry.action !== 'frequency_seeded' &&
                !entry.action.endsWith('reverted') && (
                  <button
                    className="button secondary"
                    disabled={undo.isPending}
                    onClick={() => {
                      const reason = window.prompt('Motivo para deshacer esta corrección:');
                      if (reason?.trim()) undo.mutate({ entry, reason: reason.trim() });
                    }}
                  >
                    <RotateCcw size={15} /> Deshacer
                  </button>
                )}
            </article>
          );
        })
      )}
      {undo.error && <ErrorBox error={undo.error as Error} />}
    </div>
  );
}
