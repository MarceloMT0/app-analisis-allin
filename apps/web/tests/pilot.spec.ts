import { test, expect, type Page } from './officeFixture';

// Every API request is intercepted. No test writes to the real PostgreSQL database.
async function fixture(page: Page, failSave = false, emptyPackage = false) {
  const vehicle = {
    padron: 'QA-001',
    plate: 'TEST-001',
    family: 'FAMILIA QA',
    operational_status: 'OPERATIVO',
    preventive_state: 'Proximo MP2',
    next_maintenance_type: 'MP2',
    remaining_km: 1200,
  };
  const history: Record<string, unknown>[] = [
    {
      id: 'excel:1',
      source: 'excel',
      performed_on: '2026-08-01',
      maintenance_type: 'MP1',
      work_order: 'OT-EXCEL',
      odometer_km: null,
      status: 'confirmed',
      notes: null,
      version: null,
      allowed_statuses: [],
    },
  ];
  const alert = {
    id: 'alert-qa',
    padron: 'QA-001',
    title: 'MP próximo',
    alert_code: 'MP_PROXIMO',
    detail: 'El MP2 está próximo.',
    severity: 'low',
    current_status: 'pending',
    last_action_at: null as string | null,
  };
  const panel = {
    items: [vehicle],
    total: 1,
    fleet_total: 1,
    alert_total: 1,
    families: ['FAMILIA QA'],
    states: ['Proximo MP2'],
    offset: 0,
    limit: 25,
    batch_key: 'QA-20260903',
    calculated_at: '2026-09-03T15:00:00Z',
    calculation_id: 'qa-run',
    pending_jobs: 0,
    running_jobs: 0,
    latest_job_status: null as string | null,
  };
  const writes: { url: string; body: Record<string, unknown> }[] = [];
  await page.route('**/preventivos/**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    const path = url.pathname;
    const method = route.request().method();
    if (method !== 'GET') {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      writes.push({ url: path, body });
      if (failSave)
        return route.fulfill({
          status: 422,
          json: { detail: 'No se pudo validar el MP de prueba.' },
        });
      if (path === '/preventivos/mantenimientos') {
        const selections = body.execution_items as {
          source_row: number;
          completed: boolean;
          observation: string | null;
        }[];
        history.unshift({
          ...body,
          execution_items: selections.map((selection, index) => ({
            id: `execution-${index}`,
            plan_source_row: selection.source_row,
            item_kind: index === 0 ? 'change' : 'task',
            code: index === 0 ? 'QA-FILTRO.N' : '',
            description: index === 0 ? 'Filtro de prueba' : 'Inspección de prueba',
            component: index === 0 ? 'Filtro' : '',
            system: index === 0 ? 'Motor' : '',
            activity: index === 0 ? 'Cambiar filtro' : 'Inspeccionar conexiones',
            activity_types: [index === 0 ? 'CAMBIO' : 'INSPECCION'],
            quantity: index === 0 ? 2.5 : null,
            unit: index === 0 ? 'UN' : '',
            completed: selection.completed,
            observation: selection.observation,
          })),
          id: 'mp-qa',
          source: 'app',
          version: 1,
          allowed_statuses: body.status === 'draft' ? ['confirmed', 'voided'] : ['voided'],
        });
        if (body.status === 'confirmed') {
          panel.pending_jobs = 1;
          panel.latest_job_status = 'pending';
        }
        return route.fulfill({ status: 201, json: history[0] });
      }
      if (path.includes('/mantenimientos/')) {
        const record = history.find((item) => item.id === 'mp-qa')!;
        Object.assign(record, {
          status: body.status,
          version: 2,
          allowed_statuses: body.status === 'confirmed' ? ['voided'] : [],
        });
        panel.pending_jobs = 1;
        return route.fulfill({ json: record });
      }
      if (path.includes('/acciones')) {
        alert.current_status = String(body.status);
        alert.last_action_at = '2026-09-03T17:00:00Z';
        return route.fulfill({ json: alert });
      }
      return route.fulfill({ status: 404, json: { detail: 'Endpoint no cubierto por fixture' } });
    }
    if (path === '/preventivos/panel') {
      const query = url.searchParams.get('query') || '';
      const matches = !query || vehicle.padron.includes(query) || vehicle.plate.includes(query);
      return route.fulfill({
        json: { ...panel, items: matches ? [vehicle] : [], total: matches ? 1 : 0 },
      });
    }
    if (path.endsWith('/alertas')) return route.fulfill({ json: [alert] });
    if (path === '/preventivos/importaciones')
      return route.fulfill({
        json: [
          {
            id: 'qa',
            batch_key: panel.batch_key,
            status: 'published',
            row_count: 12,
            source_created_at: panel.calculated_at,
            published_at: panel.calculated_at,
          },
        ],
      });
    if (path.endsWith('/plan-mantenimiento'))
      return route.fulfill({
        json: {
          batch_id: '00000000-0000-0000-0000-000000000001',
          batch_key: panel.batch_key,
          padron: 'QA-001',
          family: 'FAMILIA QA',
          maintenance_type: url.searchParams.get('maintenance_type') || 'MP2',
          available_mps: ['MP1', 'MP2', 'MP3'],
          status: 'ready',
          message: 'Contenido del plan para registrar la ejecución.',
          items: [
            {
              source_row: 12,
              master_source_rows: [20],
              kind: 'change',
              code: 'QA-FILTRO.N',
              description: 'Filtro de prueba',
              component: 'Filtro',
              system: 'Motor',
              activity: 'Cambiar filtro',
              activity_types: ['CAMBIO'],
              quantity: 2.5,
              unit: 'UN',
              warnings: [],
            },
            {
              source_row: 13,
              master_source_rows: [],
              kind: 'task',
              code: '',
              description: 'Inspección de prueba',
              component: '',
              system: '',
              activity: 'Inspeccionar conexiones',
              activity_types: ['INSPECCION'],
              quantity: null,
              unit: '',
              warnings: [],
            },
          ],
          part_groups: [
            {
              activity: 'Cambiar filtro',
              items: [
                {
                  source_row: 12,
                  master_source_rows: [20],
                  kind: 'change',
                  code: 'QA-FILTRO.N',
                  description: 'Filtro de prueba',
                  component: 'Filtro',
                  system: 'Motor',
                  activity: 'Cambiar filtro',
                  activity_types: ['CAMBIO'],
                  quantity: 2.5,
                  unit: 'UN',
                  warnings: [],
                },
              ],
            },
          ],
          independent_tasks: [
            {
              source_row: 13,
              master_source_rows: [],
              kind: 'task',
              code: '',
              description: 'Inspección de prueba',
              component: '',
              system: '',
              activity: 'Inspeccionar conexiones',
              activity_types: ['INSPECCION'],
              quantity: null,
              unit: '',
              warnings: [],
            },
          ],
        },
      });
    if (path.startsWith('/preventivos/padrones/'))
      return route.fulfill({
        json: {
          vehicle,
          current_odometer_km: 13800,
          last_odometer_date: '2026-09-02',
          maintenance_history: history,
          next_maintenance_package: {
            rules_version: 'maintenance-package-v1',
            family: 'FAMILIA QA',
            maintenance_type: 'MP2',
            progress_version: 'component-progress-v1',
            cutoff_date: '2026-09-02',
            last_reading_date: '2026-09-02',
            cutoff_odometer_km: 13800,
            status: emptyPackage ? 'no_package' : 'review',
            message: emptyPackage
              ? 'Este MP no tiene trabajos ni repuestos activos definidos en el plan.'
              : 'Contenido del plan para preparar el proximo MP; no confirma trabajos ejecutados.',
            changes: emptyPackage
              ? []
              : [
                  {
                    source_row: 12,
                    master_source_rows: [20],
                    kind: 'change',
                    code: 'QA-FILTRO.N',
                    description: 'Filtro de prueba',
                    component: 'Filtro',
                    system: 'Motor',
                    activity: 'Cambiar filtro según plan',
                    activity_types: ['CAMBIO'],
                    quantity: 2.5,
                    unit: 'UN',
                    warnings: [],
                    progress: {
                      frequency_km: 10000,
                      distance_km: 12000,
                      percent: 120,
                      bar_percent: 100,
                      remaining_km: -2000,
                      over_plan: true,
                      distance_label: '',
                      reason: '',
                      evidence: {
                        date: '2026-08-01',
                        work_order: 'OT-PIEZA',
                        odometer_km: 1800,
                        quantity: 2.5,
                        unit: 'UN',
                      },
                    },
                  },
                ],
            tasks: emptyPackage
              ? []
              : [
                  {
                    source_row: 13,
                    master_source_rows: [],
                    kind: 'task',
                    code: '',
                    description: 'Inspección de prueba',
                    component: '',
                    system: '',
                    activity: 'Inspeccionar conexiones',
                    activity_types: ['INSPECCION'],
                    quantity: null,
                    unit: '',
                    warnings: [],
                  },
                ],
            pending: emptyPackage
              ? []
              : [
                  {
                    source_row: 14,
                    master_source_rows: [],
                    kind: 'pending',
                    code: 'COTIZAR',
                    description: 'Elemento por definir',
                    component: '',
                    system: '',
                    activity: 'Cambio pendiente de código',
                    activity_types: ['CAMBIO'],
                    quantity: null,
                    unit: '',
                    warnings: ['Codigo de repuesto pendiente en el plan.'],
                  },
                ],
            sources: [
              {
                file_name: 'BD_Plan_Componentes_Familia.xlsx',
                table_name: 'tblDetalleComponentesMP',
                sha256: 'a'.repeat(64),
              },
            ],
            batch_key: 'QA-20260903',
            calculation_id: 'qa-run',
            calculated_at: panel.calculated_at,
          },
          preventive_status: {
            calculated_at: panel.calculated_at,
            rules_version: 'qa',
            current_odometer_km: 13800,
            last_odometer_date: '2026-09-02',
            last_maintenance_type: 'MP1',
            last_maintenance_date: '2026-08-01',
            last_work_order: 'OT-EXCEL',
            last_maintenance_source: 'excel',
            last_maintenance_odometer_km: 0,
            odometer_anchor_date: '2026-08-01',
            odometer_anchor_source: 'Exacta',
            next_maintenance_type: 'MP2',
            interval_km: 15000,
            target_odometer_km: 15000,
            remaining_km: 1200,
            state: 'Proximo MP2',
            crossing_date: null,
            issues: [],
          },
        },
      });
    return route.fulfill({ status: 404, json: { detail: 'Endpoint no cubierto por fixture' } });
  });
  return { writes, panel };
}

async function fillMP(page: Page) {
  await page.getByLabel('Tipo de MP', { exact: true }).selectOption('MP2');
  await page.getByLabel('Fecha del mantenimiento').fill('2026-09-03');
  await page.getByLabel('Orden de trabajo', { exact: true }).fill('OT-QA');
}

test('search, detail, source trace and keyboard close', async ({ page }) => {
  const { writes } = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Vehículos', exact: true, level: 1 }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Ver padrón QA-001' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByText('Excel · solo lectura')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Anular', exact: true })).toHaveCount(0);
  await page.getByText('Origen y cálculo', { exact: true }).click();
  await expect(page.getByText('Importado de Excel', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Ver padrón QA-001' })).toBeFocused();
  await page.getByLabel('Buscar por padrón o placa').fill('INEXISTENTE');
  await expect(page.getByText('No encontramos vehículos')).toBeVisible();
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Ver padrón QA-001' })).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('opens a vehicle by clicking anywhere in its row', async ({ page }) => {
  const { writes } = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await page
    .getByRole('row', { name: /QA-001/ })
    .getByRole('cell', { name: 'FAMILIA QA OPERATIVO' })
    .click();
  await expect(page.getByRole('dialog')).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('next MP shows progress, nested detail and simple inspections without writes', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await page.getByRole('button', { name: 'Ver padrón QA-001' }).click();
  await expect(page.getByRole('heading', { name: 'Detalle del próximo MP' })).toBeVisible();
  await expect(
    page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true }),
  ).toContainText('QA-FILTRO.N');
  await expect(
    page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true }),
  ).toContainText('2.5');
  const section = page.locator('.maintenance-package');
  await expect(section.getByText('120 %', { exact: true })).toBeVisible();
  await expect(section.getByText('Supera el intervalo', { exact: true })).toBeVisible();
  await expect(section.getByText('No calculable', { exact: true })).toBeVisible();
  await expect(section).not.toContainText('Origen del plan');
  await expect(section).not.toContainText('tblDetalleComponentesMP');
  await expect(section).not.toContainText('desgaste físico');
  await page.getByRole('button', { name: 'Filtro de prueba', exact: true }).click();
  const part = page.getByRole('dialog', { name: 'Filtro de prueba', exact: true });
  await expect(part.getByText('OT-PIEZA', { exact: true })).toBeVisible();
  await expect(part).toContainText('2,000 km');
  await expect(part).toContainText('no desgaste físico medido');
  await page.screenshot({ path: 'test-results/part-detail-desktop.png' });
  await page.keyboard.press('Escape');
  await expect(part).toHaveCount(0);
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Filtro de prueba', exact: true })).toBeFocused();
  await page.getByRole('button', { name: 'Elemento por definir', exact: true }).click();
  await expect(page.getByText('Codigo de repuesto pendiente en el plan.')).toBeVisible();
  await page.getByRole('button', { name: 'Volver a repuestos' }).click();
  await page.getByRole('tab', { name: /Inspecciones y otros trabajos/ }).click();
  await page.getByText('Inspeccionar conexiones', { exact: true }).click();
  await expect(page.getByText('Inspección de prueba', { exact: false })).toBeVisible();
  await expect(page.getByRole('tabpanel', { name: /Inspecciones/ })).not.toContainText('Cantidad');
  await page.getByRole('tab', { name: /Inspecciones y otros trabajos/ }).focus();
  await page.keyboard.press('ArrowLeft');
  await expect(page.getByRole('tab', { name: /Repuestos/ })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await page.screenshot({ path: 'test-results/parts-desktop.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole('heading', { name: 'Detalle del próximo MP' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Filtro de prueba', exact: true }).click();
  await expect(part).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/part-detail-mobile.png' });
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(writes).toHaveLength(0);
});

test('missing plan is explained without inventing any items', async ({ page }) => {
  await fixture(page, false, true);
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await page.getByRole('button', { name: 'Ver padrón QA-001' }).click();
  await expect(
    page.getByText('Este MP no tiene trabajos ni repuestos activos definidos en el plan.'),
  ).toBeVisible();
  await expect(
    page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true }),
  ).toHaveCount(0);
});

test('draft, confirm and void use the server version and refresh history', async ({ page }) => {
  const { writes } = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await page.getByRole('button', { name: 'Ver padrón QA-001' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Registrar MP' }).click();
  await expect(page.getByText('Ejecución del MP2')).toBeVisible();
  await page.getByLabel('Tipo de MP', { exact: true }).selectOption('MP1');
  await expect(page.getByText('Ejecución del MP1')).toBeVisible();
  await page.getByLabel('Tipo de MP', { exact: true }).selectOption('MP2');
  await expect(page.getByText('Ejecución del MP2')).toBeVisible();
  const expectedYesterday = await page.evaluate(() => {
    const value = new Date();
    value.setDate(value.getDate() - 1);
    return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;
  });
  await expect(page.getByLabel('Fecha del mantenimiento')).toHaveValue(expectedYesterday);
  await expect(page.getByLabel('Kilometraje registrado')).toHaveCount(0);
  await expect(page.getByLabel('Guardar como')).toHaveValue('confirmed');
  await expect(page.getByRole('heading', { name: 'Trabajos independientes' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Repuestos' })).toBeVisible();
  await expect(page.getByText('Actividad', { exact: true })).toBeVisible();
  await expect(page.getByText('QA-FILTRO.N · Filtro', { exact: false })).toBeVisible();
  await expect(page.locator('.execution-checklist')).not.toContainText('Inspección de prueba');
  const completed = page.getByLabel('Realizado', { exact: true });
  await expect(completed).toHaveCount(2);
  await expect(completed.nth(0)).toBeChecked();
  await expect(completed.nth(1)).toBeChecked();
  await completed.nth(0).uncheck();
  await fillMP(page);
  await page.getByLabel('Guardar como').selectOption('draft');
  await page.getByRole('button', { name: 'Guardar borrador' }).click();
  expect(writes).toHaveLength(0);
  await page.getByLabel('¿Por qué no se realizó?').fill('No hubo acceso.');
  await page.getByRole('button', { name: 'Guardar borrador' }).click();
  await expect(page.getByText('OT-QA', { exact: true })).toBeVisible();
  await page.getByText('1 de 2 elementos realizados', { exact: true }).click();
  await expect(page.locator('.execution-history')).toContainText('No hubo acceso.');
  expect(writes[0].body.status).toBe('draft');
  expect(writes[0].body).not.toHaveProperty('odometer_km');
  expect(writes[0].body.execution_items).toEqual([
    { source_row: 12, completed: true, observation: null },
    { source_row: 13, completed: false, observation: 'No hubo acceso.' },
  ]);
  await page.getByRole('button', { name: 'Confirmar', exact: true }).click();
  await page.getByRole('button', { name: 'Confirmar MP', exact: true }).click();
  await expect(page.getByText('Hay un recálculo pendiente.', { exact: false })).toBeVisible();
  expect(writes[1].body.expected_version).toBe(1);
  await page.getByRole('button', { name: 'Anular', exact: true }).click();
  await page.getByRole('button', { name: 'Anular MP', exact: true }).click();
  await expect(page.getByText('Anulado', { exact: true })).toBeVisible();
  expect(writes[2].body.expected_version).toBe(2);
});

test('failed save retains form data and does not claim success', async ({ page }) => {
  const { writes } = await fixture(page, true);
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await page.getByRole('button', { name: 'Registrar MP', exact: true }).click();
  await page.getByLabel('Padrón', { exact: true }).fill('QA-001');
  await fillMP(page);
  await page.getByRole('button', { name: 'Guardar y confirmar MP' }).click();
  await expect(page.getByRole('alert')).toContainText('No se pudo validar');
  await expect(page.getByLabel('Orden de trabajo', { exact: true })).toHaveValue('OT-QA');
  await expect(page.getByRole('dialog')).toBeVisible();
  expect(writes).toHaveLength(1);
});

async function severeAlertFixture(page: Page, count: number) {
  let reads = 0;
  const writes: Record<string, unknown>[] = [];
  const items = Array.from({ length: count }, (_, i) => ({
    id: `severe-${i}`,
    version: 1,
    episode: 1,
    kind: 'overdue',
    padron: `QA-${String(i + 1).padStart(3, '0')}`,
    subject_id: null,
    component: `MP severo ${i + 1}`,
    system: 'MP',
    family: 'QA',
    codes: [],
    title: 'Vencimiento severo',
    event_date: '2026-11-03',
    metrics: {
      target: 'mp',
      distance_km: 16000,
      frequency_km: 10000,
      percent: 160,
      excess_km: 6000,
    },
    condition_state: 'detected',
    status: 'pending',
    persists: false,
  }));
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen')
      return route.fulfill({
        json: {
          available: true,
          calculation_id: 'severe-run',
          batch_key: 'QA',
          cutoff: '2026-11-03',
          counts: {
            overdue: items.filter((i) => i.status === 'pending').length,
            incompatibility: 0,
            liquid: 0,
            repeated: 0,
          },
          total: count,
          components: [],
          indeterminate: 0,
          pending_update: false,
        },
      });
    if (url.pathname === '/alertas') {
      reads++;
      const selected = items.filter((i) =>
        url.searchParams.get('view') === 'attended'
          ? i.status === 'dismissed'
          : i.status === 'pending',
      );
      const offset = Number(url.searchParams.get('offset') ?? 0);
      return route.fulfill({
        json: {
          items: selected.slice(offset, offset + 25),
          total: selected.length,
          offset,
          limit: 25,
        },
      });
    }
    const found = items.find((i) => url.pathname.includes(i.id))!;
    if (url.pathname.endsWith('/acciones')) {
      const body = route.request().postDataJSON();
      writes.push(body);
      found.status = body.status;
      found.version++;
      found.persists = true;
    }
    return route.fulfill({ json: { ...found, calculation_id: 'severe-run', history: [] } });
  });
  return { writes, reads: () => reads };
}

test('severe alerts paginate on the server and retain access to the last case', async ({
  page,
}) => {
  await fixture(page);
  const state = await severeAlertFixture(page, 51);
  await page.goto('/app/preventivos/alertas');
  await expect(page).toHaveURL(/app\/alertas\/bandeja/);
  await expect(page.locator('.sa-row')).toHaveCount(25);
  const pager = page.locator('.sa-pagination');
  await pager.getByRole('button', { name: 'Siguiente' }).click();
  await expect(page.locator('.sa-row').first()).toContainText('MP severo 26');
  await expect(pager).toContainText('26–50 de 51');
  await pager.getByRole('button', { name: 'Siguiente' }).click();
  await expect(page.locator('.sa-row')).toHaveCount(1);
  await expect(page.locator('.sa-row')).toContainText('MP severo 51');
  expect(state.reads()).toBe(3);
});

test('severe alert dismissal requires a reason and remains in attended cases', async ({ page }) => {
  await fixture(page);
  const state = await severeAlertFixture(page, 1);
  await page.goto('/app/preventivos/alertas');
  await page.locator('.sa-row').click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'Estado de atención' }).selectOption('dismissed');
  await expect(dialog.getByRole('button', { name: 'Guardar atención' })).toBeDisabled();
  expect(state.writes).toHaveLength(0);
  await dialog.getByLabel('Observación', { exact: true }).fill('Caso revisado con taller');
  await dialog.getByRole('button', { name: 'Guardar atención' }).click();
  await expect(dialog.getByText('La condición persiste')).toBeVisible();
  await dialog.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await page.getByLabel('Mostrar').selectOption('attended');
  await expect(page.locator('.sa-row')).toContainText('Descartada');
  expect(state.writes).toHaveLength(1);
});

test('responsive layout and unavailable API', async ({ page }) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Ver padrón QA-001' })).toBeAttached();
  await page.screenshot({ path: 'test-results/pilot-mobile.png', fullPage: true });
  const overflow = await page.evaluate(() =>
    [...document.querySelectorAll('*')]
      .filter((element) => element.getBoundingClientRect().right > window.innerWidth)
      .map((element) => ({
        tag: element.tagName,
        class: element.className,
        right: element.getBoundingClientRect().right,
      })),
  );
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    JSON.stringify(overflow),
  ).toBeTruthy();
  await page.route('**/preventivos/panel?**', (route) =>
    route.fulfill({
      status: 503,
      json: { detail: 'Todavía no existe un lote de fuentes publicado.' },
    }),
  );
  await page.reload();
  await expect(page.getByRole('alert')).toContainText('Todavía no existe un lote');
});
