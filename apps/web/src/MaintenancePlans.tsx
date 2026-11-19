import { kilometers } from './distanceFormat';
import { Fragment, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowUpRight,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  Package,
  RefreshCw,
  Search,
  Wrench,
} from 'lucide-react';
import {
  api,
  number,
  type FamilyPlanPanel,
  type FamilyPlanComponentActivity,
  type FamilyPlanSequenceStep,
} from './api';
import { navigate, useLocation } from './navigation';
import { textSearch, searchHint } from './textSearch';
import { Empty, ErrorBox } from './ui';
import { InterventionPicker } from './InterventionPicker';
import { MultiSelectFilter } from './MultiSelectFilter';
import { PartsLink } from './FleetPartsNavigation';
import { requestNavigation } from './navigationBlocker';
import { PlanCycle, PlanSubstituteEditor, SequenceIntervalEditor } from './MaintenancePlanShared';
import './styles/Interventions.css';
import './styles/maintenance-plans.css';

type Activity = FamilyPlanComponentActivity;
type Part = Activity['parts'][number];
type Entry = { id: string; activity: Activity; part?: Part };
const roles = { change: 'Cambio', review: 'Inspección', other: 'Otro trabajo' };
const offsetOf = (value: string | null) =>
  Number.isSafeInteger(Number(value)) && Number(value) >= 0 ? Number(value) : 0;

function quantity(part: Part | undefined, mp: string) {
  if (!part) return 'Sin cantidad';
  const values =
    mp === 'all'
      ? [...new Set(Object.values(part.quantity_by_mp ?? {}))]
      : [part.quantity_by_mp?.[mp]];
  return values.length === 1 && values[0] != null
    ? `${number(values[0])} ${part.unit || '· sin unidad'}`
    : mp === 'all' && values.length
      ? 'Según MP'
      : 'Sin cantidad';
}

function PlanPages({
  offset,
  total,
  onChange,
}: {
  offset: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  return (
    <nav className="plan-pages" aria-label="Páginas del contenido del plan">
      <span>
        {total
          ? `${Math.min(offset + 1, total)}–${Math.min(offset + 25, total)} de ${total}`
          : '0 resultados'}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={!offset}
          onClick={() => onChange(Math.max(0, offset - 25))}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={offset + 25 >= total}
          onClick={() => onChange(offset + 25)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

function PlanEntryDetail({ entry, mp, returnTo }: { entry: Entry; mp: string; returnTo: string }) {
  const item = entry.activity;
  const references = entry.part ? [entry.part] : (item.parts ?? []);
  const params = new URLSearchParams({
    entity_component: item.component,
    entity_system: item.system,
    planReturn: returnTo,
  });
  return (
    <div className="plan-entry-detail">
      <div className="plan-entry-context">
        <div>
          <small>Actividad</small>
          <strong>{item.activity || 'Actividad no informada'}</strong>
        </div>
        <div>
          <small>Aplica en</small>
          <span>{item.maintenance_types.join(' · ') || 'Sin MP informado'}</span>
        </div>
        <div>
          <small>
            {item.frequency_role === 'sequence_interval'
              ? 'Intervalo de la secuencia'
              : 'Referencia del componente'}
          </small>
          <span>
            {item.frequency_km == null
              ? 'Sin frecuencia definida'
              : kilometers(item.frequency_km) + ' km'}
          </span>
        </div>
      </div>
      {item.conflicting && (
        <p className="notice" role="status">
          El plan tiene datos en conflicto. Revisa sus referencias.
        </p>
      )}
      {references.map((part, index) => (
        <article
          className="plan-reference"
          key={JSON.stringify([part.code, part.source_row, index])}
        >
          <small>Referencia del plan</small>
          <strong>{part.description || 'Descripción no disponible'}</strong>
          <span className="plan-reference-code">{part.code}</span>
          {part.is_active === false && <span className="plan-inactive">Producto inactivo</span>}
          <p className="plan-reference-quantity">
            {mp === 'all'
              ? Object.entries(part.quantity_by_mp ?? {})
                  .map(
                    ([key, value]) =>
                      `${key}: ${value == null ? 'Sin cantidad' : number(value)} ${part.unit}`,
                  )
                  .join(' · ')
              : quantity(part, mp)}
          </p>
          <details className="plan-substitutes">
            <summary>Sustitutos del plan</summary>
            <PlanSubstituteEditor part={part} showIdentity={false} />
          </details>
        </article>
      ))}
      {!references.length && item.codes.length > 0 && (
        <div className="plan-reference">
          <small>Referencias sin descripción disponible</small>
          <span>{item.codes.join(' · ')}</span>
        </div>
      )}
      <PartsLink
        className="text-button plan-catalog-link"
        href={'/app/catalogo/componentes/detalle?' + params}
      >
        Abrir componente <ArrowUpRight size={15} />
      </PartsLink>
    </div>
  );
}

export default function MaintenancePlans({ onSaved }: { onSaved: (message: string) => void }) {
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const family = params.get('planFamily') || '',
    mpParam = params.get('planMp') || '';
  const query = params.get('activitySearch') || '',
    roleFilter = params.getAll('activityRole').filter((v) => v in roles),
    oldMps = params.getAll('activityMp').filter(Boolean);
  const reviewCode = params.get('reviewCode') || '',
    selected = params.get('planItem') || '',
    legacyActivity = params.get('activity') || '';
  const partOffset = offsetOf(params.get('planPartsOffset')),
    taskOffset = offsetOf(params.get('planTasksOffset'));
  const [editing, setEditing] = useState<{
    family: string;
    vehicleCount: number;
    step: FamilyPlanSequenceStep;
  } | null>(null);
  const client = useQueryClient();
  function update(values: Record<string, string | string[]>, replace = false, force = false) {
    const next = new URLSearchParams(window.location.search);
    Object.entries(values).forEach(([key, value]) => {
      next.delete(key);
      if (Array.isArray(value)) value.forEach((v) => next.append(key, v));
      else if (value) next.set(key, value);
    });
    navigate('/app/mantenimiento/planes' + (next.size ? '?' + next : ''), false, replace, force);
  }
  const panel = useQuery({
    queryKey: ['component-family-plans', family],
    queryFn: ({ signal }) =>
      api<FamilyPlanPanel>('/componentes/planes?' + new URLSearchParams(family ? { family } : {}), {
        signal,
      }),
    refetchOnWindowFocus: false,
  });
  const data = panel.data;
  const reviewed = data?.activities.find(
    (a) =>
      a.codes.includes(reviewCode) ||
      a.parts?.some((p) => p.code === reviewCode || p.associated_codes?.includes(reviewCode)),
  );
  const mp =
    mpParam ||
    (oldMps.length
      ? 'all'
      : reviewed?.maintenance_types[0] ||
        data?.sequence_steps[0]?.current_maintenance ||
        data?.maintenance_types[0] ||
        'all');
  const invalidMp = data && mp !== 'all' && !data.maintenance_types.includes(mp);
  const entries = useMemo<Entry[]>(
    () =>
      (data?.activities ?? []).flatMap((activity, ai) => {
        const parts = activity.parts ?? [];
        return activity.activity_role === 'change' && parts.length
          ? parts.map((part, pi) => ({
              id: JSON.stringify([
                activity.family,
                activity.component,
                activity.system,
                activity.activity,
                activity.source_rows,
                part.source_row,
                part.code,
                pi,
              ]),
              activity,
              part,
            }))
          : [
              {
                id: JSON.stringify([
                  activity.family,
                  activity.component,
                  activity.system,
                  activity.activity,
                  activity.source_rows,
                  ai,
                ]),
                activity,
              },
            ];
      }),
    [data],
  );
  const matches = textSearch(query, { words: true, ignoreAccents: true });
  const visible = entries.filter((entry) => {
    const a = entry.activity,
      references = entry.part ? [entry.part] : (a.parts ?? []);
    return (
      (mp === 'all' || a.maintenance_types.includes(mp)) &&
      (!oldMps.length || oldMps.some((m) => a.maintenance_types.includes(m))) &&
      (!roleFilter.length || roleFilter.includes(a.activity_role)) &&
      (!reviewCode ||
        a.codes.includes(reviewCode) ||
        references.some(
          (p) => p.code === reviewCode || p.associated_codes?.includes(reviewCode),
        )) &&
      [
        a.activity,
        a.component,
        a.system,
        ...a.codes,
        ...references.flatMap((p) => [p.description, p.code, ...(p.associated_codes ?? [])]),
      ].some(matches)
    );
  });
  const parts = visible.filter((e) => e.activity.activity_role === 'change'),
    tasks = visible.filter((e) => e.activity.activity_role !== 'change');
  const selectedEntry =
    visible.find((e) => e.id === selected) ||
    (!selected
      ? visible.find((e) =>
          legacyActivity
            ? e.activity.activity.trim().toLocaleUpperCase('es') === legacyActivity
            : reviewCode && (e.part?.code === reviewCode || e.activity.codes.includes(reviewCode)),
        )
      : undefined);
  function filter(values: Record<string, string | string[]>, replace = false) {
    update(
      { planPartsOffset: '', planTasksOffset: '', planItem: '', activity: '', ...values },
      replace,
    );
  }
  const changeMp = (value: string) => filter({ planMp: value, activityMp: [] });
  function renderEntries(rows: Entry[], kind: 'parts' | 'tasks', offset: number) {
    const list = rows.slice(offset, offset + 25);
    return (
      <section
        className="plan-content-section"
        aria-label={kind === 'parts' ? 'Repuestos del plan' : 'Inspecciones y otros trabajos'}
      >
        <div className="plan-section-title">
          {kind === 'parts' ? <Package size={20} /> : <Wrench size={20} />}
          <h2>{kind === 'parts' ? 'Repuestos' : 'Inspecciones y otros trabajos'}</h2>
          <span>{rows.length}</span>
        </div>
        {!rows.length ? (
          <Empty
            title={
              kind === 'parts'
                ? 'Sin repuestos para esta consulta'
                : 'Sin trabajos para esta consulta'
            }
          />
        ) : !list.length ? (
          <button
            className="button secondary"
            onClick={() =>
              update({ [kind === 'parts' ? 'planPartsOffset' : 'planTasksOffset']: '' })
            }
          >
            Volver a la primera página
          </button>
        ) : (
          <div className="table-scroll">
            <table
              className={
                'plan-content-table ' + (kind === 'parts' ? 'plan-parts-table' : 'plan-tasks-table')
              }
            >
              <thead>
                <tr>
                  <th>{kind === 'parts' ? 'Componente controlado' : 'Actividad'}</th>
                  <th>{kind === 'parts' ? 'Cantidad' : 'Tipo de trabajo'}</th>
                  <th>Referencia</th>
                  <th aria-label="Detalle" />
                </tr>
              </thead>
              <tbody>
                {list.map((entry) => {
                  const a = entry.activity,
                    open = selectedEntry?.id === entry.id;
                  const toggle = () => {
                    if (!panel.isFetching)
                      update({
                        planItem: open ? '' : entry.id,
                        activity: '',
                        ...(open
                          ? {
                              reviewCode: '',
                              reviewIssue: '',
                              reviewFamily: '',
                              reviewActivity: '',
                            }
                          : {}),
                      });
                  };
                  return (
                    <Fragment key={entry.id}>
                      <tr className={open ? 'is-open' : ''} onClick={toggle}>
                        <td>
                          <button
                            className="plan-row-trigger"
                            id={'plan-entry-' + encodeURIComponent(entry.id)}
                            aria-expanded={open}
                            aria-label={`Abrir ${kind === 'parts' ? a.component : a.activity}`}
                            disabled={panel.isFetching}
                            onClick={(event) => {
                              event.stopPropagation();
                              toggle();
                            }}
                          >
                            <strong>
                              {kind === 'parts'
                                ? a.component || 'Sin componente'
                                : a.activity || 'Sin actividad'}
                            </strong>
                          </button>
                          <small>
                            {kind === 'parts'
                              ? a.system || 'Sin sistema'
                              : [a.component, a.system].filter(Boolean).join(' · ')}
                          </small>
                          {a.conflicting && (
                            <span className="plan-inactive">Revisar datos del plan</span>
                          )}
                        </td>
                        <td data-label={kind === 'parts' ? 'Cantidad' : 'Tipo de trabajo'}>
                          {kind === 'parts' ? quantity(entry.part, mp) : roles[a.activity_role]}
                        </td>
                        <td data-label="Referencia">
                          {a.frequency_km == null
                            ? 'Sin frecuencia definida'
                            : kilometers(a.frequency_km) + ' km'}
                        </td>
                        <td>{open ? <ChevronDown size={18} /> : <ChevronRight size={18} />}</td>
                      </tr>
                      {open && (
                        <tr className="plan-expanded-row">
                          <td colSpan={4}>
                            <PlanEntryDetail entry={entry} mp={mp} returnTo={location} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <PlanPages
          offset={offset}
          total={rows.length}
          onChange={(value) =>
            update({
              [kind === 'parts' ? 'planPartsOffset' : 'planTasksOffset']: String(value),
              planItem: '',
              activity: '',
            })
          }
        />
      </section>
    );
  }
  return (
    <section className="maintenance-plans" aria-label="Planes preventivos">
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
        <button
          className="button secondary"
          disabled={panel.isFetching}
          onClick={() =>
            requestNavigation(() => {
              update({ planItem: '', activity: '' }, false, true);
              void panel.refetch();
            })
          }
        >
          <RefreshCw size={17} />
          Actualizar datos
        </button>
      </header>
      {panel.error ? (
        <>
          <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
          {family && (
            <button
              className="text-button"
              onClick={() => filter({ planFamily: '', planMp: '', reviewCode: '' })}
            >
              Ver familias disponibles
            </button>
          )}
        </>
      ) : !data ? (
        <Empty title="Cargando planes…" />
      ) : !data.families.length ? (
        <Empty title="No hay planes disponibles" />
      ) : (
        <>
          <div className="plan-family-bar">
            <InterventionPicker
              label="Familia"
              value={data.family}
              options={data.families.map((value) => ({ value, label: value }))}
              onChange={(value) =>
                filter({
                  planFamily: value,
                  planMp: '',
                  activityMp: [],
                  activityRole: [],
                  activitySearch: '',
                  reviewCode: '',
                  reviewIssue: '',
                  reviewFamily: '',
                  reviewActivity: '',
                })
              }
            />
            <span>{number(data.vehicle_count)} buses</span>
          </div>
          <div className="plan-structure">
            <PlanCycle
              data={data}
              activeMp={mp}
              setMp={changeMp}
              editInterval={(step) =>
                setEditing({ family: data.family, vehicleCount: data.vehicle_count, step })
              }
            />
            {data.special_maintenances.length > 0 && (
              <section className="plan-specials" aria-label="Mantenimientos extraordinarios">
                <h2>
                  <CalendarDays size={18} />
                  Extraordinarios
                </h2>
                <div className="plan-special-options">
                  {data.special_maintenances.map((special, i) => (
                    <div
                      key={JSON.stringify([
                        special.base_maintenance,
                        special.special_maintenance,
                        i,
                      ])}
                    >
                      <button
                        className={
                          'plan-special-button' +
                          (mp === special.special_maintenance ? ' selected' : '')
                        }
                        onClick={() => changeMp(special.special_maintenance)}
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
            )}
          </div>
          <section className="plan-content-panel" aria-label="Contenido del plan">
            <div className="plan-content-filters">
              <label>
                Mostrar MP
                <select
                  aria-label="Mostrar MP"
                  value={invalidMp ? '' : mp}
                  onChange={(event) => changeMp(event.target.value)}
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
                    value={query}
                    placeholder="Actividad, componente o producto…"
                    title={searchHint}
                    onChange={(event) => filter({ activitySearch: event.target.value }, true)}
                  />
                </span>
              </label>
              <MultiSelectFilter
                label="Tipo de trabajo"
                emptyLabel="Todos"
                selected={roleFilter}
                options={Object.entries(roles).map(([value, label]) => ({ value, label }))}
                onChange={(values) => filter({ activityRole: values })}
              />
              <button
                className="text-button"
                onClick={() =>
                  filter({
                    activitySearch: '',
                    activityRole: [],
                    activityMp: [],
                    planMp: 'all',
                    reviewCode: '',
                    reviewIssue: '',
                    reviewFamily: '',
                    reviewActivity: '',
                  })
                }
              >
                Limpiar
              </button>
            </div>
            {oldMps.length > 0 && (
              <div className="plan-legacy-filters">
                MP filtrados: {oldMps.join(', ')}
                <button className="text-button" onClick={() => filter({ activityMp: [] })}>
                  Quitar filtro
                </button>
              </div>
            )}
            {reviewCode && (
              <button
                className="text-button plan-review-filter"
                onClick={() =>
                  filter({
                    reviewCode: '',
                    reviewIssue: '',
                    reviewFamily: '',
                    reviewActivity: '',
                    reviewReturn: '',
                  })
                }
              >
                Ver todo el plan · {reviewCode} ×
              </button>
            )}
            {invalidMp ? (
              <ErrorBox
                error={new Error('Este MP no pertenece al plan. Selecciona uno disponible.')}
              />
            ) : (
              <>
                {panel.isFetching && <p role="status">Actualizando plan…</p>}
                {renderEntries(parts, 'parts', partOffset)}
                {renderEntries(tasks, 'tasks', taskOffset)}
              </>
            )}
          </section>
        </>
      )}
      {editing && (
        <SequenceIntervalEditor
          {...editing}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null);
            onSaved(message);
            void client.invalidateQueries({ queryKey: ['component-family-plans'] });
            void client.invalidateQueries({ queryKey: ['publication-state'] });
          }}
        />
      )}
    </section>
  );
}
