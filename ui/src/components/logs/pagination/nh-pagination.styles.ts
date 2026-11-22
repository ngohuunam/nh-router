export const paginationStyles = `
nh-pagination {
  display: block;
}

.nh-pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
  padding: 0.625rem 0;
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.nh-pagination__left,
.nh-pagination__right {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  flex-wrap: wrap;
}

.nh-pagination__total {
  font-variant-numeric: tabular-nums;
  font-weight: 500;
}

.nh-pagination__nav {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}

.nh-pagination__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 2rem;
  height: 2rem;
  padding: 0 0.5rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
}

.nh-pagination__btn:hover:not(:disabled) {
  background: var(--surface-muted);
  color: var(--text);
}

.nh-pagination__btn[aria-current="page"] {
  background: var(--accent-fill);
  border-color: var(--accent-fill);
  color: #ffffff;
  font-weight: 600;
}

.nh-pagination__btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.nh-pagination__btn:focus-visible,
.nh-pagination__jump-input:focus-visible,
.nh-pagination__new-pill:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-pagination__ellipsis {
  padding: 0 0.25rem;
  color: var(--muted);
}

.nh-pagination__jump {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-pagination__jump-input {
  width: 3.5rem;
  height: 2rem;
  padding: 0 0.375rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.nh-pagination__new-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-height: 1.875rem;
  padding: 0 0.625rem;
  border-radius: 9999px;
  border: 1px solid var(--info-border);
  background: var(--accent-soft);
  color: var(--accent-strong);
  font-size: 0.6875rem;
  font-weight: 600;
  cursor: pointer;
}

@media (max-width: 639px) {
  .nh-pagination {
    flex-direction: column;
    align-items: stretch;
  }

  .nh-pagination__left,
  .nh-pagination__right {
    justify-content: space-between;
  }

  .nh-pagination__btn,
  .nh-pagination__new-pill {
    min-width: 2.75rem;
    min-height: 2.75rem;
  }
}
`;
