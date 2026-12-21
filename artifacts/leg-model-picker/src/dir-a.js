(function () {
  "use strict";
  const { state, byId, applyModel, filterModels, icons } = window.NH;
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const esc = (value) => String(value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));

  const trigger = $("#modelTrigger");
  const picker = $("#modelPicker");
  const input = $("#modelSearch");
  const list = $("#modelListbox");
  const count = $("#pickerCount");
  const closeButton = $("#pickerClose");
  let open = false;
  let filtered = [];
  let activeIndex = 0;

  function optionMarkup(model, index) {
    const selected = model.id === state.currentId;
    return `
      <li class="picker-option${index === activeIndex ? " is-active" : ""}" role="option" id="model-opt-${index}" data-id="${esc(model.id)}" data-index="${index}" aria-selected="${selected}">
        <span class="model-mark" aria-hidden="true">${esc(model.glyph)}</span>
        <span class="picker-option__main">
          <span class="picker-option__name">${esc(model.name)}${selected ? ' <span class="tag-current">Đang dùng</span>' : ""}</span>
          <span class="picker-option__id">${esc(model.id)}</span>
        </span>
        <span class="opt-check" aria-hidden="true">${icons.check}</span>
      </li>`;
  }

  function renderList() {
    activeIndex = Math.max(0, Math.min(activeIndex, filtered.length - 1));
    if (!filtered.length) {
      list.innerHTML = `<li class="picker-empty" role="presentation">Không tìm thấy model khớp “${esc(input.value.trim())}”.<br>Thử tên ngắn hơn hoặc model ID.</li>`;
      input.removeAttribute("aria-activedescendant");
      return;
    }
    list.innerHTML = filtered.map(optionMarkup).join("");
    input.setAttribute("aria-activedescendant", `model-opt-${activeIndex}`);
  }

  function updateActive(scroll) {
    $$(".picker-option", list).forEach((option, index) => {
      option.classList.toggle("is-active", index === activeIndex);
    });
    if (!filtered.length) return;
    input.setAttribute("aria-activedescendant", `model-opt-${activeIndex}`);
    if (scroll) {
      const active = list.querySelector(".is-active");
      if (active) active.scrollIntoView({ block: "nearest" });
    }
  }

  function updateCount() {
    count.textContent = input.value.trim()
      ? `${filtered.length}/${window.NH.MODELS.length} model khớp · dữ liệu mẫu`
      : `${window.NH.MODELS.length} model · dữ liệu mẫu`;
  }

  function openPicker(focusInput) {
    open = true;
    trigger.setAttribute("aria-expanded", "true");
    picker.hidden = false;
    input.value = "";
    filtered = filterModels("");
    activeIndex = Math.max(0, filtered.findIndex((model) => model.id === state.currentId));
    renderList();
    updateCount();
    if (focusInput) input.focus();
  }

  function closePicker(restoreFocus) {
    if (!open) return;
    open = false;
    trigger.setAttribute("aria-expanded", "false");
    picker.hidden = true;
    if (restoreFocus) trigger.focus();
  }

  function choose(id) {
    if (!byId(id)) return;
    const changed = applyModel(id);
    closePicker(true);
    if (!changed && id === state.currentId) trigger.focus();
  }

  trigger.addEventListener("click", () => {
    if (open) closePicker(true);
    else openPicker(true);
  });
  closeButton.addEventListener("click", () => closePicker(true));

  input.addEventListener("input", () => {
    filtered = filterModels(input.value);
    activeIndex = 0;
    renderList();
    updateCount();
    input.setAttribute("aria-expanded", "true");
  });

  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      activeIndex = Math.min(activeIndex + 1, Math.max(0, filtered.length - 1));
      updateActive(true);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      activeIndex = Math.max(activeIndex - 1, 0);
      updateActive(true);
    } else if (event.key === "Home") {
      event.preventDefault();
      activeIndex = 0;
      updateActive(true);
    } else if (event.key === "End") {
      event.preventDefault();
      activeIndex = Math.max(0, filtered.length - 1);
      updateActive(true);
    } else if (event.key === "Enter") {
      if (!filtered.length) return;
      event.preventDefault();
      choose(filtered[activeIndex].id);
    } else if (event.key === "Escape") {
      event.preventDefault();
      closePicker(true);
    }
  });

  list.addEventListener("click", (event) => {
    const option = event.target.closest(".picker-option");
    if (option) choose(option.dataset.id);
  });
  list.addEventListener("pointermove", (event) => {
    const option = event.target.closest(".picker-option");
    if (!option) return;
    const index = Number(option.dataset.index);
    if (Number.isInteger(index) && index !== activeIndex) {
      activeIndex = index;
      updateActive(false);
    }
  });

  picker.addEventListener("focusout", () => {
    window.setTimeout(() => {
      if (!open) return;
      const active = document.activeElement;
      if (active !== trigger && !picker.contains(active)) closePicker(false);
    }, 0);
  });

  document.addEventListener("pointerdown", (event) => {
    if (!open) return;
    if (!picker.contains(event.target) && !trigger.contains(event.target)) closePicker(false);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "/" || open) return;
    const target = event.target;
    const typing = target instanceof HTMLElement && (target.matches("input, textarea, select") || target.isContentEditable);
    if (typing) return;
    event.preventDefault();
    openPicker(true);
  });

  if (new URLSearchParams(window.location.search).has("open")) openPicker(false);
})();
