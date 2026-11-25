import { expect, test } from '@playwright/test';
import {
  classicLocation,
  featureLocation,
  isReorganizedPath,
  reorganizedLocation,
} from '../src/reorganization';

const browserWindow = Object.getOwnPropertyDescriptor(globalThis, 'window');
test.beforeEach(() => {
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { location: { origin: 'http://127.0.0.1' } },
  });
});
test.afterEach(() => {
  if (browserWindow) Object.defineProperty(globalThis, 'window', browserWindow);
  else Reflect.deleteProperty(globalThis, 'window');
});

test('old summaries preserve repeated filters and the pinned publication', () => {
  const destination = reorganizedLocation(
    '/app/analisis/resumen?family=UNO&family=DOS&padron=20&dateTo=2026-05-30&analysisCalculation=run&layout=classic&offset=25',
  );
  expect(destination).toBe(
    '/app/datos/salidas?offset=25&view=movimientos&outputsFamily=UNO&outputsFamily=DOS&outputsPadron=20&outputsTo=2026-05-30&outputsCalculation=run',
  );
  expect(reorganizedLocation('/app/datos/salidas?view=resumen&rankingMetric=cost')).toBe(
    '/app/datos/panel?rankingMetric=cost&period=all&componentMetric=cost&vehicleMetric=cost',
  );
  expect(reorganizedLocation('/app/analisis/resumen?rankingMetric=quantity')).toBe(
    '/app/datos/panel?rankingMetric=quantity&period=all',
  );
  expect(reorganizedLocation('/app/analisis/por-componente?calculation_id=run')).toBe(
    '/app/datos/salidas?calculation_id=run&view=componente',
  );
});

test('forecast bookmarks carry the correct tab, publication and offsets', () => {
  const forecast = '/app/mantenimiento/programacion/prevision';
  const projection = '/app/proyeccion/preventiva';
  expect(reorganizedLocation(`${forecast}?forecastTab=vehicles&view=review&offset=25&site=A`)).toBe(
    '/app/mantenimiento/programacion?site=A&scheduleTab=buses&scheduleOffset=25&states=revisar',
  );
  expect(reorganizedLocation(`${forecast}?forecastTab=vehicles`)).toBe(
    '/app/mantenimiento/programacion?scheduleTab=buses&schedulePeriod=90',
  );
  expect(reorganizedLocation(`${forecast}?demandOffset=6&offset=2`)).toBe(
    '/app/mantenimiento/programacion?scheduleTab=demand&scheduleOffset=2&demandProductOffset=6',
  );
  expect(
    reorganizedLocation(`${projection}?view=review&states=vigente&calculation_id=old&offset=75`),
  ).toBe(
    '/app/mantenimiento/programacion?offset=75&scheduleTab=buses&scheduleCalculation=old&states=revisar&scheduleOffset=75',
  );
  expect(
    reorganizedLocation(`${projection}?view=upcoming&calculation_id=old&scheduleCalculation=new`),
  ).toBe(
    '/app/mantenimiento/programacion?scheduleCalculation=new&scheduleTab=buses&schedulePeriod=90&sort=projected_date_asc',
  );
  expect(
    reorganizedLocation(`${projection}?forecastTab=demand&view=review&demandOffset=6&offset=2`),
  ).toBe(
    '/app/mantenimiento/programacion?scheduleTab=demand&demandProductOffset=6&scheduleOffset=2',
  );
  expect(reorganizedLocation('/app/preventivos/vehiculos?offset=5')).toBe(
    '/app/mantenimiento/programacion?offset=5&states=&sort=padron_asc&scheduleOffset=5',
  );
});

test('catalogue detail and review adapters retain distinct routes and scopes', () => {
  const component = reorganizedLocation('/app/componentes/controlados?edit_component=BOMBA');
  expect(component).toBe('/app/catalogo/componentes/detalle?entity_component=BOMBA');
  expect(featureLocation(component)).toMatchObject({
    location: '/app/componentes/controlados?entity_component=BOMBA&edit_component=BOMBA',
    catalogDetail: true,
    codeDetail: false,
  });
  const code = reorganizedLocation('/app/catalogo/codigos?edit_code=UNO%2FDOS');
  expect(code).toBe('/app/catalogo/codigos/UNO%2FDOS');
  expect(featureLocation(code)).toMatchObject({
    location: '/app/componentes/codigos?edit_code=UNO%2FDOS',
    catalogDetail: false,
    codeDetail: true,
  });
  expect(featureLocation('/app/catalogo/codigos/%E1').location).toBe(
    '/app/componentes/codigos?edit_code=',
  );
  expect(featureLocation('/app/catalogo/codigos?view=revision').location).toBe(
    '/app/componentes/pendientes?view=revision',
  );
  expect(featureLocation('/app/catalogo/por-clasificar?status=conflict')).toMatchObject({
    location: '/app/componentes/pendientes?status=unclassified',
    unclassified: true,
  });
  expect(reorganizedLocation('/app/componentes/pendientes')).toBe(
    '/app/catalogo/codigos?view=revision',
  );
});

test('area entry uses the default view and retains its query parameters', () => {
  expect(featureLocation('/app/flota?family=QA').location).toBe(
    '/app/ficha/vehiculos?lista=1&family=QA',
  );
  expect(featureLocation('/app/mantenimiento?site=QA').location).toBe(
    '/app/preventivos/vehiculos?site=QA',
  );
  expect(featureLocation('/app/datos/salidas?view=componente').location).toBe(
    '/app/analisis/por-componente?view=componente',
  );
  expect(featureLocation('/app/datos/salidas?view=movimientos').location).toBe(
    '/app/analisis/resumen?view=movimientos',
  );
  expect(reorganizedLocation('/app/ficha/componentes/detalle?entity_component=QA')).toBe(
    '/app/flota/estado-piezas/detalle?entity_component=QA',
  );
  expect(
    classicLocation(
      '/app/flota/estado-piezas/detalle?entity_component=QA&section=history&codeTab=x',
    ),
  ).toBe('/app/ficha/componentes/detalle?entity_component=QA');
  expect(reorganizedLocation('/app/preventivos/alertas?kind=stock')).toBe(
    '/app/alertas/bandeja?kind=overdue&target=mp',
  );
  expect(reorganizedLocation('/app/unknown?layout=classic&option=one')).toBe(
    '/app/unknown?option=one',
  );
});

test('canonical paths, summary aliases and observation scopes retain their own meaning', () => {
  expect(isReorganizedPath('/app/alertas/criterios')).toBe(true);
  expect(isReorganizedPath('/app/datos/salidas')).toBe(true);
  expect(isReorganizedPath('/app/analisis/resumen')).toBe(false);
  expect(featureLocation('/').area?.id).toBe('inicio');
  expect(featureLocation('/app').area?.id).toBe('inicio');
  expect(featureLocation('/app/catalogo/codigos').area?.id).toBe('catalogo');
  expect(featureLocation('/app/unknown').area).toBeUndefined();
  expect(featureLocation('/app/catalogo/codigos?view=movimientos').location).toBe(
    '/app/componentes/codigos?view=movimientos',
  );
  expect(featureLocation('/app/flota/vehiculos?view=revision').location).toBe(
    '/app/ficha/vehiculos?view=revision',
  );
  expect(reorganizedLocation('/app/flota/vehiculos?view=resumen')).toBe(
    '/app/flota/vehiculos?view=resumen',
  );
  expect(reorganizedLocation('/app/datos/salidas?view=movimientos')).toBe(
    '/app/datos/salidas?view=movimientos',
  );
});

test('canonical detail keys are scoped and old catalog aliases are migrated', () => {
  expect(
    reorganizedLocation('/app/catalogo/componentes?edit_component=UNO&entity_system=MOTOR'),
  ).toBe('/app/catalogo/componentes/detalle?entity_system=MOTOR&entity_component=UNO');
  expect(reorganizedLocation('/app/componentes/tecnicos?edit_code=QA%2F01')).toBe(
    '/app/catalogo/codigos/QA%2F01',
  );
  expect(reorganizedLocation('/app/ficha/vehiculos?edit_component=UNO')).toBe(
    '/app/flota/vehiculos?edit_component=UNO',
  );
  expect(reorganizedLocation('/app/catalogo/codigos?edit_component=UNO')).toBe(
    '/app/catalogo/codigos?edit_component=UNO',
  );
});

test('incoming location can be normalized before a browser exists', () => {
  const window = Object.getOwnPropertyDescriptor(globalThis, 'window');
  Reflect.deleteProperty(globalThis, 'window');
  try {
    expect(reorganizedLocation('/app/datos/salidas?view=resumen')).toBe(
      '/app/datos/panel?period=all',
    );
  } finally {
    if (window) Object.defineProperty(globalThis, 'window', window);
  }
});
