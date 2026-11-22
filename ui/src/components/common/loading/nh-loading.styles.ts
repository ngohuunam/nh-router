export const nhLoadingStyles = /* css */ `
.nh-loading {
  display: block;
}

.nh-loading__sr {
  position: absolute;
  inline-size: 1px;
  block-size: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

.nh-loading__skeleton-group {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.nh-loading__box {
  background: var(--surface-muted);
  border-radius: var(--radius-control, 8px);
}

.nh-loading__box--kpi {
  min-block-size: 6rem;
  border-radius: var(--radius-card, 14px);
}

.nh-loading__box--chart {
  min-block-size: 15rem;
  border-radius: var(--radius-inner, 10px);
}

.nh-loading__box--table-row {
  min-block-size: 2.5rem;
}

.nh-loading__box--leg-card {
  inline-size: 9.875rem;
  min-block-size: 4rem;
  border-radius: var(--radius-inner, 10px);
}

.nh-loading__box--text {
  min-block-size: 0.875rem;
  inline-size: 100%;
}

.nh-loading__box--short {
  inline-size: 62%;
}

.nh-loading__progress-wrap {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.nh-loading__progress-label {
  font-size: 0.75rem;
  color: var(--muted);
}

.nh-loading__progress {
  appearance: none;
  -webkit-appearance: none;
  border: 0 solid;
  overflow: clip;
  inline-size: 100%;
  block-size: 0.25rem;
  border-radius: 9999px;
  background: var(--surface-muted);
  container-type: inline-size;
  --nh-progress-indet-dur: 1.5s;
}

.nh-loading__progress::-webkit-progress-bar {
  background: transparent;
}

.nh-loading__progress::-webkit-progress-value {
  background: var(--accent-fill);
  border-radius: 9999px;
  transition: inline-size var(--dur-base, 200ms) var(--ease-standard, ease);
}

.nh-loading__progress::-moz-progress-bar {
  background: var(--accent-fill);
  border-radius: 9999px;
  transition: inline-size var(--dur-base, 200ms) var(--ease-standard, ease);
}

.nh-loading__progress:indeterminate::-webkit-progress-value {
  animation: nh-loading-indeterminate var(--nh-progress-indet-dur) infinite linear;
}

.nh-loading__progress:indeterminate::-moz-progress-bar {
  animation: nh-loading-indeterminate var(--nh-progress-indet-dur) infinite linear;
}

@keyframes nh-loading-indeterminate {
  from, to {
    inline-size: 32%;
    margin-right: auto;
  }
  from {
    translate: -100%;
  }
  to {
    translate: 100cqi;
  }
}

.nh-loading__error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
  padding: 0.75rem 1rem;
  border: 1px solid var(--error-border);
  border-radius: var(--radius-inner, 10px);
  background: var(--error-bg);
  color: var(--error-strong);
  font-size: 0.8125rem;
}

.nh-loading__error-text {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  font-weight: 500;
}

@media (prefers-reduced-motion: reduce) {
  .nh-loading__progress {
    --nh-progress-indet-dur: 8s;
  }
}

@media (forced-colors: active) {
  .nh-loading__box {
    border: 1px solid CanvasText;
  }
  .nh-loading__progress {
    border: 1px solid CanvasText;
  }
  .nh-loading__progress::-webkit-progress-value {
    background: Highlight;
  }
  .nh-loading__progress::-moz-progress-bar {
    background: Highlight;
  }
}
`;
