import {
  BarChart,
  Bar,
  LineChart,
  Line,
  PieChart,
  Pie,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  Cell,
} from "recharts";

interface ShowChartProps {
  chartType: "bar" | "line" | "pie" | "area";
  title?: string;
  xLabel?: string;
  yLabel?: string;
  data: Array<Record<string, unknown>>;
  series: string[];
  colors?: string[];
}

const DEFAULT_COLORS = [
  "#6366f1",
  "#f59e0b",
  "#10b981",
  "#ef4444",
  "#3b82f6",
  "#8b5cf6",
  "#ec4899",
  "#14b8a6",
];

const RADIAN = Math.PI / 180;

function renderPieLabel({
  cx,
  cy,
  midAngle,
  innerRadius,
  outerRadius,
  percent,
}: {
  cx: number;
  cy: number;
  midAngle: number;
  innerRadius: number;
  outerRadius: number;
  percent: number;
}) {
  const radius = innerRadius + (outerRadius - innerRadius) * 0.5;
  const x = cx + radius * Math.cos(-midAngle * RADIAN);
  const y = cy + radius * Math.sin(-midAngle * RADIAN);
  if (percent < 0.05) return null;
  return (
    <text
      x={x}
      y={y}
      fill="#fff"
      textAnchor="middle"
      dominantBaseline="central"
      fontSize={12}
      fontWeight={600}
    >
      {`${(percent * 100).toFixed(0)}%`}
    </text>
  );
}

export default function ShowChartView({
  chartType,
  title,
  xLabel,
  yLabel,
  data,
  series,
  colors,
}: ShowChartProps) {
  const palette = colors && colors.length > 0 ? colors : DEFAULT_COLORS;
  const showLegend = series.length > 1;

  const chartTypeLabel =
    chartType === "bar"
      ? "Bar"
      : chartType === "line"
        ? "Line"
        : chartType === "pie"
          ? "Pie"
          : "Area";

  if (chartType === "pie") {
    const dataKey = series[0] || "value";
    return (
      <div className="show-chart">
        {title && <div className="show-chart-title">{title}</div>}
        <div className="show-chart-wrapper">
          <ResponsiveContainer width="100%" height={300}>
            <PieChart>
              <Pie
                data={data}
                dataKey={dataKey}
                nameKey="name"
                cx="50%"
                cy="50%"
                outerRadius={100}
                label={renderPieLabel}
                labelLine={false}
              >
                {data.map((_, i) => (
                  <Cell
                    key={i}
                    fill={palette[i % palette.length]}
                  />
                ))}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </div>
        <div className="show-chart-footer">
          {chartTypeLabel} chart &middot; {data.length} data point
          {data.length !== 1 ? "s" : ""}
        </div>
      </div>
    );
  }

  // Cartesian charts: bar, line, area
  const ChartComponent =
    chartType === "bar"
      ? BarChart
      : chartType === "line"
        ? LineChart
        : AreaChart;

  return (
    <div className="show-chart">
      {title && <div className="show-chart-title">{title}</div>}
      <div className="show-chart-wrapper">
        <ResponsiveContainer width="100%" height={300}>
          <ChartComponent data={data}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis
              dataKey="name"
              label={
                xLabel
                  ? { value: xLabel, position: "insideBottom", offset: -5 }
                  : undefined
              }
            />
            <YAxis
              label={
                yLabel
                  ? {
                      value: yLabel,
                      angle: -90,
                      position: "insideLeft",
                    }
                  : undefined
              }
            />
            <Tooltip />
            {showLegend && <Legend />}
            {series.map((key, i) => {
              const color = palette[i % palette.length];
              if (chartType === "bar") {
                return <Bar key={key} dataKey={key} fill={color} />;
              }
              if (chartType === "line") {
                return (
                  <Line
                    key={key}
                    type="monotone"
                    dataKey={key}
                    stroke={color}
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                );
              }
              // area
              return (
                <Area
                  key={key}
                  type="monotone"
                  dataKey={key}
                  fill={color}
                  stroke={color}
                  fillOpacity={0.3}
                />
              );
            })}
          </ChartComponent>
        </ResponsiveContainer>
      </div>
      <div className="show-chart-footer">
        {chartTypeLabel} chart &middot; {data.length} data point
        {data.length !== 1 ? "s" : ""}
      </div>
    </div>
  );
}
