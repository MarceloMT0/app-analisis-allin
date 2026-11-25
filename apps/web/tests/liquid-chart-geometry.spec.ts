import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import {
  liquidChartBand,
  liquidChartKey,
  liquidChartScale,
  liquidPreviousValue,
  type LiquidChartPoint,
} from '../src/liquidChartGeometry';

function point(values: LiquidChartPoint['values'], noDistance = false): LiquidChartPoint {
  return { key: '', label: '', title: '', values, noDistance };
}

test('scale includes zero, signed values and centered single observations', () => {
  const empty = liquidChartScale([]);
  assert.equal(empty.max, 1);
  assert.equal(empty.min, 0);
  assert.equal(empty.y(0), 190);
  assert.equal(empty.y(1), 30);
  const single = liquidChartScale([point([null, 4, null])]);
  assert.equal(single.x(0), 355);
  assert.equal(single.max, 4);
  assert.equal(single.min, 0);
  const signed = liquidChartScale([point([-2, 2, 6]), point([2, null, 1]), point([3, 0, 1])]);
  assert.equal(signed.min, -2);
  assert.equal(signed.max, 6);
  assert.deepEqual([signed.x(0), signed.x(1), signed.x(2)], [55, 355, 655]);
  assert.deepEqual([signed.y(-2), signed.y(0), signed.y(6)], [190, 150, 30]);
});

test('pointer bands meet at midpoints and cover the full viewport', () => {
  const scale = liquidChartScale([point([2, 5, 8]), point([3, 6, 9]), point([4, 7, 10])]);
  const bands = [0, 1, 2].map((index) => liquidChartBand(index, 3, scale.x));
  assert.deepEqual(bands[0], { left: 0, width: (205 / 710) * 100, label: (55 / 205) * 100 });
  assert.deepEqual(bands[1], { left: (205 / 710) * 100, width: (300 / 710) * 100, label: 50 });
  assert.deepEqual(bands[2], {
    left: (505 / 710) * 100,
    width: (205 / 710) * 100,
    label: (150 / 205) * 100,
  });
});

test('missing distance breaks only the padron series and null references stay disconnected', () => {
  const points = [point([3, 0, null]), point([0, 6, 7], true), point([9, 8, 7]), point([4, 3, 2])];
  assert.equal(liquidPreviousValue(points, 0, 0), null);
  assert.equal(liquidPreviousValue(points, 1, 0), null);
  assert.equal(liquidPreviousValue(points, 2, 0), null);
  assert.equal(liquidPreviousValue(points, 3, 0), 9);
  assert.equal(liquidPreviousValue(points, 1, 1), 0);
  assert.equal(liquidPreviousValue(points, 2, 1), 6);
  assert.equal(liquidPreviousValue(points, 1, 2), null);
});

test('chart keyboard movement visits neighbours and boundaries', () => {
  assert.equal(liquidChartKey('ArrowRight', 2, 5), 3);
  assert.equal(liquidChartKey('ArrowRight', 4, 5), 4);
  assert.equal(liquidChartKey('ArrowLeft', 2, 5), 1);
  assert.equal(liquidChartKey('ArrowLeft', 0, 5), 0);
  assert.equal(liquidChartKey('Home', 2, 5), 0);
  assert.equal(liquidChartKey('End', 2, 5), 4);
  assert.equal(liquidChartKey('Enter', 2, 5), null);
});
