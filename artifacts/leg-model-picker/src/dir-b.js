(function () {
  "use strict";
  const { MODELS, state, byId, applyModel, filterModels, icons } = window.NH;
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const esc = (value) => String(value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));

  const dialog = $("#modelDialog");
  const openButton = $("#openModelDialog");
  const closeButton = $("#dialogClose");
  const cancelButton = $("#dialogCancel");
  const applyButton = $("#dialogApply");
  const search = $("#dialogSearch");
  const list = $("#dialogList");
  const count = $("#dialogCount");
  const hint = $("#dialogHint");
  let previewId = state.currentId;
  let filtered = MODELS.slice();

  function optionMarkup(model, index) {
    const checked = model.id === previewId;
    return `
      <button class="dialog-option" type="button" role="radio" aria-checked="${checked}" data-id="${esc(model.id)}" data-index="${index}" tabindex="${checked || (!filtered.some((m) => m.id === previewId) && index === 0) ? "0" : "-1"}">
        <span class="model-mark" aria-hidden="true">${esc(model.glyph)}</span>
        <span class="dialog-option__text">
          <span class="dialog-option__name">${esc(model.name)}${model.id === state.currentId ? ' <span class="tag-current">Đang dùng</span>' : ""}</span>
          <span class="dialog-option__id">${esc(model.id)}</span>
        </span>
        <span class="dialog-option__check" aria-hidden="true">${icons.check}</span>
      </button>`;
  }

  function paintDetail() {
    const model = byId(previewId) || byId(state.currentId);
    const current = byId(state.currentId);
    $("#detailMark").textContent = model.glyph;
    $("#detailName").textContent = model.name;
    $("#detailFamily").textContent = model.family;
    $("#detailId").textContent = model.id;
    $("#detailOldId").textContent = current.id;
    $("#detailNewId").textContent = model.id;
    $("#detailState").textContent = model.id === state.currentId ? "Đang dùng cho leg này" : "Sẽ dùng sau khi áp dụng";
    const same = model.id === state.currentId;
    applyButton.disabled = same;
    hint.textContent = same
      ? "Chọn một model khác để xem thay đổi."
      : `Đã chọn ${model.name}. Chưa áp dụng cho đến khi bấm “Dùng model này”.`;
  }

  function renderList() {
    if (!filtered.length) {
      list.innerHTML = `<p class="dialog-empty">Không tìm thấy model khớp “${esc(search.value.trim())}”.<br>Thử tên ngắn hơn, hãng hoặc model ID.</p>`;
      count.textContent = `0/${MODELS.length} model khớp`;
      return;
    }
    list.innerHTML = filtered.map(optionMarkup).join("");
    count.textContent = search.value.trim()
      ? `${filtered.length}/${MODELS.length} model khớp`
      : `${MODELS.length} model · dữ liệu mẫu`;
  }

  function selectPreview(id) {
    if (!byId(id)) return;
    const hadFocusInList = list.contains(document.activeElement);
    previewId = id;
    renderList();
    paintDetail();
    if (hadFocusInList) {
      const option = $$(".dialog-option", list).find((item) => item.dataset.id === id);
      if (option) option.focus();
    }
  }

  function resetDialog() {
    previewId = state.currentId;
    search.value = "";
    filtered = MODELS.slice();
    renderList();
    paintDetail();
  }

  function openDialog() {
    if (dialog.open) return;
    resetDialog();
    dialog.showModal();
  }

  openButton.addEventListener("click", openDialog);
  closeButton.addEventListener("click", () => dialog.close("cancel"));
  cancelButton.addEventListener("click", () => dialog.close("cancel"));
  applyButton.addEventListener("click", () => {
    if (previewId === state.currentId) return;
    const next = previewId;
    dialog.close("apply");
    applyModel(next);
  });

  search.addEventListener("input", () => {
    filtered = filterModels(search.value);
    renderList();
  });

  list.addEventListener("click", (event) => {
    const option = event.target.closest(".dialog-option");
    if (option) selectPreview(option.dataset.id);
  });
  list.addEventListener("keydown", (event) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    const options = $$(".dialog-option", list);
    if (!options.length) return;
    const index = options.indexOf(document.activeElement);
    let next = index < 0 ? 0 : index;
    if (event.key === "ArrowDown") next = Math.min(index + 1, options.length - 1);
    if (event.key === "ArrowUp") next = Math.max(index - 1, 0);
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = options.length - 1;
    event.preventDefault();
    options[next].focus();
    options[next].scrollIntoView({ block: "nearest" });
  });

  dialog.addEventListener("close", () => {
    resetDialog();
  });
  dialog.addEventListener("cancel", () => {
    // Hộp thoại gốc tự đóng khi Esc; reset diễn ra trong sự kiện close.
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close("cancel");
  });

  if (new URLSearchParams(window.location.search).has("open")) openDialog();
})();
