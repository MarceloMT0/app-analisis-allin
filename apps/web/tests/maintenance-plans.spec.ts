import { test, expect, type Page } from './officeFixture';

const root = '/app/mantenimiento/planes';
const activity = {
  family: 'FAMILIA A',
  activity: 'CAMBIAR ACEITE Y FILTROS',
  component: 'ACEITE MOTOR',
  system: 'MOTOR',
  activity_role: 'change',
  activity_types: ['CAMBIO'],
  maintenance_types: ['MP1', 'MP2', 'MP5'],
  codes: ['OIL.N'],
  frequency_km: 15000,
  frequency_role: 'sequence_interval',
  conflicting: false,
  source_rows: [1],
  parts: [
    {
      code: 'OIL.N',
      description: 'ACEITE TOTAL 10W40',
      component: 'ACEITE MOTOR',
      associated_codes: ['OLD.N'],
      inactive_associated_codes: ['OLD.N'],
      substitution_version: 1,
      source_row: 1,
      is_active: true,
      quantity_by_mp: { MP1: 0, MP2: 4.5, MP5: 9 },
      unit: 'GL',
    },
  ],
};
const sequence = ['MP1', 'MP2', 'MP3', 'MP4'].map((current, i, all) => ({
  current_maintenance: current,
  next_maintenance: all[(i + 1) % all.length],
  interval_km: 15000,
  imported_interval_km: 15000,
  override_version: null as number | null,
}));

async function fixture(page: Page, many = false, initialSubstitutes = ['OLD.N']) {
  const writes: { path: string; body: Record<string, unknown> }[] = [];
  const reads: string[] = [];
  let override = false,
    substitutes = initialSubstitutes,
    substituteVersion = 1;
  const tasks = Array.from({ length: many ? 27 : 1 }, (_, index) => ({
    ...activity,
    activity: 'INSPECCIONAR FRENOS ' + index,
    component: 'FRENO ' + index,
    activity_role: 'review',
    activity_types: ['INSPECCION'],
    parts: [],
    codes: [],
    frequency_km: null,
    source_rows: [200 + index],
  }));
  const parts = [
    activity,
    ...Array.from({ length: many ? 27 : 0 }, (_, index) => ({
      ...activity,
      component: 'FILTRO ' + index,
      activity: 'CAMBIAR FILTRO ' + index,
      codes: ['FILTER' + index + '.N'],
      source_rows: [index + 2],
      parts: [
        {
          ...activity.parts[0],
          source_row: index + 2,
          code: 'FILTER' + index + '.N',
          component: 'FILTRO ' + index,
          description: 'PRODUCTO ' + index,
          unit: 'UND',
          quantity_by_mp: { MP1: 1, MP2: 1, MP5: 2 },
        },
      ],
    })),
  ];
  await page.route('**/preventivos/publicaciones/estado', (r) =>
    r.fulfill({ json: { active: false, revisions: {}, publications: {} } }),
  );
  await page.route('**/preventivos/componentes/planes**', (route) => {
    const url = new URL(route.request().url());
    if (route.request().method() !== 'GET') {
      const body = route.request().postDataJSON();
      writes.push({ path: url.pathname, body });
      if (url.pathname.endsWith('/sustitutos')) {
        substitutes = body.substitute_codes;
        substituteVersion += 1;
        return route.fulfill({
          json: { primary_code: 'OIL.N', substitute_codes: substitutes, version: 2 },
        });
      }
      override = !url.pathname.endsWith('/restaurar');
      return route.fulfill({
        json: {
          ...sequence[0],
          interval_km: override ? 18000 : 15000,
          override_version: override ? 1 : null,
        },
      });
    }
    reads.push(url.search);
    const family = url.searchParams.get('family') || 'FAMILIA A';
    return route.fulfill({
      json: {
        family,
        families: ['FAMILIA A', 'FAMILIA B'],
        vehicle_count: 7,
        maintenance_types: ['MP0', 'MP1', 'MP2', 'MP3', 'MP4', 'MP5'],
        batch_key: 'QA',
        sequence_steps:
          family === 'FAMILIA B'
            ? []
            : sequence.map((s, i) =>
                i === 0 && override ? { ...s, interval_km: 18000, override_version: 1 } : s,
              ),
        special_maintenances: [
          {
            base_maintenance: 'MP4',
            special_maintenance: 'MP5',
            milestone_km: 120000,
            repetition_km: 240000,
            tolerance_km: 7500,
          },
        ],
        activities: [
          ...parts.map((p, i) =>
            i
              ? p
              : {
                  ...p,
                  parts: [
                    {
                      ...p.parts[0],
                      associated_codes: substitutes,
                      substitution_version: substituteVersion,
                    },
                  ],
                },
          ),
          ...tasks,
        ],
      },
    });
  });
  return { writes, reads };
}

test('keeps the MP cycle and separates readable components from tasks, references and special rules', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto(root);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Planes preventivos');
  await expect(page.locator('.family-plan-node.selected')).toHaveText('MP1');
  await expect(page.locator('.family-plan-cycle-return')).toHaveAttribute(
    'aria-label',
    'El ciclo vuelve a MP1',
  );
  const parts = page.getByRole('region', { name: 'Repuestos del plan', exact: true });
  await expect(parts.getByRole('row', { name: /ACEITE MOTOR/ })).toContainText('0 GL');
  await expect(parts.getByText('ACEITE TOTAL 10W40')).toHaveCount(0);
  await page.getByLabel('Mostrar MP', { exact: true }).selectOption('MP2');
  await expect(parts.getByRole('row', { name: /ACEITE MOTOR/ })).toContainText('4.5 GL');
  await parts.getByRole('cell', { name: '4.5 GL', exact: true }).click();
  await expect(page.locator('.plan-expanded-row')).toContainText('ACEITE TOTAL 10W40');
  await expect(page.locator('.plan-expanded-row')).toContainText('OIL.N');
  await expect(page.locator('.plan-expanded-row')).toContainText('CAMBIAR ACEITE Y FILTROS');
  const before = page.url();
  await page.reload();
  await expect(page.locator('.plan-expanded-row')).toBeVisible();
  await expect(page.locator('.plan-catalog-link')).toHaveAttribute('href', /planReturn=/);
  await expect(page).toHaveURL(before);
  await page.getByText('Detalles de MP5', { exact: true }).click();
  await expect(page.getByText('240,000 km', { exact: true })).toBeVisible();
  await page.locator('.plan-special-button').click();
  await expect(page.getByLabel('Mostrar MP', { exact: true })).toHaveValue('MP5');
  await page.getByLabel('Mostrar MP', { exact: true }).selectOption('MP0');
  await expect(page.getByText('Sin repuestos para esta consulta')).toBeVisible();
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByLabel('Mostrar MP', { exact: true })).toHaveValue('all');
  await page
    .getByRole('region', { name: 'Inspecciones y otros trabajos', exact: true })
    .getByRole('button', { name: 'Abrir INSPECCIONAR FRENOS 0', exact: true })
    .click();
  await expect(page.locator('.plan-expanded-row')).toContainText('Sin frecuencia definida');
  expect(writes).toHaveLength(0);
});

test('complete-plan searches and independent pages persist without truncating loaded results', async ({
  page,
}) => {
  await fixture(page, true);
  await page.goto(root + '?planMp=MP2');
  const parts = page.getByRole('region', { name: 'Repuestos del plan', exact: true });
  const tasks = page.getByRole('region', { name: 'Inspecciones y otros trabajos', exact: true });
  await expect(parts.locator('.plan-row-trigger')).toHaveCount(25);
  await parts.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(parts.locator('.plan-row-trigger')).toHaveCount(3);
  await tasks.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(tasks.locator('.plan-row-trigger')).toHaveCount(2);
  await parts.getByRole('button', { name: 'Abrir FILTRO 24', exact: true }).click();
  await expect(page).toHaveURL(/planPartsOffset=25/);
  await expect(page).toHaveURL(/planTasksOffset=25/);
  await page.reload();
  await expect(page.locator('.plan-expanded-row')).toContainText('PRODUCTO 24');
  await page
    .getByRole('textbox', { name: 'Buscar actividad o componente', exact: true })
    .fill('*filtro*26');
  await expect(parts.locator('.plan-row-trigger')).toHaveCount(1);
  await expect(page).not.toHaveURL(/Offset/);
  await expect(parts).toContainText('FILTRO 26');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await page.getByRole('button', { name: 'Tipo de trabajo', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Inspección', exact: true }).check();
  await page.keyboard.press('Escape');
  await expect(parts.getByText('Sin repuestos para esta consulta')).toBeVisible();
  await page.getByRole('combobox', { name: 'Familia', exact: true }).click();
  const search = page.getByRole('combobox', { name: 'Buscar familia', exact: true });
  await search.fill('*familia*b');
  await search.press('Enter');
  await expect(
    page.getByText('Esta familia no tiene una secuencia ordinaria válida.'),
  ).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Familia', exact: true })).toContainText(
    'FAMILIA B',
  );
});

test('shared interval editor saves, restores, keeps conflict and uncertain responses from resending', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Editar recorrido de MP1 a MP2' }).click();
  let dialog = page.getByRole('dialog', { name: 'Recorrido MP1 → MP2', exact: true });
  await dialog.getByLabel('Nuevo recorrido en km').fill('18000');
  await dialog.getByLabel('Motivo del cambio').fill('Ajuste autorizado QA');
  await dialog.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await expect(
    page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await dialog.getByRole('button', { name: 'Guardar y recalcular', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes[0].body).toMatchObject({
    family: 'FAMILIA A',
    current_maintenance: 'MP1',
    next_maintenance: 'MP2',
    interval_km: 18000,
    expected_version: null,
    recalculate: true,
  });
  await expect(page.locator('.family-plan-interval-button.overridden')).toContainText('18,000 km');
  await page.getByRole('button', { name: 'Editar recorrido de MP1 a MP2' }).click();
  dialog = page.getByRole('dialog', { name: 'Recorrido MP1 → MP2', exact: true });
  await dialog.getByLabel('Motivo del cambio').fill('Restaurar prueba QA');
  await dialog.getByRole('button', { name: 'Restaurar valor original', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes[1].path).toMatch(/restaurar$/);
  expect(writes[1].body).toMatchObject({ expected_version: 1 });
  await page.route('**/planes/secuencia/intervalo', (r) =>
    r.request().method() === 'POST'
      ? r.fulfill({ status: 409, json: { detail: 'El intervalo cambió. Actualiza la vista.' } })
      : r.fallback(),
  );
  await page.getByRole('button', { name: 'Editar recorrido de MP1 a MP2' }).click();
  await dialog.getByLabel('Nuevo recorrido en km').fill('19000');
  await dialog.getByLabel('Motivo del cambio').fill('No perder motivo');
  await dialog.getByRole('button', { name: 'Guardar y recalcular', exact: true }).click();
  await expect(dialog.getByRole('alert')).toContainText('El intervalo cambió');
  await expect(dialog.getByLabel('Nuevo recorrido en km')).toHaveValue('19000');
  await page.route('**/planes/secuencia/intervalo', (r) =>
    r.fulfill({ status: 503, json: { detail: 'Resultado incierto' } }),
  );
  await dialog.getByRole('button', { name: 'Guardar y recalcular', exact: true }).click();
  await expect(
    dialog.getByRole('button', { name: 'Guardar y recalcular', exact: true }),
  ).toBeDisabled();
  await dialog.getByLabel('Nuevo recorrido en km').fill('20000');
  await expect(
    dialog.getByRole('button', { name: 'Guardar y recalcular', exact: true }),
  ).toBeDisabled();
});

test('substitute draft is protected, references remain independent, and pages fit narrow screens', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto(root + '?planMp=MP2');
  await page.getByRole('button', { name: 'Abrir ACEITE MOTOR', exact: true }).click();
  const detail = page.locator('.plan-entry-detail');
  await detail.locator('.plan-substitutes > summary').click();
  await detail.getByRole('button', { name: 'Quitar sustituto OLD.N', exact: true }).click();
  await detail.getByLabel('Código ERP sustituto de OIL.N').fill('NEW.N');
  await detail.getByRole('button', { name: 'Agregar', exact: true }).click();
  await page.getByLabel('Mostrar MP', { exact: true }).selectOption('MP1');
  await expect(
    page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(detail.getByText('NEW.N', { exact: true })).toBeVisible();
  await detail.getByRole('button', { name: 'Guardar sustitutos', exact: true }).click();
  await expect(detail.getByRole('button', { name: 'Guardar sustitutos', exact: true })).toHaveCount(
    0,
  );
  await expect(detail.getByText('NEW.N', { exact: true })).toBeVisible();
  expect(writes[0].body).toMatchObject({
    primary_code: 'OIL.N',
    substitute_codes: ['NEW.N'],
    expected_version: 1,
  });
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await expect(page.locator('.family-plan-sequence')).toBeVisible();
  }
});

test('a substitute code containing a separator can be replaced with two distinct codes', async ({
  page,
}) => {
  const { writes } = await fixture(page, false, ['A|B']);
  await page.goto(root);
  await page.getByRole('button', { name: 'Abrir ACEITE MOTOR', exact: true }).click();
  const detail = page.locator('.plan-entry-detail');
  await detail.locator('.plan-substitutes > summary').click();
  await detail.getByRole('button', { name: 'Quitar sustituto A|B', exact: true }).click();
  const input = detail.getByLabel('Código ERP sustituto de OIL.N');
  for (const code of ['A', 'B']) {
    await input.fill(code);
    await detail.getByRole('button', { name: 'Agregar', exact: true }).click();
  }
  await expect(
    detail.getByRole('button', { name: 'Quitar sustituto A', exact: true }),
  ).toBeVisible();
  await expect(
    detail.getByRole('button', { name: 'Quitar sustituto B', exact: true }),
  ).toBeVisible();
  const save = detail.getByRole('button', { name: 'Guardar sustitutos', exact: true });
  await expect(save).toBeEnabled();
  await save.click();
  await expect(save).toHaveCount(0);
  expect(writes).toEqual([
    {
      path: '/preventivos/componentes/planes/sustitutos',
      body: {
        primary_code: 'OIL.N',
        substitute_codes: ['A', 'B'],
        expected_version: 1,
      },
    },
  ]);
});

test('errors and invalid MP are recoverable, return links reject external routes', async ({
  page,
}) => {
  await fixture(page);
  let failed = true;
  await page.route('**/preventivos/componentes/planes?**', (route) =>
    failed
      ? route.fulfill({ status: 503, json: { detail: 'Plan temporalmente no disponible' } })
      : route.fallback(),
  );
  await page.goto(root);
  await expect(page.getByRole('alert')).toContainText('Plan temporalmente no disponible');
  failed = false;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.locator('.family-plan-sequence')).toBeVisible();
  await page.goto(root + '?planMp=OTHER');
  await expect(page.getByRole('alert')).toContainText('Este MP no pertenece al plan');
  await page.getByLabel('Mostrar MP', { exact: true }).selectOption('MP2');
  await expect(page.getByRole('alert')).toHaveCount(0);
  await page.goto('/app/mantenimiento/trabajos?planReturn=https%3A%2F%2Foutside.test');
  await expect(
    page.getByRole('link', { name: 'Volver al plan preventivo', exact: true }),
  ).toHaveCount(0);
});
