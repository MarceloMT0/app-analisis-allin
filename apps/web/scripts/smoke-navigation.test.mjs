import assert from 'node:assert/strict';
import test from 'node:test';
import { openView } from './smoke-navigation.mjs';

function sidebar({ mobile = false, collapsed = false, area = 'Flota', menuOpen = false } = {}) {
  const actions = [];
  const views = { Flota: ['Estado de piezas'], Datos: ['Salidas ERP', 'Importaciones'] };
  const visible = () => !collapsed && (!mobile || menuOpen);

  function item(name, shown, attributes, activate) {
    let focused = false;
    return {
      async isVisible() {
        return shown();
      },
      async getAttribute(key) {
        assert.ok(shown(), name);
        return attributes()[key] ?? null;
      },
      async focus() {
        assert.ok(shown(), name);
        focused = true;
      },
      async press(key) {
        assert.equal(key, 'Enter');
        assert.ok(focused && shown(), name);
        actions.push(name);
        activate();
      },
    };
  }

  const nav = {
    getByRole(role, { name, exact }) {
      assert.equal(exact, true);
      if (role === 'link') {
        assert.ok(name in views, name);
        return item(
          name,
          visible,
          () => ({ 'aria-current': area === name ? 'page' : null }),
          () => {
            area = name;
            menuOpen = false;
          },
        );
      }
      assert.equal(role, 'navigation');
      assert.equal(name, `Vistas de ${area}`);
      return {
        getByRole(role, { name, exact }) {
          assert.equal(role, 'link');
          assert.equal(exact, true);
          assert.ok(views[area].includes(name), name);
          return item(
            name,
            visible,
            () => ({}),
            () => (menuOpen = false),
          );
        },
      };
    },
  };

  const page = {
    getByRole(role, { name, exact }) {
      if (role === 'navigation') {
        assert.equal(name, 'Áreas de Allin');
        assert.equal(exact, true);
        return nav;
      }
      assert.equal(role, 'button');
      if (name === 'Abrir navegación') {
        return item(
          name,
          () => !mobile && collapsed,
          () => ({ 'aria-expanded': 'false' }),
          () => {
            collapsed = false;
          },
        );
      }
      assert.equal(name, 'Menú de Allin');
      assert.equal(exact, true);
      return item(
        name,
        () => mobile,
        () => ({ 'aria-expanded': String(menuOpen) }),
        () => {
          menuOpen = !menuOpen;
        },
      );
    },
  };

  return { page, actions };
}

test('reveals a collapsed desktop sidebar and keeps the active area', async () => {
  const { page, actions } = sidebar({ collapsed: true });
  await openView(page, 'Flota', 'Estado de piezas');
  assert.deepEqual(actions, ['Abrir navegación', 'Estado de piezas']);
});

test('reopens the mobile menu after changing to another area', async () => {
  const { page, actions } = sidebar({ mobile: true });
  await openView(page, 'Datos', 'Importaciones');
  assert.deepEqual(actions, ['Menú de Allin', 'Datos', 'Menú de Allin', 'Importaciones']);
});

test('uses the current mobile area without closing an already open menu', async () => {
  const { page, actions } = sidebar({ mobile: true, area: 'Datos', menuOpen: true });
  await openView(page, 'Datos', 'Salidas ERP');
  assert.deepEqual(actions, ['Salidas ERP']);
});
