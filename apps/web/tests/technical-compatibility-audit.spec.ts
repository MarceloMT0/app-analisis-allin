import { expect, test, type Page } from './officeFixture';
import { workspaceFixture } from './workspaceFixture';

test('catalog writes keep the difference between a new value and a versioned alias', async ({
  page,
}) => {
  const catalog = {
    attributes: [
      { key: 'engine_make', label: 'Motor' },
      { key: 'gearbox_make', label: 'Caja' },
    ],
    values: [
      { id: 'known-engine', attribute: 'engine_make', label: 'FPT' },
      { id: 'known-gearbox', attribute: 'gearbox_make', label: 'ZF' },
    ],
    aliases: [
      {
        id: 'alias-qa',
        attribute: 'engine_make',
        label: 'ALIAS EXISTENTE',
        version: 3,
        value_id: 'known-engine',
      },
    ],
  };
  const writes: { path: string; body: unknown }[] = [];
  await page.route('**/ficha/catalogo-tecnico**', (route) => {
    const request = route.request();
    if (request.method() === 'GET') return route.fulfill({ json: catalog });
    const path = new URL(request.url()).pathname;
    const body = request.postDataJSON();
    writes.push({ path, body });
    if (path.endsWith('/alias') && body.expected_version !== catalog.aliases[0].version) {
      return route.fulfill({ status: 409, json: { detail: 'La versión cambió.' } });
    }
    return route.fulfill({ json: { id: 'recorded' } });
  });
  await page.goto('/app/catalogo/tecnicos');
  await page.getByText('Añadir valor o equivalencia', { exact: true }).click();
  const label = page.getByRole('textbox', { name: 'Nuevo valor o alias' });
  const target = page.getByRole('combobox', { name: 'Equivalente a' });
  const attribute = page.getByRole('combobox', { name: 'Atributo del catálogo' });
  const save = page.getByRole('button', { name: 'Guardar en catálogo' });

  await label.fill('Motor de prueba');
  await save.click();
  await expect(label).toHaveValue('');
  expect(writes[0]).toEqual({
    path: '/ficha/catalogo-tecnico',
    body: { attribute: 'engine_make', label: 'Motor de prueba' },
  });
  await target.selectOption('known-engine');
  await attribute.selectOption('gearbox_make');
  await expect(target).toHaveValue('');
  await expect(target.getByRole('option', { name: 'FPT' })).toHaveCount(0);
  await attribute.selectOption('engine_make');
  await target.selectOption('known-engine');
  await label.fill('alias    existente');
  await save.click();
  await expect
    .poll(() => writes[1])
    .toEqual({
      path: '/ficha/catalogo-tecnico/alias',
      body: {
        attribute: 'engine_make',
        label: 'alias    existente',
        value_id: 'known-engine',
        expected_version: 3,
      },
    });
  await expect(label).toHaveValue('');
});

const component = 'ACEITE MOTOR';
const code = 'OIL15';
const componentPage = '/app/componentes/controlados?edit_component=ACEITE%20MOTOR';
const item = {
  code,
  erp_name: 'ACEITE 15W40',
  effective_component: component,
  effective_system: 'MOTOR',
  imported_component: component,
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
const detail = {
  group: {
    component,
    system: 'MOTOR',
    systems: ['MOTOR'],
    codes: [code],
    families: [],
    issues: [],
    affected_vehicle_count: 1,
  },
  codes: [{ item, erp_descriptions: [] }],
  frequencies: [],
  classification_versions: { [code]: null },
  is_in_plan: true,
  available_families: [],
  independent_policy: null,
  output_quota_policies: [],
};
const compatible = {
  padron: 'QA-1',
  code,
  component,
  state: 'compatible',
  label: 'Compatible',
  reason: 'Cumple una alternativa declarada.',
  attributes: {},
  alternatives: [
    {
      result: 'true',
      conditions: [{ attribute: 'engine_make', values: ['fpt'], actual: 'FPT', result: 'true' }],
    },
  ],
  exclusions: [],
  policy_version: 1,
};
const panel = {
  publication: {
    status: 'updated',
    calculation_id: 'run-test',
    calculated_at: null,
    batch_key: 'QA',
  },
  policies: [],
  variants: [],
  candidates: [{ code, description: item.erp_name }],
  proposals: [],
  items: [compatible],
  counts: { compatible: 1, incompatible: 0 },
  states: { compatible: 'Compatible', incompatible: 'Incompatible' },
  total: 1,
};

async function compatibilityWorkspace(
  page: Page,
  onWrite?: (value: Record<string, unknown>) => void,
) {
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
  await workspaceFixture(page, { getDetail: () => detail, compatibility: true, onWrite });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({ json: detail }),
  );
  await page.route('**/ficha/catalogo-tecnico', (route) =>
    route.fulfill({
      json: {
        attributes: [{ key: 'engine_make', label: 'Motor' }],
        values: [{ id: 'fpt', attribute: 'engine_make', label: 'FPT' }],
        aliases: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/compatibilidades**', (route) =>
    route.fulfill({ json: panel }),
  );
}

test('the component rule waits for the latest preview before saving', async ({ page }) => {
  const writes: Record<string, unknown>[] = [];
  await compatibilityWorkspace(page, (value) => writes.push(value));
  let release = () => {};
  const blocked = new Promise<void>((resolve) => {
    release = resolve;
  });
  const changedBodies: unknown[] = [];
  await page.route('**/preventivos/componentes/compatibilidades/simular*', async (route) => {
    const body = route.request().postDataJSON();
    if (body.alternatives.length) {
      changedBodies.push(body.alternatives);
      await blocked;
    }
    return route.fulfill({ json: { ...panel, preview: true } });
  });
  await page.goto(componentPage);
  await page.getByLabel('Opciones de ACEITE MOTOR', { exact: true }).click();
  await page.getByRole('button', { name: 'Editar compatibilidad', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Compatibilidad del componente' });
  const save = dialog.getByRole('button', { name: 'Guardar compatibilidad', exact: true });
  await expect(save).toBeEnabled();
  try {
    await dialog.getByRole('checkbox', { name: 'FPT' }).check();
    await expect(save).toBeDisabled();
    await expect.poll(() => changedBodies.length).toBe(1);
    expect(changedBodies[0]).toEqual([[{ attribute: 'engine_make', values: ['fpt'] }]]);
    expect(writes).toEqual([]);
  } finally {
    release();
  }
  await expect(save).toBeEnabled();
  await dialog.getByRole('button', { name: 'Otras características' }).click();
  await page.clock.install();
  await dialog
    .getByRole('combobox', { name: 'Característica', exact: true })
    .selectOption('padron');
  await page.clock.runFor(350);
  await expect(save).toBeDisabled();
  await dialog.getByRole('textbox', { name: 'Padrones' }).fill('QA-1, QA-2');
  await expect(save).toBeEnabled();
  await dialog.getByText('Ver 1 vehículos', { exact: true }).click();
  await expect(dialog.getByRole('table')).toContainText(code);
  await save.click();
  await expect(dialog).toHaveCount(0);
  expect(changedBodies).toEqual([
    [[{ attribute: 'engine_make', values: ['fpt'] }]],
    [[{ attribute: 'padron', values: ['QA-1', 'QA-2'] }]],
  ]);
  expect(writes).toEqual([
    expect.objectContaining({
      action: 'compatibility',
      alternatives: [[{ attribute: 'padron', values: ['QA-1', 'QA-2'] }]],
    }),
  ]);
});

test('filtering vehicles for a fixed code resets the result page and keeps its evidence', async ({
  page,
}) => {
  await compatibilityWorkspace(page);
  const requests: URLSearchParams[] = [];
  await page.route('**/preventivos/componentes/compatibilidades/resultados?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    requests.push(params);
    const padron = params.get('offset') === '25' ? 'QA-26' : 'QA-1';
    return route.fulfill({ json: { ...panel, items: [{ ...compatible, padron }], total: 26 } });
  });
  await page.goto(componentPage);
  await page.getByLabel('Opciones de OIL15', { exact: true }).click();
  await page
    .locator('[data-code="OIL15"]')
    .getByRole('button', { name: 'Compatibilidad…', exact: true })
    .click();
  const dialog = page.getByRole('dialog', { name: 'Compatibilidad del código' });
  await dialog.getByRole('tab', { name: 'Ver vehículos', exact: true }).click();
  const table = dialog.getByRole('table', { name: 'Compatibilidad por padrón y código' });
  await expect(table).toContainText('QA-1');
  await dialog.getByRole('button', { name: 'Siguiente' }).click();
  await expect(table).toContainText('QA-26');
  await dialog
    .getByRole('combobox', { name: 'Estado de compatibilidad' })
    .selectOption('compatible');
  await expect(table).toContainText('QA-1');
  const last = requests.at(-1);
  expect(last?.get('offset')).toBe('0');
  expect(last?.get('code')).toBe(code);
  expect(last?.get('state')).toBe('compatible');
  await table.getByText('Ver condiciones', { exact: true }).click();
  await expect(table).toContainText('Motor = FPT; observado: FPT');
  await expect(table.getByRole('link', { name: 'Gestionar regla' })).toHaveAttribute(
    'href',
    '/app/componentes/controlados?edit_component=ACEITE%20MOTOR&compatibilityCode=OIL15',
  );
});

test('a code can switch from its component rule to a saved specific rule', async ({ page }) => {
  await compatibilityWorkspace(page);
  const inherited = [[{ attribute: 'engine_make', values: ['fpt'] }]];
  const specific = [[{ attribute: 'padron', values: ['QA-1'] }]];
  const exclusions = [[{ attribute: 'padron', values: ['QA-2'] }]];
  const policy = {
    id: 'code-rule',
    subject_id: 'component-rule',
    code,
    component,
    system: 'MOTOR',
    active: true,
    version: 4,
    subject_version: 7,
    alternatives: inherited,
    component_alternatives: inherited,
    inherited_component: true,
    own_alternatives: specific,
    exclusions,
    reason: '',
  };
  const previews: Record<string, unknown>[] = [];
  const writes: Record<string, unknown>[] = [];
  await page.route('**/preventivos/componentes/compatibilidades**', (route) =>
    route.fulfill({ json: { ...panel, policies: [policy] } }),
  );
  await page.route('**/preventivos/componentes/compatibilidades/simular?*', (route) => {
    previews.push(route.request().postDataJSON());
    return route.fulfill({ json: panel });
  });
  await page.route('**/preventivos/componentes/compatibilidades/lote', (route) => {
    writes.push(route.request().postDataJSON());
    return route.fulfill({ json: { policies: [policy] } });
  });

  await page.goto(componentPage);
  await page.getByLabel('Opciones de OIL15', { exact: true }).click();
  await page
    .locator('[data-code="OIL15"]')
    .getByRole('button', { name: 'Compatibilidad…', exact: true })
    .click();
  const dialog = page.getByRole('dialog', { name: 'Compatibilidad del código' });
  const usage = dialog.getByRole('combobox', { name: 'Compatibilidad', exact: true });
  await expect(usage).toHaveValue('shared');
  const save = dialog.getByRole('button', { name: 'Guardar uso', exact: true });
  await expect(save).toBeEnabled();
  expect(previews.at(-1)).toMatchObject({ inherit_component: true, alternatives: [] });
  await usage.selectOption('own');
  await expect(dialog.getByRole('textbox', { name: 'Padrones' })).toHaveValue('QA-1');
  await expect(save).toBeEnabled();
  expect(previews.at(-1)).toMatchObject({
    inherit_component: false,
    alternatives: specific,
    exclusions,
  });
  await save.click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0]).toMatchObject({
    declarations: [
      {
        code,
        inherit_component: false,
        alternatives: specific,
        exclusions,
        expected_version: 4,
        subject_expected_version: 7,
      },
    ],
  });
});
