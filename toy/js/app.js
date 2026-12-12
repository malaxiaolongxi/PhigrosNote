/* PhigrosNote Toy Web — Canvas 2D 移植版
 * 玩法参数与桌面版 src/PhigrosNote.py 保持一致。
 * 素材：官方 Tap/Drag/Flick 贴图、击打特效图集与音效（版权待确认，见 docs/RESOURCE_PACKS.md）。
 */
(() => {
  'use strict';

  const W = 1280, H = 720;
  const KEY_WIDTH = 220;
  const SAME_LINE_TOL = 12;
  const MAX_BATCH = 10;
  const DRAG_REPEAT_INTERVAL = 80;      // ms
  const FLICK_MOVE_THRESHOLD = 5;       // 逻辑像素
  const FLICK_RESET_PAUSE = 120;        // ms
  const FLICK_TURN_DOT = -0.5;          // 夹角 >120° 视为新的一次滑动
  const MIN_SCALE = 0.4, MAX_SCALE = 3.0;
  const FX_FRAME_SIZE = 256, FX_FRAMES = 30, FX_DURATION = 500;
  const FX_NOTE_RATIO = 347 / 247;
  const FX_TINTS = { '黄': [255, 236, 160, 225], '蓝': [180, 225, 255, 235] };
  const FX_PARTICLE_COLORS = { '黄': [255, 236, 160], '蓝': [180, 225, 255] };
  const FX_PARTICLE_COUNTS = { '黄': 4, '蓝': 3 };
  const PLAY = { x: 40, y: 40, w: 1200, h: 640 };
  const STORAGE_KEY = 'phigrosnote.toy.v1';

  const AUDIO_FILES = {
    'Tap': 'tap.wav', 'Drag': 'Drag.wav', 'Flick': 'Flick.wav',
    'enter': '进入.wav', 'exit': '退出.wav', 'click': '点击.wav', 'back': '返回.wav'
  };
  const MASKS = [
    ['无', null], ['黑', '#000000'], ['白', '#ffffff'],
    ['红', '#c82d2d'], ['黄', '#e8c83c'], ['绿', '#3caa6e'],
    ['青', '#3caabe'], ['蓝', '#375ac8'], ['紫', '#8250be']
  ];
  const PRESETS = ['纯黑', '深蓝渐变', '网格', '霓虹'];

  const canvas = document.getElementById('game');
  const ctx = canvas.getContext('2d');
  const stage = document.getElementById('stage');
  const panel = document.getElementById('panel');
  const gear = document.getElementById('gear');
  const statusEl = document.getElementById('status');
  const rotateHint = document.getElementById('rotate-hint');
  const countEl = document.getElementById('count');

  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const hit = (r, p) => p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h;

  const state = {
    kind: 'Tap', count: 1, mode: 'random',
    fxColor: '随机', fxLayer: '后方', deleteOnClick: false, editMode: false,
    preset: '纯黑', maskColor: '#000000', maskAlpha: 120, blur: 0, opacity: 255,
    notes: [], effects: [],
    activeTab: 'add', panelOpen: false,
    pressed: false, lastPoint: null,
    drag: null, resize: null,
    flickArmed: new Set(), flickSeg: new Map(), dragLast: new Map()
  };

  const imgs = {};      // kind -> { normal: {img,w,h,ratio}, hint: {...} }
  const fxFrames = { '黄': [], '蓝': [] };
  let audioCtx = null;
  const buffers = {};
  let loaded = false;
  let saveTimer = 0;

  function setStatus(text) { statusEl.textContent = text; }

  // ---------- 素材加载 ----------

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error(`图片加载失败：${src}`));
      img.src = src;
    });
  }

  // 与桌面版 _content_center_ratio 一致：取非透明像素包围盒的垂直中心。
  function alphaCenterRatio(img) {
    const c = document.createElement('canvas');
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height).data;
    let top = c.height, bottom = -1;
    for (let y = 0; y < c.height; y++) {
      for (let x = 0; x < c.width; x++) {
        if (d[(y * c.width + x) * 4 + 3] > 8) {
          if (y < top) top = y;
          bottom = y;
          break;
        }
      }
    }
    return bottom >= 0 ? (top + bottom) / (2 * c.height) : 0.5;
  }

  async function loadAssets() {
    const kinds = ['Tap', 'Drag', 'Flick'];
    const pairs = [];
    for (const kind of kinds) {
      pairs.push([kind, 'normal', `${kind}.png`]);
      pairs.push([kind, 'hint', `${kind}HL.png`]);
    }
    const results = await Promise.all(pairs.map(async ([kind, slot, file]) => {
      const img = await loadImage(`assets/${file}`);
      return [kind, slot, { img, w: img.naturalWidth, h: img.naturalHeight,
                            ratio: alphaCenterRatio(img) }];
    }));
    for (const [kind, slot, data] of results) {
      imgs[kind] = imgs[kind] || {};
      imgs[kind][slot] = data;
    }
    const raw = await loadImage('assets/fx/phigros_hitfx_raw.png');
    buildFxFrames(raw);
    await loadAudio();
  }

  function buildFxFrames(raw) {
    const tmp = document.createElement('canvas');
    tmp.width = tmp.height = FX_FRAME_SIZE;
    const g = tmp.getContext('2d', { willReadFrequently: true });
    for (const [color, tint] of Object.entries(FX_TINTS)) {
      for (let i = 0; i < FX_FRAMES; i++) {
        g.clearRect(0, 0, FX_FRAME_SIZE, FX_FRAME_SIZE);
        g.drawImage(raw, 0, i * FX_FRAME_SIZE, FX_FRAME_SIZE, FX_FRAME_SIZE,
                    0, 0, FX_FRAME_SIZE, FX_FRAME_SIZE);
        const imageData = g.getImageData(0, 0, FX_FRAME_SIZE, FX_FRAME_SIZE);
        const d = imageData.data;
        for (let p = 0; p < d.length; p += 4) {
          d[p] = d[p] * tint[0] / 255;
          d[p + 1] = d[p + 1] * tint[1] / 255;
          d[p + 2] = d[p + 2] * tint[2] / 255;
          d[p + 3] = d[p + 3] * tint[3] / 255;
        }
        g.putImageData(imageData, 0, 0);
        const frame = document.createElement('canvas');
        frame.width = frame.height = FX_FRAME_SIZE;
        frame.getContext('2d').drawImage(tmp, 0, 0);
        fxFrames[color].push(frame);
      }
    }
  }

  async function loadAudio() {
    const AudioCtor = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtor) return;
    try { audioCtx = new AudioCtor(); } catch (_) { return; }
    await Promise.all(Object.entries(AUDIO_FILES).map(async ([key, file]) => {
      try {
        const res = await fetch(`assets/audio/${encodeURIComponent(file)}`);
        if (!res.ok) return;
        buffers[key] = await audioCtx.decodeAudioData(await res.arrayBuffer());
      } catch (_) { /* 音效缺失时静默降级，不影响玩法 */ }
    }));
  }

  function play(key) {
    if (!audioCtx || !buffers[key]) return;
    if (audioCtx.state === 'suspended') audioCtx.resume();
    const src = audioCtx.createBufferSource();
    src.buffer = buffers[key];
    src.connect(audioCtx.destination);
    src.start();
  }

  // ---------- 按键与判定 ----------

  function noteHeight(kind, width) {
    const a = imgs[kind].normal, b = imgs[kind].hint;
    return Math.max(Math.round(a.h * width / a.w), Math.round(b.h * width / b.w));
  }

  function makeNote(kind, x, y, width = KEY_WIDTH) {
    return { kind, x, y, w: width, h: noteHeight(kind, width), hint: false };
  }

  function starterNotes() {
    const a = makeNote('Tap', 300, 250);
    const b = makeNote('Tap', 650, 250);
    const c = makeNote('Drag', 300, 430);
    const d = makeNote('Flick', 650, 430);
    return [a, b, c, d];
  }

  function visualCenter(note, useHint = null) {
    const base = imgs[note.kind][(useHint === null ? note.hint : useHint) ? 'hint' : 'normal'];
    const drawH = Math.max(1, Math.round(base.h * note.w / base.w));
    return { x: note.x + note.w / 2, y: note.y + drawH * base.ratio };
  }

  function markHints() {
    const centers = state.notes.map(n => visualCenter(n, false).y);
    state.notes.forEach((n, i) => {
      n.hint = centers.some((c, j) => i !== j && Math.abs(c - centers[i]) <= SAME_LINE_TOL);
    });
  }

  function findNoteAt(p) {
    for (let i = state.notes.length - 1; i >= 0; i--) {
      if (hit(state.notes[i], p)) return state.notes[i];
    }
    return null;
  }

  function handleRadius(note) {
    return Math.max(4, Math.min(14, Math.round(6 * note.w / KEY_WIDTH)));
  }

  function inResizeHandle(note, p) {
    const m = handleRadius(note) + 3;
    const cx = note.x + note.w - m, cy = note.y + note.h - m;
    return Math.abs(p.x - cx) <= m && Math.abs(p.y - cy) <= m;
  }

  function spawnEffect(note, p) {
    const setting = state.fxColor;
    const color = setting === '随机' ? (Math.random() < 0.68 ? '黄' : '蓝') : setting;
    const c = visualCenter(note);
    const particles = [];
    for (let i = 0; i < FX_PARTICLE_COUNTS[color]; i++) {
      particles.push({ r: 185 + Math.random() * 80, a: Math.random() * Math.PI * 2 });
    }
    state.effects.push({
      x: c.x, y: c.y, color, particles,
      scale: FX_NOTE_RATIO * note.w / FX_FRAME_SIZE,
      start: performance.now()
    });
  }

  function fire(note, p) {
    play(note.kind);
    spawnEffect(note, p);
  }

  function resetPressState() {
    state.flickArmed.clear();
    state.flickSeg = new Map();
    state.dragLast = new Map();
    state.pressed = false;
    state.lastPoint = null;
  }

  // 按住判定：Drag 持续触发，Flick 一次按下可多次滑动。
  function handleHold(p, now) {
    if (state.editMode || !state.pressed) return;
    const prev = state.lastPoint || p;
    const dx = p.x - prev.x, dy = p.y - prev.y;
    const dist = Math.hypot(dx, dy);

    for (const note of state.notes) {
      if (note.kind === 'Drag') {
        if (!hit(note, p)) continue;
        const last = state.dragLast.get(note) || 0;
        if (now - last >= DRAG_REPEAT_INTERVAL) {
          state.dragLast.set(note, now);
          fire(note, p);
        }
      } else if (note.kind === 'Flick') {
        if (!(hit(note, p) || state.flickArmed.has(note))) continue;
        const seg = state.flickSeg.get(note) || { path: 0, dx: 0, dy: 0, t: now, fired: false };
        if (dist > 0.01) {
          if (seg.fired) {
            const plen = Math.hypot(seg.dx, seg.dy);
            if (plen > 0 && (seg.dx * dx + seg.dy * dy) / (plen * dist) <= FLICK_TURN_DOT) {
              seg.path = 0; seg.fired = false;
            }
          }
          seg.path += dist;
          seg.dx = dx; seg.dy = dy; seg.t = now;
          if (seg.path >= FLICK_MOVE_THRESHOLD && !seg.fired) {
            seg.fired = true;
            fire(note, p);
          }
        }
        state.flickSeg.set(note, seg);
      }
    }
    state.lastPoint = p;
  }

  function localPoint(e) {
    const r = canvas.getBoundingClientRect();
    return { x: (e.clientX - r.left) * W / r.width, y: (e.clientY - r.top) * H / r.height };
  }

  canvas.addEventListener('pointerdown', e => {
    if (!loaded) return;
    const p = localPoint(e);
    try { canvas.setPointerCapture(e.pointerId); } catch (_) { /* 合成事件无有效 pointerId */ }
    resetPressState();
    state.pressed = true;
    state.lastPoint = p;

    if (state.editMode) {
      const note = findNoteAt(p);
      if (note) {
        if (inResizeHandle(note, p)) {
          state.resize = { note, start: { ...p }, rect: { x: note.x, y: note.y, w: note.w, h: note.h } };
        } else {
          state.drag = { note, off: { x: p.x - note.x, y: p.y - note.y } };
        }
        return;
      }
    }

    const note = findNoteAt(p);
    if (note) {
      if (note.kind === 'Flick') state.flickArmed.add(note);
      if (note.kind === 'Tap') {
        fire(note, p);
        if (state.deleteOnClick) {
          state.notes.splice(state.notes.indexOf(note), 1);
          setStatus(`已击打并移除 ${note.kind} · 当前共 ${state.notes.length} 个`);
        }
        save();
        return;
      }
    }
    handleHold(p, performance.now());
  });

  canvas.addEventListener('pointermove', e => {
    if (!loaded || !state.pressed) return;
    const p = localPoint(e);
    if (state.drag) {
      const n = state.drag.note;
      n.x = clamp(p.x - state.drag.off.x, 0, W - n.w);
      n.y = clamp(p.y - state.drag.off.y, 0, H - n.h);
      save();
      return;
    }
    if (state.resize) {
      const n = state.resize.note, r = state.resize.rect;
      const scale = clamp(1 + ((p.x - r.x) + (p.y - r.y)) / (r.w + r.h), MIN_SCALE, MAX_SCALE);
      n.w = Math.max(60, Math.round(r.w * scale));
      n.h = Math.max(18, Math.round(r.h * scale));
      n.x = clamp(n.x, 0, W - n.w);
      n.y = clamp(n.y, 0, H - n.h);
      save();
      return;
    }
    handleHold(p, performance.now());
  });

  function endPointer() {
    if (!state.pressed) return;
    resetPressState();
    state.drag = null;
    state.resize = null;
  }
  canvas.addEventListener('pointerup', endPointer);
  canvas.addEventListener('pointercancel', endPointer);
  window.addEventListener('blur', endPointer);

  // ---------- 绘制 ----------

  const bgCanvas = document.createElement('canvas');
  bgCanvas.width = W; bgCanvas.height = H;
  const bgCtx = bgCanvas.getContext('2d');

  function paintBackground(g) {
    g.clearRect(0, 0, W, H);
    g.globalAlpha = state.opacity / 255;
    if (state.preset === '纯黑') {
      g.fillStyle = '#000';
      g.fillRect(0, 0, W, H);
    } else if (state.preset === '深蓝渐变') {
      const grad = g.createLinearGradient(0, 0, W, H);
      grad.addColorStop(0, '#0a1226');
      grad.addColorStop(0.55, '#101d38');
      grad.addColorStop(1, '#050810');
      g.fillStyle = grad;
      g.fillRect(0, 0, W, H);
    } else if (state.preset === '网格') {
      g.fillStyle = '#070a12';
      g.fillRect(0, 0, W, H);
      g.strokeStyle = 'rgba(120,160,220,0.16)';
      g.lineWidth = 1;
      g.beginPath();
      for (let x = 0; x <= W; x += 40) { g.moveTo(x, 0); g.lineTo(x, H); }
      for (let y = 0; y <= H; y += 40) { g.moveTo(0, y); g.lineTo(W, y); }
      g.stroke();
    } else {
      g.fillStyle = '#080711';
      g.fillRect(0, 0, W, H);
      const grad = g.createRadialGradient(W * 0.62, H * 0.45, 20, W * 0.62, H * 0.45, W * 0.7);
      grad.addColorStop(0, 'rgba(120,70,190,0.55)');
      grad.addColorStop(0.5, 'rgba(30,90,160,0.28)');
      grad.addColorStop(1, 'rgba(8,7,17,0)');
      g.fillStyle = grad;
      g.fillRect(0, 0, W, H);
    }
    g.globalAlpha = 1;
  }

  function drawBackground() {
    if (state.blur > 0) {
      paintBackground(bgCtx);
      ctx.clearRect(0, 0, W, H);
      ctx.filter = `blur(${state.blur}px)`;
      ctx.drawImage(bgCanvas, 0, 0);
      ctx.filter = 'none';
    } else {
      paintBackground(ctx);
    }
    if (state.maskColor) {
      ctx.globalAlpha = state.maskAlpha / 255;
      ctx.fillStyle = state.maskColor;
      ctx.fillRect(0, 0, W, H);
      ctx.globalAlpha = 1;
    }
  }

  function drawNotes() {
    for (const note of state.notes) {
      const base = imgs[note.kind][note.hint ? 'hint' : 'normal'];
      const drawH = Math.max(1, Math.round(base.h * note.w / base.w));
      ctx.drawImage(base.img, note.x, note.y, note.w, drawH);
      if (state.editMode) {
        const r = handleRadius(note);
        const m = r + 3;
        ctx.fillStyle = '#fff';
        ctx.beginPath();
        ctx.arc(note.x + note.w - m, note.y + note.h - m, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }

  function drawEffects() {
    const now = performance.now();
    for (const fx of state.effects) {
      const t = clamp((now - fx.start) / FX_DURATION, 0, 1);
      const frames = fxFrames[fx.color];
      const side = Math.max(1, FX_FRAME_SIZE * fx.scale);
      const idx = Math.min(frames.length - 1, Math.floor(t * frames.length));
      if (frames[idx]) ctx.drawImage(frames[idx], fx.x - side / 2, fx.y - side / 2, side, side);

      const alpha = Math.floor(255 * (1 - t) / 8) * 8;
      if (alpha <= 0) continue;
      const rgb = FX_PARTICLE_COLORS[fx.color].join(',');
      ctx.fillStyle = `rgba(${rgb},${alpha / 255})`;
      const r3 = 30 * ((0.2078 * t - 1.6524) * t + 1.6399) * t + 0.4988;
      const ps = Math.max(1, r3 * fx.scale);
      const spread = 9 * t / (8 * t + 1) * fx.scale;
      for (const pt of fx.particles) {
        ctx.fillRect(fx.x + pt.r * spread * Math.cos(pt.a) - ps / 2,
                     fx.y + pt.r * spread * Math.sin(pt.a) - ps / 2, ps, ps);
      }
    }
    state.effects = state.effects.filter(fx => now - fx.start < FX_DURATION);
  }

  function frame() {
    if (loaded) {
      const now = performance.now();
      if (state.pressed) {
        for (const seg of state.flickSeg.values()) {
          if (now - seg.t >= FLICK_RESET_PAUSE) { seg.path = 0; seg.fired = false; }
        }
      }
      markHints();
      drawBackground();
      if (state.fxLayer === '后方') drawEffects();
      drawNotes();
      if (state.fxLayer === '前方') drawEffects();
    } else {
      ctx.fillStyle = '#05060a';
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = '#9aa3b2';
      ctx.font = '20px sans-serif';
      ctx.fillText('素材加载中…', 40, 60);
    }
    requestAnimationFrame(frame);
  }

  // ---------- 面板与设置 ----------

  function save() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({
          notes: state.notes.map(n => ({ kind: n.kind, x: n.x, y: n.y, w: n.w, h: n.h })),
          settings: {
            fxColor: state.fxColor, fxLayer: state.fxLayer,
            deleteOnClick: state.deleteOnClick, editMode: state.editMode,
            preset: state.preset, maskColor: state.maskColor, maskAlpha: state.maskAlpha,
            blur: state.blur, opacity: state.opacity
          }
        }));
      } catch (_) { /* 隐私模式下存储不可用时静默降级 */ }
    }, 300);
  }

  function loadSaved() {
    let data;
    try { data = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'); } catch (_) { return false; }
    if (!data || !Array.isArray(data.notes)) return false;
    const valid = data.notes.filter(n =>
      ['Tap', 'Drag', 'Flick'].includes(n.kind) && [n.x, n.y, n.w, n.h].every(Number.isFinite));
    state.notes = valid.map(n => ({ kind: n.kind, x: n.x, y: n.y, w: n.w, h: n.h, hint: false }));
    Object.assign(state, data.settings || {});
    return true;
  }

  function markSelected(selector, value, attr = 'data-value') {
    document.querySelectorAll(selector).forEach(el => {
      el.classList.toggle('selected', el.getAttribute(attr) === String(value));
    });
  }

  function syncPanel() {
    countEl.textContent = state.count;
    markSelected('[data-act="kind"]', state.kind);
    markSelected('[data-act="mode"]', state.mode);
    markSelected('[data-act="fx"]', state.fxColor);
    markSelected('[data-act="layer"]', state.fxLayer);
    markSelected('[data-act="delete"]', state.deleteOnClick ? 'on' : 'off');
    markSelected('[data-act="preset"]', state.preset);
    const editBtn = document.querySelector('[data-act="edit"]');
    editBtn.textContent = `编辑模式：${state.editMode ? '开' : '关'}`;
    editBtn.classList.toggle('selected', state.editMode);

    document.getElementById('maskAlpha').value = state.maskAlpha;
    document.getElementById('blur').value = state.blur;
    document.getElementById('opacity').value = state.opacity;
    document.getElementById('maskAlphaVal').textContent = state.maskAlpha;
    document.getElementById('blurVal').textContent = `${state.blur} px`;
    document.getElementById('opacityVal').textContent = state.opacity;
    document.querySelectorAll('.swatch').forEach(el => {
      el.classList.toggle('selected', el.dataset.color === String(state.maskColor));
    });
  }

  function switchTab(name) {
    state.activeTab = name;
    document.querySelectorAll('.tab').forEach(el => el.classList.toggle('active', el.dataset.tab === name));
    document.querySelectorAll('.tab-body').forEach(el => el.classList.toggle('active', el.dataset.body === name));
  }

  function openPanel(name) {
    state.panelOpen = true;
    panel.classList.remove('hidden');
    gear.setAttribute('aria-expanded', 'true');
    switchTab(name || 'settings');
    syncPanel();
    play('enter');
  }

  function closePanel() {
    state.panelOpen = false;
    panel.classList.add('hidden');
    gear.setAttribute('aria-expanded', 'false');
    play('exit');
  }

  gear.addEventListener('click', () => state.panelOpen ? closePanel() : openPanel('settings'));

  panel.addEventListener('click', e => {
    const tab = e.target.closest('.tab');
    if (tab) { switchTab(tab.dataset.tab); play('click'); return; }
    const btn = e.target.closest('[data-act]');
    if (!btn || btn.disabled) return;
    const act = btn.dataset.act;
    const value = btn.dataset.value;
    play('click');

    switch (act) {
      case 'close': closePanel(); break;
      case 'kind': state.kind = value; break;
      case 'mode': state.mode = value; break;
      case 'plus': state.count = Math.min(MAX_BATCH, state.count + 1); break;
      case 'minus': state.count = Math.max(1, state.count - 1); break;
      case 'add': {
        const n = state.count;
        for (let i = 0; i < n; i++) {
          const x = state.mode === 'same'
            ? (W - KEY_WIDTH) / 2
            : PLAY.x + Math.round(Math.random() * (PLAY.w - KEY_WIDTH));
          const y = state.mode === 'same'
            ? (H - noteHeight(state.kind, KEY_WIDTH)) / 2
            : PLAY.y + Math.round(Math.random() * (PLAY.h - noteHeight(state.kind, KEY_WIDTH)));
          state.notes.push(makeNote(state.kind, x, y));
        }
        setStatus(`已添加 ${n} 个 ${state.kind} · 当前共 ${state.notes.length} 个`);
        save();
        break;
      }
      case 'clear':
        state.notes.length = 0;
        setStatus('已清空 · 0 个按键');
        save();
        break;
      case 'fx': state.fxColor = value; setStatus(`击打特效色：${value}`); save(); break;
      case 'layer': state.fxLayer = value; setStatus(`特效层级：按键${value}`); save(); break;
      case 'delete':
        state.deleteOnClick = value === 'on';
        setStatus(state.deleteOnClick ? '击打后：删除该按键' : '击打后：保留按键');
        save();
        break;
      case 'edit':
        state.editMode = !state.editMode;
        setStatus(state.editMode ? '编辑模式：拖动按键 / 拖右下白点缩放' : '已退出编辑模式');
        save();
        break;
      case 'preset': state.preset = value; setStatus(`内置背景：${value}`); save(); break;
      case 'hex-apply': {
        const raw = document.getElementById('hex').value.trim();
        if (/^#?[0-9a-fA-F]{6}$/.test(raw)) {
          state.maskColor = '#' + raw.replace('#', '').toUpperCase();
          setStatus(`蒙版色：${state.maskColor}`);
          save();
        } else {
          setStatus('色号无效 · 请输入 6 位十六进制，如 #3CAABE');
          play('back');
        }
        break;
      }
      case 'hex-none': state.maskColor = null; setStatus('蒙版色：无'); save(); break;
      default: break;
    }
    syncPanel();
  });

  const swatchBox = document.getElementById('swatches');
  MASKS.forEach(([label, color]) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'swatch';
    b.dataset.color = color === null ? 'null' : color;
    b.title = label;
    b.setAttribute('aria-label', `蒙版色 ${label}`);
    b.style.background = color === null ? 'transparent' : color;
    if (color === null) b.style.borderColor = '#555';
    swatchBox.appendChild(b);
  });
  swatchBox.addEventListener('click', e => {
    const b = e.target.closest('.swatch');
    if (!b) return;
    state.maskColor = b.dataset.color === 'null' ? null : b.dataset.color;
    setStatus(`蒙版色：${b.title}`);
    play('click');
    save();
    syncPanel();
  });

  [['maskAlpha', 'maskAlpha'], ['blur', 'blur'], ['opacity', 'opacity']].forEach(([id, key]) => {
    const input = document.getElementById(id);
    input.addEventListener('input', () => {
      state[key] = Number(input.value);
      document.getElementById(`${id === 'maskAlpha' ? 'maskAlpha' : id}Val`).textContent =
        key === 'blur' ? `${state[key]} px` : state[key];
      save();
    });
  });

  // ---------- 自适应 ----------

  function fitStage() {
    const scale = Math.min(window.innerWidth / W, window.innerHeight / H);
    stage.style.transform = `translate(-50%, -50%) scale(${scale})`;
    rotateHint.classList.toggle('hidden', window.innerWidth >= window.innerHeight);
  }
  window.addEventListener('resize', fitStage);
  fitStage();

  // ---------- 启动 ----------

  requestAnimationFrame(frame);
  loadAssets().then(() => {
    if (!loadSaved()) state.notes = starterNotes();
    loaded = true;
    syncPanel();
    setStatus('点按任意判定键试听 · 右下角「设置」可添加与编辑');
  }).catch(err => {
    setStatus(`素材加载失败：${err.message} · 请通过本地服务器打开`);
  });
})();
