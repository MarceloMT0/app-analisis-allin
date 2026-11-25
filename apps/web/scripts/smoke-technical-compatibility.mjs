import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Real-data check: only reads and the explicitly non-mutating simulation endpoint.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  const root = 'http://127.0.0.1:8002';
  await page.route('**/*', (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const simulation =
      request.method() === 'POST' &&
      url.origin === root &&
      url.pathname === '/preventivos/componentes/compatibilidades/simular';
    return ['GET', 'HEAD'].includes(request.method()) || simulation
      ? route.continue()
      : route.abort();
  });
  const response = await page.request.get(
    `${root}/preventivos/componentes/compatibilidades?component=ACEITE%20MOTOR`,
  );
  expect(response.ok()).toBeTruthy();
  const panel = await response.json();
  expect(panel.publication.status).toBe('updated');
  expect(panel.policies.length).toBeGreaterThan(0);
  const policy = panel.policies.find((p) => p.evidence.grade === '15W40');
  expect(policy).toBeTruthy();
  expect(policy.inherit_variant).toBe(true);
  const variant = panel.variants.find((v) => v.id === policy.variant_id);
  expect(variant).toBeTruthy();
  const compatible = await page.request.get(
    `${root}/preventivos/componentes/compatibilidades?code=${encodeURIComponent(policy.code)}&state=compatible&limit=1`,
  );
  expect(compatible.ok()).toBeTruthy();
  const vehicle = (await compatible.json()).items[0];
  expect(vehicle).toBeTruthy();
  await page.goto(`${root}/app/flota/vehiculos/${encodeURIComponent(vehicle.padron)}`);
  await page.getByRole('tab', { name: 'Datos técnicos', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Editar Motor', exact: true })).toBeVisible();
  await expect(
    page
      .locator('.technical-field')
      .filter({ has: page.getByRole('heading', { name: 'Motor', exact: true }) }),
  ).toContainText('FPT');
  await page.mouse.move(1100, 300);
  await page.locator('#main').focus();
  await expect(page.getByRole('button', { name: 'Ocultar navegación', exact: true })).toBeVisible();
  await page.screenshot({ path: 'test-results/local-technical-profile.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({
    path: 'test-results/local-technical-profile-mobile.png',
    fullPage: true,
  });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole('tab', { name: 'Resumen', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Mostrar todos los componentes', exact: true }).check();
  await page.getByRole('button', { name: 'Abrir ACEITE MOTOR · MOTOR', exact: true }).click();
  const shortcut = page.getByRole('dialog').getByRole('link', { name: 'Configurar componente' });
  await shortcut.click();
  await expect(page).toHaveURL(/\/app\/catalogo\/componentes\/detalle/);
  await page.getByRole('tab', { name: 'Productos y uso', exact: true }).click();
  const products = page.getByRole('tabpanel', { name: 'Productos y uso', exact: true });
  await expect(products.getByRole('heading', { name: variant.name, exact: true })).toBeVisible();
  await page.screenshot({ path: 'test-results/local-component-variants.png' });
  const row = products.locator(`[data-code="${policy.code}"]`);
  const variantSection = products.locator(`[data-scope="${variant.id}"]`);
  await expect(variantSection).toContainText('Motor: FPT');
  await page.screenshot({ path: 'test-results/local-component-codes-compatibility.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-component-codes-compatibility-mobile.png' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await variantSection.getByLabel(`Opciones de ${variant.name}`, { exact: true }).click();
  await variantSection.getByRole('button', { name: 'Editar compatibilidad', exact: true }).click();
  const variantDialog = page.getByRole('dialog', { name: variant.name, exact: true });
  await expect(
    variantDialog.getByRole('group', { name: 'Motores permitidos', exact: true }),
  ).toBeVisible();
  await expect(
    variantDialog.getByRole('checkbox', { name: 'Eléctrico', exact: true }),
  ).toBeVisible();
  await expect(
    variantDialog.getByRole('button', { name: 'Guardar variante', exact: true }),
  ).toBeEnabled();
  await page.screenshot({ path: 'test-results/local-variant-editor.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await variantDialog.evaluate((element) => element.scrollWidth <= element.clientWidth + 1),
  ).toBe(true);
  await page.screenshot({ path: 'test-results/local-variant-editor-mobile.png' });
  await variantDialog.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await row.getByLabel(`Opciones de ${policy.code}`, { exact: true }).click();
  await row.getByRole('button', { name: 'Compatibilidad…', exact: true }).click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  const dialog = page.getByRole('dialog', { name: 'Compatibilidad del código', exact: true });
  await expect(dialog.getByRole('tab', { name: 'Regla de uso', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  const preview = dialog.getByRole('region', { name: 'Previsualización de compatibilidad' });
  await expect(preview).toBeVisible();
  await expect(dialog.locator('.cw-compatibility-sample')).toBeVisible();
  await preview.getByText(/^Ver [0-9]+ vehículos$/).click();
  await expect(preview.getByRole('table')).toBeVisible();
  await page.screenshot({ path: 'test-results/local-component-applicability.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(await dialog.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)).toBe(
    true,
  );
  await page.screenshot({ path: 'test-results/local-component-applicability-mobile.png' });
  await dialog.getByRole('tab', { name: 'Ver vehículos', exact: true }).click();
  await expect(
    dialog.getByRole('table', { name: 'Compatibilidad por padrón y código' }),
  ).toBeVisible();
  expect(errors).toEqual([]);
  console.log(
    'Technical profiles, compatibility, real simulation and desktop/mobile passed; operational writes blocked.',
  );
} finally {
  await browser.close();
}
