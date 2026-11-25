type EvolutionDatum = {
  month: string;
  estimated_cost: number | null;
  outputs: number;
};

export type EvolutionPlotPoint<T extends EvolutionDatum = EvolutionDatum> = {
  datum: T;
  x: number;
  y: number | null;
  height: number;
};

export function plotEvolution<T extends EvolutionDatum>(data: T[], metric: string) {
  const field = metric === 'cost' ? 'estimated_cost' : 'outputs';
  let max = 1;
  for (const item of data) max = Math.max(max, item[field] || 0);
  return data.map((datum, index): EvolutionPlotPoint<T> => {
    const value = datum[field];
    const x = ((index + 0.5) / data.length) * 1000;
    if (value == null) return { datum, x, y: null, height: 0 };
    const scale = value / max;
    return { datum, x, y: 160 - scale * 150, height: Math.max(1, scale * 100) };
  });
}

export function evolutionLinePaths(points: EvolutionPlotPoint[]) {
  const paths: string[] = [];
  let current = '';
  for (const { x, y } of points) {
    if (y == null) {
      if (current) paths.push(current);
      current = '';
      continue;
    }
    current += `${current ? ' L' : 'M'}${x},${y}`;
  }
  if (current) paths.push(current);
  return paths;
}
