import { test as base } from '@playwright/test';
export { expect, type Page } from '@playwright/test';

export const test = base.extend<{ officeSession: void }>({
  officeSession: [
    async ({ page }, use) => {
      await page.route('**/auth/me', (route) =>
        route.fulfill({ json: { enabled: false, role: 'admin' } }),
      );
      await page.route('**/alertas/resumen', (route) =>
        route.fulfill({
          json: {
            available: false,
            calculation_id: null,
            batch_key: 'QA',
            status: 'Pendiente de cálculo',
          },
        }),
      );
      await use();
    },
    { auto: true },
  ],
});
