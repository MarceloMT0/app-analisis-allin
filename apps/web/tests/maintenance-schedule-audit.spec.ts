import { expect, test } from './officeFixture';
import { deferResponse } from './navigationHelpers';
import type { Panel } from '../src/api';

test('typing from a later schedule page reads only the new search on its first page', async ({
  page,
}) => {
  const reads: { query: string | null; offset: string | null }[] = [];
  const searched = deferResponse();
  const calculation = 'qa-run';
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: { preventive_status: { calculation_id: calculation, status: 'updated' } },
        revisions: {},
        import: null,
        active: false,
      },
    }),
  );
  await page.route('**/preventivos/panel?*', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const query = params.get('query');
    const offset = params.get('offset');
    reads.push({ query, offset });
    const data: Panel = {
      items: [
        {
          padron: 'QA-001',
          plate: 'TEST-001',
          family: 'FAMILIA QA',
          operational_status: 'OPERATIVO',
          preventive_state: 'Al día',
          next_maintenance_type: 'MP2',
          remaining_km: 1500,
        },
      ],
      fleet_total: 40,
      attention_total: 0,
      total: query ? 1 : 40,
      offset: Number(offset),
      limit: 25,
      calculation_id: calculation,
      batch_key: 'QA',
      calculated_at: '2026-09-03T15:00:00Z',
      alert_total: 0,
      families: [],
      states: [],
      state_options: [],
      next_mps: [],
      sort_options: [],
      pending_jobs: 0,
      running_jobs: 0,
      latest_job_status: null,
    };
    if (query) await searched.promise;
    return route.fulfill({ json: data });
  });
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-run&scheduleOffset=25');
  await expect(page.getByText('26–40 de 40')).toBeVisible();
  const before = reads.length;
  await page.getByRole('textbox', { name: 'Buscar por padrón o placa' }).fill('QA*');
  try {
    await expect.poll(() => reads.at(-1)?.query).toBe('QA*');
    await expect(
      page.getByRole('button', { name: 'Actualizar datos', exact: true }),
    ).toBeDisabled();
  } finally {
    searched.resolve();
  }
  await expect(page.getByText('1–1 de 1', { exact: true })).toBeVisible();
  expect(reads.slice(before)).toEqual([{ query: 'QA*', offset: '0' }]);
  expect(new URL(page.url()).searchParams.get('query')).toBe('QA*');
  expect(new URL(page.url()).searchParams.has('scheduleOffset')).toBe(false);
});

test('schedule adopts a fresh publication, resets its page, and keeps quick filters precise', async ({
  page,
}) => {
  const queries: URLSearchParams[] = [];
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: { preventive_status: { calculation_id: 'qa-next', status: 'updated' } },
        revisions: {},
        import: null,
        active: false,
      },
    }),
  );
  await page.route('**/preventivos/panel?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    queries.push(params);
    return route.fulfill({
      json: {
        items: [{ padron: 'QA-001', family: 'FAMILIA QA', remaining_km: -50 }],
        total: 40,
        fleet_total: 40,
        attention_total: 1,
        families: ['FAMILIA QA'],
        state_options: [{ value: 'vencido', label: 'Vencido' }],
        next_mps: ['MP2'],
        sort_options: [
          { value: 'priority', label: 'Prioridad' },
          { value: 'projected_date_asc', label: 'Fecha' },
        ],
        calculation_id: params.get('calculation_id'),
      },
    });
  });
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-old&scheduleOffset=25');
  await expect(page.getByText('26–40 de 40', { exact: true })).toBeVisible();
  expect(queries.at(-1)?.get('calculation_id')).toBe('qa-old');
  const notice = page.getByRole('status').filter({ hasText: 'Hay una publicación más reciente' });
  await notice.getByRole('button', { name: 'Actualizar datos' }).click();
  await expect.poll(() => queries.at(-1)?.get('calculation_id')).toBe('qa-next');
  await expect(page.getByText('1–25 de 40', { exact: true })).toBeVisible();
  expect(queries.at(-1)?.get('offset')).toBe('0');
  expect(queries.at(-1)?.getAll('states')).toEqual(['vencido', 'proximo', 'revisar']);

  await page.getByRole('button', { name: 'Todos', exact: true }).click();
  await expect.poll(() => queries.at(-1)?.getAll('states')).toEqual([]);
  const attention = page.getByRole('button', { name: 'Por atender', exact: true });
  await attention.click();
  await expect(attention).toHaveAttribute('aria-pressed', 'true');
  expect(new URL(page.url()).searchParams.has('states')).toBe(false);
  await page.getByRole('button', { name: '60 días', exact: true }).click();
  await expect.poll(() => queries.at(-1)?.get('period_days')).toBe('60');
  expect(queries.at(-1)?.get('sort')).toBe('projected_date_asc');
  await page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }).press('Enter');
  await expect(page).toHaveURL(/[?&]vehicle=QA-001(?:&|$)/);
});
