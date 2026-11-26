import { expect, test } from '@playwright/test';
import type * as Navigation from '../src/navigation';
import { presentNavigationGuard, registerDraft } from '../src/navigationBlocker';

const browserWindow = Object.getOwnPropertyDescriptor(globalThis, 'window');
const browserDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
const browserStorage = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');
const location = new URL('http://127.0.0.1/app');
const stored = new Map<string, string>();
const focused: FocusOptions[] = [];
const lookup: string[] = [];
let pushedEntries = 0;
const history = {
  state: null as Record<string, unknown> | null,
  replaceState(state: Record<string, unknown> | null, _title: string, target?: string) {
    this.state = state;
    if (target) location.href = new URL(target, location.origin).href;
  },
  pushState(state: Record<string, unknown>, title: string, target: string) {
    pushedEntries++;
    this.replaceState(state, title, target);
  },
};
let routing: typeof Navigation;

test.beforeAll(async () => {
  Object.defineProperty(globalThis, 'window', { configurable: true, value: { location, history } });
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: {
      activeElement: { id: 'focus-origin' },
      getElementById(id: string) {
        lookup.push(id);
        if (id === 'focus-origin')
          return { focus: (options: FocusOptions) => focused.push(options) };
        return null;
      },
    },
  });
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    value: {
      getItem: (key: string) => stored.get(key) ?? null,
      setItem: (key: string, value: string) => stored.set(key, value),
    },
  });
  routing = await import('../src/navigation');
});

test.afterAll(() => {
  if (browserWindow) Object.defineProperty(globalThis, 'window', browserWindow);
  else Reflect.deleteProperty(globalThis, 'window');
  if (browserDocument) Object.defineProperty(globalThis, 'document', browserDocument);
  else Reflect.deleteProperty(globalThis, 'document');
  if (browserStorage) Object.defineProperty(globalThis, 'sessionStorage', browserStorage);
  else Reflect.deleteProperty(globalThis, 'sessionStorage');
});

test('routing preserves valid home aliases and rejects incomplete details and unrelated paths', () => {
  for (const path of ['/', '/app', '/app/']) {
    expect(routing.resolveRoute(path)).toMatchObject({ home: true, valid: true, base: '/app' });
  }
  for (const path of [
    '/app/flota/vehiculos/%E1',
    '/app/flota/vehiculos/1/not-a-child',
    '/app/flota/estado-piezas/detalle?entity_component=QA',
    '/app/catalogo/componentes/detalle?entity_system=MOTOR',
    '/other/analisis/panel',
    '/app/analisis/missing',
  ]) {
    expect(routing.resolveRoute(path).valid, path).toBe(false);
  }
  expect(routing.resolveRoute('/app/flota/vehiculos/ONE%2FTWO')).toMatchObject({
    valid: true,
    entity: 'ONE/TWO',
    base: '/app/ficha/vehiculos',
  });
  expect(
    routing.resolveRoute('/app/flota/estado-piezas/detalle?entity_component=QA&entity_system='),
  ).toMatchObject({ valid: true, entity: 'QA', displayView: 'Estado de piezas' });
});

test('routing distinguishes canonical list titles, catalog detail identity and old modal keys', () => {
  const { resolveRoute, catalogQueryLocation } = routing;
  const code = resolveRoute(
    '/app/catalogo/codigos/QA%2F01?codeTab=frequency&reviewCode=old&query=QA*&family=A&family=B',
  );
  expect(code).toMatchObject({
    valid: true,
    codeDetail: true,
    entity: 'QA/01',
    displayView: 'Códigos ERP',
    listPath: '/app/catalogo/codigos',
  });
  expect(catalogQueryLocation(code)).toBe('/app/catalogo/codigos?query=QA*&family=A&family=B');
  expect(resolveRoute('/app/catalogo/codigos?view=revision').displayView).toBe('Con observaciones');
  expect(resolveRoute('/app/catalogo/codigos?view=movimientos').displayView).toBe('Códigos ERP');
  expect(resolveRoute('/app/catalogo/por-clasificar').displayView).toBe('Por clasificar');
  expect(resolveRoute('/app/catalogo/componentes/detalle?entity_component=QA')).toMatchObject({
    valid: true,
    entity: 'QA',
    listPath: '/app/catalogo/componentes',
    displayView: 'Componentes',
  });
  expect(resolveRoute('/app/mantenimiento/programacion?vehicle=47').entity).toBe('47');
  expect(resolveRoute('/app/datos/importaciones?vehicle=47').entity).toBe('');
  expect(resolveRoute('/app/componentes/controlados?edit_component=QA').entity).toBe('QA');
  expect(resolveRoute('/app/componentes/codigos?edit_code=QA.N').entity).toBe('QA.N');
});

test('list labels and detail validity depend on the matched view and resource', () => {
  const { resolveRoute } = routing;
  expect(resolveRoute('/app/flota/estado-piezas?entity_component=NOT-AN-ENTITY')).toMatchObject({
    valid: true,
    entity: '',
    displayView: 'Estado de piezas',
  });
  expect(resolveRoute('/app/flota/vehiculos/detalle?entity_component=NOT-A-BUS')).toMatchObject({
    valid: true,
    entity: 'detalle',
  });
  expect(resolveRoute('/app/flota/estado-piezas-inexistente')).toMatchObject({
    valid: false,
    displayView: undefined,
  });
  expect(resolveRoute('/app/componentes/codigos/ajeno?edit_code=QA')).toMatchObject({
    valid: false,
  });
  expect(resolveRoute('/app/datos/stock?view=custom')).toMatchObject({
    valid: true,
    displayView: 'Stock y cobertura',
  });
  expect(resolveRoute('/app/datos/salidas/repeticiones?view=custom')).toMatchObject({
    valid: true,
    displayView: 'Repeticiones',
  });
  expect(resolveRoute('/app/analisis/resumen')).toMatchObject({
    valid: true,
    displayView: 'Resumen de salidas',
  });
});

test('navigation restores repeated list filters and keeps the original catalogue return', () => {
  const { navigate, backToQuery } = routing;
  navigate('/app/flota/vehiculos?family=A&family=B&offset=25&lista=1', false);
  navigate('/app/datos/stock?site=QA', false);
  navigate('/app/flota/vehiculos?lista=1');
  expect(location.search).toBe('?family=A&family=B&offset=25&lista=1');
  navigate('/app/flota/vehiculos?query=EX*');
  expect(location.search).toBe('?query=EX*');
  navigate('/app/catalogo/componentes/detalle?entity_component=QA&entity_system=MOTOR', false);
  navigate('/app/catalogo/componentes/detalle?entity_component=QB&entity_system=AIRE', false);
  expect(history.state?.allinOrigin).toEqual({
    path: '/app/flota/vehiculos?query=EX*',
    focus: 'focus-origin',
  });
  backToQuery('/app/catalogo/componentes');
  expect(location.pathname + location.search).toBe('/app/flota/vehiculos?query=EX*');
  expect(history.state?.allinFocus).toBe('focus-origin');
});

test('same-view navigation keeps existing filters with no saved history and works without storage', () => {
  const { navigate } = routing;
  navigate('/app/datos/salidas?view=movimientos&outputsFamily=A&outputsOffset=25', false);
  stored.clear();
  navigate('/app/datos/salidas?view=movimientos');
  expect(location.search).toBe('?view=movimientos&outputsFamily=A&outputsOffset=25');
  const storage = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    get() {
      throw new Error('Bloqueado');
    },
  });
  try {
    navigate('/app/flota/estado-piezas');
    expect(location.pathname).toBe('/app/flota/estado-piezas');
  } finally {
    if (storage) Object.defineProperty(globalThis, 'sessionStorage', storage);
  }
});

test('a catalog detail opened without a prior browser entry can switch components', () => {
  const { navigate } = routing;
  navigate('/app/catalogo/componentes/detalle?entity_component=QA&entity_system=MOTOR', false);
  history.replaceState(null, '');
  navigate('/app/catalogo/componentes/detalle?entity_component=QB&entity_system=AIRE', false);
  expect(location.search).toBe('?entity_component=QB&entity_system=AIRE');
  expect(history.state?.allinOrigin).toBeUndefined();
});

test('navigation defaults add a history entry after obtaining permission to leave a draft', () => {
  const { navigate } = routing;
  navigate('/app/datos/stock', false, true);
  const original = pushedEntries;
  const clear = registerDraft(() => true);
  const guard: { proceed?: () => void } = {};
  const stop = presentNavigationGuard((proceed) => {
    guard.proceed = proceed;
  });
  try {
    navigate('/app/flota/estado-piezas', false);
    expect(location.pathname).toBe('/app/datos/stock');
    expect(pushedEntries).toBe(original);
    expect(guard.proceed).toBeDefined();
    clear();
    guard.proceed?.();
    expect(location.pathname).toBe('/app/flota/estado-piezas');
    expect(pushedEntries).toBe(original + 1);
  } finally {
    clear();
    stop();
  }
});

test('return uses the supplied list when the original entry is missing or unsuitable', () => {
  const { backToQuery, navigate } = routing;
  for (const origin of [
    null,
    {},
    { path: 'other' },
    { path: '/app/catalogo?next=http://example.com' },
  ]) {
    navigate('/app/datos/stock?offset=25', false);
    history.replaceState(origin === null ? null : { allinOrigin: origin }, '');
    const original = pushedEntries;

    backToQuery('/app/catalogo/componentes?query=QA*');

    expect(location.pathname + location.search).toBe('/app/catalogo/componentes?query=QA*');
    expect(pushedEntries).toBe(original + 1);
    expect(history.state?.allinOrigin).toBeUndefined();
    expect(history.state?.allinFocus).toBeUndefined();
  }
});

test('return focuses the saved control without scrolling and tolerates absent controls', () => {
  const { restoreNavigationFocus } = routing;
  lookup.length = 0;
  focused.length = 0;
  for (const state of [null, { allinFocus: '' }, { allinFocus: 27 }, { allinFocus: 'gone' }]) {
    history.replaceState(state, '');
    restoreNavigationFocus();
  }
  expect(lookup).toEqual(['gone']);
  expect(focused).toEqual([]);

  history.replaceState({ allinFocus: 'focus-origin' }, '');
  restoreNavigationFocus();
  expect(lookup).toEqual(['gone', 'focus-origin']);
  expect(focused).toEqual([{ preventScroll: true }]);
});

test('filter and detail changes keep unrelated query values and replace the active entry', () => {
  const { clearViewState, navigate, navigateViewQuery, updateDetailQuery } = routing;
  navigate('/app/flota/vehiculos?family=A&family=B&query=old&offset=50&lista=1', false);
  const original = pushedEntries;

  navigateViewQuery({ query: 'QA*' }, ['offset'], true);
  expect(location.pathname + location.search).toBe(
    '/app/flota/vehiculos?family=A&family=B&lista=1&query=QA*',
  );
  expect(pushedEntries).toBe(original);

  updateDetailQuery({ vehicleReturn: '/app/ficha/vehiculos', tab: 'salidas' });
  expect(location.searchParams.getAll('family')).toEqual(['A', 'B']);
  expect(location.searchParams.get('vehicleReturn')).toBe('/app/ficha/vehiculos');
  expect(location.searchParams.get('tab')).toBe('salidas');
  expect(pushedEntries).toBe(original);

  clearViewState(['vehicleReturn', 'tab']);
  expect(location.search).toBe('?family=A&family=B&lista=1&query=QA*');
  expect(pushedEntries).toBe(original);
});
