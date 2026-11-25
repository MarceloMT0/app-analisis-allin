import { expect, test, type Page } from './officeFixture';
import { deferResponse } from './navigationHelpers';

const vehicles = '/app/flota/vehiculos';
const familyA = 'FAMILIA A';
const familyB = 'FAMILIA, B';

function observeFichaReads(page: Page) {
  const attempted: URLSearchParams[] = [];
  const completed: URLSearchParams[] = [];
  const collect = (reads: URLSearchParams[], requestUrl: string) => {
    const url = new URL(requestUrl);
    if (url.pathname === '/ficha/padrones') reads.push(url.searchParams);
  };
  page.on('request', (request) => collect(attempted, request.url()));
  page.on('requestfinished', (request) => collect(completed, request.url()));
  return { attempted, completed };
}

function vehicle(padron: string, family = familyA) {
  return {
    padron,
    plate: null,
    family,
    operational_status: 'OPERATIVO',
    brand: null,
    manufacture_year: null,
    fuel: null,
    preventive_state: 'Proximo',
    next_maintenance_type: 'MP1',
    remaining_km: 1000,
    component_attention_count: 1,
  };
}

function panel(items: ReturnType<typeof vehicle>[], total: number, offset: number, limit = 25) {
  return {
    items,
    total,
    offset,
    limit,
    families: [familyA, familyB],
    operational_statuses: ['OPERATIVO'],
    batch_key: 'QA',
    calculated_at: null,
    calculation_id: null,
  };
}

test('Ficha hides rows of the old family while preserving available filters', async ({ page }) => {
  const requested = deferResponse();
  const release = deferResponse();
  await page.route('**/ficha/padrones?*', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('family') === familyB) {
      requested.resolve();
      await release.promise;
      return route.fulfill({ json: panel([vehicle('NUEVO', familyB)], 1, 0) });
    }
    return route.fulfill({ json: panel([vehicle('ANTERIOR')], 1, 0) });
  });
  await page.goto(`${vehicles}?lista=1`, { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('button', { name: 'ANTERIOR', exact: true })).toBeVisible();
  const family = page.getByRole('button', { name: 'Familia de la ficha', exact: true });
  await family.click();
  try {
    await page.getByRole('checkbox', { name: familyB, exact: true }).check();
    await requested.promise;
    await expect(page.getByRole('button', { name: 'ANTERIOR', exact: true })).toHaveCount(0);
    await expect(page.getByRole('checkbox', { name: familyA, exact: true })).toBeVisible();
    await expect(page.getByText('No encontramos vehículos')).toHaveCount(0);
  } finally {
    release.resolve();
  }
  await expect(page.getByRole('button', { name: 'NUEVO', exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.getAll('family')).toEqual([familyB]);
});

test('Ficha keeps the displayed page range while the next page loads', async ({ page }) => {
  const requested = deferResponse();
  const release = deferResponse();
  await page.route('**/ficha/padrones?*', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('offset') === '25') {
      requested.resolve();
      await release.promise;
      return route.fulfill({ json: panel([vehicle('SEGUNDA')], 26, 25) });
    }
    return route.fulfill({ json: panel([vehicle('PRIMERA')], 26, 0) });
  });
  await page.goto(`${vehicles}?lista=1`, { waitUntil: 'domcontentloaded' });
  await expect(page.getByText('1–25 de 26', { exact: true })).toBeVisible();
  const next = page.getByRole('button', { name: 'Siguiente', exact: true });
  try {
    await next.click();
    await requested.promise;
    await expect(next).toBeDisabled();
    await expect(page.getByRole('button', { name: 'PRIMERA', exact: true })).toBeVisible();
    await expect(page.getByText('1–25 de 26', { exact: true })).toBeVisible();
  } finally {
    release.resolve();
  }
  await expect(page.getByRole('button', { name: 'SEGUNDA', exact: true })).toBeVisible();
  await expect(page.getByText('26–26 de 26', { exact: true })).toBeVisible();
});

test('Ficha falls back from a retired bookmark and keeps an unmatched explicit search', async ({
  page,
}) => {
  const { completed } = observeFichaReads(page);
  const initialSearches = () =>
    completed.filter((params) => params.get('limit') === '1').map((params) => params.get('query'));
  await page.addInitScript(() => sessionStorage.setItem('allin.ficha.last-padron', 'RETIRADO'));
  await page.route('**/ficha/**', (route) => route.fulfill({ json: {} }));
  await page.route('**/ficha/padrones?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    const items = params.has('query') ? [] : [vehicle('PRIMERO')];
    return route.fulfill({ json: panel(items, items.length, 0, Number(params.get('limit'))) });
  });
  await page.goto(`${vehicles}?family=${encodeURIComponent(familyB)}`, {
    waitUntil: 'domcontentloaded',
  });
  await expect(page).toHaveURL(/\/app\/flota\/vehiculos\/PRIMERO\?family=/);
  await expect.poll(initialSearches).toEqual(['RETIRADO', null]);
  await page.goto(`${vehicles}?query=NINGUNO*`, { waitUntil: 'domcontentloaded' });
  const list = page.getByRole('button', { name: 'Ver lista de vehículos', exact: true });
  await expect(list).toBeVisible();
  await expect.poll(initialSearches).toEqual(['RETIRADO', null, 'NINGUNO*']);
  await list.click();
  const params = new URL(page.url()).searchParams;
  expect(params.get('lista')).toBe('1');
  expect(params.get('query')).toBe('NINGUNO*');
  await expect(page.getByRole('textbox', { name: 'Buscar ficha por padrón exacto' })).toHaveValue(
    'NINGUNO*',
  );
});

test('Ficha applies the wildcard and page reset in the same read', async ({ page }) => {
  const { attempted, completed } = observeFichaReads(page);
  await page.route('**/ficha/padrones?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    const items = params.has('query') ? [] : [vehicle('PÁGINA INICIAL')];
    return route.fulfill({
      json: panel(items, items.length ? 30 : 0, Number(params.get('offset'))),
    });
  });
  const initial = new URLSearchParams({ lista: '1', offset: '25', operationalStatus: 'OPERATIVO' });
  initial.append('family', familyA);
  initial.append('family', familyB);
  await page.goto(`${vehicles}?${initial}`, { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('button', { name: 'PÁGINA INICIAL', exact: true })).toBeVisible();
  await page.getByRole('textbox', { name: 'Buscar ficha por padrón exacto' }).fill('CUAL*');
  await expect(page.getByText('No encontramos vehículos', { exact: true })).toBeVisible();
  const scope = (params: URLSearchParams) => [params.get('query'), params.get('offset')];
  const expected = [
    [null, '25'],
    ['CUAL*', '0'],
  ];
  await expect.poll(() => completed.map(scope)).toEqual(expected);
  // Development may cancel and restart the same read, but no other scope should be requested.
  for (const params of attempted) expect(expected).toContainEqual(scope(params));
  expect(completed[1].getAll('family')).toEqual([familyA, familyB]);
  expect(completed[1].getAll('operational_status')).toEqual(['OPERATIVO']);
});
