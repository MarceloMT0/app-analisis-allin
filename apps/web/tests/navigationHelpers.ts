import type { Page } from '@playwright/test';

export function deferResponse() {
  let resolve!: () => void;
  const promise = new Promise<void>((release) => {
    resolve = release;
  });
  return { promise, resolve };
}

export async function openNavigation(page: Page) {
  const reveal = page.getByRole('button', { name: 'Abrir navegación', exact: true });
  if ((await reveal.isVisible()) && (await reveal.getAttribute('aria-expanded')) === 'false') {
    // A saved preference may leave desktop navigation collapsed.
    await reveal.focus();
    await reveal.press('Enter');
  }
}

export async function openView(page: Page, name: string) {
  await openNavigation(page);
  if (name === 'Planes por familia') {
    await page.goto('/app/mantenimiento/planes');
    return;
  }
  if (name === 'Importar archivos') {
    await page.goto('/app/datos/importaciones');
    return;
  }
  if (name === 'Salidas por componente') {
    await page.goto('/app/datos/salidas?view=componente');
    return;
  }
  const toggle = page.getByRole('button', { name: 'Menú de Allin', exact: true });
  if ((await toggle.isVisible()) && (await toggle.getAttribute('aria-expanded')) === 'false') {
    await toggle.click();
  }
  const aliases: Record<string, string> = {
    'Componentes en flota': 'Estado de piezas',
    'Componentes críticos': 'Comparar críticos',
    'Componentes controlados': 'Componentes',
    'Planes por familia': 'Planes preventivos',
    'Importar archivos': 'Importaciones',
    'Resumen de salidas': 'Panel de análisis',
    'Salidas por componente': 'Salidas ERP',
    'Salidas repetidas': 'Repeticiones',
  };
  await page
    .getByRole('navigation', { name: /^Vistas de / })
    .getByRole('link', { name: aliases[name] || name, exact: true })
    .click();
}
