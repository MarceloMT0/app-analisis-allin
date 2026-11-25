import {
  formatLiquidChartNumber,
  isLiquidPointWithoutDistance,
  liquidChartSeries,
  liquidPreviousValue,
  type liquidChartScale,
  type LiquidChartPoint,
} from './liquidChartGeometry';

type ChartScale = ReturnType<typeof liquidChartScale>;

function ChartMark({
  items,
  index,
  series,
  emphasized,
  scale,
}: {
  items: LiquidChartPoint[];
  index: number;
  series: number;
  emphasized: boolean;
  scale: ChartScale;
}) {
  const point = items[index];
  const value = point.values[series];
  if (value === null) return null;
  const { x, y } = scale;
  const color = liquidChartSeries[series].color;
  const noDistance = isLiquidPointWithoutDistance(point, series);
  const previous = liquidPreviousValue(items, index, series);
  return (
    <g>
      {previous !== null && (
        <line
          x1={x(index - 1)}
          y1={y(previous)}
          x2={x(index)}
          y2={y(value)}
          stroke={color}
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
        />
      )}
      <circle
        cx={x(index)}
        cy={y(value)}
        r={emphasized ? 6 : 4}
        fill={noDistance ? 'var(--surface, white)' : color}
        stroke={emphasized && !noDistance ? 'white' : color}
        strokeWidth={noDistance || emphasized ? 2 : 0}
        vectorEffect="non-scaling-stroke"
      />
    </g>
  );
}

export function LiquidChartPlot({
  items,
  scale,
  highlighted,
  daily,
}: {
  items: LiquidChartPoint[];
  scale: ChartScale;
  highlighted: number;
  daily: boolean;
}) {
  const { x, y, min, max } = scale;
  return (
    <svg
      viewBox="0 0 710 230"
      role="img"
      aria-label={`Evolución ${daily ? 'diaria' : 'mensual'} del padrón, su familia y la flota`}
    >
      <text x="2" y="30">
        {formatLiquidChartNumber(max)}
      </text>
      <text x="25" y={y(0) + 4}>
        0
      </text>
      {min < 0 && (
        <text x="2" y="194">
          {formatLiquidChartNumber(min)}
        </text>
      )}
      <line x1="55" y1={y(0)} x2="655" y2={y(0)} stroke="currentColor" opacity=".2" />
      {highlighted >= 0 && (
        <line
          className="liquid-chart-guide"
          x1={x(highlighted)}
          x2={x(highlighted)}
          y1="20"
          y2="190"
          stroke="currentColor"
          strokeDasharray="4 3"
          vectorEffect="non-scaling-stroke"
        />
      )}
      {liquidChartSeries.map(({ name }, series) => (
        <g key={name}>
          {items.map((item, index) => (
            <ChartMark
              key={item.key}
              items={items}
              index={index}
              series={series}
              emphasized={highlighted === index}
              scale={scale}
            />
          ))}
        </g>
      ))}
    </svg>
  );
}
