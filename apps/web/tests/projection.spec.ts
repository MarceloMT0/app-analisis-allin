import { expect, test } from '@playwright/test';

test('muestra demanda pendiente y filtra los proximos MP', async ({ page }) => {
  await page.route('**/preventivos/panel?**', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        fleet_total: 0,
        alert_total: 0,
        offset: 0,
        limit: 25,
        families: [],
        states: [],
        state_options: [],
        next_mps: [],
        sort_options: [],
        batch_key: 'QA',
        calculated_at: null,
        calculation_id: null,
        pending_jobs: 0,
        running_jobs: 0,
        latest_job_status: null,
      },
    }),
  );
  await page.route('**/proyeccion/preventiva', (route) =>
    route.fulfill({
      json: {
        rules_version: 'preventive-projection-v1',
        cutoff_date: '2026-09-30',
        horizon_days: 90,
        batch_key: 'QA',
        calculated_at: '2026-09-30T12:00:00Z',
        demand: [
          {
            code: 'A.R',
            component: 'FILTRO',
            unit: 'UN',
            quantity: 2,
            events: 1,
            known_cost: 0,
            missing_price_events: 1,
            unresolved_code_events: 1,
          },
        ],
        vehicles: [
          {
            padron: '564',
            family: 'FAMILIA A',
            maintenance_type: 'MP2',
            remaining_km: 1000,
            daily_average_km: 100,
            projected_date: '2026-10-10',
            within_horizon: true,
            issues: [],
            lines: [
              {
                original_code: 'A.R',
                code: '',
                component: 'FILTRO',
                description: 'Filtro',
                quantity: 2,
                unit: 'UN',
                estimated_cost: null,
                issues: ['CODIGO_NUEVO_NO_RESUELTO'],
              },
            ],
          },
          {
            padron: '565',
            family: 'FAMILIA B',
            maintenance_type: 'MP1',
            remaining_km: null,
            daily_average_km: null,
            projected_date: null,
            within_horizon: false,
            issues: ['BUS_SIN_ULTIMO_MP'],
            lines: [],
          },
        ],
      },
    }),
  );

  await page.goto('/');
  await page.getByRole('link', { name: 'Proyección', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Demanda preventiva · próximos 90 días' }),
  ).toBeVisible();
  await expect(page.getByRole('cell', { name: /A\.R.*por confirmar/ })).toBeVisible();
  await expect(page.getByText('Padrón 564 · MP2')).toBeVisible();
  await page.getByRole('button', { name: 'Revisar' }).click();
  await expect(page.getByText('Padrón 565 · MP1')).toBeVisible();
  await page.getByRole('button', { name: 'Filtrar familia', exact: true }).click();
  await page.getByRole('checkbox', { name: 'FAMILIA A', exact: true }).check();
  await expect(page.getByText('Padrón 565 · MP1')).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'FAMILIA B', exact: true }).check();
  await expect(page.getByText('Padrón 565 · MP1')).toBeVisible();
});
