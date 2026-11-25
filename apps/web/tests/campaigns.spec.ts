import { test, expect, type Page } from './officeFixture';

const id = '02000000-0000-4000-8000-000000000001';
const workId = '03000000-0000-4000-8000-000000000001';
const root = '/app/mantenimiento/campanas';
const oil = {
  component: 'ACEITE MOTOR',
  system: 'MOTOR',
  code: 'OIL.N',
  condition: 'repair',
  quantity: 2,
  life_km: 7500,
  notes: '',
};
const filter = { ...oil, component: 'FILTRO FELPA', code: '', condition: 'new', life_km: null };
const campaign = {
  id,
  name: 'Revisión conjunta',
  notes: 'Trabajos de prueba',
  version: 1,
  items: [oil, filter],
};
const record = {
  ...oil,
  id: workId,
  campaign_id: id,
  campaign_name: campaign.name,
  padron: '805',
  performed_on: '2026-10-01',
  odometer_km: 10000,
  is_active: true,
  version: 1,
};
const bus = {
  padron: '805',
  component_total: 2,
  components_with_record: 1,
  components_without_record: 1,
  active_records: 1,
  last_performed_on: '2026-10-01',
};

async function mockCampaigns(page: Page) {
  const reads: string[] = [],
    writes: { path: string; body: Record<string, unknown> }[] = [];
  await page.route('**/preventivos/publicaciones/estado', (r) =>
    r.fulfill({ json: { active: false, revisions: {}, publications: {} } }),
  );
  await page.route('**/ficha/intervenciones**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url()),
      path = url.pathname;
    if (route.request().method() !== 'GET') {
      const body = route.request().postDataJSON();
      writes.push({ path, body });
      return route.fulfill({
        status: 201,
        json: path.endsWith('/campanas') || path.endsWith(id) ? campaign : { items: [record] },
      });
    }
    reads.push(path + url.search);
    if (path.endsWith('/opciones'))
      return route.fulfill({
        json: {
          components: [
            {
              ...oil,
              codes: ['OIL.N'],
              products: [{ code: 'OIL.N', description: 'ACEITE TOTAL 10W40' }],
            },
            { ...filter, codes: [], products: [] },
          ],
          vehicles: [
            { padron: '805', family: 'QA' },
            { padron: '806', family: 'QA' },
          ],
        },
      });
    if (path.endsWith('/kilometraje'))
      return route.fulfill({ json: { odometer_km: 10000, reading_date: '2026-10-01' } });
    if (path.endsWith('/frecuencias'))
      return route.fulfill({
        json: { items: [{ padron: '805', new_km: 15000, repair_km: 7500 }] },
      });
    if (path.includes('/registros/')) return route.fulfill({ json: record });
    if (path.endsWith('/campanas/lista'))
      return route.fulfill({
        json: {
          items:
            url.searchParams.get('query') === '*ninguna*'
              ? []
              : [
                  {
                    id,
                    name: campaign.name,
                    component_total: 2,
                    bus_total: 26,
                    active_records: 27,
                    last_performed_on: '2026-10-01',
                  },
                ],
          total: url.searchParams.get('query') === '*ninguna*' ? 0 : 26,
        },
      });
    if (path.endsWith('/campanas')) return route.fulfill({ json: [campaign] });
    if (path.endsWith('/buses/805'))
      return route.fulfill({
        json: {
          ...bus,
          coverage: [
            { item: oil, record },
            { item: filter, record: null },
          ],
        },
      });
    if (path.endsWith('/buses')) return route.fulfill({ json: { items: [bus], total: 26 } });
    if (path.endsWith('/' + id))
      return route.fulfill({
        json: {
          campaign,
          bus_total: 26,
          active_records: 27,
          code_descriptions: { 'OIL.N': 'ACEITE TOTAL 10W40' },
        },
      });
    return route.fulfill({ json: { items: [record], total: 26, components: [] } });
  });
  return { reads, writes };
}

test('campaign pages, full rows, keyboard tabs and lazy bus coverage survive reload and back', async ({
  page,
}) => {
  const { reads, writes } = await mockCampaigns(page);
  await page.goto(root);
  await expect(page.getByRole('heading', { level: 1, name: 'Campañas' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/campaignOffset=25/);
  await page.getByRole('cell', { name: '2', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: campaign.name })).toBeVisible();
  await expect(page.getByText('ACEITE TOTAL 10W40')).toBeVisible();
  expect(reads.some((r) => r.includes('/buses'))).toBe(false);
  await page.getByRole('tab', { name: 'Definición', exact: true }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab', { name: 'Buses', exact: true })).toBeFocused();
  await expect(page.getByRole('button', { name: /Padrón 805/ })).toBeVisible();
  expect(reads.some((r) => r.endsWith('/buses/805'))).toBe(false);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await page.getByRole('button', { name: /Padrón 805/ }).click();
  await expect(page.locator('.campaign-bus.is-open')).toContainText('Sin registro vigente');
  await expect(page).toHaveURL(/campaignBusOffset=25/);
  await page.reload();
  await expect(page.locator('.campaign-bus.is-open')).toBeVisible();
  await page.getByRole('button', { name: 'Historial de este bus', exact: true }).click();
  await expect
    .poll(() => reads.some((r) => r.includes('campaign_id=' + id) && r.includes('padron=805')))
    .toBe(true);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/campaignHistoryOffset=25/);
  await page.getByRole('tab', { name: 'Buses', exact: true }).click();
  await expect(page).toHaveURL(/campaignBusOffset=25/);
  await page.getByRole('button', { name: 'Campañas', exact: true }).click();
  await expect(page).toHaveURL(/campaignOffset=25/);
  await expect(page.getByRole('button', { name: 'Abrir campaña ' + campaign.name })).toBeFocused();
  expect(writes).toHaveLength(0);
});

test('campaign wildcard searches reset only their pages; work detail returns to expanded bus', async ({
  page,
}) => {
  const { reads, writes } = await mockCampaigns(page);
  await page.goto(root + '?campaignOffset=25');
  await page.getByLabel('Buscar campaña', { exact: true }).fill('*ninguna*');
  await expect(page.getByText('Sin campañas para esta búsqueda')).toBeVisible();
  await expect(page).not.toHaveURL(/campaignOffset/);
  await page.getByLabel('Buscar campaña', { exact: true }).fill('*revision*conjunta*');
  await expect(page.getByRole('button', { name: 'Abrir campaña ' + campaign.name })).toBeEnabled();
  await page.getByRole('button', { name: 'Abrir campaña ' + campaign.name }).click();
  await page.getByRole('tab', { name: 'Buses', exact: true }).click();
  await page.getByLabel('Buscar padrón', { exact: true }).fill('80*');
  await expect.poll(() => reads.some((r) => r.includes('/buses?query=80*'))).toBe(true);
  await page.getByRole('button', { name: /Padrón 805/ }).click();
  const before = page.url();
  await page.getByRole('button', { name: /Abrir trabajo/ }).click();
  await expect(page.getByRole('dialog')).toContainText('ACEITE MOTOR');
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar', exact: true }).click();
  await page.getByRole('link', { name: 'Volver a la campaña' }).click();
  await expect(page).toHaveURL(before);
  await expect(page.locator('.campaign-bus.is-open')).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('campaign registers a preselected bus with the template in the compact form', async ({
  page,
}) => {
  const { reads, writes } = await mockCampaigns(page);
  await page.goto(root + '?campaign=' + id + '&campaignTab=buses&campaignBus=805');
  await page
    .locator('.campaign-bus-actions')
    .getByRole('button', { name: 'Registrar trabajos' })
    .click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('combobox', { name: 'Padrón', exact: true })).toContainText('805');
  await expect(dialog.getByLabel('Kilometraje al intervenir')).toHaveValue('10000');
  await expect(dialog.getByText('Se aplicarán los 2 trabajos de la campaña.')).toBeVisible();
  await expect(
    dialog.getByRole('combobox', { name: 'Componente controlado', exact: true }),
  ).toHaveCount(0);
  expect(reads.some((entry) => entry.includes('/frecuencias?'))).toBe(false);
  const before = reads.length;
  await dialog.getByRole('button', { name: 'Registrar padrón', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes).toHaveLength(1);
  expect(writes[0].body).toMatchObject({
    campaign_id: id,
    campaign_version: 1,
    vehicles: [{ padron: '805', odometer_km: 10000 }],
    items: campaign.items,
  });
  await expect.poll(() => reads.length).toBeGreaterThan(before);
  await expect(page.locator('.campaign-bus.is-open')).toBeVisible();
  await page.getByRole('button', { name: 'Editar campaña', exact: true }).click();
  await dialog.getByLabel('Nombre de la campaña').fill('Borrador');
  await dialog.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await expect(page.getByRole('dialog', { name: /Cambios sin guardar/ })).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(dialog.getByLabel('Nombre de la campaña')).toHaveValue('Borrador');
});

test('campaign independent errors retry and responsive sections do not overflow', async ({
  page,
}) => {
  const { writes } = await mockCampaigns(page);
  let fail = true;
  await page.route('**/campanas/' + id + '/buses?**', (route) =>
    fail
      ? route.fulfill({ status: 503, json: { detail: 'Buses temporalmente no disponibles' } })
      : route.fallback(),
  );
  await page.goto(root + '?campaign=' + id + '&campaignTab=buses');
  await expect(page.getByText('Buses temporalmente no disponibles')).toBeVisible();
  await expect(page.getByRole('heading', { name: campaign.name })).toBeVisible();
  fail = false;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await page.getByRole('button', { name: /Padrón 805/ }).click();
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await expect(page.locator('.campaign-bus.is-open')).toBeVisible();
  }
  await page.goto(root + '?campaign=invalid');
  await expect(page.getByText(/El identificador de campaña no es válido/)).toBeVisible();
  expect(writes).toHaveLength(0);
});
