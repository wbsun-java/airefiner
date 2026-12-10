/**
 * AIRefiner — Frontend JavaScript
 * Handles API calls, UI state, and interactivity.
 * No external dependencies — vanilla JS only.
 */

'use strict';

/* ================================================================
   Constants
   ================================================================ */
const TASK_META = {
  '1': { icon: '✍️', desc: 'Polish emails, articles, and business docs' },
  '2': { icon: '📊', desc: 'Convert content into presentation bullet points' },
  '3': { icon: '🌐', desc: 'Auto-detect language and translate EN ↔ ZH' },
};

const STORAGE_KEYS = {
  model: 'airefiner.model',
  task: 'airefiner.task',
  formatted: 'airefiner.formatted',
};

/* ================================================================
   Persistence (localStorage can throw in private mode — never fatal)
   ================================================================ */
function storageGet(key) {
  try { return window.localStorage.getItem(key); } catch { return null; }
}

function storageSet(key, value) {
  try { window.localStorage.setItem(key, value); } catch { /* ignore */ }
}

/* ================================================================
   State
   ================================================================ */
const state = {
  models: [],
  tasks: [],
  providerLabels: {},
  selectedModel: storageGet(STORAGE_KEYS.model) || '',
  selectedTaskKey: storageGet(STORAGE_KEYS.task) || '1',
  processing: false,
  refreshing: false,
  abortController: null,
  timerId: null,
  copyTimerId: null,
  refreshTimerId: null,
  lastResult: '',
  formatted: storageGet(STORAGE_KEYS.formatted) !== 'false',
};

/* ================================================================
   DOM refs
   ================================================================ */
const $ = (id) => document.getElementById(id);
const modelSelect      = $('modelSelect');
const taskCards        = $('taskCards');
const inputText        = $('inputText');
const charCount        = $('charCount');
const processBtn       = $('processBtn');
const btnContent       = $('btnContent');
const btnSpinner       = $('btnSpinner');
const cancelBtn        = $('cancelBtn');
const processMeta      = $('processMeta');
const outputSection    = $('outputSection');
const outputText       = $('outputText');
const formatToggleBtn  = $('formatToggleBtn');
const errorBanner      = $('errorBanner');
const errorMessage     = $('errorMessage');
const copyBtn          = $('copyBtn');
const clearInputBtn    = $('clearInputBtn');
const statusBadge      = $('statusBadge');
const statusText       = $('statusText');
const providerBadges   = $('providerBadges');
const refreshModelsBtn = $('refreshModelsBtn');
const refreshIcon      = $('refreshIcon');
const refreshLabel     = $('refreshLabel');
const errorDismissBtn  = $('errorDismissBtn');

/* ================================================================
   Utility helpers
   ================================================================ */

function setStatus(text, statusClass) {
  statusText.textContent = text;
  statusBadge.className = 'status-badge ' + (statusClass || '');
}

function showError(msg) {
  errorMessage.textContent = msg;
  errorBanner.hidden = false;
  outputSection.hidden = true;
}

function hideError() {
  errorBanner.hidden = true;
  errorMessage.textContent = '';
}

/**
 * Parse a fetch Response as JSON. Non-JSON bodies (e.g. a proxy's HTML error
 * page) become a normal `{ok:false, error}` object instead of throwing.
 */
async function readJson(res) {
  const type = res.headers.get('content-type') || '';
  if (type.includes('application/json')) {
    try {
      return await res.json();
    } catch {
      /* fall through */
    }
  }
  return { ok: false, error: `Server error (HTTP ${res.status})` };
}

function providerLabel(provider) {
  const key = provider.toLowerCase();
  return state.providerLabels[key] || provider.charAt(0).toUpperCase() + provider.slice(1);
}

function providerOf(modelKey) {
  const slash = modelKey.indexOf('/');
  return slash !== -1 ? modelKey.slice(0, slash) : '';
}

function setSelectedModel(modelKey) {
  state.selectedModel = modelKey;
  if (modelKey) storageSet(STORAGE_KEYS.model, modelKey);
}

/* ── Processing state: spinner, elapsed timer, cancel button ───── */

function startTimer() {
  const t0 = Date.now();
  processMeta.textContent = 'Working… 0s';
  state.timerId = setInterval(() => {
    processMeta.textContent = `Working… ${Math.round((Date.now() - t0) / 1000)}s`;
  }, 1000);
}

function stopTimer() {
  if (state.timerId) clearInterval(state.timerId);
  state.timerId = null;
}

function setProcessing(isProcessing) {
  state.processing = isProcessing;
  processBtn.disabled = isProcessing;
  btnContent.hidden = isProcessing;
  btnSpinner.hidden = !isProcessing;
  cancelBtn.hidden = !isProcessing;
  inputText.disabled = isProcessing;
  modelSelect.disabled = isProcessing;
  clearInputBtn.disabled = isProcessing;
  refreshModelsBtn.disabled = isProcessing || state.refreshing;
  document.querySelectorAll('.provider-badge').forEach((badge) => {
    badge.disabled = isProcessing;
  });
  document.querySelectorAll('.task-card').forEach((card) => {
    card.setAttribute('aria-disabled', isProcessing ? 'true' : 'false');
    card.classList.toggle('disabled', isProcessing);
  });
  if (isProcessing) {
    startTimer();
  } else {
    stopTimer();
  }
}

/* ================================================================
   Minimal, safe Markdown renderer
   Builds DOM nodes with textContent only — model output is never
   interpreted as HTML.
   ================================================================ */

// Emphasis markers must not touch a letter/digit on the outside and must hug the
// text on the inside, so '2*x*y' and 'a*b*c' stay literal. '__bold__' is not
// supported at all: it would mangle identifiers such as __init__.
const INLINE_PATTERN = new RegExp('(' + [
  '`[^`\\n]+`',
  '(?<![\\w*])\\*\\*\\*(?!\\s)[^*\\n]+?(?<!\\s)\\*\\*\\*(?![\\w*])',
  '(?<![\\w*])\\*\\*(?!\\s)[^*\\n]+?(?<!\\s)\\*\\*(?![\\w*])',
  '(?<![\\w*])\\*(?![\\s*])[^*\\n]*?[^\\s*]\\*(?![\\w*])',
].map((p) => `(?:${p})`).join('|') + ')', 'g');

function appendInline(parent, text) {
  text.split(INLINE_PATTERN).forEach((part) => {
    if (!part) return;
    let el = null;
    if (part.startsWith('***') && part.endsWith('***') && part.length > 6) {
      el = document.createElement('strong');
      const em = document.createElement('em');
      em.textContent = part.slice(3, -3);
      el.appendChild(em);
    } else if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      el = document.createElement('strong');
      el.textContent = part.slice(2, -2);
    } else if (part.startsWith('`') && part.endsWith('`') && part.length > 1) {
      el = document.createElement('code');
      el.textContent = part.slice(1, -1);
    } else if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      el = document.createElement('em');
      el.textContent = part.slice(1, -1);
    }
    parent.appendChild(el || document.createTextNode(part));
  });
}

function renderMarkdown(text, container) {
  const fragment = document.createDocumentFragment();
  let list = null;       // current <ul>/<ol>
  let paragraph = null;  // current <p>
  let codeBlock = null;  // { fenceChar, fenceLen, lines }

  const closeBlocks = () => { list = null; paragraph = null; };
  const flushCodeBlock = () => {
    if (!codeBlock) return;
    const pre = document.createElement('pre');
    const code = document.createElement('code');
    code.textContent = codeBlock.lines.join('\n');
    pre.appendChild(code);
    fragment.appendChild(pre);
    codeBlock = null;
  };

  text.split('\n').forEach((rawLine) => {
    const line = rawLine.trimEnd();
    let m;

    if (codeBlock) {
      const closeRe = new RegExp(`^\\s*${codeBlock.fenceChar}{${codeBlock.fenceLen},}\\s*$`);
      if (closeRe.test(line)) {
        flushCodeBlock();
      } else {
        codeBlock.lines.push(rawLine.replace(/\r$/, ''));
      }
      return;
    }

    if ((m = line.match(/^\s*(`{3,}|~{3,})/))) {
      closeBlocks();
      codeBlock = { fenceChar: m[1][0], fenceLen: m[1].length, lines: [] };
    } else if (!line.trim()) {
      closeBlocks();
    } else if ((m = line.match(/^(#{1,6})\s+(.*)$/))) {
      closeBlocks();
      const level = Math.min(m[1].length + 2, 6); // # -> h3 … ####+ -> h6
      const heading = document.createElement(`h${level}`);
      appendInline(heading, m[2]);
      fragment.appendChild(heading);
    } else if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
      closeBlocks();
      fragment.appendChild(document.createElement('hr'));
    } else if ((m = line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/))) {
      paragraph = null;
      const tag = /\d/.test(m[1]) ? 'OL' : 'UL';
      if (!list || list.tagName !== tag) {
        list = document.createElement(tag.toLowerCase());
        fragment.appendChild(list);
      }
      const item = document.createElement('li');
      appendInline(item, m[2]);
      list.appendChild(item);
    } else {
      list = null;
      if (!paragraph) {
        paragraph = document.createElement('p');
        fragment.appendChild(paragraph);
      } else {
        paragraph.appendChild(document.createElement('br'));
      }
      appendInline(paragraph, line);
    }
  });

  flushCodeBlock();
  container.appendChild(fragment);
}

function renderOutput() {
  outputText.textContent = '';
  outputText.classList.toggle('formatted', state.formatted);
  if (state.formatted) {
    renderMarkdown(state.lastResult, outputText);
  } else {
    outputText.textContent = state.lastResult;
  }
  formatToggleBtn.textContent = state.formatted ? 'Show raw' : 'Show formatted';
  formatToggleBtn.setAttribute('aria-pressed', state.formatted ? 'true' : 'false');
}

/* ================================================================
   Rendering
   ================================================================ */

function extractProviders(models) {
  const providers = new Set();
  models.forEach((m) => {
    const provider = providerOf(m);
    if (provider) providers.add(provider.toLowerCase());
  });
  return [...providers];
}

function renderProviderBadges(providers) {
  providerBadges.textContent = '';
  if (providers.length === 0) {
    const empty = document.createElement('span');
    empty.style.fontSize = '0.8rem';
    empty.style.color = 'var(--text-muted)';
    empty.textContent = 'No providers available';
    providerBadges.appendChild(empty);
    return;
  }
  const fragment = document.createDocumentFragment();
  providers.forEach((p) => {
    const badge = document.createElement('button');
    badge.type = 'button';
    badge.className = `provider-badge ${p}`;
    badge.textContent = providerLabel(p);
    badge.dataset.provider = p;
    badge.setAttribute('aria-label', `Select ${providerLabel(p)} models`);
    badge.addEventListener('click', () => selectProvider(p));
    fragment.appendChild(badge);
  });
  providerBadges.appendChild(fragment);
}

/** Jump the dropdown to the first model belonging to `provider` and highlight the badge. */
function selectProvider(provider) {
  if (state.processing) return;
  const firstModel = state.models.find((m) => m.toLowerCase().startsWith(provider.toLowerCase() + '/'));
  if (!firstModel) return;
  modelSelect.value = firstModel;
  setSelectedModel(firstModel);
  syncBadgeToModel(firstModel);
}

/** Highlight the provider badge that matches the currently selected model. */
function syncBadgeToModel(modelKey) {
  const currentProvider = providerOf(modelKey).toLowerCase();
  document.querySelectorAll('.provider-badge').forEach((badge) => {
    const isMatch = badge.dataset.provider.toLowerCase() === currentProvider;
    badge.classList.toggle('selected', isMatch);
  });
}

function renderModelSelect(models) {
  modelSelect.textContent = '';
  if (models.length === 0) {
    const opt = document.createElement('option');
    opt.value = '';
    opt.textContent = 'No models available';
    modelSelect.appendChild(opt);
    state.selectedModel = '';
    return;
  }

  // Group by provider
  const grouped = {};
  models.forEach((m) => {
    const provider = providerOf(m) || 'Other';
    if (!grouped[provider]) grouped[provider] = [];
    grouped[provider].push(m);
  });

  const fragment = document.createDocumentFragment();
  Object.entries(grouped).forEach(([provider, providerModels]) => {
    const group = document.createElement('optgroup');
    group.label = providerLabel(provider);
    providerModels.forEach((m) => {
      const opt = document.createElement('option');
      opt.value = m;
      const slash = m.indexOf('/');
      opt.textContent = slash !== -1 ? m.slice(slash + 1) : m;
      group.appendChild(opt);
    });
    fragment.appendChild(group);
  });
  modelSelect.appendChild(fragment);

  // Preserve the current/remembered selection if still available, else select first model
  const nextModel = models.includes(state.selectedModel) ? state.selectedModel : models[0];
  setSelectedModel(nextModel);
  modelSelect.value = nextModel;
  syncBadgeToModel(nextModel);
}

function renderTaskCards(tasks) {
  taskCards.textContent = '';
  const fragment = document.createDocumentFragment();

  tasks.forEach((task) => {
    const meta = TASK_META[task.key] || { icon: '⚙️', desc: '' };
    const isActive = task.key === state.selectedTaskKey;

    const card = document.createElement('div');
    card.className = 'task-card' + (isActive ? ' active' : '');
    card.setAttribute('role', 'radio');
    card.setAttribute('aria-checked', isActive ? 'true' : 'false');
    card.setAttribute('tabindex', '0');
    card.dataset.key = task.key;

    const icon = document.createElement('span');
    icon.className = 'task-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = meta.icon;

    const info = document.createElement('span');
    info.className = 'task-info';

    const name = document.createElement('span');
    name.className = 'task-name';
    name.textContent = task.name;

    const desc = document.createElement('span');
    desc.className = 'task-desc';
    desc.textContent = meta.desc;

    info.appendChild(name);
    info.appendChild(desc);
    card.appendChild(icon);
    card.appendChild(info);

    card.addEventListener('click', () => selectTask(task.key));
    card.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        selectTask(task.key);
      }
    });

    fragment.appendChild(card);
  });

  taskCards.appendChild(fragment);
}

function selectTask(key) {
  if (state.processing) return;
  state.selectedTaskKey = key;
  storageSet(STORAGE_KEYS.task, key);
  document.querySelectorAll('.task-card').forEach((card) => {
    const isActive = card.dataset.key === key;
    card.classList.toggle('active', isActive);
    card.setAttribute('aria-checked', isActive ? 'true' : 'false');
  });

  const task = state.tasks.find((t) => t.key === key);
  if (task) {
    const meta = TASK_META[key] || {};
    btnContent.textContent = '';

    const iconSpan = document.createElement('span');
    iconSpan.className = 'btn-icon';
    iconSpan.setAttribute('aria-hidden', 'true');
    iconSpan.textContent = meta.icon || '✨';

    const labelSpan = document.createElement('span');
    labelSpan.textContent = task.name.split('(')[0].trim();

    btnContent.appendChild(iconSpan);
    btnContent.appendChild(labelSpan);
  }
}

/* ================================================================
   API calls
   ================================================================ */

async function loadStatus() {
  setStatus('Connecting…', '');
  let data;
  try {
    data = await readJson(await fetch('/api/status'));
  } catch (err) {
    setStatus('Offline', 'error');
    showError('Could not reach the server. Make sure web_main.py is running.');
    return false;
  }

  if (!data.ok) {
    setStatus('Error — check .env', 'error');
    const base = data.error || 'Server initialization failed. Check that your API keys are set in .env';
    showError(data.hint ? `${base} — ${data.hint.replace('POST /api/refresh', 'click Refresh')}` : base);
    return false;
  }

  state.models = data.models;
  state.tasks = data.tasks;
  state.providerLabels = data.providers || {};
  if (!state.tasks.some((t) => t.key === state.selectedTaskKey)) {
    state.selectedTaskKey = state.tasks.length ? state.tasks[0].key : '1';
  }

  renderModelSelect(data.models);
  renderTaskCards(data.tasks);
  renderProviderBadges(extractProviders(data.models));
  selectTask(state.selectedTaskKey);

  setStatus(`${data.models.length} models ready`, 'online');
  hideError();
  return true;
}

async function processText() {
  if (state.processing) return;
  hideError();

  const text = inputText.value.trim();
  if (!text) {
    showError('Please enter some text before refining.');
    inputText.focus();
    return;
  }
  if (!state.selectedModel) {
    showError('Please select a model.');
    return;
  }

  outputSection.hidden = true;
  state.abortController = new AbortController();
  setProcessing(true);
  const t0 = Date.now();

  try {
    const res = await fetch('/api/refine', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: state.selectedModel,
        task_key: state.selectedTaskKey,
        text: text,
      }),
      signal: state.abortController.signal,
    });

    const data = await readJson(res);
    const elapsed = ((Date.now() - t0) / 1000).toFixed(1);

    if (!data.ok) {
      processMeta.textContent = '';
      showError(data.error || 'An error occurred.');
      return;
    }

    state.lastResult = data.result;
    renderOutput();
    outputSection.hidden = false;
    processMeta.textContent = `Completed in ${elapsed}s · ${data.model}`;

    outputSection.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  } catch (err) {
    processMeta.textContent = '';
    if (err.name === 'AbortError') {
      showError('Request cancelled. (The model may still finish on the server; the result is discarded.)');
    } else {
      showError('Network error: ' + err.message);
    }
  } finally {
    state.abortController = null;
    setProcessing(false);
  }
}

function cancelProcessing() {
  if (state.abortController) state.abortController.abort();
}

/* ================================================================
   Refresh Models
   ================================================================ */
async function refreshModels() {
  if (state.refreshing || state.processing) return;
  state.refreshing = true;
  if (state.refreshTimerId) {
    clearTimeout(state.refreshTimerId);
    state.refreshTimerId = null;
  }
  refreshModelsBtn.disabled = true;
  refreshIcon.classList.add('spinning');
  refreshLabel.textContent = 'Refreshing…';
  hideError();

  try {
    const data = await readJson(await fetch('/api/refresh', { method: 'POST' }));

    if (!data.ok) {
      showError(data.error || 'Refresh failed.');
      refreshLabel.textContent = 'Refresh';
      return;
    }

    if (state.tasks.length === 0) {
      // Startup had failed and the server just recovered: render the whole page.
      const loaded = await loadStatus();
      if (!loaded) {
        refreshLabel.textContent = 'Refresh';
        return;
      }
    } else {
      state.models = data.models;
      renderModelSelect(data.models);
      renderProviderBadges(extractProviders(data.models));
      if (state.selectedModel) syncBadgeToModel(state.selectedModel);
      setStatus(`${data.models.length} models ready`, 'online');
    }
    refreshLabel.textContent = '✓ Done';
    state.refreshTimerId = setTimeout(() => {
      refreshLabel.textContent = 'Refresh';
      state.refreshTimerId = null;
    }, 2000);
  } catch (err) {
    showError('Refresh failed: ' + err.message);
    refreshLabel.textContent = 'Refresh';
  } finally {
    refreshIcon.classList.remove('spinning');
    state.refreshing = false;
    refreshModelsBtn.disabled = state.processing;
  }
}

async function copyResult() {
  const text = state.lastResult;  // always the raw text, even when showing formatted
  if (!text) return;
  const showCopied = () => {
    if (state.copyTimerId) clearTimeout(state.copyTimerId);
    copyBtn.textContent = '✅ Copied!';
    state.copyTimerId = setTimeout(() => {
      copyBtn.textContent = '⎘ Copy';
      state.copyTimerId = null;
    }, 2000);
  };
  try {
    await navigator.clipboard.writeText(text);
    showCopied();
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
    showCopied();
  }
}

/* ================================================================
   Global helpers
   ================================================================ */

function scrollToApp() {
  $('appSection').scrollIntoView({ behavior: 'smooth' });
  setTimeout(() => inputText.focus(), 600);
}

/* ================================================================
   Event Listeners
   ================================================================ */

refreshModelsBtn.addEventListener('click', refreshModels);

errorDismissBtn.addEventListener('click', hideError);

modelSelect.addEventListener('change', () => {
  setSelectedModel(modelSelect.value);
  syncBadgeToModel(modelSelect.value);
});

inputText.addEventListener('input', () => {
  const len = inputText.value.length;
  charCount.textContent = `${len.toLocaleString()} char${len !== 1 ? 's' : ''}`;
});

processBtn.addEventListener('click', processText);

cancelBtn.addEventListener('click', cancelProcessing);

copyBtn.addEventListener('click', copyResult);

formatToggleBtn.addEventListener('click', () => {
  state.formatted = !state.formatted;
  storageSet(STORAGE_KEYS.formatted, String(state.formatted));
  renderOutput();
});

clearInputBtn.addEventListener('click', () => {
  if (state.processing) return;
  inputText.value = '';
  charCount.textContent = '0 chars';
  outputSection.hidden = true;
  state.lastResult = '';
  hideError();
  processMeta.textContent = '';
  inputText.focus();
});

// Ctrl/Cmd+Enter to process
inputText.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault();
    processText();
  }
});

/* ================================================================
   Init
   ================================================================ */
document.addEventListener('DOMContentLoaded', () => {
  hideError();
  loadStatus();
});

// Expose scrollToApp globally (called from HTML)
window.scrollToApp = scrollToApp;
