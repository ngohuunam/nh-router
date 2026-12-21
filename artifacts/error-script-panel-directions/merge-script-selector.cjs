const fs=require('fs');
const file=__dirname+'/dir-1.html';
let h=fs.readFileSync(file,'utf8');
const oldTop=`      <div style="display:flex; align-items:center; flex-wrap:wrap; gap:4px 0">
        <div class="presets" role="radiogroup" aria-label="Preset kịch bản">
          <button role="radio" aria-checked="true" data-preset="standard">Chuẩn</button>
          <button role="radio" aria-checked="false" data-preset="persistent">Kiên trì</button>
          <button role="radio" aria-checked="false" data-preset="fail_fast">Dừng ngay</button>
        </div>
        <span class="preset-state" id="preset-state">7 lớp mặc định</span>
      </div>`;
if(!h.includes(oldTop)) throw Error('preset toolbar not found');
h=h.replace(oldTop,`      <span class="preset-state" id="preset-state" aria-live="polite">Đang dùng: Chuẩn</span>`);
const oldLib=`    <div class="library" aria-label="Thư viện kịch bản của tôi">
      <span class="library-label"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 6a2 2 0 012-2h4l2 2h6a2 2 0 012 2v9a2 2 0 01-2 2H6a2 2 0 01-2-2V6z"/></svg>Thư viện của tôi</span>
      <label class="sr" for="lib-select">Chọn kịch bản đã lưu</label>
      <select id="lib-select"><option value="">Chọn kịch bản đã lưu…</option></select>
      <label class="sr" for="lib-name">Tên kịch bản</label>
      <input id="lib-name" type="text" placeholder="Đặt tên bản này…" maxlength="80">
      <button class="btn btn--sm" id="lib-save"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 5v14M5 12h14"/></svg>Lưu tên</button>
      <button class="btn btn--sm" id="lib-default"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3z"/></svg>Mặc định</button>
      <span class="lib-note" title="Chỉ dùng khi tạo leg mới trong trình duyệt này, theo user đang chọn. Không đổi leg hiện có.">Chỉ cho leg mới · không đổi leg này</span>
    </div>`;
if(!h.includes(oldLib)) throw Error('library strip not found');
h=h.replace(oldLib,`    <div class="library" aria-label="Chọn kịch bản">
      <label class="library-label" for="script-select"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 6a2 2 0 012-2h4l2 2h6a2 2 0 012 2v9a2 2 0 01-2 2H6a2 2 0 01-2-2V6z"/></svg>Chọn kịch bản</label>
      <select id="script-select" aria-describedby="preset-state">
        <optgroup label="Kịch bản có sẵn">
          <option value="standard" selected>Chuẩn</option>
          <option value="persistent">Kiên trì</option>
          <option value="fail_fast">Dừng ngay</option>
        </optgroup>
        <optgroup label="Kịch bản của tôi" id="saved-options">
          <option value="custom">Bản đang chỉnh sửa</option>
        </optgroup>
      </select>
      <span class="lib-note" id="preset-state">Đang dùng: Chuẩn</span>
      <label class="sr" for="lib-name">Tên kịch bản để lưu</label>
      <input id="lib-name" type="text" placeholder="Tên để lưu bản này…" maxlength="80">
      <button class="btn btn--sm" id="lib-save"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 5v14M5 12h14"/></svg>Lưu tên</button>
      <button class="btn btn--sm" id="lib-default"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3z"/></svg>Mặc định</button>
      <span class="lib-note" title="Chỉ dùng khi tạo leg mới trong trình duyệt này, theo user đang chọn. Không đổi leg hiện có.">Mặc định cho leg mới · không đổi leg này</span>
    </div>`);
h=h.replace("const state = {\n    preset:'standard'", "const savedScripts = new Map();\n  const presetNames = {standard:'Chuẩn', persistent:'Kiên trì', fail_fast:'Dừng ngay'};\n  const state = {\n    preset:'standard'");
h=h.replace(`    // presets
    $$('.presets button').forEach(b=>b.setAttribute('aria-checked', b.dataset.preset===state.preset ? 'true':'false'));
    $('#preset-state').textContent = state.preset==='custom' ? 'Đang tùy chỉnh thủ công' : state.dirty ? 'Đã chỉnh sửa thủ công' : '7 lớp mặc định';`, `    // A single chooser contains built-in scenarios and the user's saved scripts.
    $('#script-select').value = state.preset;
    const selectedLabel = presetNames[state.preset] || (state.preset.startsWith('saved:') ? state.preset.slice(6) : 'Bản đang chỉnh sửa');
    $('#preset-state').textContent = state.dirty ? 'Đang chỉnh sửa · '+selectedLabel : 'Đang dùng: '+selectedLabel;`);
const oldStart=h.indexOf('  // presets');
const oldEnd=h.indexOf("  $('#lib-default').addEventListener",oldStart);
if(oldStart<0||oldEnd<0) throw Error('preset event block bounds not found');
const oldEvents=h.slice(oldStart,oldEnd).trimEnd();
const events=`  // All three built-in presets and saved scripts share one chooser.
  $('#script-select').addEventListener('change', e=>{
    const key=e.target.value;
    if(presets[key]) { state.preset=key; state.rules=structuredClone(presets[key]); }
    else if(savedScripts.has(key)) { state.preset=key; state.rules=structuredClone(savedScripts.get(key)); }
    else { state.preset='custom'; }
    state.dirty=false; state.selectedStep=null; render();
    toast('Đã chọn kịch bản: '+(presetNames[key] || key.replace(/^saved:/,'')));
  });
  $('#lib-save').addEventListener('click', ()=>{
    const name=$('#lib-name').value.trim() || 'Bản của tôi · 20/12';
    const key='saved:'+name; const group=$('#saved-options');
    let opt=[...group.options].find(o=>o.value===key);
    if(!opt){ opt=new Option(name,key); group.append(opt); }
    savedScripts.set(key,structuredClone(state.rules)); state.preset=key; state.dirty=false;
    $('#script-select').value=key; $('#lib-name').value='';
    toast('Đã lưu “'+name+'” trong danh sách kịch bản'); render();
  });`;
if(!h.includes(oldEvents)) throw Error('preset event block not found');
h=h.replace(oldEvents,events);
fs.writeFileSync(file,h);
