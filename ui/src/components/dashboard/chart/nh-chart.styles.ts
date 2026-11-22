export const chartStyles = `
nh-chart {
  display: block;
}

.nh-chart {
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
  position: relative;
}

.nh-chart__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.nh-chart__legend {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  font-size: 0.6875rem;
  color: var(--muted);
  flex-wrap: wrap;
}

.nh-chart__legend-item {
  display: inline-flex;
  align-items: center;
  gap: 0.3125rem;
}

.nh-chart__swatch {
  width: 0.875rem;
  height: 0.125rem;
  display: inline-block;
  border-radius: 1px;
}

.nh-chart__swatch--req { background: var(--accent); }
.nh-chart__swatch--err { border-top: 2px dashed var(--error); }
.nh-chart__swatch--cache { border-top: 2px dotted var(--success); }
.nh-chart__swatch--p95 { border-top: 2px dashed var(--warning); }

.nh-chart__tabs {
  display: inline-flex;
  gap: 0.25rem;
  padding: 0.1875rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-muted);
}

.nh-chart__tab {
  min-height: 1.75rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 0.6875rem;
  font-weight: 500;
  cursor: pointer;
}

.nh-chart__tab--active {
  background: var(--surface);
  color: var(--text);
  font-weight: 600;
  box-shadow: 0 1px 2px rgb(15 23 42 / 0.06);
}

.nh-chart__tab:focus-visible,
.nh-chart__band:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-chart__panels {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  position: relative;
}

.nh-chart__svg {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}

.nh-chart__grid {
  stroke: var(--border);
  stroke-width: 1;
}

.nh-chart__axis-label {
  fill: var(--muted);
  font-size: 10px;
  font-family: var(--font);
  font-variant-numeric: tabular-nums;
}

.nh-chart__line {
  fill: none;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.nh-chart__line--req { stroke: var(--accent); }
.nh-chart__line--err { stroke: var(--error); stroke-dasharray: 4 3; stroke-width: 1.75; }
.nh-chart__line--cache { stroke: var(--success); stroke-dasharray: 2 3; stroke-width: 1.75; }
.nh-chart__line--p50 { stroke: var(--accent); }
.nh-chart__line--p95 { stroke: var(--warning); stroke-dasharray: 4 3; stroke-width: 1.75; }

.nh-chart__crosshair {
  stroke: var(--muted);
  stroke-width: 1;
  stroke-dasharray: 2 2;
  pointer-events: none;
}

.nh-chart__dot {
  stroke: var(--surface);
  stroke-width: 1.5;
  pointer-events: none;
}

.nh-chart__band {
  fill: transparent;
  cursor: crosshair;
}

/* Exempt per UI-SPEC §3 / §AF: fixed high-contrast dark chart tooltip */
.nh-chart__tooltip {
  position: absolute;
  top: 0.375rem;
  z-index: 4;
  min-width: 11rem;
  padding: 0.5rem 0.625rem;
  border-radius: var(--radius-control);
  background: #0f172a;
  color: #e2e8f0;
  border: 1px solid #334155;
  font-size: 0.6875rem;
  line-height: 1.45;
  font-variant-numeric: tabular-nums;
  pointer-events: none;
  box-shadow: var(--shadow);
}

[data-theme="dark"] .nh-chart__tooltip {
  background: #1e293b;
  border-color: #334155;
  color: #e2e8f0;
}

.nh-chart__summary {
  margin: 0;
  font-size: 0.6875rem;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
`;
