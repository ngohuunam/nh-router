export interface NhChartPoint {
  ts?: number;
  label: string;
  requests: number;
  errors: number;
  cachePct: number;
  p50Ms?: number;
  p95Ms?: number;
  inputTok?: number;
  outputTok?: number;
  cacheReadTok?: number;
}

export interface ChartGeometryConfig {
  width: number;
  height: number;
  padLeft: number;
  padRight: number;
  padTop: number;
  padBottom: number;
}

export const TOP_CHART_GEO: ChartGeometryConfig = {
  width: 640,
  height: 148,
  padLeft: 42,
  padRight: 42,
  padTop: 10,
  padBottom: 18,
};

export const BOTTOM_CHART_GEO: ChartGeometryConfig = {
  width: 640,
  height: 104,
  padLeft: 42,
  padRight: 42,
  padTop: 8,
  padBottom: 22,
};

export function xForIndex(index: number, count: number, geo: ChartGeometryConfig): number {
  const usable = geo.width - geo.padLeft - geo.padRight;
  if (count <= 1) return geo.padLeft + usable / 2;
  return geo.padLeft + (index / (count - 1)) * usable;
}

export function yForValue(val: number, maxVal: number, geo: ChartGeometryConfig): number {
  const safeMax = maxVal > 0 ? maxVal : 1;
  const usable = geo.height - geo.padTop - geo.padBottom;
  const clamped = Math.max(0, Math.min(safeMax, val));
  return geo.padTop + usable - (clamped / safeMax) * usable;
}

export function buildPolylinePath(
  values: number[],
  maxVal: number,
  geo: ChartGeometryConfig,
): string {
  if (values.length === 0) return "";
  return values
    .map((v, i) => `${i === 0 ? "M" : "L"}${xForIndex(i, values.length, geo).toFixed(1)},${yForValue(v, maxVal, geo).toFixed(1)}`)
    .join(" ");
}

export function niceCeiling(val: number): number {
  if (val <= 0) return 10;
  const exp = Math.pow(10, Math.floor(Math.log10(val)));
  const norm = val / exp;
  if (norm <= 1.2) return Math.ceil(1.2 * exp);
  if (norm <= 2) return 2 * exp;
  if (norm <= 5) return 5 * exp;
  return 10 * exp;
}
