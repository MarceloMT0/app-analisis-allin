import { test, expect, type Page } from './officeFixture';

test('Programación preserves detail tabs, part and page on reload; closing the part leaves the bus open', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto(
    '/app/mantenimiento/programacion?scheduleCalculation=qa-run&scheduleOffset=25&offset=25&vehicle=QA-001',
  );
  const bus = page.getByRole('dialog', { name: 'Padrón QA-001', exact: true });
  await bus.getByRole('tab', { name: /Historial/ }).click();
  await expect(page).toHaveURL(/scheduleDetailTab=history/);
  await page.reload();
  await expect(bus.getByRole('tab', { name: /Historial/ })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await bus.getByRole('tab', { name: 'Próximo MP', exact: true }).click();
  await bus.getByRole('button', { name: 'Filtro', exact: true }).click();
  const part = page.getByRole('dialog', { name: 'Filtro', exact: true });
  await expect(part).toBeVisible();
  await page.reload();
  await expect(part).toBeVisible();
  expect(new URL(page.url()).searchParams.get('scheduleOffset')).toBe('25');
  expect(new URL(page.url()).searchParams.get('offset')).toBe('25');
  await page.keyboard.press('Escape');
  await expect(part).toHaveCount(0);
  await expect(bus).toBeVisible();
  const link = bus.getByRole('link', { name: 'Abrir ficha del bus' });
  const href = await link.getAttribute('href');
  const destination = new URL(href!, 'http://localhost');
  expect(destination.pathname).toBe('/app/flota/vehiculos/QA-001');
  expect(destination.searchParams.get('vehicleCalculation')).toBe('qa-run');
  expect(destination.searchParams.get('scheduleReturn')).toContain('offset=25');
  await page.keyboard.press('Escape');
  await expect(bus).toHaveCount(0);
  expect(new URL(page.url()).searchParams.has('scheduleDetailTab')).toBe(false);
  expect(new URL(page.url()).searchParams.get('scheduleOffset')).toBe('25');
  expect(writes).toEqual([]);
});

test('MP protects its draft on Cancel, Escape and outside click without closing its parent', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001');
  const bus = page.getByRole('dialog', { name: 'Padrón QA-001', exact: true });
  await bus.getByRole('button', { name: 'Registrar MP', exact: true }).click();
  const form = page.getByRole('dialog', { name: 'Registrar mantenimiento', exact: true });
  await expect(form).toBeVisible();
  await form.getByLabel('Orden de trabajo', { exact: true }).fill('BORRADOR-QA');
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true });
  for (const method of ['cancel', 'escape', 'outside']) {
    if (method === 'cancel')
      await form.getByRole('button', { name: 'Cancelar', exact: true }).click();
    else if (method === 'escape') await page.keyboard.press('Escape');
    else await page.mouse.click(2, 2);
    await expect(guard).toBeVisible();
    await guard.getByRole('button', { name: 'Seguir editando' }).click();
    await expect(form.getByLabel('Orden de trabajo', { exact: true })).toHaveValue('BORRADOR-QA');
  }
  await form.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await guard.getByRole('button', { name: 'Descartar y salir' }).click();
  await expect(form).toHaveCount(0);
  await expect(bus).toBeVisible();
  expect(writes).toEqual([]);
});

test('legacy alert attention in a scheduled bus preserves its filter and recovers a conflict', async ({
  page,
}) => {
  await fixture(page);
  const title = 'Revisar vencimiento de MP';
  const posted: unknown[] = [];
  let status = 'reviewed';
  let reads = 0;
  await page.route('**/preventivos/padrones/QA-001/alertas*', (route) => {
    reads++;
    return route.fulfill({
      json: [
        {
          id: 'legacy-alert',
          title,
          detail: 'Lectura pendiente',
          padron: 'QA-001',
          severity: 'high',
          current_status: status,
          last_action_at: '2026-09-28T13:00:00Z',
        },
        {
          id: 'other',
          title: 'Otra alerta pendiente',
          padron: 'QA-001',
          severity: 'low',
          current_status: 'pending',
          last_action_at: null,
        },
      ],
    });
  });
  await page.route('**/preventivos/alertas/legacy-alert/acciones', (route) => {
    posted.push(route.request().postDataJSON());
    if (posted.length === 1)
      return route.fulfill({ status: 409, json: { detail: 'La alerta cambió' } });
    status = 'dismissed';
    return route.fulfill({ json: { status } });
  });
  await page.goto(
    '/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001&attention_status=reviewed&alert_page=3',
    { waitUntil: 'domcontentloaded' },
  );
  const bus = page.getByRole('dialog', { name: 'Padrón QA-001', exact: true });
  await expect(bus.getByRole('tab', { name: 'Próximo MP', exact: true })).toBeVisible();
  expect(reads).toBe(0);
  await bus.getByRole('tab', { name: 'Alertas', exact: true }).click();
  await expect(bus.getByText('Última atención:', { exact: false })).toBeVisible();
  await expect(bus.getByText('Otra alerta pendiente')).toHaveCount(0);
  await expect(page).toHaveURL(/scheduleDetailTab=alerts/);
  expect(new URL(page.url()).searchParams.get('alert_page')).toBe('3');
  await bus.getByRole('button', { name: `Gestionar alerta ${title} del padrón QA-001` }).click();
  const action = page.getByRole('dialog', { name: 'Seguimiento de alerta', exact: true });
  await action.getByRole('combobox', { name: 'Estado de atención' }).selectOption('dismissed');
  const reason = action.getByRole('textbox', { name: 'Motivo del descarte' });
  await expect(reason).toHaveAttribute('required', '');
  await reason.fill('Lectura confirmada');
  const submit = action.getByRole('button', { name: 'Guardar seguimiento' });
  await submit.click();
  await expect(action.getByText('La alerta cambió')).toBeVisible();
  await expect(reason).toHaveValue('Lectura confirmada');
  await submit.click();
  await expect(action).toHaveCount(0);
  await expect(bus.getByText('Sin alertas en esta selección')).toBeVisible();
  expect(posted).toEqual(
    Array.from({ length: 2 }, () => ({
      status: 'dismissed',
      comment: null,
      dismissal_reason: 'Lectura confirmada',
    })),
  );
  await page.goto(
    '/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001&scheduleDetailTab=alerts',
    { waitUntil: 'domcontentloaded' },
  );
  await expect(bus.getByText('Otra alerta pendiente')).toBeVisible();
  await expect(bus.getByText('Sin atención registrada')).toBeVisible();
});

// Every API request is intercepted. No test writes to the real PostgreSQL database.
async function fixture(
  page: Page,
  failSave = false,
  emptyPackage = false,
  partPercents?: (number | null)[],
  recordedCode = 'QA-FILTRO.N',
) {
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
    state_options: [{ value: 'proximo', label: 'Próximo' }],
    next_mps: ['MP2'],
    sort_options: [{ value: 'priority', label: 'Prioridad' }],
    attention_total: 1,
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
    if (path.endsWith('/publicaciones/estado'))
      return route.fulfill({
        json: {
          batch_key: panel.batch_key,
          revisions: {},
          active: false,
          import: null,
          publications: {
            preventive_status: { calculation_id: panel.calculation_id, status: 'updated' },
          },
        },
      });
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
    if (path.endsWith('/repuestos-compatibles'))
      return route.fulfill({
        json: {
          items: [{ code: 'QA-FILTRO.N', description: 'Filtro compatible de prueba' }],
          calculation_id: 'qa-run',
          compatibility_calculation_id: 'qa-compatibility',
          status: 'ready',
          message: '',
        },
      });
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
            code_descriptions: {
              [recordedCode]:
                recordedCode === 'QA-FILTRO.N' ? 'Filtro de prueba' : 'Filtro realmente registrado',
            },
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
                        codes: [recordedCode],
                        condition: 'Nuevo',
                        resolution: 'Codigo unico',
                        kind: 'erp_evidence',
                        odometer_km: 1800,
                        quantity: 2.5,
                        unit: 'UN',
                      },
                    },
                  },
                ].flatMap((item) =>
                  partPercents
                    ? partPercents.map((percent, index) => ({
                        ...item,
                        source_row: index,
                        code: `QA-${index}.N`,
                        component: `Componente ${index}`,
                        progress: percent == null ? null : { ...item.progress, percent },
                      }))
                    : [item],
                ),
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
  await page.route('**/ficha/padrones/**/ultimas-salidas?*', (route) => {
    if (route.request().method() !== 'GET') {
      writes.push({ url: route.request().url(), body: {} });
      return route.abort();
    }
    return route.fulfill({ json: { items: [], calculation_id: 'qa-run' } });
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
  await page.goto('/app/preventivos/vehiculos');
  await expect(
    page.getByRole('heading', { name: 'Programación de mantenimiento', exact: true, level: 1 }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('tab', { name: 'Historial' }).click();
  await expect(page.getByText('Excel · solo lectura')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Anular', exact: true })).toHaveCount(0);
  await page.getByRole('tab', { name: 'Próximo MP' }).click();
  await page.getByText('Detalle del cálculo', { exact: true }).click();
  await expect(page.getByText('Importado de Excel', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(
    page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }),
  ).toBeFocused();
  await page.getByLabel('Buscar por padrón o placa').fill('INEXISTENTE');
  await expect(page.getByText('No hay buses para estos filtros.')).toBeVisible();
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(
    page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }),
  ).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('opens a vehicle by clicking anywhere in its row', async ({ page }) => {
  const { writes } = await fixture(page);
  await page.goto('/app/preventivos/vehiculos');
  await page
    .getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' })
    .getByRole('cell', { name: 'Padrón QA-001 FAMILIA QA' })
    .click();
  await expect(page.getByRole('dialog')).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('Programación lists all compatible active alternatives lazily and distinguishes pending, empty and retry', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  let mode: 'ready' | 'pending' | 'empty' | 'error' = 'ready';
  const reads: URL[] = [];
  await page.route('**/preventivos/padrones/**/repuestos-compatibles?*', (route) => {
    reads.push(new URL(route.request().url()));
    return route.fulfill({
      status: mode === 'error' ? 503 : 200,
      json:
        mode === 'error'
          ? { detail: 'Compatibilidad temporalmente no disponible' }
          : {
              status: mode === 'pending' ? 'pending' : 'ready',
              message: 'Compatibilidad pendiente de actualización para este bus.',
              calculation_id: 'qa-run',
              compatibility_calculation_id: 'compat-qa',
              items:
                mode === 'ready'
                  ? Array.from({ length: 105 }, (_, index) => ({
                      code: `ALT-${index}.N`,
                      description: `Alternativa compatible ${index}`,
                    }))
                  : [],
            },
    });
  });
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-run');
  await page.getByRole('button', { name: /Abrir próximo MP del padrón QA-001/ }).click();
  await expect(
    page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true }),
  ).toBeVisible();
  expect(reads).toHaveLength(0);
  const open = async () => {
    await page.getByRole('button', { name: 'Filtro', exact: true }).click();
    return page.getByRole('dialog', { name: 'Filtro', exact: true });
  };
  let part = await open();
  await expect(part.locator('.part-compatible-list li')).toHaveCount(105);
  await expect(part.getByText('Alternativa compatible 104', { exact: true })).toBeVisible();
  for (const read of reads)
    expect(Object.fromEntries(read.searchParams)).toEqual({
      calculation_id: 'qa-run',
      component: 'Filtro',
      system: 'Motor',
    });
  await page.keyboard.press('Escape');
  mode = 'pending';
  part = await open();
  await expect(
    part.getByText('Compatibilidad pendiente de actualización para este bus.'),
  ).toBeVisible();
  mode = 'ready';
  await part.getByRole('button', { name: 'Actualizar compatibilidad' }).click();
  await expect(part.locator('.part-compatible-list li')).toHaveCount(105);
  await page.keyboard.press('Escape');
  mode = 'empty';
  part = await open();
  await expect(
    part.getByText('No hay repuestos activos con compatibilidad confirmada para este bus.'),
  ).toBeVisible();
  await page.keyboard.press('Escape');
  mode = 'error';
  part = await open();
  await expect(part.getByText('Compatibilidad temporalmente no disponible')).toBeVisible();
  mode = 'ready';
  await part.getByRole('button', { name: 'Reintentar' }).click();
  await expect(part.locator('.part-compatible-list li')).toHaveCount(105);
  expect(writes).toEqual([]);
});

test('Programación resolves the recorded product and lazily shows five outputs across codes on its snapshot', async ({
  page,
}) => {
  const { writes } = await fixture(page, false, false, undefined, 'QA-OTRO.N');
  const reads: URL[] = [];
  await page.route('**/ficha/padrones/**/ultimas-salidas?*', (route) => {
    reads.push(new URL(route.request().url()));
    return route.fulfill({
      json: {
        calculation_id: 'qa-run',
        items: Array.from({ length: 5 }, (_, index) => ({
          id: index + 1,
          date: `2026-09-0${5 - index}`,
          work_order: `OT-${index}`,
          code: `OTRO-${index}.N`,
          description: `Salida del componente ${index}`,
          quantity: 0.5,
          unit: 'GLN',
        })),
      },
    });
  });
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-run');
  await page.getByRole('button', { name: /Abrir próximo MP del padrón QA-001/ }).click();
  await expect(
    page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true }),
  ).toBeVisible();
  expect(reads).toHaveLength(0);
  await page.getByRole('button', { name: 'Filtro', exact: true }).click();
  const part = page.getByRole('dialog', { name: 'Filtro', exact: true });
  await expect(part.getByText('Filtro realmente registrado', { exact: true })).toBeVisible();
  await expect(part.getByText('Código ERP · QA-OTRO.N', { exact: true })).toBeVisible();
  await expect(part.getByText('Repuestos compatibles vigentes', { exact: true })).toBeVisible();
  await expect(part.getByText('Filtro compatible de prueba', { exact: true })).toBeVisible();
  await expect(part.locator('.part-recent-outputs li')).toHaveCount(5);
  await expect(part.locator('.part-recent-outputs li').first()).toContainText(
    'Salida del componente 0',
  );
  // React StrictMode may cancel the first mount request and start it again.
  expect(reads.length).toBeGreaterThanOrEqual(1);
  expect(reads.length).toBeLessThanOrEqual(2);
  for (const read of reads) {
    expect(Object.fromEntries(read.searchParams)).toEqual({
      calculation_id: 'qa-run',
      component: 'Filtro',
      system: 'Motor',
    });
  }
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Padrón QA-001', exact: true })).toBeVisible();
  expect(writes).toEqual([]);
});

test('Programación retries only failed component outputs and hides a successful empty list', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  let reads = 0;
  let fail = true;
  await page.route('**/ficha/padrones/**/ultimas-salidas?*', (route) => {
    reads++;
    return route.fulfill({
      status: fail ? 503 : 200,
      json: fail ? { detail: 'Salidas temporalmente no disponibles' } : { items: [] },
    });
  });
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-run');
  await page.getByRole('button', { name: /Abrir próximo MP del padrón QA-001/ }).click();
  await page.getByRole('button', { name: 'Filtro', exact: true }).click();
  const part = page.getByRole('dialog', { name: 'Filtro', exact: true });
  await expect(part.getByText('Salidas temporalmente no disponibles')).toBeVisible();
  await expect(part.getByText('Filtro de prueba', { exact: true })).toBeVisible();
  const beforeRetry = reads;
  fail = false;
  await part.getByRole('button', { name: /Reintentar/ }).click();
  await expect(part.locator('.part-recent-outputs')).toHaveCount(0);
  expect(reads).toBe(beforeRetry + 1);
  expect(writes).toEqual([]);
});

test('Programación unifies buses and demand with a traceable product breakdown', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  const demandReads: URL[] = [];
  await page.route('**/proyeccion/preventiva/**', (route) => {
    const url = new URL(route.request().url());
    demandReads.push(url);
    const metadata = {
      calculation_id: 'qa-run',
      batch_key: 'QA-20260903',
      calculated_at: '2026-09-03T15:00:00Z',
      offset: 0,
      limit: 50,
    };
    if (url.pathname.endsWith('/demanda/por-resolver'))
      return route.fulfill({ json: { ...metadata, items: [], total: 0 } });
    if (url.pathname.endsWith('/demanda/necesidades'))
      return route.fulfill({
        json: {
          ...metadata,
          items: [
            {
              need_id: 'QA-001|MP2|12',
              padron: 'QA-001',
              family: 'FAMILIA QA',
              maintenance_type: 'MP2',
              projected_date: '2026-10-03',
              original_code: 'ACEITE.R',
              code: 'ACEITE.N',
              component: 'Aceite motor',
              description: 'Aceite compatible',
              quantity: 2,
              unit: 'GLN',
              selection_origin: 'padron',
              selection_evidence: {
                date: '2026-08-20',
                work_order: 'OT-772',
                padron: 'QA-001',
                code: 'ACEITE.N',
                unit: 'GLN',
                description: 'Aceite registrado en el bus',
              },
              issues: [],
              estimated_cost: 20,
            },
          ],
          total: 1,
        },
      });
    return route.fulfill({
      json: {
        ...metadata,
        items: [
          {
            code: 'ACEITE.N',
            component: 'Aceite motor',
            description: 'Aceite compatible',
            unit: 'GLN',
            quantity: 2,
            events: 1,
            buses: 1,
            known_cost: 20,
            missing_price_events: 0,
            needs: ['QA-001|MP2|12'],
          },
        ],
        total: 1,
      },
    });
  });
  await page.goto('/app/mantenimiento/programacion');
  await expect(page.getByRole('heading', { name: 'Programación de mantenimiento' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
  await expect(page.getByText('Vehículos del lote', { exact: true })).toHaveCount(0);
  await expect(page.getByText('Último cálculo publicado', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Buses por atender', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Por atender' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.getByRole('button', { name: 'Demanda de repuestos' }).click();
  await expect(
    page.getByRole('heading', { name: 'Demanda de repuestos', exact: true }),
  ).toBeVisible();
  await expect(page.getByText('Aceite compatible', { exact: true })).toBeVisible();
  await expect(page.getByText('2 GLN', { exact: true })).toBeVisible();
  expect(
    demandReads.some((url) => url.searchParams.get('calculation_id') === 'qa-run'),
  ).toBeTruthy();
  expect(demandReads.some((url) => url.searchParams.get('period_days') === '90')).toBeTruthy();
  await page.getByRole('button', { name: /Aceite compatible/ }).click();
  await page.getByText('Salida de referencia', { exact: true }).click();
  await expect(
    page.getByText(/OT-772.*QA-001.*Aceite registrado en el bus.*ACEITE\.N/),
  ).toBeVisible();
  await expect(page.getByRole('button', { name: /Padrón QA-001/ })).toBeVisible();
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    const navigation = page.getByRole('navigation', { name: 'Vistas de programación' });
    const bounds = await navigation.boundingBox();
    expect(bounds!.height).toBeLessThanOrEqual(66);
    await navigation.getByRole('button', { name: 'Buses', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Buses por atender', exact: true }),
    ).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await navigation.getByRole('button', { name: 'Demanda de repuestos', exact: true }).click();
    await expect(
      navigation.getByRole('button', { name: 'Demanda de repuestos', exact: true }),
    ).toHaveAttribute('aria-pressed', 'true');
  }
  expect(writes).toEqual([]);
});

test('next MP orders parts by published progress with missing values last and stable ties', async ({
  page,
}) => {
  const { writes } = await fixture(page, false, false, [22, null, 130, 0, 94, 130, null]);
  await page.goto('/app/preventivos/vehiculos');
  await page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }).click();
  const parts = page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true });
  await expect(parts.locator('tbody .part-name')).toHaveText([
    'Componente 2',
    'Componente 5',
    'Componente 4',
    'Componente 0',
    'Componente 3',
    'Componente 1',
    'Componente 6',
    'Sin componente asignado',
  ]);
  await parts.getByRole('button', { name: 'Componente 2', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Componente 2', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(parts.getByRole('button', { name: 'Componente 2', exact: true })).toBeFocused();
  expect(writes).toEqual([]);
});

test('next MP shows progress, nested detail and simple inspections without writes', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.goto('/app/preventivos/vehiculos');
  await page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }).click();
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
  await expect(section.getByRole('columnheader', { name: 'Componente controlado' })).toBeVisible();
  await expect(section).not.toContainText('Filtro de prueba');
  await page.getByRole('button', { name: 'Filtro', exact: true }).click();
  const part = page.getByRole('dialog', { name: 'Filtro', exact: true });
  await expect(part.getByText('OT-PIEZA', { exact: true })).toBeVisible();
  await expect(part).toContainText('2,000 km');
  await expect(part.getByText('Exceso de recorrido', { exact: true })).toBeVisible();
  await expect(part.getByText('Frecuencia del plan', { exact: true })).toBeVisible();
  await expect(part.getByText('Filtro de prueba', { exact: true })).toHaveCount(1);
  await expect(
    part
      .getByRole('region', { name: 'Último registro' })
      .getByText('Código ERP · QA-FILTRO.N', { exact: true }),
  ).toBeVisible();
  await expect(part).not.toContainText('%');
  await part.getByText('Detalle de la referencia del plan', { exact: true }).click();
  await expect(part).toContainText('no desgaste físico medido');
  await page.screenshot({ path: 'test-results/part-detail-desktop.png' });
  await page.keyboard.press('Escape');
  await expect(part).toHaveCount(0);
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Filtro', exact: true })).toBeFocused();
  await page.getByRole('button', { name: 'Sin componente asignado', exact: true }).click();
  await page.getByText('Detalle de la referencia del plan', { exact: true }).click();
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
  await page.getByRole('button', { name: 'Filtro', exact: true }).click();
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
  await page.goto('/app/preventivos/vehiculos');
  await page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }).click();
  await expect(
    page.getByText('Este MP no tiene trabajos ni repuestos activos definidos en el plan.'),
  ).toBeVisible();
  await expect(
    page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true }),
  ).toHaveCount(0);
});

test('draft, confirm and void use the server version and refresh history', async ({ page }) => {
  const { writes } = await fixture(page);
  await page.goto('/app/preventivos/vehiculos');
  await page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }).click();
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
  await page.getByRole('tab', { name: 'Historial' }).click();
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
  const confirm = page.getByRole('button', { name: 'Confirmar MP', exact: true });
  await expect(confirm).toBeVisible();
  await confirm.click();
  await expect(page.getByText('MP confirmado. El cambio quedó registrado.')).toBeVisible();
  expect(writes[1].body.expected_version).toBe(1);
  await page.getByRole('tab', { name: 'Historial' }).click();
  await page.getByRole('button', { name: 'Anular', exact: true }).click();
  const voidMp = page.getByRole('button', { name: 'Anular MP', exact: true });
  await expect(voidMp).toBeVisible();
  await voidMp.click();
  await expect(page.getByText('Anulado', { exact: true })).toBeVisible();
  expect(writes[2].body.expected_version).toBe(2);
});

test('failed save retains form data and does not claim success', async ({ page }) => {
  const { writes } = await fixture(page, true);
  await page.goto('/app/preventivos/vehiculos');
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
  await page.goto('/app/preventivos/vehiculos');
  await expect(
    page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-001' }),
  ).toBeAttached();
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
