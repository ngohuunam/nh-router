export const tagChipStyles = `
nh-tag-chip {
  display: inline-flex;
  max-width: 100%;
}

.nh-tag-chip__bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
}

.nh-tag-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.3125rem;
  min-height: 1.375rem;
  padding: 0.125rem 0.4375rem;
  border-radius: 9999px;
  border: 1px solid var(--border);
  background: var(--surface-muted);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 0.6875rem;
  font-weight: 500;
  line-height: 1.2;
}

.nh-tag-chip--clickable {
  cursor: pointer;
  transition:
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    background-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-tag-chip--clickable:hover {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-text);
}

.nh-tag-chip--clickable:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

@media (prefers-reduced-motion: reduce) {
  .nh-tag-chip--clickable {
    transition: none;
  }
}

.nh-tag-chip__dot {
  width: 0.4375rem;
  height: 0.4375rem;
  border-radius: 50%;
  flex-shrink: 0;
}

.nh-tag-chip__dot--0 { background: var(--accent); }
.nh-tag-chip__dot--1 { background: var(--success); }
.nh-tag-chip__dot--2 { background: var(--warning); }
.nh-tag-chip__dot--3 { background: var(--error); }
.nh-tag-chip__dot--4 { background: var(--chain-text-fg); }
.nh-tag-chip__dot--5 { background: var(--chain-vision-fg); }
.nh-tag-chip__dot--6 { background: var(--chain-image-fg); }
.nh-tag-chip__dot--7 { background: var(--chain-video-fg); }

.nh-tag-chip__remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1rem;
  height: 1rem;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}

.nh-tag-chip__remove:hover {
  background: var(--border);
  color: var(--text);
}

.nh-tag-chip__remove:focus-visible,
.nh-tag-chip__pick-item:focus-visible,
.nh-tag-chip__create-input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-tag-chip__picker {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  min-width: 13rem;
}

.nh-tag-chip__pick-list {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  max-height: 11rem;
  overflow-y: auto;
}

.nh-tag-chip__pick-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  width: 100%;
  padding: 0.375rem 0.5rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text);
  font-size: 0.75rem;
  text-align: left;
  cursor: pointer;
}

.nh-tag-chip__pick-item:hover {
  background: var(--surface-muted);
}

.nh-tag-chip__pick-left {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-tag-chip__create {
  display: flex;
  gap: 0.25rem;
  padding-top: 0.375rem;
  border-top: 1px solid var(--border);
}

.nh-tag-chip__create-input {
  flex: 1;
  min-width: 0;
  height: 1.875rem;
  padding: 0 0.5rem;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-size: 0.75rem;
}
`;
