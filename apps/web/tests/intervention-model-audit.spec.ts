import { expect, test } from '@playwright/test';
import {
  blankWork,
  indexInterventionOptions,
  interventionFrequencies,
  interventionProductAvailable,
  interventionProductOptions,
  interventionScopeKey,
  type Campaign,
  type Vehicle,
} from '../src/InterventionModel';
import { interventionRegistration, interventionSubjects } from '../src/InterventionFormState';

const scope = {
  component: 'FILTRO, LÍNEA A',
  system: 'MOTOR',
  codes: ['QA.N'],
  products: [{ code: 'QA.N', description: 'Filtro nuevo' }],
};
const item = { ...blankWork(), component: scope.component, system: scope.system, code: 'QA.N' };
const vehicle: Vehicle = { padron: 'QA-001', performed_on: '2026-11-01', odometer_km: null };
const catalog = {
  components: [
    scope,
    { ...scope, codes: ['DUPLICADO.N'] },
    { component: scope.component, system: '', codes: ['OLD.N'] },
  ],
  vehicles: [{ padron: vehicle.padron, family: 'FAMILIA QA' }],
};

test('the intervention selector indexes exact identities and preserves earlier catalog records', () => {
  expect(blankWork().quantity).toBe(1);
  const empty = indexInterventionOptions();
  expect(empty.componentOptions).toEqual([]);
  expect(empty.vehicleOptions).toEqual([]);
  expect(interventionProductAvailable(item, empty)).toBe(false);
  const indexed = indexInterventionOptions(catalog);
  expect(indexed.scopes.get(interventionScopeKey(item))).toBe(scope);
  expect(indexed.componentOptions.map(({ detail }) => detail)).toEqual([
    'MOTOR',
    'MOTOR',
    'Sistema por definir',
  ]);
  expect(indexed.vehicleOptions).toEqual([
    { value: 'QA-001', label: 'QA-001', detail: 'FAMILIA QA' },
  ]);
  expect(interventionProductAvailable(item, indexed)).toBe(true);
  expect(interventionProductAvailable({ ...item, code: 'DUPLICADO.N' }, indexed)).toBe(false);
  expect(interventionProductAvailable({ ...item, system: '' }, indexed)).toBe(false);
  expect(interventionProductAvailable({ ...item, code: '' }, indexed)).toBe(true);
  expect(interventionProductOptions(scope).at(1)).toEqual({
    value: 'QA.N',
    label: 'Filtro nuevo',
    detail: 'QA.N',
  });
  expect(interventionProductOptions(catalog.components[2]).at(1)).toEqual({
    value: 'OLD.N',
    label: 'Descripción no disponible',
    detail: 'OLD.N',
  });
  expect(interventionProductOptions(undefined)).toEqual([
    { value: '', label: 'Sin producto identificado' },
  ]);
});

test('frequency evaluation preserves uniform zero, mixed rows and missing values for each condition', () => {
  expect(interventionFrequencies([])).toEqual({
    new: { uniform: null, missing: false },
    repair: { uniform: null, missing: false },
  });
  const mixed = [
    { padron: 'QA-001', new_km: 0, repair_km: null },
    { padron: 'QA-002', new_km: 0, repair_km: 125 },
  ];
  expect(interventionFrequencies([mixed[0]])).toEqual({
    new: { uniform: 0, missing: false },
    repair: { uniform: null, missing: true },
  });
  expect(interventionFrequencies(mixed)).toEqual({
    new: { uniform: 0, missing: false },
    repair: { uniform: null, missing: false },
  });
  expect(
    interventionFrequencies([
      { ...mixed[0], new_km: 200, repair_km: 75 },
      { ...mixed[1], new_km: 300, repair_km: null },
    ]),
  ).toEqual({
    new: { uniform: null, missing: false },
    repair: { uniform: null, missing: false },
  });
  expect(
    interventionFrequencies([
      { ...mixed[0], new_km: null, repair_km: 500 },
      { ...mixed[1], new_km: null, repair_km: 500 },
    ]),
  ).toEqual({
    new: { uniform: null, missing: true },
    repair: { uniform: 500, missing: false },
  });
  expect(
    interventionFrequencies([
      { ...mixed[0], new_km: 1000 },
      { ...mixed[1], new_km: 1500, repair_km: null },
    ]),
  ).toEqual({
    new: { uniform: null, missing: false },
    repair: { uniform: null, missing: true },
  });
});

test('intervention writes preserve request identity, exact km and active catalog validation', () => {
  const index = indexInterventionOptions(catalog);
  expect(() => interventionSubjects([item], [vehicle], index, true, false)).not.toThrow();
  expect(() => interventionSubjects([item], [vehicle], index, false, false)).toThrow(
    'Selecciona un componente',
  );
  expect(() =>
    interventionSubjects([{ ...item, system: 'AJENO' }], [vehicle], index, true, false),
  ).toThrow('Selecciona un componente');
  const unknown = { ...vehicle, padron: 'QA-002' };
  expect(() => interventionSubjects([item], [unknown], index, true, false)).toThrow('padrón');
  expect(() => interventionSubjects([item], [unknown], index, true, true)).not.toThrow();

  const campaign: Campaign = {
    id: 'campaign-qa',
    name: 'QA',
    notes: '',
    items: [item],
    version: 5,
  };
  const draft = {
    name: '',
    notes: 'Prueba',
    requestId: 'request-qa',
    items: [item],
    vehicles: [vehicle],
  };
  expect(interventionRegistration(draft, campaign, () => 15000.248)).toEqual({
    request_id: 'request-qa',
    campaign_id: 'campaign-qa',
    campaign_version: 5,
    items: [item],
    notes: 'Prueba',
    vehicles: [{ ...vehicle, odometer_km: 15000.248 }],
  });
  expect(
    interventionRegistration(
      { ...draft, vehicles: [{ ...vehicle, odometer_km: '0' }] },
      undefined,
      () => 100,
    ).vehicles[0].odometer_km,
  ).toBe(0);
  expect(() => interventionRegistration(draft, campaign, () => undefined)).toThrow('kilometraje');
  expect(() =>
    interventionRegistration(
      { ...draft, vehicles: [{ ...vehicle, odometer_km: '' }] },
      campaign,
      () => 100,
    ),
  ).toThrow('kilometraje');
});
