export const nhBadgeStyles = `
.nh-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  min-block-size: 1.375rem;
  padding-inline: 0.625rem;
  padding-block: 0.125rem;
  border-radius: 9999px;
  font-family: inherit;
  font-size: 0.6875rem;
  font-weight: 600;
  line-height: 1.2;
  white-space: nowrap;
  vertical-align: middle;
}

.nh-badge--sm {
  min-block-size: 1.25rem;
  padding-inline: 0.5rem;
  font-size: 0.625rem;
}

.nh-badge--xs {
  min-block-size: 1.125rem;
  padding-inline: 0.4375rem;
  font-size: 0.625rem;
}

.nh-badge--countdown {
  font-variant-numeric: tabular-nums;
}

.nh-badge__dot {
  inline-size: 0.375rem;
  block-size: 0.375rem;
  border-radius: 50%;
  flex-shrink: 0;
  background-color: currentColor;
}

.nh-badge__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 0.6875rem;
  block-size: 0.6875rem;
  flex-shrink: 0;
}

.nh-badge__icon svg {
  inline-size: 0.6875rem;
  block-size: 0.6875rem;
}

.nh-badge--success {
  background-color: color-mix(in oklab, var(--success) 10%, var(--surface));
  color: var(--success);
}

.nh-badge--error {
  background-color: var(--error-bg);
  color: var(--error-strong);
}

.nh-badge--warning {
  background-color: var(--warning-bg);
  color: var(--warning-strong);
}

.nh-badge--cache {
  background-color: var(--cache-bg);
  color: var(--cache);
}

.nh-badge--info {
  background-color: var(--info-bg);
  color: var(--info-text);
}

.nh-badge--neutral {
  background-color: var(--surface-muted);
  color: var(--muted);
}

.nh-badge--chain-text {
  background-color: var(--chain-text-bg);
  color: var(--chain-text-fg);
}

.nh-badge--chain-vision {
  background-color: var(--chain-vision-bg);
  color: var(--chain-vision-fg);
}

.nh-badge--chain-image {
  background-color: var(--chain-image-bg);
  color: var(--chain-image-fg);
}

.nh-badge--chain-video {
  background-color: var(--chain-video-bg);
  color: var(--chain-video-fg);
}

@media (forced-colors: active) {
  .nh-badge {
    border: 1px solid CanvasText;
  }

  .nh-badge__dot {
    background-color: CanvasText;
    forced-color-adjust: none;
  }
}
`;
