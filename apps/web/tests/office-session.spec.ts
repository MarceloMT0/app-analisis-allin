import { test, expect } from './officeFixture';

test('exige acceso y muestra el perfil de consulta', async ({ page }) => {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ status: 401, json: { detail: 'Inicia sesión' } }),
  );
  await page.route('**/auth/login', async (route) => {
    expect(route.request().postDataJSON()).toEqual({
      username: 'consulta',
      password: 'example-password',
    });
    await route.fulfill({
      json: { enabled: true, role: 'viewer', username: 'consulta', csrf_token: 'csrf-test' },
    });
  });
  await page.route('**/system/sources', (route) =>
    route.fulfill({
      json: [{ source: 'stock', status: 'stored', last_success_day: '2026-10-28' }],
    }),
  );
  await page.goto('/app');
  await expect(page.getByRole('heading', { name: 'appAllin' })).toBeVisible();
  await page.getByLabel('Usuario', { exact: true }).fill('consulta');
  await page.getByLabel('Contraseña', { exact: true }).fill('example-password');
  await expect(page.getByRole('button', { name: 'Iniciar sesión', exact: true })).toHaveCSS(
    'min-height',
    '48px',
  );
  await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click();
  await expect(page.getByLabel('Sesión de oficina')).toContainText('Solo consulta');
  await expect(page.getByRole('button', { name: 'Cerrar sesión' })).toBeVisible();
  await page.getByText('Actualización de datos', { exact: true }).click();
  await expect(page.getByLabel('Sesión de oficina')).toContainText(
    'Stock: 2026-10-28 · Almacenado',
  );
});

test('la oficina muestra el error del último intento de ingresar', async ({ page }) => {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ status: 401, json: { detail: 'Inicia sesión' } }),
  );
  await page.route('**/auth/login', (route) =>
    route.fulfill({ status: 403, json: { detail: 'Acceso rechazado' } }),
  );
  await page.goto('/app');
  await expect(page.getByRole('alert')).toBeEmpty();
  await page.getByLabel('Usuario', { exact: true }).fill('qa-denied');
  await page.getByLabel('Contraseña', { exact: true }).fill('synthetic-password');
  await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click();
  await expect(
    page.getByText('No se pudo completar el acceso. Inténtalo más tarde.'),
  ).toBeVisible();
  await expect(page.getByLabel('Sesión de oficina')).toHaveCount(0);
});

test('el acceso pendiente evita duplicados y muestra un rechazo 401 distinto del estado inicial', async ({
  page,
}) => {
  let requests = 0;
  let finish = () => {};
  const reply = new Promise<void>((resolve) => {
    finish = resolve;
  });
  await page.route('**/auth/me', (route) =>
    route.fulfill({ status: 401, json: { detail: 'Inicia sesión' } }),
  );
  await page.route('**/auth/login', async (route) => {
    requests++;
    await reply;
    await route.fulfill({ status: 401, json: { detail: 'Credenciales rechazadas' } });
  });
  await page.goto('/app');
  await expect(page.getByRole('alert')).toBeEmpty();
  await page.getByLabel('Usuario', { exact: true }).fill('qa-denied');
  await page.getByLabel('Contraseña', { exact: true }).fill('synthetic-password');
  const submit = page.getByRole('button', { name: 'Iniciar sesión', exact: true });
  await submit.evaluate((button: HTMLButtonElement) => {
    button.click();
    button.click();
  });
  try {
    await expect(page.getByRole('button', { name: 'Iniciando sesión…' })).toBeDisabled();
    await expect.poll(() => requests).toBe(1);
  } finally {
    finish();
  }
  await expect(page.getByRole('alert')).toHaveText(
    'Usuario o contraseña incorrectos. Revisa tus datos e inténtalo de nuevo.',
  );
  await expect(submit).toBeEnabled();
  await expect(page.getByLabel('Usuario', { exact: true })).toHaveValue('qa-denied');
  expect(requests).toBe(1);
});

test('la oficina informa un cambio de contraseña rechazado y mantiene el formulario', async ({
  page,
}) => {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'admin', username: 'QA', csrf_token: 'qa' } }),
  );
  await page.route('**/system/sources', (route) => route.fulfill({ json: [] }));
  await page.route('**/auth/password', (route) => {
    expect(route.request().headers()['x-allin-csrf']).toBe('qa');
    return route.fulfill({ status: 422, json: { detail: 'Contraseña rechazada' } });
  });
  await page.goto('/app');
  const toolbar = page.getByLabel('Sesión de oficina');
  await toolbar.getByRole('button', { name: 'Contraseña', exact: true }).click();
  await toolbar.getByLabel('Contraseña actual').fill('old-synthetic');
  await toolbar.getByLabel('Contraseña nueva').fill('new-synthetic-password');
  await toolbar.getByRole('button', { name: 'Cambiar contraseña' }).click();
  await expect(
    toolbar.getByText('No se pudo completar el acceso. Inténtalo más tarde.'),
  ).toBeVisible();
  await expect(toolbar.getByLabel('Contraseña nueva')).toHaveValue('new-synthetic-password');
});

test('un reintento de carga sin respuesta pide revisar la ejecución y evita reenviarlo', async ({
  page,
}) => {
  let writes = 0;
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'admin', username: 'QA', csrf_token: 'qa' } }),
  );
  await page.route('**/system/sources', (route) => route.fulfill({ json: [] }));
  await page.route('**/system/ingestions', (route) =>
    route.fulfill({
      json: [
        {
          id: 'qa-review',
          source: 'stock',
          status: 'review_required',
          target_day: '2026-11-25',
          error: null,
        },
      ],
    }),
  );
  await page.route('**/system/ingestions/qa-review/retry', (route) => {
    writes++;
    return route.abort();
  });
  await page.goto('/app');
  const toolbar = page.getByLabel('Sesión de oficina');
  await toolbar.getByText('Actualización de datos', { exact: true }).click();
  const retry = toolbar.getByRole('button', { name: 'Reintentar carga' });
  await expect(retry).toBeEnabled();
  await retry.click();
  await expect(toolbar.getByRole('alert')).toHaveText(
    'No se pudo confirmar el reintento. Revisa la ejecución antes de intentarlo otra vez.',
  );
  await expect(retry).toBeEnabled();
  expect(writes).toBe(1);
});

test('la oficina verifica la ejecución después de un reintento confirmado', async ({ page }) => {
  let writes = 0;
  let reads = 0;
  let finishRetry = () => {};
  const reply = new Promise<void>((resolve) => {
    finishRetry = resolve;
  });
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'admin', username: 'QA', csrf_token: 'qa' } }),
  );
  await page.route('**/system/sources', (route) =>
    route.fulfill({
      json: [{ source: 'stock', status: 'stored', last_success_day: '2026-11-25' }],
    }),
  );
  await page.route('**/system/ingestions', (route) => {
    reads++;
    return route.fulfill({
      json: [
        {
          id: 'qa-review',
          source: 'stock',
          status: writes ? 'loading' : 'review_required',
          target_day: '2026-11-25',
          error: writes ? null : 'Error sintético al leer la fuente',
        },
      ],
    });
  });
  await page.route('**/system/ingestions/qa-review/retry', async (route) => {
    expect(route.request().headers()['x-allin-csrf']).toBe('qa');
    writes++;
    await reply;
    return route.fulfill({ status: 204 });
  });
  await page.goto('/app');
  const toolbar = page.getByLabel('Sesión de oficina');
  await expect(toolbar.getByText('Stock: 2026-11-25 · Almacenado')).toHaveCount(1);
  expect(reads).toBe(0);
  await toolbar.getByText('Actualización de datos', { exact: true }).click();
  const retry = toolbar.getByRole('button', { name: 'Reintentar carga' });
  await expect(retry).toBeEnabled();
  await expect(toolbar.getByText(/Error sintético al leer la fuente/)).toBeVisible();
  const before = reads;
  await retry.evaluate((button: HTMLButtonElement) => {
    button.click();
    button.click();
  });
  try {
    await expect(retry).toBeDisabled();
    expect(reads).toBe(before);
  } finally {
    finishRetry();
  }
  await expect(retry).toHaveCount(0);
  await expect(toolbar.getByText(/2026-11-25.*Recalculando/)).toBeVisible();
  expect(writes).toBe(1);
  expect(reads).toBe(before + 1);
});

test('la oficina muestra el rechazo del reintento y permite intentarlo otra vez', async ({
  page,
}) => {
  const faults = [
    { status: 409, json: { detail: 'La carga cambió de estado.' } },
    { status: 502, body: 'Respuesta inesperada' },
    { status: 409, json: { detail: '' } },
    { status: 409, json: { detail: 17 } },
  ];
  let writes = 0;
  let reads = 0;
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'admin', username: 'QA', csrf_token: 'qa' } }),
  );
  await page.route('**/system/sources', (route) => route.fulfill({ json: [] }));
  await page.route('**/system/ingestions', (route) => {
    reads++;
    return route.fulfill({
      json: [
        {
          id: 'qa-review',
          source: 'stock',
          target_day: '2026-11-25',
          status: 'review_required',
          error: null,
        },
      ],
    });
  });
  await page.route('**/system/ingestions/qa-review/retry', (route) =>
    route.fulfill(faults[writes++]),
  );
  await page.goto('/app');
  const toolbar = page.getByLabel('Sesión de oficina');
  await toolbar.getByText('Actualización de datos', { exact: true }).click();
  const retry = toolbar.getByRole('button', { name: 'Reintentar carga' });
  await expect(retry).toBeEnabled();
  const before = reads;
  await retry.click();
  await expect(toolbar.getByRole('alert')).toHaveText('La carga cambió de estado.');
  await expect(retry).toBeEnabled();
  await retry.click();
  await expect(toolbar.getByRole('alert')).toHaveText('No se pudo reintentar.');
  await retry.click();
  await expect(retry).toBeEnabled();
  await expect(toolbar.getByRole('alert')).toHaveText('No se pudo reintentar.');
  await retry.click();
  await expect(retry).toBeEnabled();
  await expect(toolbar.getByRole('alert')).toHaveText('No se pudo reintentar.');
  expect(writes).toBe(4);
  expect(reads).toBe(before);
});
