export const assignCellStyles = `
nh-assign-cell {
  display: block;
  min-width: 9rem;
}

.nh-assign-cell {
  display: flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-assign-cell__select {
  flex: 1;
  min-width: 0;
}

.nh-assign-cell__changed-dot {
  width: 0.4375rem;
  height: 0.4375rem;
  border-radius: 50%;
  background: var(--warning);
  flex-shrink: 0;
}
`;
