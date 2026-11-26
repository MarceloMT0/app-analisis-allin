import { expect, test, type Page } from './officeFixture';
import { workspaceFixture } from './workspaceFixture';

const publication = {
  status: 'updated',
  calculation_id: 'run-qa',
  calculated_at: '2026-10-19T14:00:00Z',
  batch_key: 'QA',
};

test('technical catalogs have their own page, wildcard search, guarded editor and return to the bus', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto('/app/ficha/vehiculos/QA-1?vehicleSection=technical');
  await page.getByRole('link', { name: /Administrar valores y equivalencias/ }).click();
  await expect(
    page.getByRole('heading', { name: 'Catálogos técnicos', exact: true, level: 1 }),
  ).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Buscar', exact: true })).toBeVisible();
  await page.getByRole('textbox', { name: 'Buscar', exact: true }).fill('*CUM*');
  await expect(page.locator('.technical-catalog-card tbody tr')).toHaveCount(1);
  await expect(page.locator('.technical-catalog-card tbody')).toContainText('CUMMINS');
  await page.getByText('Añadir valor o equivalencia', { exact: true }).click();
  await page.getByRole('textbox', { name: 'Nuevo valor o alias', exact: true }).fill('BORRADOR');
  await page.getByRole('link', { name: 'Volver al bus', exact: true }).click();
  await expect(
    page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando' }).click();
  await expect(page.getByRole('textbox', { name: 'Nuevo valor o alias', exact: true })).toHaveValue(
    'BORRADOR',
  );
  await page.getByRole('textbox', { name: 'Nuevo valor o alias', exact: true }).fill('');
  await page.getByRole('link', { name: 'Volver al bus', exact: true }).click();
  await expect(page).toHaveURL(/vehicleSection=technical/);
  expect(writes).toEqual([]);
});

test('new navigation is the default home without temporary layout buttons', async ({ page }) => {
  await fixture(page);
  await page.goto('/app');
  await expect(page.locator('.area-launcher .home-area')).toHaveCount(5);
  await expect(
    page.getByRole('button', { name: /^(Nueva navegación|Navegación anterior)$/ }),
  ).toHaveCount(0);
  await page.locator('.area-launcher').getByRole('link', { name: 'Catálogo', exact: true }).click();
  await expect(page).toHaveURL(/\/app\/catalogo\/componentes/);
  await page.getByRole('link', { name: 'Catálogos técnicos', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Catálogos técnicos', level: 1, exact: true }),
  ).toBeVisible();
});

test('technical catalog pages all values, searches aliases and protects read-only and small-screen access', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'viewer', username: 'QA' } }),
  );
  await page.route('**/system/sources', (route) => route.fulfill({ json: [] }));
  await page.route('**/ficha/catalogo-tecnico', (route) =>
    route.fulfill({
      json: {
        ...catalog,
        values: Array.from({ length: 61 }, (_, index) => ({
          id: `value-${index}`,
          attribute: 'engine_make',
          label: `MOTOR ${index}`,
        })),
        aliases: [
          {
            id: 'alias',
            attribute: 'engine_make',
            value_id: 'value-60',
            label: 'ALIAS FINAL',
            version: 1,
          },
        ],
      },
    }),
  );
  await page.goto('/app/catalogo/tecnicos?technicalReturn=https://example.com');
  const rows = page.locator('.technical-catalog-card tbody tr');
  await expect(rows).toHaveCount(50);
  await expect(page.getByRole('button', { name: 'Guardar en catálogo' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Volver al bus' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await page.reload();
  await expect(rows).toHaveCount(11);
  await page.getByRole('textbox', { name: 'Buscar', exact: true }).fill('*ALIAS*');
  await expect(rows).toHaveCount(1);
  await expect(rows).toContainText('MOTOR 60');
  expect(new URL(page.url()).searchParams.has('offset')).toBe(false);
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
  }
  expect(writes).toEqual([]);
});
const catalog = {
  attributes: [
    { key: 'engine_make', label: 'Motor' },
    { key: 'fuel', label: 'Combustible' },
  ],
  values: [
    { id: 'fpt', attribute: 'engine_make', label: 'FPT' },
    { id: 'cummins', attribute: 'engine_make', label: 'CUMMINS' },
    { id: 'electric', attribute: 'fuel', label: 'ELECTRICO' },
  ],
  aliases: [],
};
const motor = {
  attribute: 'engine_make',
  label: 'Motor',
  imported: 'FPT',
  value: 'FPT',
  value_id: 'fpt',
  state: 'known',
  corrected: false,
  differs_from_excel: false,
  correction: null as null | {
    version: number;
    active: boolean;
    actor: string;
    known_since: string;
    reason: string;
  },
};
const policy = {
  id: 'policy-qa',
  subject_id: 'subject-qa',
  code: 'OIL15',
  component: 'ACEITE MOTOR',
  system: 'MOTOR',
  active: true,
  version: 1,
  subject_version: 1,
  alternatives: [[{ attribute: 'engine_make', values: ['fpt'] }]],
  exclusions: [[{ attribute: 'fuel', values: ['electric'] }]],
  reason: 'QA',
};
const states = {
  compatible: 'Compatible',
  incompatible: 'Incompatible',
  undefined: 'Sin regla definida',
};
const item = {
  code: 'OIL15',
  erp_name: 'ACEITE 15W40',
  effective_component: 'ACEITE MOTOR',
  effective_system: 'MOTOR',
  imported_component: 'ACEITE MOTOR',
  imported_system: 'MOTOR',
  equivalent_codes: [],
  families: [],
  activities: [],
  plan_usages: [],
  status: 'correct',
  issues: [],
  frequency_km: null,
  affected_vehicle_count: 1,
  classification_version: null,
};
const group = {
  component: 'ACEITE MOTOR',
  system: 'MOTOR',
  systems: ['MOTOR'],
  codes: ['OIL15'],
  families: [],
  issues: [],
  affected_vehicle_count: 1,
};
const result = {
  padron: 'QA-1',
  code: 'OIL15',
  component: 'ACEITE MOTOR',
  state: 'compatible',
  label: 'Compatible',
  reason: 'Cumple una alternativa declarada.',
  attributes: { engine_make: motor },
  alternatives: [
    {
      result: 'true',
      conditions: [{ attribute: 'engine_make', values: ['fpt'], actual: 'FPT', result: 'true' }],
    },
  ],
  exclusions: [],
  policy_version: 1,
};

async function fixture(page: Page) {
  const writes: { path: string; body: Record<string, unknown> }[] = [];
  let field = structuredClone(motor);
  let conflict = false;
  const currentCatalog = structuredClone(catalog);
  await page.route('**/preventivos/**', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        systems: [],
        families: [],
        states: [],
        state_options: [],
        sort_options: [],
        pending_jobs: 0,
        running_jobs: 0,
        batch_key: 'QA',
      },
    }),
  );
  await page.route('**/ficha/**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === '/ficha/catalogo-tecnico') {
      if (request.method() === 'POST') {
        const body = request.postDataJSON();
        writes.push({ path, body });
        const value = { id: 'new-engine', attribute: body.attribute, label: body.label };
        currentCatalog.values.push(value);
        return route.fulfill({ json: value });
      }
      return route.fulfill({ json: currentCatalog });
    }
    if (path.endsWith('/datos-tecnicos') || path.endsWith('/restaurar')) {
      if (request.method() !== 'GET') {
        const body = request.postDataJSON();
        writes.push({ path, body });
        if (conflict)
          return route.fulfill({
            status: 409,
            json: { detail: 'La versión cambió. Actualiza el formulario antes de guardar.' },
          });
        if (path.endsWith('/restaurar'))
          field = {
            ...structuredClone(motor),
            correction: {
              version: 2,
              active: false,
              actor: 'QA',
              known_since: '2026-10-19',
              reason: '',
            },
          };
        else
          field = {
            ...field,
            value: 'CUMMINS',
            value_id: 'cummins',
            corrected: true,
            differs_from_excel: true,
            correction: {
              version: 1,
              active: true,
              actor: 'QA',
              known_since: '2026-10-19',
              reason: 'Caja verificada',
            },
          };
      }
      return route.fulfill({
        json: {
          padron: 'QA-1',
          fields: { engine_make: field },
          source_observed_at: '2026-10-19T14:00:00Z',
          publication,
        },
      });
    }
    return route.fulfill({
      json: {
        vehicle: {
          padron: 'QA-1',
          plate: 'QA-001',
          family: 'QA',
          operational_status: 'OPERATIVO',
          brand: 'QA',
          manufacture_year: 2024,
          fuel: 'GNV',
          preventive_state: 'Vigente',
          next_maintenance_type: null,
          remaining_km: null,
          component_attention_count: 0,
        },
        component_sheet: {
          rules_version: 'QA',
          cutoff_date: '2026-10-19',
          current_odometer_km: 10000,
          last_reading_date: '2026-10-19',
          upcoming_threshold: 0.1,
          state_counts: { Vigente: 1 },
          components: [
            {
              component: 'ACEITE MOTOR',
              system: 'MOTOR',
              state: 'Vigente',
              planned: true,
              catalog_codes: ['OIL15'],
              plan_codes: ['OIL15'],
              last_codes: ['OIL15'],
              progress: {
                frequency_km: 15000,
                frequency_source: 'Plan',
                frequency_source_rows: [],
                distance_km: 1000,
                percent: 7,
                bar_percent: 7,
                remaining_km: 14000,
                over_plan: false,
                reason: '',
                evidence: null,
              },
            },
          ],
        },
        preventive_status: null,
        batch_key: 'QA',
        calculation_id: null,
        calculated_at: null,
      },
    });
  });
  await page.route('**/preventivos/componentes/agrupados**', (route) => {
    if (new URL(route.request().url()).pathname.endsWith('/detalle'))
      return route.fulfill({
        json: {
          group,
          codes: [{ item, erp_descriptions: [] }],
          frequencies: [],
          classification_versions: {},
          is_in_plan: true,
          available_families: [],
          independent_policy: null,
          output_quota_policies: [],
        },
      });
    return route.fulfill({
      json: {
        items: [group],
        total: 1,
        offset: 0,
        limit: 25,
        systems: ['MOTOR'],
        families: [],
        batch_key: 'QA',
      },
    });
  });
  await page.route('**/preventivos/componentes/compatibilidades**', (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path.endsWith('/simular'))
      return route.fulfill({
        json: {
          items: [result],
          total: 1,
          counts: { compatible: 1 },
          states,
          preview: true,
          batch_key: 'QA',
        },
      });
    if (request.method() !== 'GET') {
      writes.push({ path, body: request.postDataJSON() });
      return route.fulfill({ json: { policies: [policy] } });
    }
    return route.fulfill({
      json: {
        publication,
        policies: [policy],
        candidates: [{ code: 'OIL15', description: 'ACEITE 15W40' }],
        proposals: [],
        items: [result],
        total: 1,
        counts: { compatible: 1 },
        states,
      },
    });
  });
  await workspaceFixture(page, {
    getDetail: () => ({
      group,
      codes: [{ item, erp_descriptions: [] }],
      frequencies: [],
      classification_versions: {},
      is_in_plan: true,
      available_families: [],
      independent_policy: null,
      output_quota_policies: [],
    }),
  });
  return {
    writes,
    rejectUpdates: () => {
      conflict = true;
    },
  };
}

async function openVehicleComponent(page: Page) {
  const show = page.getByRole('checkbox', { name: 'Mostrar todos los componentes', exact: true });
  await expect(show).toBeVisible();
  await show.check();
  await page.getByRole('button', { name: 'Abrir ACEITE MOTOR · MOTOR', exact: true }).click();
}

async function activityFixture(page: Page, reject = false) {
  await fixture(page);
  let active = true;
  let version: number | null = null;
  const writes: Record<string, unknown>[] = [];
  const currentItem = () => ({ ...item, is_active: active, activity_version: version });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({
      json: {
        group,
        codes: [{ item: currentItem(), erp_descriptions: [] }],
        frequencies: [],
        classification_versions: {},
        is_in_plan: true,
        available_families: [],
        independent_policy: null,
        output_quota_policies: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/OIL15/estado', (route) => {
    const body = route.request().postDataJSON();
    writes.push(body);
    if (reject)
      return route.fulfill({
        status: 409,
        json: { detail: 'El estado del código cambió. Vuelve a abrirlo antes de guardar.' },
      });
    active = body.active;
    version = (version ?? 0) + 1;
    return route.fulfill({
      json: {
        item: currentItem(),
        classification_id: null,
        classification_reason: null,
        frequency_overrides: [],
        erp_descriptions: [],
      },
    });
  });
  return writes;
}

test('inactive codes stay visible and can be reactivated from their checkbox', async ({ page }) => {
  const writes = await activityFixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const workspace = page.getByRole('region', { name: 'ACEITE MOTOR', exact: true });
  await workspace.getByRole('checkbox', { name: 'En uso: OIL15', exact: true }).click();
  await expect(
    workspace
      .getByRole('tabpanel', { name: 'Productos y uso', exact: true })
      .getByText('Fuera de uso', { exact: true }),
  ).toBeVisible();
  await expect(
    workspace.getByRole('checkbox', { name: 'En uso: OIL15', exact: true }),
  ).not.toBeChecked();
  await workspace.getByRole('checkbox', { name: 'En uso: OIL15', exact: true }).click();
  await expect(
    workspace.getByRole('checkbox', { name: 'En uso: OIL15', exact: true }),
  ).toBeChecked();
  expect(writes).toEqual([
    { active: false, expected_version: null, reason: '' },
    { active: true, expected_version: 1, reason: '' },
  ]);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await workspace.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
});

test('a conflicting checkbox change keeps the code visible and its saved state', async ({
  page,
}) => {
  const writes = await activityFixture(page, true);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const workspace = page.getByRole('region', { name: 'ACEITE MOTOR', exact: true });
  await workspace.getByRole('checkbox', { name: 'En uso: OIL15', exact: true }).click();
  await expect(workspace.getByRole('alert')).toContainText('El estado del código cambió');
  await expect(
    workspace.getByRole('checkbox', { name: 'En uso: OIL15', exact: true }),
  ).toBeChecked();
  expect(writes).toHaveLength(1);
});

test('technical correction and restore preserve source and work on mobile', async ({ page }) => {
  const { writes } = await fixture(page);
  await page.goto('/app/ficha/vehiculos/QA-1');
  await page.getByRole('tab', { name: 'Datos técnicos', exact: true }).click();
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  await page.getByRole('combobox', { name: 'Valor de Motor', exact: true }).selectOption('cummins');
  await page.getByRole('button', { name: 'Guardar dato' }).click();
  await expect(page.getByText('Difiere de Excel')).toBeVisible();
  expect(writes[0].body).toEqual({
    changes: [
      {
        attribute: 'engine_make',
        state: 'known',
        value_id: 'cummins',
        expected_version: null,
        reason: '',
      },
    ],
  });
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  await page.getByRole('button', { name: 'Usar dato de Excel' }).click();
  await expect(page.getByText('Difiere de Excel')).toHaveCount(0);
  await page.getByRole('tab', { name: 'Resumen', exact: true }).click();
  await openVehicleComponent(page);
  await expect(
    page.getByRole('link', { name: 'Configurar componente', exact: false }),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

for (const [layout, componentUrl] of [
  ['classic', '/app/componentes/controlados?edit_component=ACEITE%20MOTOR'],
  [
    'new catalog',
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR',
  ],
]) {
  test(`${layout}: component editor previews in place and preserves conditions between views`, async ({
    page,
  }) => {
    const { writes } = await fixture(page);
    await page.goto(componentUrl);
    await expect(page.getByRole('tab', { name: 'Productos y uso', exact: true })).toBeVisible();
    if (layout === 'new catalog') {
      await page.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
      await page.getByRole('tab', { name: 'Productos y uso', exact: true }).click();
    }
    await page.getByLabel('Opciones de OIL15', { exact: true }).click();
    await page
      .locator('[data-code="OIL15"]')
      .getByRole('button', { name: 'Compatibilidad…', exact: true })
      .click();
    const dialog = page.getByRole('dialog', { name: 'Compatibilidad del código', exact: true });
    await dialog.getByRole('button', { name: 'Otras características', exact: true }).click();
    await dialog.getByRole('button', { name: '+ Alternativa', exact: true }).click();
    await dialog
      .getByRole('group', { name: 'Valores permitidos 2.1', exact: true })
      .getByRole('checkbox', { name: 'CUMMINS', exact: true })
      .check();
    if (layout === 'new catalog') {
      await page.goBack();
      await page
        .getByRole('dialog', { name: 'Cambios sin guardar', exact: true })
        .getByRole('button', { name: 'Seguir editando', exact: true })
        .click();
      await expect(
        dialog
          .getByRole('group', { name: 'Valores permitidos 2.1', exact: true })
          .getByRole('checkbox', { name: 'CUMMINS', exact: true }),
      ).toBeChecked();
    }
    await dialog.getByRole('tab', { name: 'Ver vehículos', exact: true }).click();
    await dialog.getByRole('tab', { name: 'Regla de uso', exact: true }).click();
    await expect(
      dialog
        .getByRole('group', { name: 'Valores permitidos 2.1', exact: true })
        .getByRole('checkbox', { name: 'CUMMINS', exact: true }),
    ).toBeChecked();
    await expect(
      dialog.getByRole('region', { name: 'Previsualización de compatibilidad' }),
    ).toBeVisible();
    expect(writes).toHaveLength(0);
    await dialog.getByRole('button', { name: 'Guardar uso', exact: true }).click();
    await expect.poll(() => writes.length).toBe(1);
    await expect(dialog).toHaveCount(0);
    const declarations = writes[0].body.declarations as { alternatives: unknown[] }[];
    expect(declarations[0].alternatives).toEqual([
      [{ attribute: 'engine_make', values: ['fpt'] }],
      [{ attribute: 'engine_make', values: ['cummins'] }],
    ]);
    await expect(page.getByRole('tab', { name: 'Productos y uso', exact: true })).toBeVisible();
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
  });
}
const sharedVariant = { ...policy, id: 'variant-qa', name: 'Aceite 15W40' };

async function keywordFixture(page: Page, conflict = false) {
  await variantFixture(page);
  const writes: { path: string; body: Record<string, unknown> }[] = [];
  let patterns: string[] = [];
  let version: number | null = null;
  let associated = false;
  const candidate = {
    code: 'NEW15',
    description: 'ACEITE 15W-40',
    classification_version: null,
    policy_version: null,
    matches: [{ pattern: '*15*w*40*', description: 'ACEITE 15W-40', source: 'Salidas ERP' }],
    also_variants: [{ id: 'another', name: 'Aceite alternativo' }],
  };
  await page.route(
    '**/preventivos/componentes/compatibilidades/variantes/variant-qa/**',
    (route) => {
      const path = new URL(route.request().url()).pathname;
      const body = route.request().postDataJSON();
      if (path.endsWith('/palabras-clave')) {
        writes.push({ path, body });
        if (conflict)
          return route.fulfill({
            status: 409,
            json: { detail: 'La versión cambió. Actualiza el formulario antes de guardar.' },
          });
        patterns = body.patterns;
        version = (version ?? 0) + 1;
        return route.fulfill({ json: { variant_id: 'variant-qa', patterns, version } });
      }
      const hits = body.patterns.length && !associated ? [candidate] : [];
      return route.fulfill({
        json: {
          variant_id: 'variant-qa',
          variant_version: 1,
          keyword_version: version,
          patterns: body.patterns,
          items: hits,
          total: hits.length,
          offset: 0,
          limit: 25,
          batch_key: 'QA',
        },
      });
    },
  );
  await page.route('**/preventivos/componentes/agrupados/correccion', (route) => {
    writes.push({
      path: new URL(route.request().url()).pathname,
      body: route.request().postDataJSON(),
    });
    associated = true;
    return route.fulfill({
      json: {
        group: { ...group, codes: ['OIL15', 'OIL16', 'NEW15'] },
        codes: [
          { item, erp_descriptions: [] },
          { item: { ...item, code: 'OIL16' }, erp_descriptions: [] },
          { item: { ...item, code: 'NEW15' }, erp_descriptions: [] },
        ],
        frequencies: [],
        classification_versions: { NEW15: 1 },
        is_in_plan: true,
        available_families: [],
        independent_policy: null,
        output_quota_policies: [],
      },
    });
  });
  await page.route('**/preventivos/componentes/mesa/*?*', (route) =>
    route.fulfill({
      json: {
        settings: {
          version: null,
          keywords: [],
          dismissed_codes: [],
          default_alternatives: [],
          default_frequency_km: null,
          variant_frequencies: {},
          code_frequencies: {},
        },
        frequency_results: { component: { km: null, origin: 'undefined' } },
        items:
          patterns.length && !associated
            ? [
                {
                  ...candidate,
                  is_active: true,
                  activity_version: null,
                  destinations: ['variant-qa'],
                  dismissed: false,
                },
              ]
            : [],
        total: patterns.length && !associated ? 1 : 0,
        counts: { all: 1, suggested: patterns.length && !associated ? 1 : 0, discarded: 0 },
        batch_key: 'QA',
        offset: 0,
        limit: 25,
      },
    }),
  );
  return writes;
}

test('variant keywords preview matches without classifying and associate only after explicit review', async ({
  page,
}) => {
  const writes = await keywordFixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByLabel('Opciones de Aceite 15W40', { exact: true }).click();
  await page
    .locator('[data-scope="variant-qa"]')
    .getByRole('button', { name: 'Palabras clave', exact: true })
    .click();
  const dialog = page.getByRole('dialog', { name: 'Palabras clave', exact: true });
  await dialog.getByRole('textbox', { name: 'Nueva palabra clave', exact: true }).fill('*15*w*40*');
  await dialog.getByRole('button', { name: 'Añadir', exact: true }).click();
  expect(writes).toHaveLength(0);
  await dialog.getByRole('button', { name: 'Guardar palabras clave', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  const tile = page.locator('[data-code="NEW15"]');
  await expect(tile.getByText('ACEITE 15W-40', { exact: true })).toBeVisible();
  expect(writes[0].body).toEqual({ patterns: ['*15*w*40*'], expected_version: null });
  await tile.getByRole('button', { name: 'Asociar a Aceite 15W40', exact: true }).click();
  await expect.poll(() => writes.length).toBe(2);
  expect(writes[1].body).toMatchObject({
    codes: ['OIL15', 'OIL16', 'NEW15'],
    expected_codes: ['OIL15', 'OIL16'],
    require_unclassified_codes: ['NEW15'],
    classification_versions: { NEW15: null },
    variant_assignments: [
      {
        code: 'NEW15',
        variant_id: 'variant-qa',
        variant_expected_version: 1,
        expected_version: null,
      },
    ],
    frequencies: [],
    output_quota_policies: [],
  });
});

test('keyword conflict keeps the draft and works on a small screen', async ({ page }) => {
  const writes = await keywordFixture(page, true);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByLabel('Opciones de Aceite 15W40', { exact: true }).click();
  await page
    .locator('[data-scope="variant-qa"]')
    .getByRole('button', { name: 'Palabras clave', exact: true })
    .click();
  const dialog = page.getByRole('dialog', { name: 'Palabras clave', exact: true });
  await dialog.getByRole('textbox', { name: 'Nueva palabra clave', exact: true }).fill('*15*w*40*');
  await dialog.getByRole('button', { name: 'Añadir', exact: true }).click();
  await dialog.getByRole('button', { name: 'Guardar palabras clave', exact: true }).click();
  await expect(
    dialog.getByText('La versión cambió. Actualiza el formulario antes de guardar.'),
  ).toBeVisible();
  await expect(dialog.getByText('*15*w*40*', { exact: true })).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(await dialog.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
});

async function variantFixture(page: Page) {
  const state = await fixture(page);
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({
      json: {
        group: { ...group, codes: ['OIL15', 'OIL16'] },
        codes: [
          { item, erp_descriptions: [] },
          { item: { ...item, code: 'OIL16' }, erp_descriptions: [] },
        ],
        frequencies: [],
        classification_versions: {},
        is_in_plan: true,
        available_families: [],
        independent_policy: null,
        output_quota_policies: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/compatibilidades/configuracion?*', (route) =>
    route.fulfill({
      json: {
        publication,
        variants: [sharedVariant],
        policies: [
          { ...policy, variant_id: sharedVariant.id, variant_version: 1, inherit_variant: true },
          {
            ...policy,
            id: 'other',
            code: 'OIL16',
            variant_id: sharedVariant.id,
            inherit_variant: false,
          },
        ],
        candidates: [],
        proposals: [],
        items: [],
        total: 0,
        counts: {},
        states,
      },
    }),
  );
  return state;
}

test('named variant edits its shared rule without replacing code exceptions', async ({ page }) => {
  const { writes } = await variantFixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await expect(page.getByRole('heading', { name: 'Aceite 15W40', exact: true })).toBeVisible();
  await expect(page.getByText('Compatibilidad específica', { exact: true })).toBeVisible();
  await page.getByLabel('Opciones de Aceite 15W40', { exact: true }).click();
  await page
    .locator('[data-scope="variant-qa"]')
    .getByRole('button', { name: 'Editar compatibilidad', exact: true })
    .click();
  await page.getByRole('checkbox', { name: 'CUMMINS', exact: true }).check();
  const save = page.getByRole('button', { name: 'Guardar variante', exact: true });
  await expect(save).toBeEnabled();
  await save.click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].path).toContain('/variantes/variant-qa');
  expect(writes[0].body).toMatchObject({
    name: 'Aceite 15W40',
    expected_version: 1,
    assignments: [],
    alternatives: [[{ attribute: 'engine_make', values: ['fpt', 'cummins'] }]],
  });
  expect(writes[0].body.declarations).toBeUndefined();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('a code can replace inherited use with an explicit own exception', async ({ page }) => {
  const { writes } = await variantFixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByLabel('Opciones de OIL15', { exact: true }).click();
  await page
    .locator('[data-code="OIL15"]')
    .getByRole('button', { name: 'Compatibilidad…', exact: true })
    .click();
  await expect(page.getByRole('combobox', { name: 'Variante', exact: true })).toHaveValue(
    'variant-qa',
  );
  await expect(page.getByRole('combobox', { name: 'Uso', exact: true })).toHaveValue('shared');
  await expect(page.getByRole('checkbox', { name: 'FPT', exact: true })).toHaveCount(0);
  await page.getByRole('combobox', { name: 'Uso', exact: true }).selectOption('own');
  await page.getByRole('checkbox', { name: 'FPT', exact: true }).uncheck();
  await page.getByRole('checkbox', { name: 'CUMMINS', exact: true }).check();
  await page.getByRole('button', { name: 'Guardar uso', exact: true }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.declarations).toMatchObject([
    {
      code: 'OIL15',
      variant_id: 'variant-qa',
      inherit_variant: false,
      alternatives: [[{ attribute: 'engine_make', values: ['cummins'] }]],
    },
  ]);
});

for (const [layout, componentUrl] of [
  ['classic', '/app/componentes/controlados?edit_component=ACEITE%20MOTOR'],
  [
    'new catalog',
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR',
  ],
]) {
  test(`${layout}: new variants are created with only a name and no automatic compatibility`, async ({
    page,
  }) => {
    const { writes } = await fixture(page);
    await page.goto(componentUrl);
    await page.getByRole('button', { name: 'Nueva variante', exact: true }).click();
    await page
      .getByRole('textbox', { name: 'Nombre de la variante', exact: true })
      .fill('Aceite 15W40');
    await page.getByRole('button', { name: 'Crear variante', exact: true }).click();
    await expect.poll(() => writes.length).toBe(1);
    expect(writes[0]).toMatchObject({
      path: '/preventivos/componentes/compatibilidades/variantes',
      body: { name: 'Aceite 15W40', expected_version: null, alternatives: [] },
    });
  });
}
test('a changed draft cannot be saved using the previous simulation', async ({ page }) => {
  const { writes } = await fixture(page);
  let release!: () => void;
  const response = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route('**/preventivos/componentes/compatibilidades/simular?*', async (route) => {
    if (!JSON.stringify(route.request().postDataJSON()).includes('cummins'))
      return route.fallback();
    await response;
    await route.fulfill({ json: { items: [result], total: 1, counts: { compatible: 1 }, states } });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByLabel('Opciones de OIL15', { exact: true }).click();
  await page
    .locator('[data-code="OIL15"]')
    .getByRole('button', { name: 'Compatibilidad…', exact: true })
    .click();
  const save = page.getByRole('button', { name: 'Guardar uso', exact: true });
  await expect(save).toBeEnabled();
  await page.getByRole('checkbox', { name: 'CUMMINS', exact: true }).check();
  await expect(save).toBeDisabled();
  expect(writes).toHaveLength(0);
  release();
  await expect(save).toBeEnabled();
  await save.click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.declarations).toMatchObject([
    { alternatives: [[{ attribute: 'engine_make', values: ['fpt', 'cummins'] }]] },
  ]);
});

test('concurrent technical edit reports conflict and keeps the draft', async ({ page }) => {
  const fixtureState = await fixture(page);
  fixtureState.rejectUpdates();
  await page.goto('/app/ficha/vehiculos/QA-1');
  await page.getByRole('tab', { name: 'Datos técnicos', exact: true }).click();
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  await page.getByRole('combobox', { name: 'Valor de Motor', exact: true }).selectOption('cummins');
  await page.getByRole('button', { name: 'Guardar dato' }).click();
  await expect(
    page.getByText('La versión cambió. Actualiza el formulario antes de guardar.'),
  ).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Valor de Motor', exact: true })).toHaveValue(
    'cummins',
  );
});

test('vehicle tabs support direct links, keyboard and keep a technical draft', async ({ page }) => {
  const { writes } = await fixture(page);
  await page.goto('/app/ficha/vehiculos/QA-1?vehicleSection=technical');
  const technical = page.getByRole('tab', { name: 'Datos técnicos', exact: true });
  await expect(technical).toHaveAttribute('aria-selected', 'true');
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  await page.getByRole('combobox', { name: 'Valor de Motor', exact: true }).selectOption('cummins');
  await technical.focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab', { name: 'Resumen', exact: true })).toBeFocused();
  await expect(page.getByRole('tab', { name: 'Compatibilidad', exact: true })).toHaveCount(0);
  await expect(page.getByRole('combobox', { name: 'Filtrar Motor', exact: true })).toHaveCount(0);
  await page.keyboard.press('ArrowLeft');
  await expect(page.getByRole('combobox', { name: 'Valor de Motor', exact: true })).toHaveValue(
    'cummins',
  );
  expect(writes).toHaveLength(0);
});

test('Flota bus tabs retain a technical draft and guard leaving the canonical bus', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: {
          preventive_status: { status: 'updated', calculation_id: null },
          component_compatibility: { status: 'updated', calculation_id: null },
          operational_alerts: { status: 'updated', calculation_id: null },
        },
        revisions: {},
        active: false,
        import: null,
      },
    }),
  );
  await page.goto('/app/flota/vehiculos/QA-1?vehicleSection=technical');
  const technical = page.getByRole('tab', { name: 'Datos técnicos', exact: true });
  await expect(technical).toHaveAttribute('aria-selected', 'true');
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  await page.getByRole('combobox', { name: 'Valor de Motor', exact: true }).selectOption('cummins');
  await technical.focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab', { name: 'Resumen', exact: true })).toBeFocused();
  await technical.click();
  await expect(page.getByRole('combobox', { name: 'Valor de Motor', exact: true })).toHaveValue(
    'cummins',
  );
  await page.route(
    (url) => url.pathname === '/ficha/padrones/QA-1',
    (route) => route.fulfill({ status: 503, json: { detail: 'Fallo de actualización de prueba' } }),
  );
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(page.getByText('Fallo de actualización de prueba', { exact: true })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Valor de Motor', exact: true })).toHaveValue(
    'cummins',
  );
  await page.getByRole('button', { name: 'Vehículos', exact: true }).click();
  await expect(
    page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Valor de Motor', exact: true })).toHaveValue(
    'cummins',
  );
  expect(writes).toHaveLength(0);
});

test('Flota protects browser history with a technical draft and replays an approved return', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto('/app/flota/vehiculos/QA-1');
  const tabs = page.getByRole('tablist', { name: 'Secciones de la ficha' });
  const summary = tabs.getByRole('tab', { name: 'Resumen', exact: true });
  const technical = tabs.getByRole('tab', { name: 'Datos técnicos', exact: true });
  await summary.focus();
  await summary.press('End');
  await expect(technical).toBeFocused();
  await technical.press('Home');
  await expect(summary).toBeFocused();
  await technical.click();
  await expect(technical).toHaveAttribute('aria-selected', 'true');
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  const engine = page.getByRole('combobox', { name: 'Valor de Motor', exact: true });
  await engine.selectOption('cummins');

  await page.evaluate(() => window.history.back());
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true });
  await expect(guard).toBeVisible();
  await guard.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(engine).toHaveValue('cummins');
  await expect(technical).toHaveAttribute('aria-selected', 'true');

  await page.evaluate(() => window.history.back());
  await expect(guard).toBeVisible();
  await guard.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  await expect(summary).toHaveAttribute('aria-selected', 'true');
  await page.evaluate(() => {
    let forwards = 0;
    window.addEventListener('popstate', () => {
      document.documentElement.dataset.auditPopEvents = String(++forwards);
    });
  });
  await page.evaluate(() => window.history.forward());
  await expect(technical).toHaveAttribute('aria-selected', 'true');
  await expect(engine).toHaveCount(0);
  await expect(page.locator('html')).toHaveAttribute('data-audit-pop-events', '1');
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  await engine.selectOption('cummins');
  await page.evaluate(() => window.history.back());
  await expect(guard).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('Flota returns safely to an untracked browser entry while a technical draft is open', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto('/app/flota/vehiculos/QA-1?vehicleSection=technical');
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  const engine = page.getByRole('combobox', { name: 'Valor de Motor', exact: true });
  await engine.selectOption('cummins');

  await page.evaluate(() => {
    const destination = new URL(window.location.href);
    destination.searchParams.delete('vehicleSection');
    window.history.replaceState(null, '', destination);
    window.dispatchEvent(new PopStateEvent('popstate', { state: null }));
  });
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true });
  await expect(guard).toBeVisible();
  await expect(page).toHaveURL(/vehicleSection=technical/);
  const entries = await page.evaluate(() => window.history.length);
  await guard.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  await expect(page.getByRole('tab', { name: 'Resumen', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await expect(page).not.toHaveURL(/vehicleSection=/);
  expect(await page.evaluate(() => window.history.length)).toBe(entries);
  expect(writes).toHaveLength(0);
});

test('Flota keeps the zero history position and accepts untracked navigation without a draft', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/app/flota/vehiculos/QA-1');
  const summary = page.getByRole('tab', { name: 'Resumen', exact: true });
  const technical = page.getByRole('tab', { name: 'Datos técnicos', exact: true });
  await technical.click();
  await expect(technical).toHaveAttribute('aria-selected', 'true');
  await page.goBack();
  await expect(summary).toHaveAttribute('aria-selected', 'true');
  await technical.click();
  await expect(technical).toHaveAttribute('aria-selected', 'true');
  expect(await page.evaluate(() => window.history.state.allinPosition)).toBe(1);

  await page.evaluate(() => {
    const destination = new URL(window.location.href);
    destination.searchParams.delete('vehicleSection');
    window.history.replaceState(null, '', destination);
    window.dispatchEvent(new PopStateEvent('popstate', { state: null }));
  });
  await expect(summary).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('dialog', { name: 'Cambios sin guardar' })).toHaveCount(0);
});

test('Flota completes an approved browser return while a discarded draft finishes cleanup', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/app/flota/vehiculos/QA-1');
  const technical = page.getByRole('tab', { name: 'Datos técnicos', exact: true });
  await technical.click();
  await expect(technical).toHaveAttribute('aria-selected', 'true');
  const cleanup = await page.evaluateHandle(async () => {
    const blockers = '/src/navigationBlocker.ts';
    const { registerDraft } = await import(blockers);
    return registerDraft(() => true);
  });
  try {
    await page.goBack();
    const dialog = page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true });
    await dialog.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
    await expect(page.getByRole('tab', { name: 'Resumen', exact: true })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    await expect(dialog).toHaveCount(0);
  } finally {
    await cleanup.evaluate((release) => release());
    await cleanup.dispose();
  }
});

test('searching published bus outputs keeps a technical draft and protects actual departures', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.route('**/ficha/padrones/QA-1/salidas?**', (route) =>
    route.fulfill({ json: { calculation_id: 'run-qa', items: [], total: 0 } }),
  );
  await page.goto('/app/flota/vehiculos/QA-1?vehicleSection=technical&vehicleCalculation=run-qa');
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  const motor = page.getByRole('combobox', { name: 'Valor de Motor', exact: true });
  await motor.selectOption('cummins');
  await page.getByRole('tab', { name: 'Historial', exact: true }).click();
  const outputRead = page.waitForRequest((request) => {
    const url = new URL(request.url());
    return (
      url.pathname === '/ficha/padrones/QA-1/salidas' && url.searchParams.get('query') === 'aceite'
    );
  });
  await page.getByRole('textbox', { name: 'Buscar en las salidas del bus' }).fill('aceite');
  await expect(page).toHaveURL(/[?&]busHistoryQuery=aceite(?:&|$)/);
  await outputRead;
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true });
  await expect(guard).toHaveCount(0);
  await page.getByRole('button', { name: 'Vehículos', exact: true }).click();
  await expect(guard).toBeVisible();
  await guard.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(page).toHaveURL(/[?&]busHistoryQuery=aceite(?:&|$)/);
  await page.getByRole('tab', { name: 'Datos técnicos', exact: true }).click();
  await expect(motor).toHaveValue('cummins');
  expect(writes).toEqual([]);
});

test('a missing technical value can be created in context before saving the vehicle', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto('/app/ficha/vehiculos/QA-1?vehicleSection=technical');
  await page.getByRole('button', { name: 'Editar Motor', exact: true }).click();
  await page.getByRole('button', { name: '¿Falta un valor? Agregar', exact: true }).click();
  await page.getByRole('textbox', { name: 'Nuevo valor de Motor', exact: true }).fill('OTRA MARCA');
  await page.getByRole('button', { name: 'Crear y seleccionar', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Valor de Motor', exact: true })).toHaveValue(
    'new-engine',
  );
  expect(writes).toEqual([
    { path: '/ficha/catalogo-tecnico', body: { attribute: 'engine_make', label: 'OTRA MARCA' } },
  ]);
  await page.getByRole('button', { name: 'Guardar dato', exact: true }).click();
  await expect.poll(() => writes.length).toBe(2);
  expect(writes[1].body).toMatchObject({
    changes: [
      {
        attribute: 'engine_make',
        value_id: 'new-engine',
        state: 'known',
        expected_version: null,
        reason: '',
      },
    ],
  });
});

test('vehicle component offers only a shortcut to manage compatibility in Components', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  const compatibilityRequests: string[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.startsWith('/preventivos/componentes/compatibilidades'))
      compatibilityRequests.push(request.url());
  });
  await page.goto('/app/ficha/vehiculos/QA-1');
  await expect(page.getByRole('tab', { name: 'Compatibilidad', exact: true })).toHaveCount(0);
  await openVehicleComponent(page);
  await expect(
    page.getByText('Este registro procede de una salida ERP.', { exact: false }),
  ).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Compatibilidad con este vehículo' })).toHaveCount(
    0,
  );
  await expect(page.getByLabel('Filtrar código ERP')).toHaveCount(0);
  expect(compatibilityRequests).toHaveLength(0);
  const shortcut = page.getByRole('link', { name: 'Configurar componente', exact: false });
  const target = new URL((await shortcut.getAttribute('href'))!, 'http://localhost');
  expect(target.pathname).toBe('/app/catalogo/componentes/detalle');
  expect(target.searchParams.get('entity_component')).toBe('ACEITE MOTOR');
  await shortcut.click();
  await expect(page).toHaveURL(/\/app\/catalogo\/componentes\/detalle/);
  await expect(page.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await expect(
    page.getByRole('dialog', { name: 'Compatibilidad del código', exact: true }),
  ).toHaveCount(0);
  expect(writes).toHaveLength(0);
});
