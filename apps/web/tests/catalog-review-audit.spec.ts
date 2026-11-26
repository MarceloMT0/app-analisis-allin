import { expect, test } from './officeFixture';
import { workspaceFixture } from './workspaceFixture';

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
  let summaryReads = 0;
  let settingsReads = 0;
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const { pathname } = new URL(route.request().url());
    if (pathname.endsWith('/resumen')) {
      summaryReads++;
      return route.fulfill({ json: summary });
    }
    if (pathname.endsWith('/configuracion')) {
      settingsReads++;
      return route.fulfill({ json: { version: 1, thresholds, components: [] } });
    }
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
  const refresh = page.getByRole('button', { name: 'Actualizar datos', exact: true });
  await expect(refresh).toBeEnabled();
  const beforeSettings = settingsReads;
  await refresh.click();
  await expect.poll(() => settingsReads).toBeGreaterThan(beforeSettings);
  await inbox.click();
  await expect(page.getByRole('heading', { name: 'Alertas', exact: true })).toBeVisible();
  await expect(inbox).toHaveAttribute('aria-current', 'page');
  const filters = new URL(page.url()).searchParams;
  expect(filters.get('kind')).toBe('overdue');
  expect(filters.get('query')).toBe('ERP*');
  expect(filters.get('alertsCalculation')).toBe('run-qa');
  await expect(refresh).toBeEnabled();
  const beforeSummary = summaryReads;
  await refresh.click();
  await expect.poll(() => summaryReads).toBeGreaterThan(beforeSummary);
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

test('outputs below the minimum preserve their publication and explain the threshold', async ({
  page,
}) => {
  const run = 'run-small-outputs';
  const scope = { component: 'ACEITE MOTOR', system: 'MOTOR' };
  const smallReads: URLSearchParams[] = [];
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: { preventive_status: { status: 'updated', calculation_id: run } },
        revisions: {},
        active: false,
        import: null,
      },
    }),
  );
  await page.route('**/ficha/componentes/detalle?*', (route) =>
    route.fulfill({
      json: {
        ...scope,
        items: [
          {
            padron: 'QA-1',
            plate: 'QA',
            family: 'QA',
            operational_status: 'OPERATIVO',
            state: 'Vigente',
            planned: true,
            catalog_codes: ['OIL'],
            plan_codes: [],
            last_codes: [],
            progress: { frequency_km: 1000, distance_km: 200, remaining_km: 800, evidence: null },
          },
        ],
        code_options: ['OIL'],
        code_descriptions: { OIL: 'Aceite de prueba' },
        vehicle_count: 1,
        attention_count: 0,
        total: 1,
        offset: 0,
        limit: 25,
        families: ['QA'],
        state_counts: { Vigente: 1 },
        calculation_id: run,
        batch_key: 'QA',
      },
    }),
  );
  await page.route('**/ficha/padrones/QA-1/ultimas-salidas?*', (route) =>
    route.fulfill({ json: { items: [], calculation_id: run } }),
  );
  await page.route('**/ficha/padrones/QA-1/salidas-bajo-minimo?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    smallReads.push(params);
    const second = params.get('offset') === '10';
    return route.fulfill({
      json: {
        available: true,
        total: 11,
        calculation_id: run,
        items: [
          {
            date: '2026-01-01',
            work_order: second ? '' : 'QA-OT-1',
            code: 'OIL',
            description: second ? 'Segunda página' : 'Primera página',
            quantity: 1,
            minimum_quantity: 2,
            units: second ? ['L', 'GLN'] : ['L'],
          },
        ],
      },
    });
  });
  await page.goto(
    `/app/flota/estado-piezas/detalle?${new URLSearchParams({
      entity_component: scope.component,
      entity_system: scope.system,
      pieceVehicle: 'QA-1',
      partsCalculation: run,
    })}`,
  );
  const modal = page.getByRole('dialog', { name: scope.component, exact: true });
  await modal.getByText('Salidas por debajo del mínimo (11)', { exact: true }).click();
  const table = modal.getByRole('table', {
    name: 'Salidas que no alcanzaron la cantidad mínima de cambio',
  });
  await expect(table).toContainText('Primera página');
  await expect(modal).toContainText(
    'Estas salidas no cuentan como cambio ni reinician el recorrido.',
  );
  await modal.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(table).toContainText('Segunda página');
  await expect(table).toContainText('Unidades mixtas');
  await expect(modal.getByRole('button', { name: 'Siguiente', exact: true })).toBeDisabled();
  expect([...new Set(smallReads.map((params) => params.get('offset')))]).toEqual(['0', '10']);
  expect(smallReads.every((params) => params.get('calculation_id') === run)).toBe(true);
});

test('replacing distinct family quotas keeps their expected versions and the selected control', async ({
  page,
}) => {
  const scope = { component: 'ACEITE MOTOR', system: 'MOTOR' };
  const families = ['FAMILIA A', 'FAMILIA B'];
  let detail: Record<string, unknown> = {
    group: {
      ...scope,
      systems: ['MOTOR'],
      codes: [],
      families,
      issues: [],
      affected_vehicle_count: 1,
    },
    codes: [],
    frequencies: [],
    classification_versions: {},
    available_families: families,
    is_in_plan: true,
    independent_policy: null,
    output_quota_policies: families.map((family, index) => ({
      family,
      policy_type: 'liquid',
      unit: 'GLN',
      quota_quantity: null,
      window_km: 15000,
      tolerance_percent: 20 + index,
      minimum_samples: 10,
      version: index ? 7 : 4,
      effective_limit: null,
      reason: '',
    })),
  };
  const writes: Record<string, unknown>[] = [];
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({
      json: { items: [], systems: [], total: 0, batch_key: 'QA' },
    }),
  );
  await workspaceFixture(page, {
    getDetail: () => detail,
    setDetail: (value) => {
      detail = value;
    },
    onWrite: (value) => writes.push(value),
    compatibility: true,
  });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({ json: detail }),
  );
  await page.goto(
    `/app/catalogo/componentes/detalle?${new URLSearchParams({
      entity_component: scope.component,
      entity_system: scope.system,
      section: 'control-salidas',
    })}`,
  );
  const control = page.getByRole('region', { name: 'Salidas repetidas', exact: true });
  await expect(control.getByText('Configuraciones distintas por familia.')).toBeVisible();
  await control.getByRole('button', { name: 'Editar', exact: true }).click();
  await control.getByRole('radio', { name: 'Varias unidades', exact: true }).check();
  const quantity = control.getByLabel('Cantidad instalada por bus');
  await quantity.fill('');
  await quantity.fill('3');
  await control.getByText('Más opciones', { exact: true }).click();
  await control.getByLabel('Recorrido de respaldo', { exact: true }).fill('13000');
  await control.getByRole('button', { name: 'Guardar control', exact: true }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0]).toMatchObject({
    component: scope.component,
    policy_type: 'installed_units',
    unit: 'UND',
    quota_quantity: 3,
    window_km: 13000,
    expected_versions: { 'FAMILIA A': 4, 'FAMILIA B': 7 },
  });
  await expect(control.getByText('Configuraciones distintas por familia.')).toHaveCount(0);
  await expect(control).toContainText('3 UND por bus');
});

const reviewComponent = 'ACEITE MOTOR';
const reviewSystem = 'MOTOR';
const reviewCode = 'QA-OIL';
const reviewFamily = 'FAMILIA A';

function syntheticWorkspaceDetail() {
  return {
    group: {
      component: reviewComponent,
      system: reviewSystem,
      systems: [reviewSystem],
      codes: [reviewCode],
      families: [reviewFamily],
      issues: [],
      affected_vehicle_count: 1,
    },
    codes: [
      {
        item: {
          code: reviewCode,
          erp_name: 'ACEITE DE PRUEBA',
          effective_component: reviewComponent,
          effective_system: reviewSystem,
          imported_component: reviewComponent,
          imported_system: reviewSystem,
          is_active: true,
          status: 'correct',
          issues: [],
          families: [reviewFamily],
        },
        erp_descriptions: [],
      },
    ],
    frequencies: [],
    classification_versions: { [reviewCode]: 2 },
    available_families: [reviewFamily],
    is_in_plan: true,
    independent_policy: null as Record<string, unknown> | null,
    output_quota_policies: [],
  };
}

const componentWorkspacePath = (section: string) =>
  '/app/catalogo/componentes/detalle?' +
  new URLSearchParams({
    entity_component: reviewComponent,
    entity_system: reviewSystem,
    section,
  });

test('adding a technical frequency condition skips retired families and previews the current page', async ({
  page,
}) => {
  const detail = syntheticWorkspaceDetail();
  const bodyReads: Record<string, unknown>[] = [];
  const writes: Record<string, unknown>[] = [];
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({
      json: { items: [], systems: [], total: 0, batch_key: 'QA' },
    }),
  );
  await workspaceFixture(page, {
    getDetail: () => detail,
    compatibility: true,
    onWrite: (body) => writes.push(body),
  });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({ json: detail }),
  );
  await page.route('**/preventivos/componentes/mesa/configuracion?*', (route) =>
    route.fulfill({
      json: {
        settings: {
          version: 11,
          keywords: [],
          dismissed_codes: [],
          default_alternatives: [],
          default_frequency_km: 15000,
          variant_frequencies: {},
          code_frequencies: { 'QA-LEGACY': 12345 },
          frequency_exceptions: {},
        },
        frequency_results: {
          component: { km: 15000, origin: 'component' },
          [reviewCode]: { km: 15000, origin: 'component' },
        },
        batch_key: 'QA',
      },
    }),
  );
  await page.route('**/ficha/catalogo-tecnico', (route) =>
    route.fulfill({
      json: {
        attributes: [
          { key: 'gearbox_make', label: 'Caja' },
          { key: 'family', label: 'Familia retirada' },
          { key: 'engine_make', label: 'Motor' },
        ],
        values: [{ id: 'meritor', attribute: 'gearbox_make', label: 'MERITOR' }],
        aliases: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/mesa/frecuencias/simular', (route) => {
    const body = route.request().postDataJSON();
    bodyReads.push(body);
    return route.fulfill({
      json: {
        total: 26,
        batch_key: 'QA',
        items: [
          {
            padron: body.offset ? 'QA-26' : 'QA-01',
            km: body.offset ? null : 12000,
            origin: body.offset ? 'component' : 'exception',
            reason: 'Sin dato técnico',
          },
        ],
      },
    });
  });
  await page.goto(componentWorkspacePath('frecuencias'));
  await page
    .getByRole('button', { name: 'Añadir excepción a Frecuencia general', exact: true })
    .click();
  const dialog = page.getByRole('dialog', { name: 'Nueva excepción', exact: true });
  await dialog.getByRole('button', { name: 'Valores 1', exact: true }).click();
  await dialog.getByRole('checkbox', { name: 'MERITOR', exact: true }).check();
  await dialog.getByRole('button', { name: 'Valores 1', exact: true }).click();
  await dialog.getByRole('button', { name: 'Añadir condición', exact: true }).click();
  const second = dialog.getByRole('combobox', { name: 'Característica 2', exact: true });
  await expect(second).toHaveValue('engine_make');
  await second.selectOption('padron');
  await dialog.getByRole('textbox', { name: 'Valores 2', exact: true }).fill('QA-01, QA-26');
  await dialog
    .getByRole('spinbutton', { name: 'Frecuencia de la excepción', exact: true })
    .fill('12000');
  await dialog.getByText('Vista previa por vehículo', { exact: true }).click();
  await dialog.getByRole('button', { name: 'Ver frecuencia', exact: true }).click();
  await expect(dialog.getByText('QA-01', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(dialog.getByText('QA-26', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Sin dato técnico', { exact: true })).toBeVisible();
  expect(bodyReads).toMatchObject([
    {
      offset: 0,
      limit: 25,
      code: reviewCode,
      expected_version: 11,
      scope: 'component',
      frequency_exceptions: [
        {
          frequency_km: 12000,
          conditions: [
            { attribute: 'gearbox_make', values: ['meritor'] },
            { attribute: 'padron', values: ['QA-01', 'QA-26'] },
          ],
        },
      ],
    },
    { offset: 25, limit: 25, code: reviewCode },
  ]);
  await dialog
    .getByRole('spinbutton', { name: 'Frecuencia de la excepción', exact: true })
    .fill('13000');
  await expect(dialog.getByText('QA-26', { exact: true })).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Cancelar', exact: true }).click();
  const legacy = page.locator('.cw-legacy-frequencies');
  await legacy.getByText('Excepciones por código (1)', { exact: true }).click();
  await legacy.getByRole('button', { name: 'Editar', exact: true }).click();
  const code = page.getByRole('dialog', { name: 'Editar frecuencia del código', exact: true });
  await expect(code.getByRole('spinbutton')).toHaveValue('12345');
  await code.getByRole('spinbutton').fill('17000');
  await code.getByRole('button', { name: 'Guardar', exact: true }).click();
  expect(writes).toEqual([
    expect.objectContaining({ scope: 'code', code: 'QA-LEGACY', frequency_km: 17000 }),
  ]);
});

test('workspace code addition and restrictions preserve their versioned writes', async ({
  page,
}) => {
  const detail = syntheticWorkspaceDetail();
  detail.independent_policy = {
    version: 3,
    reason: '',
    default_frequency_km: null,
    restrict_codes_by_family: true,
    code_families: [{ code: reviewCode, families: [reviewFamily] }],
  };
  const variant = {
    id: 'v-qa',
    name: 'QA-Variante',
    component: reviewComponent,
    system: reviewSystem,
    version: 9,
    active: true,
    alternatives: [],
    exclusions: [],
  };
  const writes: Record<string, unknown>[] = [];
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({
      json: { items: [], systems: [], total: 0, batch_key: 'QA' },
    }),
  );
  await workspaceFixture(page, { getDetail: () => detail, compatibility: true });
  await page.route('**/preventivos/componentes/compatibilidades/configuracion?*', (route) =>
    route.fulfill({
      json: {
        policies: [],
        variants: [variant],
        proposals: [],
        candidates: [],
        items: [],
        counts: {},
        total: 0,
      },
    }),
  );
  await page.route('**/preventivos/componentes/agrupados**', (route) => {
    if (route.request().method() === 'POST') writes.push(route.request().postDataJSON());
    return route.fulfill({ json: detail });
  });
  await page.goto(componentWorkspacePath('productos'));
  await page.getByRole('button', { name: 'Código', exact: true }).click();
  const add = page.getByRole('dialog', { name: 'Añadir código', exact: true });
  await add.getByRole('textbox', { name: 'Código ERP', exact: true }).fill(reviewCode);
  await add.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(add.getByRole('alert')).toContainText('Revisa el código.');
  await add.getByRole('textbox', { name: 'Código ERP', exact: true }).fill(' qa-added ');
  await add.getByRole('combobox', { name: 'Variante', exact: true }).selectOption('v-qa');
  await add.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(add).toHaveCount(0);
  expect(writes[0]).toMatchObject({
    codes: ['QA-ADDED', reviewCode],
    variant_assignments: [
      { code: 'QA-ADDED', variant_id: 'v-qa', variant_expected_version: 9, expected_version: null },
    ],
    independent_policy: {
      expected_version: 3,
      restrict_codes_by_family: true,
      code_families: [
        { code: reviewCode, families: [reviewFamily] },
        { code: 'QA-ADDED', families: [reviewFamily] },
      ],
    },
  });

  await page.getByLabel('Opciones del componente', { exact: true }).click();
  await page.getByRole('button', { name: 'Revisar restricciones anteriores', exact: true }).click();
  const families = page.getByRole('dialog', { name: 'Familias permitidas', exact: true });
  await families.getByRole('checkbox', { name: reviewFamily, exact: true }).uncheck();
  await families.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(families.getByRole('alert')).toContainText('Selecciona al menos una familia');
  await families.getByRole('checkbox', { name: reviewFamily, exact: true }).check();
  await families.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(families).toHaveCount(0);
  expect(writes[1]).toMatchObject({
    independent_policy: {
      expected_version: 3,
      restrict_codes_by_family: true,
      code_families: [{ code: reviewCode, families: [reviewFamily] }],
    },
  });
});

test('workspace moves reuse the created variant after a write conflict', async ({ page }) => {
  const detail = syntheticWorkspaceDetail();
  const creations: Record<string, unknown>[] = [];
  const moves: Record<string, unknown>[] = [];
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({
      json: { items: [], systems: [], total: 0, batch_key: 'QA' },
    }),
  );
  await workspaceFixture(page, { getDetail: () => detail, compatibility: true });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({ json: detail }),
  );
  await page.route('**/preventivos/componentes/compatibilidades/variantes', (route) => {
    const body = route.request().postDataJSON();
    creations.push(body);
    return route.fulfill({
      status: 201,
      json: {
        ...body,
        id: 'created-qa',
        version: 1,
        component: reviewComponent,
        system: reviewSystem,
      },
    });
  });
  await page.route('**/preventivos/componentes/mesa/mover', (route) => {
    moves.push(route.request().postDataJSON());
    return moves.length === 1
      ? route.fulfill({ status: 409, json: { detail: 'La asociación cambió.' } })
      : route.fulfill({ json: {} });
  });
  await page.goto(componentWorkspacePath('productos'));
  await page.getByLabel(`Opciones de ${reviewCode}`, { exact: true }).click();
  await page.getByRole('button', { name: 'Mover a…', exact: true }).click();
  const modal = page.getByRole('dialog', { name: `Mover ${reviewCode}`, exact: true });
  await modal.getByRole('radio', { name: 'Nueva variante', exact: true }).check();
  await modal.getByRole('textbox', { name: 'Nombre de la variante', exact: true }).fill('Lote QA');
  const save = modal.getByRole('button', { name: 'Mover código', exact: true });
  await save.click();
  await expect(modal.getByRole('alert')).toContainText('La asociación cambió.');
  await save.click();
  await expect(modal).toHaveCount(0);
  expect(creations).toEqual([expect.objectContaining({ name: 'Lote QA', expected_version: null })]);
  expect(moves).toEqual(
    Array.from({ length: 2 }, () =>
      expect.objectContaining({
        code: reviewCode,
        variant_id: 'created-qa',
        variant_expected_version: 1,
        expected_version: null,
      }),
    ),
  );
});

test('dragging an assigned code to a variant keeps its revision and recovers inbox reads', async ({
  page,
}) => {
  const detail = syntheticWorkspaceDetail();
  const writes: Record<string, unknown>[] = [];
  let inboxAvailable = false;
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({ json: { items: [], systems: [], total: 0, batch_key: 'QA' } }),
  );
  await workspaceFixture(page, { getDetail: () => detail, compatibility: true });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({ json: detail }),
  );
  await page.route('**/preventivos/componentes/compatibilidades/configuracion?*', (route) =>
    route.fulfill({
      json: {
        policies: [
          { code: reviewCode, version: 6, active: true, alternatives: [], exclusions: [] },
        ],
        variants: [
          {
            id: 'drag-target',
            name: 'Variante de destino',
            system: reviewSystem,
            version: 7,
            active: true,
            alternatives: [],
            exclusions: [],
          },
        ],
        proposals: [],
        candidates: [],
        items: [],
        counts: {},
        total: 0,
      },
    }),
  );
  await page.route('**/preventivos/componentes/mesa/bandeja?*', (route) =>
    inboxAvailable
      ? route.fulfill({
          json: {
            items: [],
            total: 0,
            counts: { all: 0, suggested: 0, discarded: 0 },
            offset: 0,
            limit: 25,
          },
        })
      : route.fulfill({ status: 503, json: { detail: 'Bandeja temporalmente no disponible.' } }),
  );
  await page.route('**/preventivos/componentes/mesa/mover', (route) => {
    writes.push(route.request().postDataJSON());
    return route.fulfill({ json: {} });
  });
  await page.goto(componentWorkspacePath('productos'));
  const error = page.getByRole('alert').filter({ hasText: 'Bandeja temporalmente no disponible' });
  await expect(error).toBeVisible();
  inboxAvailable = true;
  await error.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(error).toHaveCount(0);
  const code = page.locator(`[data-code="${reviewCode}"]`);
  const target = page.locator('[data-scope="drag-target"]');
  await code.dragTo(target);
  await expect
    .poll(() => writes)
    .toEqual([
      {
        component: reviewComponent,
        system: reviewSystem,
        code: reviewCode,
        expected_version: 6,
        variant_id: 'drag-target',
        variant_expected_version: 7,
      },
    ]);
});

test('catalog history distinguishes quota, preventive plan, and tracking decisions', async ({
  page,
}) => {
  const detail = syntheticWorkspaceDetail();
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({
      json: { items: [], systems: [], total: 0, batch_key: 'QA' },
    }),
  );
  await workspaceFixture(page, { getDetail: () => detail, compatibility: true });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({ json: detail }),
  );
  const row = (
    entity_kind: string,
    entity_id: string,
    action: string,
    values: Record<string, unknown>,
  ) => ({
    id: entity_kind + '-' + action + '-' + JSON.stringify(values),
    entity_kind,
    entity_id,
    action,
    actor: 'QA',
    occurred_at: '2026-11-01T00:00:00Z',
    previous_values: null,
    new_values: { component: reviewComponent, ...values },
  });
  const entries = [
    row('classification', 'qa-code', 'classification_updated', {
      code: reviewCode,
      system: reviewSystem,
      active: true,
      version: 3,
    }),
    row('classification', 'qa-code', 'classification_updated', {
      code: reviewCode,
      system: reviewSystem,
      active: true,
      version: 2,
    }),
    row('output_quota', 'liquid', 'quota_saved', {
      policy_type: 'liquid',
      tolerance_percent: 25,
      window_km: 15000,
    }),
    row('output_quota', 'units', 'quota_saved', {
      policy_type: 'installed_units',
      quota_quantity: 2,
      unit: 'UND',
      window_km: 13000,
    }),
    row('independent_policy', 'outside', 'component_saved', { default_frequency_km: 30000 }),
    row('component_plan', 'MP1', 'activity_added', {
      family: reviewFamily,
      maintenance_type: 'MP1',
    }),
    row('component_plan', 'MP2', 'excluded', { family: reviewFamily, maintenance_type: 'MP2' }),
    row('component_plan', 'MP3', 'included', { family: reviewFamily, maintenance_type: 'MP3' }),
    row('component_workspace', 'tracking', 'workspace_tracking', { ficha_tracking: null }),
    row('component_workspace', 'tracking', 'workspace_tracking', { ficha_tracking: true }),
    row('component_workspace', 'tracking', 'workspace_tracking', { ficha_tracking: false }),
  ];
  await page.route('**/preventivos/componentes/historial**', (route) =>
    route.fulfill({ json: entries }),
  );
  const undo: Record<string, unknown>[] = [];
  await page.route(
    '**/preventivos/componentes/correcciones/classification/qa-code/deshacer',
    (route) => {
      undo.push(route.request().postDataJSON());
      return route.fulfill({ json: { ok: true } });
    },
  );
  await page.goto('/app/catalogo/historial');
  const history = page.locator('.component-history');
  for (const phrase of [
    'Mediana familiar + 25 %',
    '2 UND',
    'Frecuencia base',
    'Actividad asociada',
    'Componente quitado',
    'Componente incluido',
  ]) {
    await expect(history.getByText(phrase, { exact: true })).toBeVisible();
  }
  const revert = history.getByRole('button', { name: 'Deshacer', exact: true });
  await expect(revert).toHaveCount(1);
  page.once('dialog', (dialog) => dialog.accept('  motivo QA  '));
  await revert.click();
  await expect.poll(() => undo.length).toBe(1);
  expect(undo[0]).toEqual({ expected_version: 3, reason: 'motivo QA', recalculate: true });

  await page.goto(componentWorkspacePath('productos'));
  await page.getByLabel('Opciones del componente', { exact: true }).click();
  await page.getByRole('button', { name: 'Historial', exact: true }).click();
  const local = page.getByRole('dialog', { name: 'Historial', exact: true });
  for (const label of ['Valor importado', 'Sí', 'No']) {
    await expect(local.getByText(`Controlar en Ficha: ${label}`, { exact: true })).toBeVisible();
  }
});
