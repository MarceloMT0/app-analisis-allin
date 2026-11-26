import { expect, test } from './officeFixture';

const identity = '22222222-2222-4222-8222-222222222222';
const scenarios = [
  {
    view: 'list',
    query: 'campaignOffset=25',
    offset: 'campaignOffset',
    response: '**/ficha/intervenciones/campanas/lista?*',
    input: 'Nombre u observación…',
  },
  {
    view: 'buses',
    query: `campaign=${identity}&campaignTab=buses&campaignBusOffset=25`,
    offset: 'campaignBusOffset',
    response: `**/ficha/intervenciones/campanas/${identity}/buses?*`,
    input: 'Padrón…',
  },
  {
    view: 'history',
    query: `campaign=${identity}&campaignTab=history&campaignHistoryOffset=25`,
    offset: 'campaignHistoryOffset',
    response: '**/ficha/intervenciones?*',
    input: 'Padrón, componente u observación…',
  },
];

for (const scenario of scenarios) {
  test(`campaign ${scenario.view} searches the first page with the new query only`, async ({
    page,
  }) => {
    const reads: { query: string | null; offset: string | null }[] = [];
    await page.route(`**/ficha/intervenciones/campanas/${identity}`, (route) =>
      route.fulfill({
        json: {
          campaign: { id: identity, name: 'Campaña QA', notes: '', items: [], version: 1 },
          bus_total: 40,
          active_records: 40,
          code_descriptions: {},
        },
      }),
    );
    await page.route(scenario.response, (route) => {
      const params = new URL(route.request().url()).searchParams;
      const query = params.get('query');
      const offset = params.get('offset');
      reads.push({ query, offset });
      return route.fulfill({ json: { items: [], total: query ? 1 : 40 } });
    });
    await page.goto('/app/mantenimiento/campanas?' + scenario.query);
    await expect(page.getByText('26–40 de 40', { exact: true })).toBeVisible();
    const before = reads.length;
    await page.getByPlaceholder(scenario.input, { exact: true }).fill('QA*');
    await expect(page.getByText('1–1 de 1', { exact: true })).toBeVisible();
    expect(reads.slice(before)).toEqual([{ query: 'QA*', offset: '0' }]);
    expect(new URL(page.url()).searchParams.has(scenario.offset)).toBe(false);
  });
}

test('saving the same campaign preserves its bus tab and page', async ({ page }) => {
  let campaign = {
    id: identity,
    name: 'Campaña QA',
    notes: '',
    items: [
      {
        component: 'FILTRO QA',
        system: 'MOTOR',
        code: '',
        condition: 'repair',
        quantity: 1,
        life_km: null,
        notes: '',
      },
    ],
    version: 5,
  };
  await page.route('**/ficha/intervenciones/opciones', (route) =>
    route.fulfill({
      json: { components: [{ component: 'FILTRO QA', system: 'MOTOR', codes: [] }], vehicles: [] },
    }),
  );
  await page.route(`**/ficha/intervenciones/campanas/${identity}`, (route) => {
    if (route.request().method() === 'GET')
      return route.fulfill({
        json: { campaign, bus_total: 40, active_records: 0, code_descriptions: {} },
      });
    expect(route.request().method()).toBe('PUT');
    const body = route.request().postDataJSON();
    expect(body.expected_version).toBe(5);
    campaign = { ...campaign, name: body.name, version: 6 };
    return route.fulfill({ json: campaign });
  });
  await page.route(`**/ficha/intervenciones/campanas/${identity}/buses?*`, (route) =>
    route.fulfill({ json: { items: [], total: 40 } }),
  );
  await page.goto(
    `/app/mantenimiento/campanas?campaign=${identity}&campaignTab=buses&campaignBusOffset=25`,
  );
  await page.getByRole('button', { name: 'Editar campaña', exact: true }).click();
  const editor = page.getByRole('dialog', { name: 'Editar campaña', exact: true });
  await editor.getByLabel('Nombre de la campaña').fill('Campaña revisada');
  await editor.getByRole('button', { name: 'Guardar campaña', exact: true }).click();
  await expect(editor).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Campaña revisada', exact: true })).toBeVisible();
  await expect(page.getByRole('tab', { name: 'Buses', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await expect(page.getByText('26–40 de 40', { exact: true })).toBeVisible();
});
