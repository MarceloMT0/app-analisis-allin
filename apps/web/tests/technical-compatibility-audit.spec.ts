import { expect, test } from './officeFixture';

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
    writes.push({ path: new URL(request.url()).pathname, body: request.postDataJSON() });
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
  await label.fill('alias existente');
  await save.click();
  await expect(label).toHaveValue('');
  expect(writes[1]).toEqual({
    path: '/ficha/catalogo-tecnico/alias',
    body: {
      attribute: 'engine_make',
      label: 'alias existente',
      value_id: 'known-engine',
      expected_version: 3,
    },
  });
});
