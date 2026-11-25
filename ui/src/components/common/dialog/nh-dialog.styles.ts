export const nhDialogStyles = /* css */ `
dialog.nh-dialog {
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  padding: 1.25rem;
  background: var(--surface);
  color: var(--text);
  box-shadow: var(--shadow);
  inline-size: calc(100vw - 2rem);
  /* Kích thước đặt tường minh KHÔNG gate [open]: khi tắt dialog, attribute [open]
     mất ngay trong khi transition exit (allow-discrete display) vẫn chạy ~120ms —
     nếu gate thì max-inline-size/max-block-size mất trước, khung giãn gần full
     màn hình rồi mới ẩn (bug đo 2026-11-21: 549px → 1211px lúc tắt). */
  max-inline-size: min(560px, calc(100vw - 2rem));
  max-block-size: calc(100dvh - 2rem);
  flex-direction: column;
  gap: 1rem;
  overscroll-behavior: contain;
}

dialog.nh-dialog--wide {
  max-inline-size: min(720px, calc(100vw - 2rem));
}

dialog.nh-dialog[open] {
  display: flex;
}

/* Scrim cố định theo COMPONENTS.md §H — giá trị literal, không có token */
dialog.nh-dialog::backdrop {
  background: rgba(15, 23, 42, 0.5);
}

.nh-dialog__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.nh-dialog__header .nh-dialog__title {
  min-width: 0;
  overflow-wrap: anywhere;
}

.nh-dialog__header-actions {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  flex-shrink: 0;
}

.nh-dialog__title {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  color: var(--text);
}

.nh-dialog__body {
  min-block-size: 0;
  padding: 0.125rem;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.nh-dialog__footer {
  display: flex;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 0.5rem;
}
`;
