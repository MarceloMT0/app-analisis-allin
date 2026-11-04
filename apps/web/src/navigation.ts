import { useMemo, useSyncExternalStore, type SetStateAction } from 'react';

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
      ['por-componente', 'Salidas por componente'],
      ['vida-historica', 'Vida histórica'],
      ['salidas-repetidas', 'Salidas repetidas'],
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
      ['pendientes', 'Pendientes de clasificación'],
      ['historial', 'Historial'],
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
function subscribe(listener: () => void) {
  if (!listeners.size) window.addEventListener('popstate', notify);
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (!listeners.size) window.removeEventListener('popstate', notify);
  };
}
const snapshot = () => window.location.pathname + window.location.search;
export function useLocation() {
  return useSyncExternalStore(subscribe, snapshot);
}

export function resolveRoute(location: string) {
  const url = new URL(location, window.location.origin);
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
    valid:
      home ||
      (parts[0] === 'app' &&
        Boolean(module && view && validDetail) &&
        (!detail.length || Boolean(entity))),
  };
}

function remember() {
  const route = resolveRoute(snapshot());
  if (!route.module || !route.view || route.entity || window.location.pathname !== route.base)
    return;
  const params = new URLSearchParams(window.location.search);
  for (const key of ['entity_component', 'entity_system', 'vehicle', 'edit_code', 'edit_component'])
    params.delete(key);
  try {
    sessionStorage.setItem(`allin.navigation.v1:${route.base}`, params.toString());
  } catch {
    /* storage can be disabled */
  }
}
export function navigate(path: string, restore = true, replace = false) {
  remember();
  const url = new URL(path, window.location.origin);
  if (restore && !url.search) {
    try {
      const saved = sessionStorage.getItem(`allin.navigation.v1:${url.pathname}`);
      if (saved !== null) {
        url.search = saved;
        if (
          url.pathname === '/app/ficha/vehiculos' &&
          resolveRoute(snapshot()).base !== url.pathname
        )
          url.searchParams.delete('lista');
      } else if (resolveRoute(snapshot()).base === url.pathname) {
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
  if (replace) window.history.replaceState(null, '', url.pathname + url.search);
  else window.history.pushState(null, '', url.pathname + url.search);
  notify();
}

export function clearViewState(keys: string[]) {
  const url = new URL(window.location.href);
  keys.forEach((key) => url.searchParams.delete(key));
  window.history.replaceState(null, '', url.pathname + url.search);
  notify();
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
    const entity = ['vehicle', 'edit_code', 'edit_component'].includes(key);
    if (key !== 'offset' && !entity) url.searchParams.delete('offset');
    if (entity) {
      remember();
      window.history.pushState(null, '', url.pathname + url.search);
    } else window.history.replaceState(null, '', url.pathname + url.search);
    notify();
  }
  return [value, setValue];
}
