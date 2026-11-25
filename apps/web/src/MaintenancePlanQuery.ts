import { useMemo } from 'react';
import type { FamilyPlanComponentActivity, FamilyPlanPanel } from './api';
import { navigate } from './navigation';
import { textSearch } from './textSearch';

export type Activity = FamilyPlanComponentActivity;
export type Part = Activity['parts'][number];
export type Entry = { id: string; activity: Activity; part?: Part };
export const planRoles = { change: 'Cambio', review: 'Inspección', other: 'Otro trabajo' };

type PlanPatch = Record<string, string | string[]>;
const contentKeys = new Set(['activitySearch', 'activityRole', 'activityMp', 'reviewCode']);

export function updatePlan(values: PlanPatch, replace = false, force = false) {
  const next = new URLSearchParams(window.location.search);
  Object.entries(values).forEach(([key, value]) => {
    next.delete(key);
    if (Array.isArray(value)) value.forEach((item) => next.append(key, item));
    else if (value) next.set(key, value);
  });
  navigate('/app/mantenimiento/planes' + (next.size ? '?' + next : ''), false, replace, force);
}

export function filterPlan(values: PlanPatch, replace = false) {
  updatePlan(
    { planPartsOffset: '', planTasksOffset: '', planItem: '', activity: '', ...values },
    replace,
  );
}

export function changePlanMp(value: string) {
  filterPlan({ planMp: value, activityMp: [] });
}

export function planOffset(value: string | null) {
  const parsed = Number(value);
  return Number.isSafeInteger(parsed) && parsed >= 0 ? parsed : 0;
}

export function togglePlanEntry(id: string, open: boolean) {
  if (open) {
    updatePlan({
      planItem: '',
      activity: '',
      reviewCode: '',
      reviewIssue: '',
      reviewFamily: '',
      reviewActivity: '',
    });
  } else {
    updatePlan({ planItem: id, activity: '' });
  }
}

function contentFilterKey(params: URLSearchParams) {
  const filters = new URLSearchParams();
  for (const [key, value] of params) {
    if (contentKeys.has(key)) filters.append(key, value);
  }
  return filters.toString();
}

function contentFilters(key: string) {
  const filters = new URLSearchParams(key);
  return {
    query: filters.get('activitySearch') || '',
    roleFilter: filters.getAll('activityRole').filter((value) => Object.hasOwn(planRoles, value)),
    oldMps: filters.getAll('activityMp').filter(Boolean),
    reviewCode: filters.get('reviewCode') || '',
  };
}

type PlanFilters = ReturnType<typeof contentFilters>;

function partHasCode(part: Part, code: string) {
  return part.code === code || part.associated_codes?.includes(code);
}

function activityHasCode(activity: Activity, code: string) {
  return activity.codes.includes(code) || activity.parts?.some((part) => partHasCode(part, code));
}

function defaultMp(data: FamilyPlanPanel | undefined, reviewed: Activity | undefined) {
  const reviewMp = reviewed?.maintenance_types[0];
  if (reviewMp) return reviewMp;
  if (!data) return 'all';
  return data.sequence_steps[0]?.current_maintenance || data.maintenance_types[0] || 'all';
}

function expandedActivities(activities?: Activity[]): Entry[] {
  return (activities ?? []).flatMap((activity, index) => {
    const key = [
      activity.family,
      activity.component,
      activity.system,
      activity.activity,
      activity.source_rows,
    ];
    const parts = activity.parts ?? [];
    if (activity.activity_role !== 'change' || !parts.length)
      return [{ id: JSON.stringify([...key, index]), activity }];
    return parts.map((part, order) => ({
      id: JSON.stringify([...key, part.source_row, part.code, order]),
      activity,
      part,
    }));
  });
}

function inPlanMp(activity: Activity, mp: string, legacy: string[]) {
  if (mp !== 'all' && !activity.maintenance_types.includes(mp)) return false;
  return !legacy.length || legacy.some((value) => activity.maintenance_types.includes(value));
}

function matchesPlanReferences(activity: Activity, references: Part[], filters: PlanFilters) {
  if (filters.roleFilter.length && !filters.roleFilter.includes(activity.activity_role))
    return false;
  const code = filters.reviewCode;
  return (
    !code || activity.codes.includes(code) || references.some((part) => partHasCode(part, code))
  );
}

function planSearchFields(activity: Activity, references: Part[]) {
  return [
    activity.activity,
    activity.component,
    activity.system,
    ...activity.codes,
    ...references.flatMap((part) => [
      part.description,
      part.code,
      ...(part.associated_codes ?? []),
    ]),
  ];
}

function groupPlanEntries(entries: Entry[], mp: string, filters: PlanFilters) {
  const match = textSearch(filters.query, { words: true, ignoreAccents: true });
  const hasText = Boolean(filters.query.trim());
  const visible: Entry[] = [],
    parts: Entry[] = [],
    tasks: Entry[] = [];
  for (const entry of entries) {
    const { activity, part } = entry;
    const references = part ? [part] : (activity.parts ?? []);
    if (!inPlanMp(activity, mp, filters.oldMps)) continue;
    if (!matchesPlanReferences(activity, references, filters)) continue;
    if (hasText && !match.fields(planSearchFields(activity, references))) continue;
    visible.push(entry);
    (activity.activity_role === 'change' ? parts : tasks).push(entry);
  }
  return { visible, parts, tasks };
}

function legacyEntry(entries: Entry[], activity: string, reviewCode: string) {
  if (activity)
    return entries.find(
      (entry) => entry.activity.activity.trim().toLocaleUpperCase('es') === activity,
    );
  if (!reviewCode) return undefined;
  return entries.find(
    (entry) => entry.part?.code === reviewCode || entry.activity.codes.includes(reviewCode),
  );
}

export function usePlanContents(data: FamilyPlanPanel | undefined, params: URLSearchParams) {
  const filterKey = contentFilterKey(params);
  const filters = useMemo(() => contentFilters(filterKey), [filterKey]);
  const activities = data?.activities;
  const reviewed = useMemo(
    () => activities?.find((activity) => activityHasCode(activity, filters.reviewCode)),
    [activities, filters.reviewCode],
  );
  const explicitMp = params.get('planMp');
  const mp = explicitMp || (filters.oldMps.length ? 'all' : defaultMp(data, reviewed));
  const entries = useMemo(() => expandedActivities(activities), [activities]);
  const { visible, parts, tasks } = useMemo(
    () => groupPlanEntries(entries, mp, filters),
    [entries, mp, filters],
  );
  const selected = params.get('planItem');
  const selectedEntry = selected
    ? visible.find((entry) => entry.id === selected)
    : legacyEntry(visible, params.get('activity') || '', filters.reviewCode);
  return { ...filters, mp, parts, tasks, selectedId: selectedEntry?.id };
}
