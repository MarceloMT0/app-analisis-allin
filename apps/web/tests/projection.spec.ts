import { expect, test } from './officeFixture';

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
  const projection = {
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
  };
  let detailRequests = 0;
  await page.route('**/proyeccion/preventiva**', (route) => {
    const url = new URL(route.request().url());
    const metadata = {
      batch_key: 'QA',
      calculation_id: 'run-qa',
      calculated_at: projection.calculated_at,
    };
    if (url.pathname.endsWith('/resumen'))
      return route.fulfill({
        json: {
          ...metadata,
          rules_version: projection.rules_version,
          cutoff_date: projection.cutoff_date,
          horizon_days: 90,
          families: ['FAMILIA A', 'FAMILIA B'],
          upcoming_count: 1,
          review_count: 1,
          demand_count: 1,
          known_cost: 0,
          missing_price_events: 1,
          unresolved_code_events: 1,
        },
      });
    if (url.pathname.endsWith('/demanda'))
      return route.fulfill({
        json: { ...metadata, items: projection.demand, total: 1, offset: 0, limit: 50 },
      });
    if (url.pathname.endsWith('/vehiculos')) {
      const families = url.searchParams.getAll('family'),
        view = url.searchParams.get('view');
      const items = projection.vehicles.filter(
        (v) =>
          (view === 'review' ? v.issues.length : v.within_horizon && !v.issues.length) &&
          (!families.length || families.includes(v.family)),
      );
      return route.fulfill({
        json: {
          ...metadata,
          items: items.map(({ lines, ...v }) => v),
          total: items.length,
          offset: 0,
          limit: 25,
        },
      });
    }
    detailRequests++;
    const v = projection.vehicles.find((v) => url.pathname.endsWith('/' + v.padron))!;
    return route.fulfill({
      json: {
        ...metadata,
        vehicle: v,
        items: v.lines,
        total: v.lines.length,
        offset: 0,
        limit: 50,
      },
    });
  });

  await page.goto('/');
  await page.getByRole('link', { name: 'Proyección', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Demanda preventiva · próximos 90 días' }),
  ).toBeVisible();
  await expect(page.getByRole('cell', { name: /A\.R.*por confirmar/ })).toBeVisible();
  await expect(page.getByText('Padrón 564 · MP2')).toBeVisible();
  expect(detailRequests).toBe(0);
  await page.getByText('Padrón 564 · MP2').click();
  await expect(page.getByText(/CODIGO_NUEVO_NO_RESUELTO/)).toBeVisible();
  expect(detailRequests).toBeGreaterThan(0);
  const loadedRequests = detailRequests;
  await page.getByText('Padrón 564 · MP2').click();
  await expect(page.getByText(/CODIGO_NUEVO_NO_RESUELTO/)).toHaveCount(0);
  await page.getByText('Padrón 564 · MP2').click();
  await expect(page.getByText(/CODIGO_NUEVO_NO_RESUELTO/)).toBeVisible();
  expect(detailRequests).toBe(loadedRequests);
  await page.getByRole('button', { name: 'Revisar' }).click();
  await expect(page.getByText('Padrón 565 · MP1')).toBeVisible();
  await page.getByRole('button', { name: 'Filtrar familia', exact: true }).click();
  await page.getByRole('checkbox', { name: 'FAMILIA A', exact: true }).check();
  await expect(page.getByText('Padrón 565 · MP1')).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'FAMILIA B', exact: true }).check();
  await expect(page.getByText('Padrón 565 · MP1')).toBeVisible();
});

test('updating the publication never shows old vehicles under the new calculation', async ({
  page,
}) => {
  let version = 'old';
  let releaseVehicles!: () => void;
  const heldVehicles = new Promise<void>((resolve) => {
    releaseVehicles = resolve;
  });
  const metadata = (id: string) => ({
    batch_key: id.toUpperCase(),
    calculation_id: id,
    calculated_at: '2026-10-22T12:00:00Z',
  });
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'OLD',
        revisions: {},
        active: false,
        import: null,
        publications: {
          preventive_status: { status: 'updated', ...metadata('old') },
          component_compatibility: { status: 'updated', ...metadata('old') },
        },
      },
    }),
  );
  await page.route('**/proyeccion/preventiva/**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/resumen'))
      return route.fulfill({
        json: {
          ...metadata(version),
          rules_version: 'qa',
          cutoff_date: '2026-10-22',
          horizon_days: 90,
          families: ['QA'],
          upcoming_count: 1,
          review_count: 0,
          demand_count: 0,
          known_cost: 0,
          missing_price_events: 0,
          unresolved_code_events: 0,
        },
      });
    const id = url.searchParams.get('calculation_id')!;
    if (url.pathname.endsWith('/demanda'))
      return route.fulfill({
        json: { ...metadata(id), items: [], total: 0, offset: 0, limit: 50 },
      });
    if (id === 'new') await heldVehicles;
    return route.fulfill({
      json: {
        ...metadata(id),
        total: 1,
        offset: 0,
        limit: 25,
        items: [
          {
            padron: id,
            family: 'QA',
            maintenance_type: 'MP1',
            remaining_km: 100,
            daily_average_km: 10,
            projected_date: '2026-10-23',
            issues: [],
          },
        ],
      },
    });
  });
  await page.goto('/app/proyeccion/preventiva');
  await expect(page.getByText('Padrón old · MP1')).toBeVisible();
  version = 'new';
  await page.getByRole('button', { name: 'Actualizar', exact: true }).click();
  await expect(page.getByText(/lote NEW/)).toBeVisible();
  await expect(page.getByText('Padrón old · MP1')).toHaveCount(0);
  releaseVehicles();
  await expect(page.getByText('Padrón new · MP1')).toBeVisible();
});

test('a module download failure preserves the navigation and offers recovery', async ({ page }) => {
  await page.route('**/src/Projection.tsx*', (route) => route.abort());
  await page.goto('/app/proyeccion/preventiva');
  await expect(page.getByRole('button', { name: 'Recargar página', exact: true })).toBeVisible();
  await expect(page.locator('aside').first()).toBeVisible();
});
