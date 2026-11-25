import { expect, test } from '@playwright/test';
import { evolutionLinePaths, plotEvolution } from '../src/analysisEvolutionPlot';

const months = [
  { month: '2026-01', outputs: 2, estimated_cost: 0 },
  { month: '2026-02', outputs: 3, estimated_cost: null },
  { month: '2026-03', outputs: 1, estimated_cost: 4 },
  { month: '2026-04', outputs: 4, estimated_cost: 8 },
];

test('cost plots keep a zero reading, break the line at missing costs and scale the bars', () => {
  const points = plotEvolution(months, 'cost');
  expect(evolutionLinePaths(points)).toEqual(['M125,160', 'M625,85 L875,10']);
  expect(points.map(({ height }) => height)).toEqual([1, 0, 50, 100]);
  expect(points.map(({ y }) => y)).toEqual([160, null, 85, 10]);
});

test('movement plots include every month and the empty plot has no paths', () => {
  const points = plotEvolution(months, 'outputs');
  expect(evolutionLinePaths(points)).toEqual(['M125,85 L375,47.5 L625,122.5 L875,10']);
  expect(points.map(({ height }) => height)).toEqual([50, 75, 25, 100]);
  expect(evolutionLinePaths(plotEvolution([], 'outputs'))).toEqual([]);
});
