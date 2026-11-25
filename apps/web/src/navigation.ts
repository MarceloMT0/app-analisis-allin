import {
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type SetStateAction,
} from 'react';
import { areas, featureLocation, reorganizedLocation } from './reorganization';
import { hasDrafts, requestNavigation } from './navigationBlocker';
import { applyViewQuery, type ViewQueryPatch } from './queryFilters';
export { areas };

export const modules = [
  {
    id: 'alertas',
    label: 'Alertas',
    description: 'Casos severos y atención',
    views: [
      ['bandeja', 'Bandeja'],
      ['configuracion', 'Configuración'],
    ],
  },
  {
    id: 'ficha',
    label: 'Ficha',
    description: 'Consultar vehículos y componentes de la flota',
    views: [
      ['vehiculos', 'Vehículos'],
      ['componentes', 'Componentes en flota'],
      ['componentes-criticos', 'Componentes críticos'],
      ['consumo-liquidos', 'Consumo de líquidos'],
      ['intervenciones', 'Intervenciones y campañas'],
    ],
  },
  {
    id: 'analisis',
    label: 'Análisis',
    description: 'Investigar salidas y casos repetidos',
    views: [
      ['resumen', 'Resumen de salidas'],
      ['panel', 'Panel de análisis'],
      ['stock', 'Stock y cobertura'],
      ['por-componente', 'Salidas por componente'],
      ['vida-historica', 'Vida histórica'],
      ['salidas-repetidas', 'Salidas repetidas'],
      ['kilometraje', 'Kilometraje'],
    ],
  },
  {
    id: 'preventivos',
    label: 'Preventivos',
    description: 'Revisar mantenimientos y registrar ejecuciones',
    views: [
      ['vehiculos', 'Vehículos'],
      ['alertas', 'Alertas'],
      ['importaciones', 'Importar archivos'],
    ],
  },
  {
    id: 'componentes',
    label: 'Componentes',
    description: 'Gestionar componentes, códigos y planes',
    views: [
      ['controlados', 'Componentes controlados'],
      ['codigos', 'Códigos ERP'],
      ['planes', 'Planes por familia'],
      ['pendientes', 'Con observaciones'],
      ['historial', 'Historial'],
      ['tecnicos', 'Catálogos técnicos'],
    ],
  },
  {
    id: 'proyeccion',
    label: 'Proyección',
    description: 'Consultar próximos MP y demanda estimada',
    views: [['preventiva', 'Proyección preventiva']],
  },
] as const;

const listeners = new Set<() => void>();
const notify = () => listeners.forEach((listener) => listener());
const snapshot = () => window.location.pathname + window.location.search;
// Normalize incoming bookmarks before any screen mounts or starts a request.
const initialLocation = reorganizedLocation(snapshot());
if (initialLocation !== snapshot())
  window.history.replaceState(window.history.state, '', initialLocation);
let position = Number(window.history.state?.allinPosition ?? 0);
let previousLocation = snapshot();
let previousState = window.history.state;
let restoring: { delta: number } | null = null;
let permittedPop = false;
window.history.replaceState({ ...previousState, allinPosition: position }, '');
previousState = window.history.state;
function onPop(event: PopStateEvent) {
  if (restoring) {
    const { delta } = restoring;
    restoring = null;
    requestNavigation(() => {
      permittedPop = true;
      window.history.go(delta);
    });
    return;
  }
  if (!permittedPop && hasDrafts()) {
    restoreCurrentEntry(event.state);
    return;
  }
  permittedPop = false;
  position = Number(event.state?.allinPosition ?? position);
  previousLocation = snapshot();
  previousState = event.state;
  notify();
}

function restoreCurrentEntry(state: { allinPosition?: unknown } | null) {
  const delta = typeof state?.allinPosition === 'number' ? state.allinPosition - position : 0;
  if (delta) {
    restoring = { delta };
    window.history.go(-delta);
  } else {
    const target = snapshot();
    window.history.pushState(previousState, '', previousLocation);
    requestNavigation(() => commit(target, true));
  }
}
function subscribe(listener: () => void) {
  if (!listeners.size) window.addEventListener('popstate', onPop);
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (!listeners.size) window.removeEventListener('popstate', onPop);
  };
}
export function useLocation() {
  return useSyncExternalStore(subscribe, snapshot);
}

/** Scope asynchronous navigation to the view instance that started it. */
export function useViewActive() {
  const active = useRef(false);
  useLayoutEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);
  return active;
}

function commit(target: string, replace: boolean, state?: Record<string, unknown>) {
  if (!replace) {
    window.history.replaceState(
      { ...window.history.state, allinFocus: document.activeElement?.id || undefined },
      '',
    );
    position++;
  }
  const next = { ...window.history.state, ...state, allinPosition: position };
  window.history[replace ? 'replaceState' : 'pushState'](next, '', target);
  previousLocation = snapshot();
  previousState = next;
  notify();
}
export function restoreNavigationFocus() {
  const id = window.history.state?.allinFocus;
  if (typeof id === 'string' && id) document.getElementById(id)?.focus({ preventScroll: true });
}
export function backToQuery(fallback: string) {
  const origin = window.history.state?.allinOrigin;
  const safe =
    typeof origin?.path === 'string' &&
    origin.path.startsWith('/app/') &&
    !origin.path.includes('://');
  requestNavigation(() => {
    const target = safe ? origin.path : fallback;
    commit(reorganizedLocation(target), false, {
      allinOrigin: undefined,
      allinFocus: safe ? origin.focus : undefined,
    });
  });
}

type FeatureRoute = ReturnType<typeof featureLocation>;
type ModuleId = (typeof modules)[number]['id'];
type ViewId = (typeof modules)[number]['views'][number][0];

const areaViews = new Map(
  areas.map(({ id, views }) => [
    id,
    views
      .map(([label, href]) => ({ label, url: new URL(href, window.location.origin) }))
      .sort((left, right) => Number(Boolean(right.url.search)) - Number(Boolean(left.url.search))),
  ]),
);

function isHomePath(path: string) {
  return path === '/' || path === '/app' || path === '/app/';
}

function fichaEntity(
  view: ViewId | undefined,
  segment: string | undefined,
  params: URLSearchParams,
) {
  if (view === 'componentes' && segment === 'detalle') return params.get('entity_component') || '';
  if (view !== 'vehiculos' || !segment) return '';
  try {
    return decodeURIComponent(segment);
  } catch {
    return '';
  }
}

function routeEntity(
  module: ModuleId | undefined,
  view: ViewId | undefined,
  detail: string[],
  params: URLSearchParams,
) {
  if (module === 'ficha') return fichaEntity(view, detail[0], params);
  if (module === 'preventivos' && view !== 'importaciones') return params.get('vehicle') || '';
  if (module === 'componentes')
    return params.get('edit_code') || params.get('edit_component') || '';
  return '';
}

function validDetailPath(
  module: ModuleId | undefined,
  view: ViewId | undefined,
  detail: string[],
  params: URLSearchParams,
) {
  if (!detail.length) return true;
  if (module !== 'ficha') return false;
  if (view === 'vehiculos') return detail.length === 1;
  return (
    view === 'componentes' &&
    detail.join('/') === 'detalle' &&
    params.has('entity_component') &&
    params.has('entity_system')
  );
}

function areaViewName(area: FeatureRoute['area'], actual: URL) {
  if (!area) return undefined;
  const view = actual.searchParams.get('view');
  return areaViews
    .get(area.id)
    ?.find(
      ({ url }) =>
        url.pathname === actual.pathname && (!url.search || url.searchParams.get('view') === view),
    )?.label;
}

function displayViewName(
  adapted: FeatureRoute,
  actual: URL,
  view: readonly [ViewId, string] | undefined,
) {
  if (actual.pathname.startsWith('/app/flota/estado-piezas') && view?.[0] === 'componentes')
    return 'Estado de piezas';
  if (adapted.unclassified) return 'Por clasificar';
  if (adapted.catalogDetail) return 'Componentes';
  if (adapted.codeDetail) return 'Códigos ERP';
  return areaViewName(adapted.area, actual) || view?.[1];
}

function routeListPath(adapted: FeatureRoute, actual: URL) {
  if (adapted.catalogDetail) return '/app/catalogo/componentes';
  if (adapted.codeDetail) return '/app/catalogo/codigos';
  return actual.pathname;
}

function validEntity(adapted: FeatureRoute, detail: string[], entity: string) {
  const requiresEntity = adapted.catalogDetail || adapted.codeDetail || detail.length > 0;
  return !requiresEntity || Boolean(entity);
}

function matchedView(path: string) {
  const [root, moduleId, viewId, ...detail] = path.split('/').filter(Boolean);
  const module = modules.find((item) => item.id === moduleId);
  const view = module?.views.find((item) => item[0] === viewId);
  return { root, module, view, detail };
}

function routeIsValid(
  url: URL,
  match: ReturnType<typeof matchedView>,
  adapted: FeatureRoute,
  entity: string,
) {
  if (isHomePath(url.pathname)) return true;
  const { root, module, view, detail } = match;
  return (
    root === 'app' &&
    Boolean(module && view) &&
    validDetailPath(module?.id, view?.[0], detail, url.searchParams) &&
    validEntity(adapted, detail, entity)
  );
}

function viewBase(match: ReturnType<typeof matchedView>) {
  return match.module && match.view ? `/app/${match.module.id}/${match.view[0]}` : '/app';
}

export function resolveRoute(location: string) {
  const adapted = featureLocation(location);
  const url = new URL(adapted.location, window.location.origin);
  const actual = new URL(location, window.location.origin);
  const match = matchedView(url.pathname);
  const { module, view, detail } = match;
  const entity = routeEntity(module?.id, view?.[0], detail, url.searchParams);
  return {
    home: isHomePath(url.pathname),
    module,
    view,
    entity,
    params: url.searchParams,
    base: viewBase(match),
    area: adapted.area,
    catalogDetail: adapted.catalogDetail,
    codeDetail: adapted.codeDetail,
    unclassified: adapted.unclassified,
    actualParams: actual.searchParams,
    listPath: routeListPath(adapted, actual),
    displayView: displayViewName(adapted, actual, view),
    valid: routeIsValid(url, match, adapted, entity),
  };
}

export function catalogQueryLocation(route: ReturnType<typeof resolveRoute>) {
  const params = new URLSearchParams(route.actualParams);
  for (const key of [
    'reviewCode',
    'reviewIssue',
    'reviewFamily',
    'reviewActivity',
    'reviewPadron',
    'reviewReturn',
    'partsReturn',
    'outputsReturn',
    'repeatedReturn',
    'mileageReturn',
    'alertsReturn',
    'vehicleReturn',
    'entity_component',
    'entity_system',
    'edit_component',
    'edit_code',
    'section',
    'frequencyCode',
    'frequencyFamily',
    'compatibilityCode',
    'codeTab',
    'inboxQuery',
    'inboxView',
    'inboxOffset',
  ])
    params.delete(key);
  return route.listPath + (params.size ? '?' + params : '');
}
function viewStorageKey(route: ReturnType<typeof resolveRoute>) {
  return `${route.listPath}:${route.actualParams.get('view') || ''}`;
}
type ResolvedRoute = ReturnType<typeof resolveRoute>;

const listEntityKeys = [
  'entity_component',
  'entity_system',
  'vehicle',
  'edit_code',
  'edit_component',
];

function remember(route = resolveRoute(snapshot())) {
  if (
    !route.module ||
    !route.view ||
    route.entity ||
    (window.location.pathname !== route.base && window.location.pathname !== route.listPath)
  )
    return;
  const params = new URLSearchParams(window.location.search);
  for (const key of [
    ...listEntityKeys,
    'reviewCode',
    'reviewIssue',
    'reviewFamily',
    'reviewActivity',
    'reviewPadron',
    'reviewReturn',
    'partsReturn',
    'outputsReturn',
    'repeatedReturn',
    'mileageReturn',
    'alertsReturn',
    'vehicleReturn',
    ...(params.has('reviewCode') ? ['activity'] : []),
  ])
    params.delete(key);
  try {
    sessionStorage.setItem(`allin.navigation.v2:${viewStorageKey(route)}`, params.toString());
  } catch {
    /* storage can be disabled */
  }
}

function canKeepCurrentList(current: ResolvedRoute, target: ResolvedRoute) {
  return (
    current.base === target.base &&
    !current.entity &&
    current.unclassified === target.unclassified &&
    current.actualParams.get('view') === target.actualParams.get('view')
  );
}

function restoreListQuery(url: URL, target: ResolvedRoute) {
  try {
    const saved = sessionStorage.getItem(`allin.navigation.v2:${viewStorageKey(target)}`);
    const current = resolveRoute(snapshot());
    if (saved !== null) {
      const explicit = new URLSearchParams(url.search);
      url.search = saved;
      explicit.forEach((value, key) => url.searchParams.set(key, value));
      if (url.pathname === '/app/ficha/vehiculos' && current.base !== url.pathname)
        url.searchParams.delete('lista');
    } else if (canKeepCurrentList(current, target)) {
      const params = new URLSearchParams(window.location.search);
      listEntityKeys.forEach((key) => params.delete(key));
      url.search = params.toString();
    }
  } catch {
    /* navigation works without storage */
  }
}

function isListEntry(params: URLSearchParams) {
  return [...params.keys()].every((key) => key === 'view' || key === 'lista');
}

function leaveView(destination: string, target: ResolvedRoute, replace: boolean) {
  const path = snapshot();
  const current = resolveRoute(path);
  remember(current);
  const origin = { path, focus: document.activeElement?.id || '' };
  const carryOrigin = current.catalogDetail && target.catalogDetail;
  commit(destination, replace, {
    allinOrigin: carryOrigin ? window.history.state?.allinOrigin : origin,
    allinFocus: undefined,
  });
}

export function navigate(path: string, restore = true, replace = false, force = false) {
  const url = new URL(reorganizedLocation(path), window.location.origin);
  const targetRoute = resolveRoute(url.pathname + url.search);
  if (restore && isListEntry(url.searchParams)) restoreListQuery(url, targetRoute);
  const destination = url.pathname + url.search;
  if (snapshot() !== destination)
    requestNavigation(() => leaveView(destination, targetRoute, replace), force);
}

export function clearViewState(keys: string[]) {
  const url = new URL(window.location.href);
  keys.forEach((key) => url.searchParams.delete(key));
  commit(url.pathname + url.search, true);
}

/** Apply a filter change through normal navigation, including stored origin and draft protection. */
export function navigateViewQuery(
  values: ViewQueryPatch,
  clear: readonly string[],
  replace: boolean,
) {
  const url = new URL(window.location.href);
  applyViewQuery(url.searchParams, values, [...clear, ...Object.keys(values)]);
  navigate(url.pathname + url.search, false, replace);
}

/** Change contextual state together, preserving the list page and unrelated filters. */
export function updateDetailQuery(values: ViewQueryPatch) {
  const url = new URL(window.location.href);
  applyViewQuery(url.searchParams, values);
  commit(url.pathname + url.search, true);
}

export function useQueryDraft(committed: string, apply: (value: string) => void) {
  const [draft, setDraft] = useState(committed);
  useEffect(() => setDraft(committed), [committed]);
  useEffect(() => {
    if (draft === committed) return;
    const timer = window.setTimeout(() => apply(draft), 250);
    return () => window.clearTimeout(timer);
  }, [apply, committed, draft]);
  return [draft, setDraft] as const;
}

export function useDetailQuery<T extends string | null>(key: string, initial: T, enabled: boolean) {
  const location = useLocation();
  const value = new URL(location, window.location.origin).searchParams.get(key);
  return [
    enabled ? ((value as T) ?? initial) : initial,
    (next: T) => updateDetailQuery({ [key]: next }),
  ] as const;
}

function criticalSelection(value: string) {
  try {
    const item: { component?: unknown; system?: unknown } | null = JSON.parse(value);
    return typeof item?.component === 'string' && typeof item.system === 'string'
      ? [{ component: item.component, system: item.system }]
      : [];
  } catch {
    return [];
  }
}

function readList(params: URLSearchParams, key: string) {
  const values = params.getAll(key).filter(Boolean);
  return key === 'critical' ? values.flatMap(criticalSelection) : values;
}

function read<T>(params: URLSearchParams, key: string, initial: T): T {
  if (!params.has(key)) return initial;
  if (Array.isArray(initial)) return readList(params, key) as T;
  if (typeof initial === 'number') {
    const value = Number(params.get(key));
    return (Number.isFinite(value) && value >= 0 ? value : initial) as T;
  }
  return params.get(key) as T;
}

const navigationEntities = new Set([
  'vehicle',
  'edit_code',
  'edit_component',
  'compatibilityCode',
  'frequencyCode',
  'frequencyFamily',
]);
const retainedOffsets = new Set([
  'offset',
  'section',
  'codeTab',
  'inboxQuery',
  'inboxView',
  'inboxOffset',
]);

function keepsEmptyList<T>(result: T, initial: T) {
  return Array.isArray(result) && !result.length && Array.isArray(initial) && initial.length > 0;
}

function writeViewParameter<T>(
  params: URLSearchParams,
  key: string,
  result: T,
  initial: T,
  defaults: string,
) {
  params.delete(key);
  if (keepsEmptyList(result, initial)) {
    params.append(key, '');
    return;
  }
  if (result === null || result === '' || JSON.stringify(result) === defaults) return;
  const values = Array.isArray(result) ? result : [result];
  values.forEach((item) =>
    params.append(key, typeof item === 'object' ? JSON.stringify(item) : String(item)),
  );
}

function commitViewParameter<T>(
  key: string,
  initial: T,
  defaults: string,
  next: SetStateAction<T>,
) {
  const url = new URL(window.location.href);
  const params = url.searchParams;
  const result =
    typeof next === 'function' ? (next as (previous: T) => T)(read(params, key, initial)) : next;
  writeViewParameter(params, key, result, initial, defaults);
  const entity = navigationEntities.has(key);
  if (!entity && !retainedOffsets.has(key)) params.delete('offset');
  if (entity) remember();
  commit(url.pathname + url.search, !entity);
}

/** Query state survives reload, browser history and returning to a saved list. */
export function useViewState<T>(key: string, initial: T): [T, (value: SetStateAction<T>) => void] {
  const location = useLocation();
  const raw = new URL(location, window.location.origin).search;
  const defaults = JSON.stringify(initial);
  const value = useMemo(() => read(new URLSearchParams(raw), key, initial), [raw, key, defaults]);
  return [value, (next) => commitViewParameter(key, initial, defaults, next)];
}
