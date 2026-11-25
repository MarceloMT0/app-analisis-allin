import {
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type SetStateAction,
} from 'react';
import { featureLocation, reorganizedLocation } from './reorganization';
import { hasDrafts, requestNavigation } from './navigationBlocker';
import { applyViewQuery, type ViewQueryPatch } from './queryFilters';
export { areas } from './reorganization';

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
    const delta =
      typeof event.state?.allinPosition === 'number' ? event.state.allinPosition - position : 0;
    if (delta) {
      restoring = { delta };
      window.history.go(-delta);
    } else {
      const target = snapshot();
      window.history.pushState(previousState, '', previousLocation);
      requestNavigation(() => commit(target, true));
    }
    return;
  }
  permittedPop = false;
  position = Number(event.state?.allinPosition ?? position);
  previousLocation = snapshot();
  previousState = event.state;
  notify();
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

export function resolveRoute(location: string) {
  const adapted = featureLocation(location);
  const url = new URL(adapted.location, window.location.origin);
  const actual = new URL(location, window.location.origin);
  const parts = url.pathname.split('/').filter(Boolean);
  const home = url.pathname === '/' || url.pathname === '/app' || url.pathname === '/app/';
  const module = modules.find((item) => item.id === parts[1]);
  const view = module?.views.find((item) => item[0] === parts[2]);
  const detail = parts.slice(3);
  const validDetail =
    detail.length === 0 ||
    (module?.id === 'ficha' &&
      ((view?.[0] === 'vehiculos' && detail.length === 1) ||
        (view?.[0] === 'componentes' &&
          detail.join('/') === 'detalle' &&
          url.searchParams.has('entity_component') &&
          url.searchParams.has('entity_system'))));
  let entity = '';
  try {
    entity =
      module?.id === 'ficha' && view?.[0] === 'vehiculos' && detail[0]
        ? decodeURIComponent(detail[0])
        : module?.id === 'ficha' && view?.[0] === 'componentes' && detail[0] === 'detalle'
          ? url.searchParams.get('entity_component') || ''
          : module?.id === 'preventivos' && view?.[0] !== 'importaciones'
            ? url.searchParams.get('vehicle') || ''
            : module?.id === 'componentes'
              ? url.searchParams.get('edit_code') || url.searchParams.get('edit_component') || ''
              : '';
  } catch {
    /* invalid encoded identifier */
  }
  return {
    home,
    module,
    view,
    entity,
    params: url.searchParams,
    base: module && view ? `/app/${module.id}/${view[0]}` : '/app',
    area: adapted.area,
    catalogDetail: adapted.catalogDetail,
    codeDetail: adapted.codeDetail,
    unclassified: adapted.unclassified,
    actualParams: actual.searchParams,
    listPath: adapted.catalogDetail
      ? '/app/catalogo/componentes'
      : adapted.codeDetail
        ? '/app/catalogo/codigos'
        : actual.pathname,
    displayView:
      actual.pathname.startsWith('/app/flota/estado-piezas') && view?.[0] === 'componentes'
        ? 'Estado de piezas'
        : adapted.unclassified
          ? 'Por clasificar'
          : adapted.catalogDetail
            ? 'Componentes'
            : adapted.codeDetail
              ? 'Códigos ERP'
              : [...(adapted.area?.views ?? [])]
                  .sort(
                    (left, right) => Number(right[1].includes('?')) - Number(left[1].includes('?')),
                  )
                  .find(([, href]) => {
                    const candidate = new URL(href, window.location.origin);
                    return (
                      candidate.pathname === actual.pathname &&
                      (!candidate.search ||
                        candidate.searchParams.get('view') === actual.searchParams.get('view'))
                    );
                  })?.[0] || view?.[1],
    valid:
      home ||
      (parts[0] === 'app' &&
        Boolean(
          module &&
          view &&
          validDetail &&
          (!(adapted.catalogDetail || adapted.codeDetail) || entity),
        ) &&
        (!detail.length || Boolean(entity))),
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
function remember() {
  const route = resolveRoute(snapshot());
  if (
    !route.module ||
    !route.view ||
    route.entity ||
    (window.location.pathname !== route.base && window.location.pathname !== route.listPath)
  )
    return;
  const params = new URLSearchParams(window.location.search);
  for (const key of [
    'entity_component',
    'entity_system',
    'vehicle',
    'edit_code',
    'edit_component',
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
export function navigate(path: string, restore = true, replace = false, force = false) {
  const url = new URL(reorganizedLocation(path), window.location.origin);
  const targetRoute = resolveRoute(url.pathname + url.search);
  const onlyStructural = [...url.searchParams.keys()].every(
    (key) => key === 'view' || key === 'lista',
  );
  if (restore && (!url.search || onlyStructural)) {
    try {
      const saved = sessionStorage.getItem(`allin.navigation.v2:${viewStorageKey(targetRoute)}`);
      if (saved !== null) {
        const explicit = new URLSearchParams(url.search);
        url.search = saved;
        explicit.forEach((value, key) => url.searchParams.set(key, value));
        if (
          url.pathname === '/app/ficha/vehiculos' &&
          resolveRoute(snapshot()).base !== url.pathname
        )
          url.searchParams.delete('lista');
      } else if (
        resolveRoute(snapshot()).base === targetRoute.base &&
        !resolveRoute(snapshot()).entity &&
        resolveRoute(snapshot()).unclassified === targetRoute.unclassified &&
        resolveRoute(snapshot()).actualParams.get('view') === targetRoute.actualParams.get('view')
      ) {
        const params = new URLSearchParams(window.location.search);
        for (const key of [
          'entity_component',
          'entity_system',
          'vehicle',
          'edit_code',
          'edit_component',
        ])
          params.delete(key);
        url.search = params.toString();
      }
    } catch {
      /* navigation works without storage */
    }
  }
  if (snapshot() === url.pathname + url.search) return;
  requestNavigation(() => {
    remember();
    const origin = { path: snapshot(), focus: document.activeElement?.id || '' };
    const carryOrigin = resolveRoute(snapshot()).catalogDetail && targetRoute.catalogDetail;
    commit(url.pathname + url.search, replace, {
      allinOrigin: carryOrigin ? window.history.state?.allinOrigin : origin,
      allinFocus: undefined,
    });
  }, force);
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

function read<T>(params: URLSearchParams, key: string, initial: T): T {
  if (!params.has(key)) return initial;
  if (Array.isArray(initial)) {
    const values = params.getAll(key).filter(Boolean);
    if (key !== 'critical') return values as T;
    return values.flatMap((value) => {
      try {
        const item = JSON.parse(value);
        return item && typeof item.component === 'string' && typeof item.system === 'string'
          ? [{ component: item.component, system: item.system }]
          : [];
      } catch {
        return [];
      }
    }) as T;
  }
  if (typeof initial === 'number') {
    const value = Number(params.get(key));
    return (Number.isFinite(value) && value >= 0 ? value : initial) as T;
  }
  return params.get(key) as T;
}

/** Query state survives reload, browser history and returning to a saved list. */
export function useViewState<T>(key: string, initial: T): [T, (value: SetStateAction<T>) => void] {
  const location = useLocation();
  const raw = new URL(location, window.location.origin).search;
  const defaults = JSON.stringify(initial);
  const value = useMemo(() => read(new URLSearchParams(raw), key, initial), [raw, key, defaults]);
  function setValue(next: SetStateAction<T>) {
    const url = new URL(window.location.href);
    const previous = read(url.searchParams, key, initial);
    const result = typeof next === 'function' ? (next as (previous: T) => T)(previous) : next;
    url.searchParams.delete(key);
    if (Array.isArray(result) && !result.length && Array.isArray(initial) && initial.length)
      url.searchParams.append(key, '');
    else if (result !== null && result !== '' && JSON.stringify(result) !== defaults) {
      for (const item of Array.isArray(result) ? result : [result])
        url.searchParams.append(
          key,
          typeof item === 'object' ? JSON.stringify(item) : String(item),
        );
    }
    const entity = [
      'vehicle',
      'edit_code',
      'edit_component',
      'compatibilityCode',
      'frequencyCode',
      'frequencyFamily',
    ].includes(key);
    if (
      key !== 'offset' &&
      !entity &&
      !['section', 'codeTab', 'inboxQuery', 'inboxView', 'inboxOffset'].includes(key)
    )
      url.searchParams.delete('offset');
    if (entity) {
      remember();
      commit(url.pathname + url.search, false);
    } else commit(url.pathname + url.search, true);
  }
  return [value, setValue];
}
