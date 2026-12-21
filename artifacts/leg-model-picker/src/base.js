(function () {
  "use strict";

  // Dữ liệu thiết kế — không gọi API, không phải catalog live.
  const MODELS = [
    { id: "z-ai/glm-5.3:free", name: "GLM 5.3", family: "Z.AI", glyph: "Z", recent: false },
    { id: "~z-ai/glm-latest:free", name: "GLM Latest", shortName: "GLM Latest", family: "Z.AI", glyph: "Z", recent: true },
    { id: "meta/muse-ember-1.1:free", name: "Muse Ember 1.1", shortName: "Muse Ember", family: "Meta", glyph: "M", recent: true },
    { id: "deepseek/deepseek-v4.1-flash:free", name: "DeepSeek V4.1 Flash", shortName: "DeepSeek V4.1", family: "DeepSeek", glyph: "D", recent: true },
    { id: "qwen/qwen3.7-flash:free", name: "Qwen3.7 Flash", family: "Qwen", glyph: "Q", recent: false },
    { id: "minimax/minimax-m3.1-flash:free", name: "MiniMax M3.1 Flash", family: "MiniMax", glyph: "M", recent: false },
    { id: "google/gemini-3.1-flash-lite:free", name: "Gemini 3.1 Flash-Lite", family: "Google", glyph: "G", recent: false },
    { id: "mistralai/mistral-small-3.2-24b-instruct:free", name: "Mistral Small 3.2 24B", family: "Mistral AI", glyph: "M", recent: false },
    { id: "nvidia/nemotron-3.5-lightning:free", name: "Nemotron 3.5 Lightning", family: "NVIDIA", glyph: "N", recent: false },
    { id: "openai/gpt-oss-120b:free", name: "GPT-OSS 120B", family: "OpenAI", glyph: "O", recent: false },
    { id: "qwen/qwen4-35b-a3b:free", name: "Qwen4 35B A3B", family: "Qwen", glyph: "Q", recent: false },
    { id: "z-ai/glm-4.7-flash:free", name: "GLM 4.7 Flash", family: "Z.AI", glyph: "Z", recent: false }
  ];

  const state = { currentId: MODELS[0].id, previousId: null };
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const byId = (id) => MODELS.find((model) => model.id === id);

  const icons = {
    check: '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="m3.2 8.3 3 3 6.6-6.7" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    search: '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="7" cy="7" r="4.2" stroke="currentColor" stroke-width="1.5"/><path d="m10.3 10.3 2.8 2.8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
    close: '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    chevron: '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="m4 6 4 4 4-4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    swap: '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M3 5.5h9m0 0L9.5 3M12 5.5 9.5 8M13 10.5H4m0 0L6.5 8M4 10.5 6.5 13" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
  };

  let toastTimer;
  function toast(message) {
    const node = $("#toast");
    if (!node) return;
    node.textContent = message;
    node.hidden = false;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => { node.hidden = true; }, 3400);
  }

  function normalize(value) {
    return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  }

  function filterModels(query) {
    const needle = normalize(query.trim());
    if (!needle) return MODELS;
    return MODELS.filter((model) => normalize([model.name, model.id, model.family].join(" ")).includes(needle));
  }

  function paintModel() {
    const model = byId(state.currentId);
    const bindings = {
      "#currentMark": model.glyph,
      "#currentModelName": model.name,
      "#currentModelId": model.id,
      "#cardModelId": model.id,
      "#diagModelId": "Model hiện tại: " + model.id
    };
    Object.entries(bindings).forEach(([selector, value]) => {
      const node = $(selector);
      if (node) node.textContent = value;
    });
  }

  function applyModel(id) {
    const next = byId(id);
    if (!next) return false;
    if (id === state.currentId) {
      toast("Model này đang được dùng cho leg OPR-2.");
      return false;
    }
    state.previousId = state.currentId;
    state.currentId = id;
    paintModel();
    document.dispatchEvent(new CustomEvent("nh:modelchange"));
    const notice = $("#draftNotice");
    if (notice) notice.hidden = false;
    toast("Đã đổi sang " + next.name + " · bản nháp mô phỏng");
    return true;
  }

  function undoModel() {
    if (!state.previousId) return;
    const target = state.previousId;
    state.previousId = state.currentId;
    state.currentId = target;
    paintModel();
    document.dispatchEvent(new CustomEvent("nh:modelchange"));
    const notice = $("#draftNotice");
    if (notice) notice.hidden = true;
    toast("Đã hoàn tác về " + byId(target).name + " · mô phỏng");
  }

  const undoButton = $("#undoBtn");
  if (undoButton) undoButton.addEventListener("click", undoModel);

  // Tabs: Cổng / Giới hạn / Chẩn đoán
  const tabs = $$(".tab");
  function selectTab(name, focusTab) {
    tabs.forEach((tab) => {
      const active = tab.dataset.tab === name;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      if (active && focusTab) tab.focus();
    });
    $$(".tab-panel").forEach((panel) => {
      panel.hidden = panel.dataset.panel !== name;
    });
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => selectTab(tab.dataset.tab));
    tab.addEventListener("keydown", (event) => {
      let next = null;
      if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
      if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = tabs.length - 1;
      if (next === null) return;
      event.preventDefault();
      selectTab(tabs[next].dataset.tab, true);
    });
  });

  $$(".scope-toggle").forEach((toggle) => {
    toggle.addEventListener("click", () => {
      const next = toggle.getAttribute("aria-checked") !== "true";
      toggle.setAttribute("aria-checked", String(next));
      toggle.classList.toggle("is-on", next);
    });
  });

  $$("[data-mock-action]").forEach((button) => {
    button.addEventListener("click", () => {
      toast(button.dataset.mockMessage || "Bản thiết kế chỉ minh hoạ thao tác chọn model.");
    });
  });

  paintModel();
  window.NH = { MODELS, state, byId, applyModel, undoModel, toast, filterModels, normalize, icons, paintModel };
})();
