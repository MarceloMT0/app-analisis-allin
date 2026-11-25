import { test, expect, type Page } from './officeFixture';

const calculation = '00000000-0000-0000-0000-000000000001';
async function fixture(page: Page) {
  const reads: URL[] = [];
  const writes: string[] = [];
  await page.route('**/*', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (
      request.isNavigationRequest() ||
      !['/preventivos/', '/analisis/', '/alertas/'].some((prefix) =>
        url.pathname.startsWith(prefix),
      )
    )
      return route.fallback();
    if (!['GET', 'HEAD'].includes(request.method())) {
      writes.push(url.pathname);
      return route.abort();
    }
    reads.push(url);
    if (url.pathname.endsWith('/publicaciones/estado'))
      return route.fulfill({
        json: {
          batch_key: 'QA',
          revisions: {},
          active: false,
          import: null,
          publications: { preventive_status: { calculation_id: calculation, status: 'updated' } },
        },
      });
    if (url.pathname === '/preventivos/panel')
      return route.fulfill({
        json: {
          calculation_id: calculation,
          batch_key: 'QA',
          calculated_at: '2026-11-11T12:00:00Z',
          items: [
            {
              padron: '888',
              family: 'QA',
              preventive_state: 'Vencido MP2',
              next_maintenance_type: 'MP2',
              remaining_km: -100,
            },
          ],
          total: 1,
          fleet_total: 1,
          attention_total: 1,
          alert_total: 0,
          pending_jobs: 0,
          running_jobs: 0,
          families: ['QA'],
          state_options: [],
          next_mps: ['MP2'],
          sort_options: [
            { value: 'priority', label: 'Prioridad de atención' },
            { value: 'padron_asc', label: 'Padrón: A a Z' },
          ],
        },
      });
    return route.fulfill({ status: 404, json: { detail: 'Consulta secundaria aislada' } });
  });
  return { reads, writes };
}

test('classic preference and URL cannot restore the retired interface', async ({ page }) => {
  await fixture(page);
  await page.addInitScript(() => localStorage.setItem('allin.navigation.layout.v2', 'classic'));
  await page.goto('/app?layout=classic');
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Áreas de Allin' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Cambiar módulo' })).toHaveCount(0);
  expect(new URL(page.url()).searchParams.has('layout')).toBe(false);
});

test('return links enforce the route they promise and preserve a valid query', async ({ page }) => {
  await fixture(page);
  const link = page.getByRole('link', { name: 'Volver a Estado de piezas', exact: true });
  const wrongRoute = '/app/flota/estado-piezas/../vehiculos?lista=1';
  await page.goto('/app?' + new URLSearchParams({ partsReturn: wrongRoute }));
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
  await expect(link).toHaveCount(0);
  const target = '/app/flota/estado-piezas/criticos?criticalScope=preventive_plan&family=QA';
  await page.goto('/app?' + new URLSearchParams({ partsReturn: target }));
  await expect(link).toHaveAttribute('href', target);
  await link.click();
  await expect(page).toHaveURL(target);
});

test('legacy preventive bookmarks retain all, exact state and independent page', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  await page.goto(
    `/app/preventivos/vehiculos?state=Vencido+MP2&offset=25&family=A&family=B&scheduleCalculation=${calculation}&layout=classic`,
  );
  await expect(page).toHaveURL(/\/app\/mantenimiento\/programacion/);
  await expect(page.getByRole('button', { name: 'Abrir próximo MP del padrón 888' })).toBeVisible();
  const panel = reads.find((url) => url.pathname === '/preventivos/panel')!;
  expect(panel.searchParams.get('state')).toBe('Vencido MP2');
  expect(panel.searchParams.getAll('states')).toEqual([]);
  expect(panel.searchParams.get('offset')).toBe('25');
  expect(panel.searchParams.getAll('family')).toEqual(['A', 'B']);
  expect(panel.searchParams.get('sort')).toBe('padron_asc');
  await page.getByRole('button', { name: 'Todos', exact: true }).click();
  await expect(page.getByText('Estado: Vencido MP2')).toHaveCount(0);
  expect(writes).toEqual([]);
});

test('Programación requests only its resolved publication and no separate counter', async ({
  page,
}) => {
  const { reads } = await fixture(page);
  await page.goto('/app/mantenimiento/programacion');
  await expect(page).toHaveURL(new RegExp('scheduleCalculation=' + calculation));
  await expect(page.getByRole('button', { name: 'Abrir próximo MP del padrón 888' })).toBeVisible();
  // StrictMode can cancel a development probe, but never request an unpinned variant.
  expect(
    new Set(reads.filter((url) => url.pathname === '/preventivos/panel').map(String)).size,
  ).toBe(1);
  expect(
    reads
      .filter((url) => url.pathname === '/preventivos/panel')[0]
      .searchParams.get('calculation_id'),
  ).toBe(calculation);
});

test('publication consumers share a single polling timer', async ({ page }) => {
  await fixture(page);
  await page.addInitScript(() => {
    const intervals = new Set<number>();
    const create = window.setInterval.bind(window);
    const clear = window.clearInterval.bind(window);
    window.setInterval = ((handler: TimerHandler, ms?: number, ...args: unknown[]) => {
      const id = create(handler, ms, ...args);
      if ((ms === 30_000 || ms === 3_000) && !new Error().stack?.includes('/@vite/client'))
        intervals.add(id);
      return id;
    }) as typeof window.setInterval;
    window.clearInterval = (id) => {
      intervals.delete(Number(id));
      clear(id);
    };
    Object.defineProperty(window, 'allinPollCount', { get: () => intervals.size });
  });
  await page.goto(`/app/mantenimiento/programacion?scheduleCalculation=${calculation}`);
  await expect(page.getByRole('button', { name: 'Abrir próximo MP del padrón 888' })).toBeVisible();
  await expect.poll(() => page.evaluate(() => Reflect.get(window, 'allinPollCount'))).toBe(1);
});

test('publication polling recovers from a transient failure without changing the pinned view', async ({
  page,
}) => {
  await fixture(page);
  await page.clock.install();
  const endpoint = '**/preventivos/publicaciones/estado';
  const nextCalculation = '00000000-0000-0000-0000-000000000002';
  let latest = calculation;
  let available = true;
  await page.route(endpoint, (route) =>
    available
      ? route.fulfill({
          json: {
            batch_key: 'QA',
            revisions: {},
            active: true,
            import: null,
            publications: { preventive_status: { calculation_id: latest, status: 'updated' } },
          },
        })
      : route.fulfill({ status: 503, json: { detail: 'Error transitorio' } }),
  );
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=' + calculation);
  await expect(page.getByRole('button', { name: 'Abrir próximo MP del padrón 888' })).toBeVisible();
  available = false;
  const failure = page.waitForResponse(
    (response) =>
      response.url().endsWith('/preventivos/publicaciones/estado') && response.status() === 503,
  );
  await page.clock.runFor(3_100);
  await failure;
  available = true;
  latest = nextCalculation;
  await page.clock.runFor(3_100);
  await expect(page.getByText('Hay una publicación más reciente.', { exact: false })).toBeVisible();
  await expect(page).toHaveURL(new RegExp('scheduleCalculation=' + calculation));
});

test('a failed initial publication can retry without remaining on an indefinite loader', async ({
  page,
}) => {
  await fixture(page);
  let fail = true;
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    fail
      ? route.fulfill({ status: 503, json: { detail: 'Publicación temporalmente no disponible' } })
      : route.fallback(),
  );
  await page.goto('/app/mantenimiento/programacion');
  await expect(page.getByRole('alert')).toContainText('Publicación temporalmente no disponible');
  fail = false;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Abrir próximo MP del padrón 888' })).toBeVisible();
});

test('old analysis summary preserves unsupported scopes in Movimientos rather than dropping them', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(
    '/app/analisis/resumen?system=&component=ACEITE&padron=888&family=A&family=B&dateFrom=2026-01-01&dateTo=2026-02-01&layout=classic',
  );
  const params = new URL(page.url()).searchParams;
  expect(new URL(page.url()).pathname).toBe('/app/datos/salidas');
  expect(params.get('view')).toBe('movimientos');
  expect(params.getAll('outputsSystem')).toEqual(['']);
  expect(params.getAll('outputsComponent')).toEqual(['ACEITE']);
  expect(params.getAll('outputsPadron')).toEqual(['888']);
  expect(params.getAll('outputsFamily')).toEqual(['A', 'B']);
  expect(params.get('outputsFrom')).toBe('2026-01-01');
  expect(params.get('outputsTo')).toBe('2026-02-01');
});
