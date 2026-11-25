import { expect, test } from './officeFixture';

test('a saved technical catalog page still shows the last results after values are removed', async ({
  page,
}) => {
  await page.route('**/system/sources', (route) => route.fulfill({ json: [] }));
  await page.route('**/ficha/catalogo-tecnico', (route) =>
    route.fulfill({
      json: {
        attributes: [{ key: 'engine_make', label: 'Motor' }],
        values: Array.from({ length: 52 }, (_, index) => ({
          id: `engine-${index}`,
          attribute: 'engine_make',
          label: `MOTOR ${index}`,
        })),
        aliases: [],
      },
    }),
  );
  await page.goto('/app/catalogo/tecnicos?offset=150');
  const table = page.getByRole('table');
  await expect(table.getByRole('row').filter({ hasText: 'MOTOR 51' })).toBeVisible();
  await expect(table.getByRole('row')).toHaveCount(3);
  await expect(page.getByRole('navigation', { name: 'Valores técnicos' })).toContainText(
    '51–52 de 52',
  );
  await page.getByRole('button', { name: 'Anterior', exact: true }).click();
  await expect(table.getByRole('row')).toHaveCount(51);
  expect(new URL(page.url()).searchParams.has('offset')).toBe(false);
  await expect(page.getByRole('navigation', { name: 'Valores técnicos' })).toContainText(
    '1–50 de 52',
  );
});

test('Alertas links mark the current view and return to the saved inbox filters', async ({
  page,
}) => {
  const summary = {
    available: true,
    calculation_id: 'run-qa',
    cutoff: '2026-11-03',
    counts: {},
    total: 0,
    indeterminate: 0,
    pending_update: false,
    components: [],
  };
  const thresholds = {
    enabled: { incompatibility: true, overdue: true, liquid: true, repeated: true },
    liquid_multiple: 2,
    repeated_life_percent: 20,
    installed_multiple: 2,
    overdue_percent: 150,
  };
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const { pathname } = new URL(route.request().url());
    if (pathname.endsWith('/resumen')) return route.fulfill({ json: summary });
    if (pathname.endsWith('/configuracion'))
      return route.fulfill({ json: { version: 1, thresholds, components: [] } });
    return route.fulfill({ json: { items: [], total: 0 } });
  });
  await page.goto('/app/alertas/bandeja?alertsCalculation=run-qa&kind=overdue&query=ERP%2A');
  const views = page.locator('#main').getByRole('navigation', { name: 'Vistas de Alertas' });
  const inbox = views.getByRole('link', { name: 'Bandeja', exact: true });
  const criteria = views.getByRole('link', { name: 'Criterios de severidad', exact: true });
  await expect(inbox).toHaveAttribute('aria-current', 'page');
  await expect(criteria).not.toHaveAttribute('aria-current', 'page');
  await criteria.click();
  await expect(
    page.getByRole('heading', { name: 'Criterios de severidad', exact: true }),
  ).toBeVisible();
  await expect(criteria).toHaveAttribute('aria-current', 'page');
  await expect(inbox).not.toHaveAttribute('aria-current', 'page');
  await inbox.click();
  await expect(page.getByRole('heading', { name: 'Alertas', exact: true })).toBeVisible();
  await expect(inbox).toHaveAttribute('aria-current', 'page');
  const filters = new URL(page.url()).searchParams;
  expect(filters.get('kind')).toBe('overdue');
  expect(filters.get('query')).toBe('ERP*');
  expect(filters.get('alertsCalculation')).toBe('run-qa');
});

test('an observation switches to another affected bus without losing its review context', async ({
  page,
}) => {
  const code = 'QA-OBS';
  const returnTo = '/app/catalogo/codigos?view=revision&offset=25';
  const issue = {
    kind: 'compatibility_missing_data',
    message: 'Datos técnicos pendientes.',
    family: '',
    activity: '',
    source_row: null,
    padrons: ['QA-17', 'QA-23'],
  };
  await page.route(`**/componentes/${code}`, (route) =>
    route.fulfill({
      json: {
        item: {
          code,
          observations: [issue],
          effective_component: 'MOTOR',
          effective_system: 'MOTOR',
        },
      },
    }),
  );
  await page.route('**/ficha/padrones/**', (route) =>
    route.fulfill({ status: 404, json: { detail: 'Ficha sintética' } }),
  );
  await page.goto(
    `/app/flota/vehiculos/QA-17?${new URLSearchParams({
      vehicleSection: 'technical',
      reviewCode: code,
      reviewIssue: issue.kind,
      reviewReturn: returnTo,
    })}`,
  );
  const context = page.getByRole('region', { name: 'Observación a revisar', exact: true });
  await expect(context).toContainText(issue.message);
  const vehicle = context.getByRole('combobox', { name: 'Vehículo con datos pendientes' });
  await expect(vehicle).toHaveValue('QA-17');
  await vehicle.selectOption('QA-23');
  await expect(page).toHaveURL(/\/app\/flota\/vehiculos\/QA-23\?/);
  await expect(vehicle).toHaveValue('QA-23');
  const params = new URL(page.url()).searchParams;
  expect(params.get('vehicleSection')).toBe('technical');
  expect(params.get('reviewPadron')).toBe('QA-23');
  expect(params.get('reviewCode')).toBe(code);
  await expect(context.getByRole('link', { name: 'Volver a Con observaciones' })).toHaveAttribute(
    'href',
    returnTo,
  );
});
