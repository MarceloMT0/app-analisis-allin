import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live UI verification with every write blocked at the browser boundary.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  const writes = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) => {
    if (['GET', 'HEAD'].includes(route.request().method())) return route.continue();
    writes.push(route.request().url());
    return route.abort();
  });
  const panel = await page.request.get('http://127.0.0.1:8000/preventivos/panel?limit=100');
  const vehicles = (await panel.json()).items;
  let sample;
  for (const vehicle of vehicles) {
    const response = await page.request.get(
      `http://127.0.0.1:8000/preventivos/padrones/${encodeURIComponent(vehicle.padron)}/plan-mantenimiento`,
    );
    if (!response.ok()) continue;
    const plan = await response.json();
    if (plan.items.length) {
      sample = { vehicle, plan };
      break;
    }
  }
  expect(sample).toBeTruthy();
  await page.goto('http://127.0.0.1:8000/app/preventivos/vehiculos');
  await page.getByRole('button', { name: 'Registrar MP', exact: true }).click();
  await page.getByLabel('Padrón', { exact: true }).fill(sample.vehicle.padron);
  await expect(page.getByText(`Ejecución del ${sample.plan.maintenance_type}`)).toBeVisible();
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  const expectedDate = `${yesterday.getFullYear()}-${String(yesterday.getMonth() + 1).padStart(2, '0')}-${String(yesterday.getDate()).padStart(2, '0')}`;
  await expect(page.getByLabel('Fecha del mantenimiento')).toHaveValue(expectedDate);
  await expect(page.getByLabel('Kilometraje registrado')).toHaveCount(0);
  await expect(page.getByLabel('Guardar como')).toHaveValue('confirmed');
  const completed = page.getByLabel('Realizado', { exact: true });
  await expect(completed).toHaveCount(sample.plan.items.length);
  expect(await completed.evaluateAll((inputs) => inputs.every((input) => input.checked))).toBe(
    true,
  );
  await completed.last().uncheck();
  await expect(page.getByLabel('¿Por qué no se realizó?')).toBeVisible();
  await page.screenshot({ path: 'test-results/maintenance-form-desktop.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByLabel('¿Por qué no se realizó?').scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/maintenance-form-mobile.png' });
  expect(errors).toEqual([]);
  expect(writes).toEqual([]);
  console.log(
    JSON.stringify({
      padron: sample.vehicle.padron,
      family: sample.plan.family,
      maintenance_type: sample.plan.maintenance_type,
      items: sample.plan.items.length,
      writes: writes.length,
    }),
  );
} finally {
  await browser.close();
}
