(function () {
  "use strict";
  const { MODELS, state, applyModel, filterModels, icons } = window.NH;
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const esc = (value) => String(value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));

  const quick = $("#quickModels");
  const toggle = $("#toggleAllModels");
  const toggleLabel = $("#toggleAllLabel");
  const closeAll = $("#closeAllModels");
  const panel = $("#allModelsPanel");
  const search = $("#cSearch");
  const list = $("#cList");
  const count = $("#cCount");
  let expanded = false;
  let filtered = MODELS.slice();

  function renderQuick() {
    const recents = MODELS.filter((model) => model.recent && model.id !== state.currentId).slice(0, 3);
    if (!recents.length) {
      quick.innerHTML = '<span class="quick-empty">Chưa có model nào khác được dùng gần đây.</span>';
      return;
    }
    quick.innerHTML = recents.map((model) => `
      <button class="quick-model" type="button" data-id="${esc(model.id)}" title="${esc(model.name)} · ${esc(model.id)}" aria-label="Dùng ${esc(model.name)} cho leg OPR-2">
        <span class="model-mark" aria-hidden="true">${esc(model.glyph)}</span>
        <span>${esc(model.shortName || model.name)}</span>
      </button>`).join("");
  }

  function optionMarkup(model, index) {
    const selected = model.id === state.currentId;
    const focusable = selected || (index === 0 && !filtered.some((item) => item.id === state.currentId));
    return `
      <li class="c-option" role="option" id="c-opt-${index}" tabindex="${focusable ? "0" : "-1"}" aria-selected="${selected}" data-id="${esc(model.id)}">
        <span class="model-mark" aria-hidden="true">${esc(model.glyph)}</span>
        <span class="c-option__text">
          <span class="c-option__name">${esc(model.name)}${selected ? ' <span class="tag-current">Đang dùng</span>' : ""}</span>
          <span class="c-option__id">${esc(model.id)}</span>
        </span>
        <span class="opt-check" aria-hidden="true">${icons.check}</span>
      </li>`;
  }

  function updateCount() {
    count.textContent = search.value.trim()
      ? `${filtered.length}/${MODELS.length} model khớp`
      : `${MODELS.length} model · dữ liệu mẫu`;
  }

  function renderList() {
    if (!filtered.length) {
      list.innerHTML = `<li class="c-empty" role="presentation">Không tìm thấy model khớp “${esc(search.value.trim())}”.<br>Thử tên ngắn hơn hoặc model ID.</li>`;
      return;
    }
    list.innerHTML = filtered.map(optionMarkup).join("");
  }

  function setExpanded(next, focusSearch) {
    expanded = next;
    panel.hidden = !expanded;
    toggle.setAttribute("aria-expanded", String(expanded));
    toggleLabel.textContent = expanded ? "Thu gọn" : `Xem tất cả ${MODELS.length}`;
    if (expanded) {
      filtered = filterModels(search.value);
      renderList();
      updateCount();
      if (focusSearch) search.focus();
    } else {
      search.value = "";
      filtered = MODELS.slice();
      renderList();
      updateCount();
    }
  }

  function choose(id, restoreFocus) {
    const changed = applyModel(id);
    if (changed) {
      setExpanded(false);
      if (restoreFocus) toggle.focus();
    }
  }

  quick.addEventListener("click", (event) => {
    const button = event.target.closest(".quick-model");
    if (button) choose(button.dataset.id, true);
  });

  toggle.addEventListener("click", () => setExpanded(!expanded, !expanded));
  closeAll.addEventListener("click", () => {
    setExpanded(false);
    toggle.focus();
  });

  search.addEventListener("input", () => {
    filtered = filterModels(search.value);
    renderList();
    updateCount();
  });

  list.addEventListener("click", (event) => {
    const option = event.target.closest(".c-option");
    if (option) choose(option.dataset.id, true);
  });

  list.addEventListener("keydown", (event) => {
    const options = $$(".c-option", list);
    const current = options.indexOf(document.activeElement);
    if (event.key === "ArrowDown" || event.key === "ArrowUp" || event.key === "Home" || event.key === "End") {
      if (!options.length) return;
      event.preventDefault();
      let next = current < 0 ? 0 : current;
      if (event.key === "ArrowDown") next = Math.min(current + 1, options.length - 1);
      if (event.key === "ArrowUp") next = Math.max(current - 1, 0);
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = options.length - 1;
      options.forEach((option, index) => { option.tabIndex = index === next ? 0 : -1; });
      options[next].focus();
      options[next].scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter" || event.key === " ") {
      const option = event.target.closest(".c-option");
      if (!option) return;
      event.preventDefault();
      choose(option.dataset.id, true);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setExpanded(false);
      toggle.focus();
    }
  });

  document.addEventListener("nh:modelchange", () => {
    renderQuick();
    if (expanded) renderList();
  });
  document.addEventListener("pointerdown", (event) => {
    if (!expanded) return;
    if (!panel.contains(event.target) && !toggle.contains(event.target)) setExpanded(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && expanded) {
      setExpanded(false);
      toggle.focus();
    }
  });

  renderQuick();
  renderList();
  updateCount();
  if (new URLSearchParams(window.location.search).has("open")) setExpanded(true, false);
})();
