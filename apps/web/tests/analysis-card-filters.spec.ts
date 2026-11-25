import { expect, test } from '@playwright/test';
import { kinds, hasMaintenance, parseCardFilters } from '../src/analysisCardCatalog';

test('keeps exact scope, wildcard strings, and the limits of supported fields', () => {
  const maintenanceCard = kinds.find(hasMaintenance)!;
  const filters = {
    [maintenanceCard]: { maintenance: 'M'.repeat(200) },
    outputs: {
      componentScope: JSON.stringify(['X'.repeat(300), '']),
      system: '',
      condition: 'C'.repeat(100),
    },
    cost: { componentScope: JSON.stringify(['X', '']) },
    preventive: { states: ['proximo', 'sin_registro'] },
    parts: { states: ['Vigente', 'Otro estado publicado'] },
    demand: { horizon: 90, origin: 'padron', unit: 'U'.repeat(50) },
    repeated: { caseTypes: ['C'.repeat(100)], severities: [] },
    doc_01_movements: {
      offset: 0,
      top: 30,
      caseId: 1_000_000,
      code: 'ERP*',
      workOrder: 'OT*',
      query: 'Q'.repeat(200),
    },
  };
  expect(parseCardFilters(null)).toEqual({});
  expect(parseCardFilters(JSON.stringify(filters))).toEqual(filters);
});

test('rejects unknown fields, out-of-range values and filters with the wrong scope', () => {
  const invalid = [
    { unknown: {} },
    { outputs: null },
    { outputs: [] },
    { outputs: { unsupported: true } },
    { outputs: { componentScope: '["", "MOTOR"]' } },
    { outputs: { componentScope: '["FILTRO", 3]' } },
    { outputs: { componentScope: JSON.stringify(['X'.repeat(301), '']) } },
    { preventive: { system: '' } },
    { demand: { condition: '' } },
    { preventive: { states: ['Vigente'] } },
    { parts: { states: ['X'.repeat(101)] } },
    { parts: { horizon: 90 } },
    { demand: { horizon: '90' } },
    { demand: { origin: 'family' } },
    { outputs: { unit: 'UN' } },
    { outputs: { maintenance: 'MP2' } },
    { repeated: { caseTypes: [null] } },
    { outputs: { severities: [] } },
    { doc_01_movements: { offset: -1 } },
    { doc_01_movements: { offset: 0.25 } },
    { doc_01_movements: { top: 4 } },
    { doc_01_movements: { top: 31 } },
    { doc_01_movements: { caseId: 1_000_001 } },
    { doc_01_movements: { workOrder: 'Z'.repeat(201) } },
    { outputs: { query: '*' } },
  ];
  for (const value of [null, [], 4, ...invalid]) {
    const raw = JSON.stringify(value);
    expect(() => parseCardFilters(raw), raw).toThrow();
  }
  expect(() => parseCardFilters('{"outputs":{"__proto__":{}}}')).toThrow('Filtro inválido');
});

test('requires a string for the serialized component pair', () => {
  const scope = JSON.stringify(['ACEITE', 'MOTOR']);
  expect(() => parseCardFilters(JSON.stringify({ outputs: { componentScope: [scope] } }))).toThrow(
    'Componente inválido',
  );
});
