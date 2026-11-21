import { afterEach, describe, expect, it } from 'vitest';
import { html } from 'lit';
import '../components/common/button';
import type { NhButton } from '../components/common/button';

describe('nh-button (§A)', () => {
  afterEach(() => {
    document.body.innerHTML = '';
  });

  it('renders into Light DOM (no shadowRoot) with default type="button" and secondary/md classes', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.label = 'Lưu nháp';
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const btn = el.querySelector('button');
    expect(btn).not.toBeNull();
    expect(btn?.getAttribute('type')).toBe('button');
    expect(btn?.classList.contains('nh-button')).toBe(true);
    expect(btn?.classList.contains('nh-button--secondary')).toBe(true);
    expect(btn?.classList.contains('nh-button--md')).toBe(true);
    expect(btn?.textContent?.trim()).toBe('Lưu nháp');
  });

  it('falls back to initial Light DOM textContent when label prop is omitted', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.textContent = 'Áp dụng';
    document.body.appendChild(el);
    await el.updateComplete;

    const btn = el.querySelector('button');
    expect(btn?.textContent?.trim()).toBe('Áp dụng');
  });

  it('applies variant and size modifier classes', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.variant = 'danger';
    el.size = 'sm';
    el.label = 'Xóa';
    document.body.appendChild(el);
    await el.updateComplete;

    const btn = el.querySelector('button');
    expect(btn?.classList.contains('nh-button--danger')).toBe(true);
    expect(btn?.classList.contains('nh-button--sm')).toBe(true);
  });

  it('dispatches bubbling nh-click when clicked and not disabled/loading', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.label = 'Chạy thử';
    document.body.appendChild(el);
    await el.updateComplete;

    let clicked = 0;
    document.body.addEventListener('nh-click', () => {
      clicked += 1;
    }, { once: true });

    el.querySelector('button')?.click();
    expect(clicked).toBe(1);
  });

  it('blocks nh-click when disabled', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.label = 'Khóa';
    el.disabled = true;
    document.body.appendChild(el);
    await el.updateComplete;

    const btn = el.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(true);

    let clicked = 0;
    el.addEventListener('nh-click', () => {
      clicked += 1;
    });
    btn.click();
    expect(clicked).toBe(0);
  });

  it('renders spinner with aria-hidden, sets aria-busy="true" and aria-disabled="true" (preserving focus), and blocks click when loading', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.label = 'Đang lưu';
    el.loading = true;
    document.body.appendChild(el);
    await el.updateComplete;

    const btn = el.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(false);
    expect(btn.getAttribute('aria-disabled')).toBe('true');
    expect(btn.getAttribute('aria-busy')).toBe('true');
    expect(btn.classList.contains('nh-button--loading')).toBe(true);

    const spinner = btn.querySelector('.nh-button__spinner');
    expect(spinner).not.toBeNull();
    expect(spinner?.getAttribute('aria-hidden')).toBe('true');

    let clicked = 0;
    el.addEventListener('nh-click', () => {
      clicked += 1;
    });
    btn.click();
    btn.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    btn.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', bubbles: true }));
    expect(clicked).toBe(0);
  });

  it('renders icon with aria-hidden="true" and supports iconOnly + ariaLabel', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.icon = html`<svg viewBox="0 0 24 24"><path d="M5 12h14"/></svg>`;
    el.iconOnly = true;
    el.ariaLabel = 'Đóng hộp thoại';
    document.body.appendChild(el);
    await el.updateComplete;

    const btn = el.querySelector('button') as HTMLButtonElement;
    expect(btn.classList.contains('nh-button--icon-only')).toBe(true);
    expect(btn.getAttribute('aria-label')).toBe('Đóng hộp thoại');

    const iconWrap = btn.querySelector('.nh-button__icon');
    expect(iconWrap).not.toBeNull();
    expect(iconWrap?.getAttribute('aria-hidden')).toBe('true');
  });

  it('passes through commandfor and command attributes for Invoker Commands', async () => {
    const el = document.createElement('nh-button') as NhButton;
    el.label = 'Mở';
    el.commandfor = 'my-dialog';
    el.command = 'show-modal';
    document.body.appendChild(el);
    await el.updateComplete;

    const btn = el.querySelector('button');
    expect(btn?.getAttribute('commandfor')).toBe('my-dialog');
    expect(btn?.getAttribute('command')).toBe('show-modal');
  });
});
