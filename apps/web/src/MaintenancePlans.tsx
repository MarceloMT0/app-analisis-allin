import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, ClipboardList, RefreshCw, Search } from 'lucide-react';
import { api, number, type FamilyPlanPanel, type FamilyPlanSequenceStep } from './api';
import { kilometers } from './distanceFormat';
import { InterventionPicker } from './InterventionPicker';
import { PlanEntries } from './MaintenancePlanEntries';
import {
  changePlanMp,
  filterPlan,
  planOffset,
  planRoles,
  togglePlanEntry,
  updatePlan,
  usePlanContents,
} from './MaintenancePlanQuery';
import { PlanCycle, SequenceIntervalEditor } from './MaintenancePlanShared';
import { MultiSelectFilter } from './MultiSelectFilter';
import { useLocation } from './navigation';
import { requestNavigation } from './navigationBlocker';
import { searchHint } from './textSearch';
import { Empty, ErrorBox } from './ui';
import './styles/Interventions.css';
import './styles/maintenance-plans.css';

const reviewFilters = {
  reviewCode: '',
  reviewIssue: '',
  reviewFamily: '',
  reviewActivity: '',
};
const activityFilters = { activitySearch: '', activityRole: [], activityMp: [], ...reviewFilters };

type Contents = ReturnType<typeof usePlanContents>;
type PlanPanel = ReturnType<typeof usePlanPanel>;
type EditingInterval = { family: string; vehicleCount: number; step: FamilyPlanSequenceStep };

function usePlanPanel(family: string) {
  return useQuery({
    queryKey: ['component-family-plans', family],
    queryFn: ({ signal }) =>
      api<FamilyPlanPanel>('/componentes/planes?' + new URLSearchParams(family ? { family } : {}), {
        signal,
      }),
    refetchOnWindowFocus: false,
  });
}

function PlanHeading({ panel }: { panel: PlanPanel }) {
  function refresh() {
    requestNavigation(() => {
      updatePlan({ planItem: '', activity: '' }, false, true);
      void panel.refetch();
    });
  }
  return (
    <header className="page-heading">
      <div className="page-title-group">
        <span className="page-title-icon">
          <ClipboardList size={25} />
        </span>
        <div>
          <h1>Planes preventivos</h1>
          <p>Consulta los repuestos y trabajos de cada MP.</p>
        </div>
      </div>
      <button className="button secondary" disabled={panel.isFetching} onClick={refresh}>
        <RefreshCw size={17} />
        Actualizar datos
      </button>
    </header>
  );
}

function PlanFamily({ data }: { data: FamilyPlanPanel }) {
  return (
    <div className="plan-family-bar">
      <InterventionPicker
        label="Familia"
        value={data.family}
        options={data.families.map((value) => ({ value, label: value }))}
        onChange={(value) => filterPlan({ planFamily: value, planMp: '', ...activityFilters })}
      />
      <span>{number(data.vehicle_count)} buses</span>
    </div>
  );
}

function PlanSpecials({
  items,
  mp,
}: {
  items: FamilyPlanPanel['special_maintenances'];
  mp: string;
}) {
  if (!items.length) return null;
  return (
    <section className="plan-specials" aria-label="Mantenimientos extraordinarios">
      <h2>
        <CalendarDays size={18} />
        Extraordinarios
      </h2>
      <div className="plan-special-options">
        {items.map((special, index) => (
          <div key={JSON.stringify([special.base_maintenance, special.special_maintenance, index])}>
            <button
              className={
                'plan-special-button' + (mp === special.special_maintenance ? ' selected' : '')
              }
              onClick={() => changePlanMp(special.special_maintenance)}
            >
              {special.special_maintenance}
              <small>Objetivo {kilometers(special.milestone_km)} km</small>
            </button>
            <details>
              <summary>Detalles de {special.special_maintenance}</summary>
              <dl>
                <div>
                  <dt>MP base</dt>
                  <dd>{special.base_maintenance}</dd>
                </div>
                <div>
                  <dt>Repetición</dt>
                  <dd>{kilometers(special.repetition_km)} km</dd>
                </div>
                <div>
                  <dt>Tolerancia</dt>
                  <dd>{kilometers(special.tolerance_km)} km</dd>
                </div>
              </dl>
            </details>
          </div>
        ))}
      </div>
    </section>
  );
}

const roleOptions = Object.entries(planRoles).map(([value, label]) => ({ value, label }));
function PlanFilters({
  data,
  contents,
  invalidMp,
}: {
  data: FamilyPlanPanel;
  contents: Contents;
  invalidMp: boolean;
}) {
  return (
    <div className="plan-content-filters">
      <label>
        Mostrar MP
        <select
          aria-label="Mostrar MP"
          value={invalidMp ? '' : contents.mp}
          onChange={(event) => changePlanMp(event.target.value)}
        >
          <option value="all">Todos los MP</option>
          {invalidMp && <option value="">MP no disponible</option>}
          {data.maintenance_types.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
      </label>
      <label className="plan-text-search">
        Buscar actividad o componente
        <span>
          <Search size={17} />
          <input
            value={contents.query}
            placeholder="Actividad, componente o producto…"
            title={searchHint}
            onChange={(event) => filterPlan({ activitySearch: event.target.value }, true)}
          />
        </span>
      </label>
      <MultiSelectFilter
        label="Tipo de trabajo"
        emptyLabel="Todos"
        selected={contents.roleFilter}
        options={roleOptions}
        onChange={(values) => filterPlan({ activityRole: values })}
      />
      <button
        className="text-button"
        onClick={() => filterPlan({ ...activityFilters, planMp: 'all' })}
      >
        Limpiar
      </button>
    </div>
  );
}

function PreviousPlanFilters({ oldMps, reviewCode }: Pick<Contents, 'oldMps' | 'reviewCode'>) {
  return (
    <>
      {oldMps.length > 0 && (
        <div className="plan-legacy-filters">
          MP filtrados: {oldMps.join(', ')}
          <button className="text-button" onClick={() => filterPlan({ activityMp: [] })}>
            Quitar filtro
          </button>
        </div>
      )}
      {reviewCode && (
        <button
          className="text-button plan-review-filter"
          onClick={() => filterPlan({ ...reviewFilters, reviewReturn: '' })}
        >
          Ver todo el plan · {reviewCode} ×
        </button>
      )}
    </>
  );
}

const invalidMpError = new Error('Este MP no pertenece al plan. Selecciona uno disponible.');
type BrowseProps = {
  contents: Contents;
  fetching: boolean;
  location: string;
  params: URLSearchParams;
};
const contentSeries = [
  { kind: 'parts', key: 'planPartsOffset' },
  { kind: 'tasks', key: 'planTasksOffset' },
] as const;

function ContentEntries({
  contents,
  fetching,
  location,
  params,
  invalidMp,
}: BrowseProps & { invalidMp: boolean }) {
  if (invalidMp) return <ErrorBox error={invalidMpError} />;
  return (
    <>
      {fetching && <p role="status">Actualizando plan…</p>}
      {contentSeries.map(({ kind, key }) => (
        <PlanEntries
          key={kind}
          kind={kind}
          mp={contents.mp}
          selectedId={contents.selectedId}
          fetching={fetching}
          returnTo={location}
          rows={contents[kind]}
          offset={planOffset(params.get(key))}
          onToggle={togglePlanEntry}
          onReset={() => updatePlan({ [key]: '' })}
          onPage={(offset) => updatePlan({ [key]: String(offset), planItem: '', activity: '' })}
        />
      ))}
    </>
  );
}

function FamilyPlanPage({
  data,
  editInterval,
  ...browse
}: BrowseProps & {
  data: FamilyPlanPanel;
  editInterval: (step: FamilyPlanSequenceStep) => void;
}) {
  const { contents } = browse;
  const { mp } = contents;
  const invalidMp = mp !== 'all' && !data.maintenance_types.includes(mp);
  return (
    <>
      <PlanFamily data={data} />
      <div className="plan-structure">
        <PlanCycle data={data} activeMp={mp} setMp={changePlanMp} editInterval={editInterval} />
        <PlanSpecials items={data.special_maintenances} mp={mp} />
      </div>
      <section className="plan-content-panel" aria-label="Contenido del plan">
        <PlanFilters data={data} contents={contents} invalidMp={invalidMp} />
        <PreviousPlanFilters oldMps={contents.oldMps} reviewCode={contents.reviewCode} />
        <ContentEntries {...browse} invalidMp={invalidMp} />
      </section>
    </>
  );
}

function PlanLoadError({
  error,
  retry,
  family,
}: {
  error: Error;
  retry: () => void;
  family: string;
}) {
  return (
    <>
      <ErrorBox error={error} retry={retry} />
      {family && (
        <button
          className="text-button"
          onClick={() => filterPlan({ planFamily: '', planMp: '', reviewCode: '' })}
        >
          Ver familias disponibles
        </button>
      )}
    </>
  );
}

function PlanBody({
  panel,
  family,
  onEdit,
  ...browse
}: BrowseProps & {
  panel: PlanPanel;
  family: string;
  onEdit: (editing: EditingInterval) => void;
}) {
  if (panel.error)
    return <PlanLoadError error={panel.error} family={family} retry={() => void panel.refetch()} />;
  const data = panel.data;
  if (!data) return <Empty title="Cargando planes…" />;
  if (!data.families.length) return <Empty title="No hay planes disponibles" />;
  return (
    <FamilyPlanPage
      data={data}
      editInterval={(step) =>
        onEdit({ family: data.family, vehicleCount: data.vehicle_count, step })
      }
      {...browse}
    />
  );
}

export default function MaintenancePlans({ onSaved }: { onSaved: (message: string) => void }) {
  const location = useLocation();
  const params = new URL(location, window.location.origin).searchParams;
  const family = params.get('planFamily') || '';
  const [editing, setEditing] = useState<EditingInterval | null>(null);
  const client = useQueryClient();
  const panel = usePlanPanel(family);
  const contents = usePlanContents(panel.data, params);

  function intervalSaved(message: string) {
    setEditing(null);
    onSaved(message);
    void client.invalidateQueries({ queryKey: ['component-family-plans'] });
    void client.invalidateQueries({ queryKey: ['publication-state'] });
  }

  return (
    <section className="maintenance-plans" aria-label="Planes preventivos">
      <PlanHeading panel={panel} />
      <PlanBody
        panel={panel}
        family={family}
        contents={contents}
        location={location}
        params={params}
        fetching={panel.isFetching}
        onEdit={setEditing}
      />
      {editing && (
        <SequenceIntervalEditor
          {...editing}
          onClose={() => setEditing(null)}
          onSaved={intervalSaved}
        />
      )}
    </section>
  );
}
