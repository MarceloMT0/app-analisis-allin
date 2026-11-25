import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import { alertDetailMetric, alertRowMetric } from '../src/operationalAlertMetrics';
import { operationalAlertRequest } from '../src/operationalAlertRequest';

test('alert rows and details distinguish unmeasured values from a measured zero', () => {
  for (const excess_km of ['  ', '', null, [], {}, 'sin lectura', undefined]) {
    const alert: Parameters<typeof alertRowMetric>[0] = {
      kind: 'overdue',
      metrics: excess_km === undefined ? {} : { excess_km },
    };
    assert.equal(alertRowMetric(alert), '— km de exceso');
    assert.equal(alertDetailMetric(alert).observed, '— km');
  }
  for (const excess_km of [0, ' 0 ', 0.4]) {
    const alert = {
      kind: 'overdue' as const,
      metrics: { excess_km, distance_km: 16.6, frequency_km: 10.4, percent: 160 },
    };
    assert.equal(alertRowMetric(alert), '0 km de exceso');
    assert.deepEqual(alertDetailMetric(alert), {
      label: 'Exceso de recorrido',
      observed: '0 km',
      reference: '17 / 10 km · 160% de referencia',
    });
  }
});

test('alert metrics retain the distinct contracts for consumption, quota and repetition', () => {
  const liquid = {
    kind: 'liquid' as const,
    metrics: { ratio: '3.25', quantity_gallons: 8.4, difference_percent: 200 },
  };
  assert.equal(alertRowMetric(liquid), '3.25× el promedio comparable');
  assert.deepEqual(alertDetailMetric(liquid), {
    label: 'Consumo observado',
    observed: '8.4 GLN',
    reference: '3.25× el promedio comparable · +200%',
  });

  const quota = {
    kind: 'repeated' as const,
    metrics: { case_type: 'QUOTA_EXCEEDED', quantity: 2, unit: 'UN', quota: 1 },
  };
  assert.equal(alertRowMetric(quota), '2 UN · cupo 1');
  assert.deepEqual(alertDetailMetric(quota), {
    label: 'Cantidad observada',
    observed: '2 UN',
    reference: 'Cupo: 1 UN',
  });
  const missingUnit = { ...quota, metrics: { ...quota.metrics, unit: '' } };
  assert.equal(alertRowMetric(missingUnit), '2  · cupo 1');
  assert.equal(alertDetailMetric(missingUnit).reference, 'Cupo: 1 ');

  const interval = {
    kind: 'repeated' as const,
    metrics: { km_between: 1.6, frequency_km: 10.4, life_percent: 10 },
  };
  assert.equal(alertRowMetric(interval), '2 km entre salidas');
  assert.deepEqual(alertDetailMetric(interval), {
    label: 'Recorrido entre salidas',
    observed: '2 km',
    reference: 'Referencia: 10 km · 10% de vida',
  });
});

test('incompatibility reasons agree across the row and the detail', () => {
  for (const [reason, expected] of [
    ['', 'No cumple la compatibilidad declarada'],
    ['Piezas incompatibles', 'Piezas incompatibles'],
  ]) {
    const alert = { kind: 'incompatibility' as const, metrics: { reason } };
    assert.equal(alertRowMetric(alert), expected);
    assert.deepEqual(alertDetailMetric(alert), { label: 'Motivo del caso', observed: expected });
  }
});

test('alert requests preserve exact filters and map each attention status to its list', () => {
  const filters = {
    calculation: 'qa',
    view: 'pending',
    kind: 'overdue',
    subject: 'radiator+123',
    search: 'ÓT*',
    target: 'mp',
    offset: 25,
  };
  assert.deepEqual(Object.fromEntries(new URLSearchParams(operationalAlertRequest(filters))), {
    calculation_id: 'qa',
    view: 'active',
    offset: '25',
    limit: '25',
    attention: 'pending',
    kind: 'overdue',
    subject_id: 'radiator+123',
    query: 'ÓT*',
    target: 'mp',
  });
  for (const view of ['reviewed', 'in_progress', 'resolved', 'dismissed', 'history', 'attended']) {
    const params = new URLSearchParams(operationalAlertRequest({ ...filters, view }));
    const grouped = ['history', 'attended'].includes(view);
    assert.equal(params.get('attention'), grouped ? null : view);
    assert.equal(
      params.get('view'),
      ['reviewed', 'in_progress'].includes(view)
        ? 'active'
        : view === 'history'
          ? 'history'
          : 'attended',
    );
  }
});
