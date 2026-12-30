/* CKAD Labs — browser desktop, scenario pane, grading, and SSH terminal. */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const labPathMatch = window.location.pathname.match(/^\/lab\/([^/]+)/);
  const LAB_ID = labPathMatch ? decodeURIComponent(labPathMatch[1]) : 'ckad';
  const LAB_BASE = `/api/labs/${encodeURIComponent(LAB_ID)}`;
  let labInfo = null;
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));

  const els = {
    topbarVersion: $('#topbarVersion'), brandOverline: $('#brandOverline'), brandEdition: $('#brandEdition'),
    timer: $('#timer'), timerState: $('#timerState'), timerDot: $('#timerDot'), timerBlock: $('.timer-block'),
    scorePassed: $('#scorePassed'), scoreTotal: $('#scoreTotal'), scoreBar: $('#scoreBar'), scoreRing: $('#scoreRing'),
    questionSelect: $('#questionSelect'), prevQuestion: $('#prevQuestion'), nextQuestion: $('#nextQuestion'),
    examPane: $('#examPane'), examScroll: $('#examScroll'), questionNumber: $('#questionNumber'),
    questionCategory: $('#questionCategory'), questionTitle: $('#questionTitle'), questionInstance: $('#questionInstance'),
    questionPoints: $('#questionPoints'), questionResultChip: $('#questionResultChip'),
    questionFlaggedChip: $('#questionFlaggedChip'), questionBody: $('#questionBody'), docsRow: $('#docsRow'),
    hintFold: $('#hintFold'), hintsBody: $('#hintsBody'), resultPanel: $('#resultPanel'),
    flagButton: $('#flagButton'), flagLabel: $('#flagLabel'), checkButton: $('#checkButton'), checkLabel: $('#checkLabel'),
    workspace: $('#workspace'), desktop: $('#desktop'),
    pauseMenuLabel: $('#pauseMenuLabel'),
    appsButton: $('#appsButton'), appsMenu: $('#appsMenu'),
    healthChip: $('#healthChip'), healthText: $('#healthText'),
    panelTime: $('#panelTime'), panelDate: $('#panelDate'), panelActiveApp: $('#panelActiveApp'),
    terminalWindow: $('#terminalWindow'), terminal: $('#terminal'), terminalCover: $('#terminalCover'),
    terminalCoverTitle: $('#terminalCoverTitle'), terminalCoverText: $('#terminalCoverText'),
    terminalStatus: $('#terminalStatus'), guideWindow: $('#guideWindow'), solutionsWindow: $('#solutionsWindow'),
    solutionsTitle: $('#solutionsTitle'), solutionsBody: $('#solutionsBody'),
    modalBackdrop: $('#modalBackdrop'), modal: $('#modal'), modalEyebrow: $('#modalEyebrow'),
    modalTitle: $('#modalTitle'), modalBody: $('#modalBody'), modalActions: $('#modalActions'), modalClose: $('#modalClose'),
    busyOverlay: $('#busyOverlay'), busyTitle: $('#busyTitle'), busyText: $('#busyText'), toastStack: $('#toastStack'),
    menuButtons: $$('[data-menu]'), windowEls: $$('.window'),
  };

  const state = {
    scenarios: [], meta: null, currentId: 1, exam: null, health: null,
    checking: false, healthPending: false, selectSignature: '',
    modalReturnFocus: null, activeWindow: null, zCounter: 60,
    timer: { elapsedMs: 0, at: Date.now(), running: false },
  };

  let terminal = null;
  let fitAddon = null;
  let termSocket = null;
  let terminalAttempt = 0;
  let terminalTimer = null;
  let terminalFitRaf = 0;

  // --------------------------------------------------------------- small utilities
  function scenario(id = state.currentId) {
    return state.scenarios.find((item) => Number(item.id) === Number(id));
  }

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));
  }

  async function api(path, options = {}) {
    const response = await fetch(path, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    });
    let data = null;
    try { data = await response.json(); } catch (_) { /* non-JSON error */ }
    if (!response.ok) {
      const detail = data && (data.detail || data.message) ? (data.detail || data.message) : `HTTP ${response.status}`;
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    return data;
  }

  function toast(title, message = '', kind = 'info', ms = 5200) {
    const node = document.createElement('div');
    node.className = `toast ${kind}`;
    const iconName = kind === 'ok' ? 'check' : kind === 'warn' ? 'alert' : kind === 'error' ? 'x' : 'info';
    node.innerHTML = `<span class="toast-icon"><svg class="icon"><use href="#i-${iconName}"></use></svg></span><div><strong>${escapeHtml(title)}</strong>${message ? `<span>${escapeHtml(message)}</span>` : ''}</div><button class="toast-x" type="button" aria-label="Dismiss">×</button>`;
    node.querySelector('.toast-x').addEventListener('click', () => node.remove());
    els.toastStack.appendChild(node);
    while (els.toastStack.children.length > 4) els.toastStack.firstElementChild.remove();
    setTimeout(() => { if (node.isConnected) node.remove(); }, ms);
  }

  function clock(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    if (hours > 0) return `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
    return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
  }

  function timeAgo(epochMs) {
    const diff = Math.max(0, Date.now() - Number(epochMs || 0));
    const seconds = Math.floor(diff / 1000);
    if (seconds < 8) return 'just now';
    if (seconds < 60) return `${seconds}s ago`;
    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) return `${minutes}m ago`;
    return `${Math.floor(minutes / 60)}h ago`;
  }

  function resultFor(id = state.currentId) {
    return state.exam && state.exam.results ? state.exam.results[String(id)] : null;
  }

  function setBusy(visible, title = '', text = '') {
    if (title) els.busyTitle.textContent = title;
    if (text) els.busyText.textContent = text;
    els.busyOverlay.hidden = !visible;
  }

  function setTimerFromExam(exam) {
    state.exam = exam;
    state.timer = {
      elapsedMs: Number(exam.elapsedMs || 0),
      at: Date.now(),
      running: !exam.paused && !exam.finished && !exam.stopped,
    };
  }

  function elapsedNow() {
    return state.timer.elapsedMs + (state.timer.running ? Math.max(0, Date.now() - state.timer.at) : 0);
  }

  function applyLabBranding() {
    const code = (labInfo && labInfo.code) || LAB_ID.toUpperCase();
    const number = (labInfo && labInfo.number) || 2026;
    if (els.brandOverline) els.brandOverline.textContent = `K8S LEARNING LABS · ${code} ${number}`;
    if (els.brandEdition) els.brandEdition.textContent = code;
    document.documentElement.dataset.lab = LAB_ID;
  }

  // --------------------------------------------------------------- boot
  async function init() {
    bindGlobalUi();
    bindWindows();
    updateClock();
    initTerminal();
    try {
      const [payload, labsPayload] = await Promise.all([
        api(`${LAB_BASE}/scenarios`),
        api('/api/labs'),
      ]);
      state.scenarios = payload.scenarios || [];
      state.meta = payload.meta || {};
      labInfo = (labsPayload.labs || []).find((item) => item.id === LAB_ID) || null;
      applyLabBranding();
      els.scoreTotal.textContent = String(state.scenarios.length || 17);
      const saved = Number(localStorage.getItem(`${LAB_ID}-current-question`) || '1');
      state.currentId = Number.isInteger(saved) && saved >= 1 && saved <= state.scenarios.length ? saved : 1;
    } catch (error) {
      document.body.innerHTML = `<main style="padding:48px;font-family:system-ui;color:#17324a"><h1>${LAB_ID.toUpperCase()} 2026 is unavailable</h1><p>${escapeHtml(error.message)}</p><p>Start the simulator on the host with <code>./lab.sh up</code>, then reload this page.</p></main>`;
      return;
    }
    try {
      const exam = await api(`${LAB_BASE}/state`);
      setTimerFromExam(exam);
    } catch (error) {
      state.exam = { elapsedMs: 0, paused: false, finished: false, flagged: [], results: {}, total: 17 };
    }
    selectScenario(state.currentId, { resetScroll: true });
    applyExamUi();
    refreshHealth();
    focusWindow(els.terminalWindow);
    setInterval(timerTick, 250);
    setInterval(() => syncState(), 30000);
    setInterval(() => refreshHealth(), 30000);
    setInterval(updateClock, 1000);
  }

  // --------------------------------------------------------------- exam state & timer
  async function syncState() {
    try {
      const exam = await api(`${LAB_BASE}/state`);
      setTimerFromExam(exam);
      applyExamUi();
    } catch (_) { /* The host API can be briefly busy during reset. */ }
  }

  function applyExamUi() {
    if (!state.exam) return;
    maybeFillSelect();
    updateScore();
    updateTimerChrome();
    updateCurrentChrome();
    updateResultPanel(resultFor());
    if (state.activeWindow && state.activeWindow.id === 'solutionsWindow' && !els.solutionsWindow.hidden) renderSolutionWindow();
  }

  function maybeFillSelect() {
    const results = state.exam.results || {};
    const signature = state.scenarios.map((item) => {
      const result = results[String(item.id)];
      return result ? (result.passed ? 'P' : 'F') : '-';
    }).join('');
    if (signature === state.selectSignature) return;
    state.selectSignature = signature;
    els.questionSelect.replaceChildren();
    for (const item of state.scenarios) {
      const result = results[String(item.id)];
      const marker = result ? (result.passed ? '  ✓' : '  ·') : '';
      const option = document.createElement('option');
      option.value = String(item.id);
      option.textContent = `Question ${item.id} · ${item.title}${marker}`;
      els.questionSelect.appendChild(option);
    }
    els.questionSelect.value = String(state.currentId);
  }

  function updateScore() {
    const results = state.exam && state.exam.results ? Object.values(state.exam.results) : [];
    const passed = results.filter((item) => item && item.passed).length;
    const total = state.scenarios.length || 17;
    els.scorePassed.textContent = String(passed);
    els.scoreTotal.textContent = String(total);
    els.scoreBar.style.width = `${Math.round(passed / total * 100)}%`;
    els.scoreRing.style.setProperty('--score', String(Math.round(passed / total * 100)));
  }

  function updateTimerChrome() {
    const exam = state.exam || {};
    els.examPane.classList.toggle('is-paused', Boolean(exam.paused));
    els.examPane.classList.toggle('is-finished', Boolean(exam.finished));
    els.pauseMenuLabel.textContent = exam.paused ? 'Resume timer' : 'Pause timer';
    if (exam.stopped) els.timerState.textContent = 'Lab VM stopped · timer frozen';
    else if (exam.finished) els.timerState.textContent = 'Exam finished · timer frozen';
    else if (exam.paused) els.timerState.textContent = 'Timer paused';
    else els.timerState.textContent = '120-minute lab · elapsed';
  }

  function timerTick() {
    const exam = state.exam || {};
    const elapsed = elapsedNow();
    els.timer.textContent = clock(elapsed);
    if (!exam.finished && !exam.paused && !exam.stopped) {
      const limit = Number(state.meta && state.meta.timeLimitMinutes ? state.meta.timeLimitMinutes : 120) * 60000;
      els.timerState.textContent = elapsed > limit ? 'Over suggested 120-minute limit' : '120-minute lab · elapsed';
    }
    els.timer.setAttribute('aria-label', `Elapsed time ${clock(elapsed)}`);
  }

  async function syncStateNow() {
    try {
      const exam = await api(`${LAB_BASE}/state`);
      setTimerFromExam(exam);
      applyExamUi();
    } catch (error) {
      toast('Could not refresh exam state', error.message, 'error');
    }
  }

  // --------------------------------------------------------------- scenario rendering
  function selectScenario(id, options = {}) {
    if (!state.scenarios.length) return;
    const next = Math.min(state.scenarios.length, Math.max(1, Number(id) || 1));
    state.currentId = next;
    try { localStorage.setItem(`${LAB_ID}-current-question`, String(next)); } catch (_) {}
    const sc = scenario(next);
    els.questionSelect.value = String(next);
    els.questionNumber.textContent = `Question ${sc.id}`;
    els.questionCategory.textContent = sc.category || '';
    els.questionTitle.textContent = sc.title;
    els.questionInstance.textContent = sc.instance || 'labs-control';
    els.questionPoints.textContent = `${sc.points || 1} point${Number(sc.points || 1) === 1 ? '' : 's'}`;
    els.questionBody.innerHTML = sc.prompt || '';
    els.docsRow.innerHTML = (sc.docs || []).map((doc) => `<a class="doc-link" href="${escapeHtml(doc.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(doc.title)}</a>`).join('');
    els.hintsBody.innerHTML = (sc.hints || []).length
      ? `<ul>${sc.hints.map((hint) => `<li>${hint}</li>`).join('')}</ul>`
      : '<p>No hints for this scenario.</p>';
    els.hintFold.open = false;
    els.prevQuestion.disabled = next <= 1;
    els.nextQuestion.disabled = next >= state.scenarios.length;
    document.title = `Question ${sc.id} · ${sc.title} — ${(labInfo && labInfo.code) || LAB_ID.toUpperCase()} 2026`;
    updateCurrentChrome();
    updateResultPanel(resultFor());
    if (options.resetScroll) els.examScroll.scrollTop = 0;
    if (!els.solutionsWindow.hidden) renderSolutionWindow();
  }

  function updateCurrentChrome() {
    const sc = scenario();
    if (!sc || !state.exam) return;
    const result = resultFor();
    const flagged = (state.exam.flagged || []).includes(Number(sc.id));
    els.questionResultChip.className = 'meta-chip result-chip ' + (result ? (result.passed ? 'passed' : 'failed') : 'pending');
    const earned = Number((result && result.pointsEarned) || 0);
    const possible = Number((result && result.maxPoints) || (sc.points || 1));
    els.questionResultChip.textContent = result ? (result.passed ? '✓ Passed' : (earned > 0 ? `• Partial ${earned}/${possible}` : '• Needs work')) : 'Not checked';
    els.questionFlaggedChip.hidden = !flagged;
    els.flagButton.classList.toggle('active', flagged);
    els.flagLabel.textContent = flagged ? 'Flagged' : 'Flag';
    els.flagButton.setAttribute('aria-pressed', String(flagged));
    els.flagButton.setAttribute('aria-label', flagged ? 'Remove flag from this question' : 'Flag this question for review');
  }

  function updateResultPanel(result) {
    if (!result) {
      els.resultPanel.hidden = true;
      els.resultPanel.innerHTML = '';
      return;
    }
    els.resultPanel.hidden = false;
    const passed = Boolean(result.passed);
    const earned = Number(result.pointsEarned || 0);
    const possible = Number(result.maxPoints || 1);
    const checks = Array.isArray(result.checks) ? result.checks : [];
    const list = checks.map((check) => `
      <li class="${check.ok ? 'ok' : 'bad'}">
        <span class="check-mark">${check.ok ? '✓' : '×'}</span>
        <span><span class="check-name">${escapeHtml(check.name || 'Check')}</span>${check.detail ? `<span class="check-detail">${escapeHtml(check.detail)}</span>` : ''}</span>
      </li>`).join('');
    els.resultPanel.innerHTML = `
      <div class="result-card ${passed ? 'passed' : 'failed'}">
        <div class="result-summary">
          <span class="result-icon">${passed ? '✓' : '!'}</span>
          <div><strong>${passed ? 'Solution accepted' : 'Not there yet'}</strong>
            <span>${escapeHtml(result.summary || '')} · ${earned}/${possible} points · checked ${timeAgo(result.checkedAt)}</span></div>
          <button class="result-toggle" type="button" aria-expanded="true">Hide checks</button>
        </div>
        <ul class="result-check-list">${list || '<li><span class="check-mark">·</span><span class="check-name">The validator returned no checks.</span></li>'}</ul>
      </div>`;
  }

  els.resultPanel.addEventListener('click', (event) => {
    const button = event.target.closest('.result-toggle');
    if (!button) return;
    const list = $('.result-check-list', els.resultPanel);
    if (!list) return;
    const hide = !list.hidden;
    list.hidden = hide;
    button.textContent = hide ? 'Show checks' : 'Hide checks';
    button.setAttribute('aria-expanded', String(!hide));
  });

  function renderSolutionWindow() {
    const sc = scenario();
    if (!sc) return;
    els.solutionsTitle.textContent = `Simulator Solution — Question ${sc.id}`;
    const steps = (sc.solution || []).map((item, index) => `
      <section class="solution-step">
        <h3 class="solution-step-title">${item.title || `Step ${index + 1}`}</h3>
        ${item.text ? `<p class="solution-step-text">${item.text}</p>` : ''}
        ${item.code ? `<pre class="solution-code"><button class="copy-code" type="button" data-copy-step="${index}">Copy</button>${escapeHtml(item.code)}</pre>` : ''}
      </section>`).join('');
    els.solutionsBody.innerHTML = `
      <h2 class="solutions-heading">${escapeHtml(sc.title)}</h2>
      <p class="solution-subtitle">Question ${sc.id} · ${escapeHtml(sc.category || '')} · instance ${escapeHtml(sc.instance || 'labs-control')}</p>
      ${steps || '<p class="solutions-empty">No worked solution is attached to this scenario.</p>'}`;
  }

  els.solutionsBody.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-copy-step]');
    if (!button) return;
    const code = button.parentElement;
    let text = '';
    if (code) {
      const clone = code.cloneNode(true);
      const cloneButton = clone.querySelector('.copy-code');
      if (cloneButton) cloneButton.remove();
      text = clone.textContent || '';
    }
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = 'Copied ✓';
      setTimeout(() => { button.textContent = 'Copy'; }, 1300);
    } catch (_) { toast('Clipboard unavailable', 'Select the command and copy it manually.', 'warn'); }
  });

  // --------------------------------------------------------------- flags & grading
  async function toggleFlag() {
    const sc = scenario();
    const flagged = (state.exam.flagged || []).includes(Number(sc.id));
    try {
      const exam = await api(`${LAB_BASE}/exam/flag/${sc.id}`, {
        method: 'POST', body: JSON.stringify({ flagged: !flagged }),
      });
      setTimerFromExam(exam);
      applyExamUi();
      toast(flagged ? 'Flag removed' : 'Question flagged', flagged ? 'The question is no longer marked for review.' : 'You can find it again from the flagged marker.', 'info', 2800);
    } catch (error) {
      toast('Could not update flag', error.message, 'error');
    }
  }

  async function checkCurrent() {
    if (state.checking) return;
    state.checking = true;
    els.checkButton.disabled = true;
    els.checkLabel.textContent = 'Checking…';
    try {
      const result = await api(`${LAB_BASE}/check/${state.currentId}`, { method: 'POST' });
      await syncStateNow();
      const passed = Boolean(result.passed);
      toast(passed ? `Question ${state.currentId} passed` : `Question ${state.currentId} needs work`,
        passed ? (result.summary || 'All checks passed.') : (result.summary || 'Review the checks below.'),
        passed ? 'ok' : 'warn');
      if (!passed) { els.hintFold.open = true; }
      setTimeout(() => els.resultPanel.scrollIntoView({ block: 'nearest', behavior: 'smooth' }), 60);
    } catch (error) {
      toast('Check failed to run', error.message, 'error');
    } finally {
      state.checking = false;
      els.checkButton.disabled = false;
      els.checkLabel.textContent = 'Check answer';
    }
  }

  async function checkAll() {
    setBusy(true, 'Checking all 17 scenarios…', 'Running each validator against the live cluster.');
    try {
      const summary = await api(`${LAB_BASE}/check-all`, { method: 'POST' });
      await syncStateNow();
      toast(`${summary.passed} / ${summary.total} scenarios passing`,
        summary.passed === summary.total
          ? 'Every scenario passed. Review or keep exploring.'
          : 'Use the selector to review anything that still needs work.',
        summary.passed === summary.total ? 'ok' : 'info', 6000);
    } catch (error) {
      toast('Check all failed', error.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function togglePause() {
    if (!state.exam) return;
    if (state.exam.finished) { toast('Exam already finished', 'Reset the lab to start a fresh run.', 'info'); return; }
    try {
      const exam = await api(`${LAB_BASE}/exam/pause`, { method: 'POST' });
      setTimerFromExam(exam);
      applyExamUi();
      toast(exam.paused ? 'Timer paused' : 'Timer resumed', exam.paused ? 'Take your time.' : 'The elapsed clock is running again.', 'info', 2800);
    } catch (error) {
      toast('Could not pause timer', error.message, 'error');
    }
  }

  async function finishExam() {
    if (state.exam.finished) { showScore(); return; }
    const results = Object.values(state.exam.results || {});
    const passed = results.filter((r) => r && r.passed).length;
    showModal({
      eyebrow: 'FINISH EXAM', title: 'Submit this run?',
      html: `<p>This freezes the elapsed timer and shows your score summary. You can still review the questions and solutions afterward.</p>
        <div class="warn-box"><strong>${passed} of ${state.scenarios.length}</strong> scenarios are currently passing. Use <em>Check all answers</em> first if you want every scenario graded now.</div>`,
      actions: [
        { label: 'Keep working', className: 'ghost', close: true },
        { label: 'Finish and show score', className: 'primary', onClick: async () => {
          closeModal();
          try {
            const exam = await api(`${LAB_BASE}/exam/finish`, { method: 'POST' });
            setTimerFromExam(exam); applyExamUi(); showScore();
          } catch (error) { toast('Could not finish exam', error.message, 'error'); }
        } },
      ],
    });
  }

  async function resetLab() {
    showModal({
      eyebrow: 'EXAM CONTROLS', title: 'Reset the whole lab?',
      html: `<p>This deletes every lab Namespace, the StorageClass, PVC, Ingress, Docker containers/images, and Docker registry contents. It then restores <code>/course</code> and seeds all 17 scenarios again.</p>
        <div class="warn-box"><strong>This is a full reset.</strong> Your candidate scratch files in <code>/home/candidate</code> are removed, the timer goes back to zero, and all answers are cleared. The ingress controller and CNI stay installed.</div>`,
      actions: [
        { label: 'Cancel', className: 'ghost', close: true },
        { label: 'Reset lab', className: 'danger-solid', onClick: async () => {
          closeModal();
          setBusy(true, 'Resetting the lab…', 'Deleting resources, clearing Docker state, and reseeding all 17 scenarios. This can take a minute.');
          try {
            await api(`${LAB_BASE}/reset`, { method: 'POST' });
            await syncStateNow();
            selectScenario(1);
            reconnectTerminal();
            refreshHealth();
            toast('Lab reset complete', 'Question 1 is ready; every scenario is back to its starting state.', 'ok', 6000);
          } catch (error) {
            toast('Reset failed', error.message, 'error', 9000);
          } finally { setBusy(false); }
        } },
      ],
    });
  }

  // --------------------------------------------------------------- health
  async function refreshHealth() {
    if (state.healthPending) return;
    state.healthPending = true;
    try {
      const health = await api('/api/health');
      state.health = health;
    } catch (error) {
      state.health = { vm: 'unknown', cluster: 'unavailable', detail: error.message };
    } finally {
      state.healthPending = false;
      updateHealthUi();
    }
  }

  function updateHealthUi() {
    const health = state.health || {};
    const ready = health.cluster === 'ready';
    els.healthChip.classList.toggle('down', !ready);
    els.healthText.textContent = ready ? `Kubernetes ${health.version || 'v1.37.4'}` : (health.vm === 'stopped' ? 'Lab VM offline' : 'cluster waiting');
    els.healthChip.title = health.detail || '';
    if (health.version) els.topbarVersion.textContent = String(health.version).replace(/^v/, '');
  }

  async function startVmFromUi() {
    closeModal();
    setBusy(true, 'Starting the lab VM…', 'Booting Kubernetes 1.37 and waiting for the API server.');
    try {
      await api('/api/vm/start', { method: 'POST' });
      for (let i = 0; i < 40; i += 1) {
        await new Promise((resolve) => setTimeout(resolve, 1500));
        const health = await api('/api/health');
        state.health = health;
        updateHealthUi();
        if (health.cluster === 'ready') break;
      }
      reconnectTerminal();
      toast('Lab VM is ready', 'The Kubernetes API is answering again.', state.health && state.health.cluster === 'ready' ? 'ok' : 'warn');
    } catch (error) {
      toast('Could not start the VM', error.message, 'error', 9000);
    } finally { setBusy(false); }
  }

  // --------------------------------------------------------------- modal dialogs
  function showModal({ eyebrow = '', title = '', html = '', actions = [] }) {
    state.modalReturnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    els.modalEyebrow.textContent = eyebrow;
    els.modalTitle.textContent = title;
    els.modalBody.innerHTML = html;
    els.modalActions.replaceChildren();
    for (const action of actions) {
      const node = document.createElement(action.href ? 'a' : 'button');
      if (action.href) { node.href = action.href; node.target = '_blank'; node.rel = 'noopener noreferrer'; }
      else node.type = 'button';
      node.textContent = action.label;
      node.className = action.className || '';
      if (!action.href) node.addEventListener('click', () => {
        if (action.close) closeModal();
        if (action.onClick) void action.onClick();
      });
      els.modalActions.appendChild(node);
    }
    els.modalBackdrop.hidden = false;
    document.body.classList.add('modal-open');
    setTimeout(() => els.modalClose.focus(), 30);
  }

  function closeModal() {
    if (els.modalBackdrop.hidden) return;
    els.modalBackdrop.hidden = true;
    document.body.classList.remove('modal-open');
    const target = state.modalReturnFocus;
    state.modalReturnFocus = null;
    if (target && target.isConnected) target.focus();
  }

  function showLabInfo() {
    const health = state.health || {};
    const ready = health.cluster === 'ready';
    const platformName = (window.__labUiConfig && window.__labUiConfig.platform) || 'lima';
    const onOpenShift = platformName === 'openshift';
    const vmKind = onOpenShift ? 'KubeVirt VM' : (platformName === 'kvm' ? 'KVM VM' : 'Lima VM');
    const code = (labInfo && labInfo.code) || LAB_ID.toUpperCase();
    const isCka = LAB_ID === 'cka';
    const isCks = LAB_ID === 'cks';
    const endpoint = isCka ? 'http://r500.gateway:30080' : (isCks ? 'https://secure-ingress.test:31443' : 'http://titan.galaxy.mine:30080');
    const aliases = isCks
      ? 'ssh cks3477 / cks8930 / cks5608 / cks7262 / cks2546 / cks4024 · worker labs-worker-1'
      : (isCka
        ? 'ssh cka9412 / cka7968 / cka3962 / cka2556 / cka5774 · workers labs-worker-1/2, labs-staged'
        : 'ssh labs-control / ckad7326 / ckad9043');
    const clusterIntro = isCks
      ? 'This CKS Kubernetes 1.37.4 cluster adds Cilium policy enforcement, audit logging, AppArmor, gVisor, Falco and the admission/etcd security fixtures on top of the same multi-node ' + vmKind + '.'
      : (isCka
        ? 'This is a multi-node Kubernetes 1.37.4 cluster in a ' + vmKind + ': a control plane, two joined worker nodes, and labs-staged staged for the upgrade-and-join question.'
        : 'This is a Kubernetes 1.37.4 cluster in a ' + vmKind + ' with a control plane and two worker nodes. The browser terminal is a real SSH shell inside it — everything you type is also possible from <code>./lab.sh ssh</code> on the host.');
    const coursePath = isCks ? '<code>/opt/course/1</code> … <code>/opt/course/17</code>' : '<code>/course/1</code> … <code>/course/17</code>';
    const actions = [
      { label: 'Open field guide', onClick: () => { closeModal(); openApp('docs'); } },
      { label: 'Close', className: 'primary', close: true },
    ];
    if (!ready) actions.unshift({ label: 'Start VM', className: 'primary', onClick: startVmFromUi });
    showModal({
      eyebrow: 'EXAM INFORMATION', title: `Your local ${code} lab`,
      html: `<p>${clusterIntro}</p>
        <div class="info-grid">
          <div class="info-tile"><span>Cluster</span><strong>${escapeHtml(health.version || 'v1.37.4')} · ${ready ? 'Ready' : 'not answering'}</strong></div>
          <div class="info-tile"><span>Nodes</span><strong>${health.readyNodes || '—'} ready / ${health.totalNodes || '—'} total</strong></div>
          <div class="info-tile"><span>VM</span><strong>${onOpenShift ? 'KubeVirt · 4 vCPU · 8 GiB · 30 GiB' : (platformName === 'kvm' ? 'KVM · 4 vCPU · 8 GiB · 50 GiB' : 'Lima · 4 vCPU · 8 GiB · 50 GiB')}</strong></div>
          <div class="info-tile"><span>Terminal</span><strong><code>candidate@labs-control</code></strong></div>
          <div class="info-tile"><span>${isCka ? 'Gateway endpoint' : 'Ingress endpoint'}</span><strong><code>${endpoint}</code></strong></div>
          <div class="info-tile"><span>Local registry</span><strong><code>registry.labs.local:5000</code></strong></div>
          <div class="info-tile"><span>Course files</span><strong>${coursePath}</strong></div>
          <div class="info-tile"><span>Helper aliases</span><strong><code>${aliases}</code></strong></div>
        </div>
        <h3>How this works</h3>
        <p>Every question is seeded in the cluster. Run commands in the terminal as <code>candidate</code>; <code>k</code> is an alias for <code>kubectl</code>, and <code>sudo</code> and <code>sudo docker</code> need no password. Each lab has its own cluster setup: switching labs from the launcher reseeds the cluster and starts a fresh scorecard.</p>
        <h3>Useful host commands</h3>
        <p><code>./lab.sh status</code> · <code>./lab.sh url</code> · <code>./lab.sh ssh</code> · <code>./lab.sh reset</code> · <code>./lab.sh switch &lt;lab&gt;</code> · <code>./lab.sh down</code>. The lab README has the full reference.</p>
        <div class="${ready ? 'success-box' : 'warn-box'}">${ready ? 'The VM and Kubernetes API are reachable.' : 'The VM is not answering. Start it from here or run ./lab.sh up on the host.'}</div>`,
      actions,
    });
  }

  function showShortcuts() {
    showModal({
      eyebrow: 'KEYBOARD', title: 'Shortcuts worth knowing',
      html: `<div class="shortcut-row"><span>Previous question</span><span><kbd>Alt</kbd> <kbd>←</kbd></span></div>
        <div class="shortcut-row"><span>Next question</span><span><kbd>Alt</kbd> <kbd>→</kbd></span></div>
        <div class="shortcut-row"><span>Check the current answer</span><span><kbd>Ctrl</kbd> / <kbd>⌘</kbd> + <kbd>Enter</kbd></span></div>
        <div class="shortcut-row"><span>Clear the terminal</span><span><kbd>Ctrl</kbd> / <kbd>⌘</kbd> + <kbd>K</kbd></span></div>
        <div class="shortcut-row"><span>Close menus / dialogs</span><span><kbd>Esc</kbd></span></div>
        <p style="margin-top:15px;color:#6e8495;font-size:11.5px">Inside the terminal, normal bash shortcuts apply too: <kbd>Tab</kbd> completes, <kbd>↑</kbd> recalls history, and <kbd>Ctrl</kbd>+<kbd>C</kbd> cancels.</p>`,
      actions: [{ label: 'Close', className: 'primary', close: true }],
    });
  }

  function showScore() {
    const results = state.exam.results || {};
    const passed = Object.values(results).filter((result) => result && result.passed).length;
    const total = state.scenarios.length;
    const possible = state.scenarios.reduce((sum, sc) => sum + Number(sc.points || 1), 0);
    const earned = Object.values(results).reduce((sum, result) => sum + Number((result && result.pointsEarned) || 0), 0);
    const percent = possible ? Math.round(earned / possible * 100) : 0;
    const rows = state.scenarios.map((sc) => {
      const result = results[String(sc.id)];
      const stateClass = result ? (result.passed ? 'ok' : 'bad') : 'new';
      const pts = result ? Number(result.pointsEarned || 0) : 0;
      const label = result ? (result.passed ? 'Passed' : (pts > 0 ? `Partial ${pts}/${Number(result.maxPoints || sc.points || 1)}` : 'Needs work')) : 'Not checked';
      const flagged = (state.exam.flagged || []).includes(sc.id) ? ' ⚑' : '';
      return `<tr><td>${String(sc.id).padStart(2, '0')}</td><td>${escapeHtml(sc.title)}${flagged}</td><td><span class="status-pill ${stateClass}">${label}</span></td><td>${pts ? `${pts}/${Number(sc.points || 1)}` : '—'}</td></tr>`;
    }).join('');
    showModal({
      eyebrow: state.exam.finished ? 'FINAL SCORE' : 'PROGRESS SCORE', title: 'K8s Learning Labs score summary',
      html: `<div class="big-score">${earned}<small>/ ${possible} pts · ${percent}%</small></div>
        <p>Fully passed: <strong>${passed} / ${total}</strong>. Partial credit is based on weighted checks. ${state.exam.finished ? 'This run is finished and the timer is frozen.' : 'The timer is still running. Press Check all to refresh every result.'} Flagged questions: ${(state.exam.flagged || []).length}.</p>
        <table class="score-table"><thead><tr><th>#</th><th>Scenario</th><th>Status</th><th>Points</th></tr></thead><tbody>${rows}</tbody></table>`,
      actions: [
        { label: 'Check all answers', onClick: async () => { closeModal(); await checkAll(); } },
        { label: 'Close', className: 'primary', close: true },
      ],
    });
  }

  // --------------------------------------------------------------- menus and commands
  function closeMenus() {
    for (const button of els.menuButtons) {
      button.setAttribute('aria-expanded', 'false');
      const menu = document.getElementById(`menu-${button.dataset.menu}`);
      if (menu) menu.hidden = true;
    }
  }

  function closeAppsMenu() {
    els.appsMenu.hidden = true;
    els.appsButton.setAttribute('aria-expanded', 'false');
  }

  function bindGlobalUi() {
    for (const button of els.menuButtons) {
      button.addEventListener('click', (event) => {
        event.stopPropagation();
        const menu = document.getElementById(`menu-${button.dataset.menu}`);
        const wasHidden = menu.hidden;
        closeMenus(); closeAppsMenu();
        if (wasHidden) { menu.hidden = false; button.setAttribute('aria-expanded', 'true'); }
      });
    }
    els.appsButton.addEventListener('click', (event) => {
      event.stopPropagation();
      const wasHidden = els.appsMenu.hidden;
      closeMenus(); closeAppsMenu();
      if (wasHidden) { els.appsMenu.hidden = false; els.appsButton.setAttribute('aria-expanded', 'true'); }
    });
    document.addEventListener('click', (event) => {
      const command = event.target.closest('[data-command]');
      if (command) {
        closeMenus(); closeAppsMenu();
        void handleCommand(command.dataset.command);
        return;
      }
      const appButton = event.target.closest('[data-app]');
      if (appButton) {
        closeMenus(); closeAppsMenu();
        openApp(appButton.dataset.app);
        return;
      }
      if (!event.target.closest('.menu-wrap')) closeMenus();
      if (!event.target.closest('.apps-anchor')) closeAppsMenu();
    });

    els.questionSelect.addEventListener('change', () => selectScenario(Number(els.questionSelect.value)));
    els.prevQuestion.addEventListener('click', () => selectScenario(state.currentId - 1));
    els.nextQuestion.addEventListener('click', () => selectScenario(state.currentId + 1));
    els.checkButton.addEventListener('click', () => void checkCurrent());
    els.flagButton.addEventListener('click', () => void toggleFlag());
    els.modalClose.addEventListener('click', closeModal);
    els.modalBackdrop.addEventListener('click', (event) => { if (event.target === els.modalBackdrop) closeModal(); });

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        if (!els.modalBackdrop.hidden) { closeModal(); return; }
        closeMenus(); closeAppsMenu();
        return;
      }
      // Do not steal keys from the SSH shell; bash and xterm need Alt+arrow,
      // Ctrl+Enter, etc. as normal terminal input.
      if (event.target && event.target.closest && event.target.closest('#terminalWindow')) return;
      if (event.altKey && event.key === 'ArrowLeft') { event.preventDefault(); selectScenario(state.currentId - 1); return; }
      if (event.altKey && event.key === 'ArrowRight') { event.preventDefault(); selectScenario(state.currentId + 1); return; }
      if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') { event.preventDefault(); void checkCurrent(); }
    });
  }

  async function handleCommand(command) {
    switch (command) {
      case 'toggle-pane':
        els.workspace.classList.toggle('pane-hidden');
        setTimeout(() => { fitTerminal(); refreshHealth(); }, 120);
        break;
      case 'home': window.location.href = '/'; break;
      case 'reconnect-terminal': openApp('terminal'); reconnectTerminal(); break;
      case 'reload': window.location.reload(); break;
      case 'pause': await togglePause(); break;
      case 'check-all': await checkAll(); break;
      case 'finish': await finishExam(); break;
      case 'reset': await resetLab(); break;
      case 'lab-info': showLabInfo(); break;
      case 'shortcuts': showShortcuts(); break;
      case 'open-guide': openApp('docs'); break;
      default: break;
    }
  }

  // --------------------------------------------------------------- window management
  function bindWindows() {
    for (const button of $$('[data-window-action]')) {
      button.addEventListener('click', (event) => {
        event.stopPropagation();
        const win = button.closest('.window');
        if (button.dataset.windowAction === 'close' || button.dataset.windowAction === 'minimize') hideWindow(win);
        else if (button.dataset.windowAction === 'maximize') toggleMaximized(win);
      });
    }
    for (const win of els.windowEls) {
      makeDraggable(win);
      win.addEventListener('pointerdown', () => focusWindow(win), true);
    }
    window.addEventListener('resize', () => {
      fitTerminal();
      keepWindowsInView();
    });
  }

  function openApp(app) {
    if (app === 'terminal') showWindow(els.terminalWindow);
    else if (app === 'docs') showWindow(els.guideWindow);
    else if (app === 'solutions') { renderSolutionWindow(); showWindow(els.solutionsWindow); }
    else if (app === 'score') showScore();
    else if (app === 'info') showLabInfo();
  }

  function showWindow(win) {
    win.hidden = false;
    win.classList.remove('maximized');
    focusWindow(win);
    if (win === els.terminalWindow) setTimeout(fitTerminal, 50);
  }

  function hideWindow(win) {
    win.hidden = true;
    if (state.activeWindow === win) {
      state.activeWindow = null;
      for (const w of els.windowEls) w.classList.remove('is-active');
      els.panelActiveApp.textContent = 'Desktop';
    }
  }

  function focusWindow(win) {
    if (!win || win.hidden) return;
    if (state.activeWindow === win) return;
    if (state.zCounter >= 450) {
      const ordered = els.windowEls.filter((item) => !item.hidden)
        .sort((a, b) => (Number(a.style.zIndex) || 0) - (Number(b.style.zIndex) || 0));
      ordered.forEach((item, index) => { item.style.zIndex = String(60 + index); });
      state.zCounter = 60 + ordered.length;
    }
    state.zCounter += 1;
    win.style.zIndex = String(state.zCounter);
    for (const other of els.windowEls) other.classList.toggle('is-active', other === win);
    state.activeWindow = win;
    els.panelActiveApp.textContent = win.dataset.window === 'terminal'
      ? 'Terminal — candidate@labs-control'
      : win.dataset.window === 'docs' ? 'Kubernetes Field Guide'
        : 'Simulator Solution';
  }

  function toggleMaximized(win) {
    win.classList.toggle('maximized');
    focusWindow(win);
    if (win === els.terminalWindow) setTimeout(fitTerminal, 80);
  }

  function makeDraggable(win) {
    const bar = $('.window-titlebar', win);
    if (!bar) return;
    let drag = null;
    bar.addEventListener('dblclick', (event) => {
      if (event.target.closest('button')) return;
      toggleMaximized(win);
    });
    bar.addEventListener('pointerdown', (event) => {
      if (event.button !== 0 || event.target.closest('button')) return;
      if (win.classList.contains('maximized')) return;
      const desktopRect = els.desktop.getBoundingClientRect();
      const winRect = win.getBoundingClientRect();
      drag = {
        pointerId: event.pointerId, startX: event.clientX, startY: event.clientY,
        left: winRect.left - desktopRect.left, top: winRect.top - desktopRect.top,
        width: winRect.width, height: winRect.height, desktopW: desktopRect.width, desktopH: desktopRect.height,
      };
      try { bar.setPointerCapture(event.pointerId); } catch (_) {}
      event.preventDefault();
    });
    bar.addEventListener('pointermove', (event) => {
      if (!drag) return;
      const nextLeft = Math.min(Math.max(0, drag.left + event.clientX - drag.startX), Math.max(0, drag.desktopW - 90));
      const nextTop = Math.min(Math.max(31, drag.top + event.clientY - drag.startY), Math.max(31, drag.desktopH - 58));
      win.style.left = `${nextLeft}px`;
      win.style.top = `${nextTop}px`;
    });
    const endDrag = (event) => {
      if (!drag) return;
      drag = null;
      try { bar.releasePointerCapture(event.pointerId); } catch (_) {}
    };
    bar.addEventListener('pointerup', endDrag);
    bar.addEventListener('pointercancel', endDrag);
  }

  function keepWindowsInView() {
    if (!els.desktop) return;
    const rect = els.desktop.getBoundingClientRect();
    for (const win of els.windowEls) {
      if (win.hidden || win.classList.contains('maximized')) continue;
      const wr = win.getBoundingClientRect();
      const left = wr.left - rect.left;
      const top = wr.top - rect.top;
      if (left + 70 > rect.width) win.style.left = `${Math.max(0, rect.width - 100)}px`;
      if (top + 40 > rect.height) win.style.top = `${Math.max(31, rect.height - 90)}px`;
    }
  }

  // --------------------------------------------------------------- clock
  function updateClock() {
    const date = new Date();
    els.panelTime.textContent = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
    els.panelDate.textContent = date.toLocaleDateString([], { month: 'short', day: '2-digit' });
  }

  // --------------------------------------------------------------- terminal
  function initTerminal() {
    if (!window.Terminal || !window.FitAddon) {
      setTerminalCover('Terminal library failed to load', true);
      return;
    }
    terminal = new window.Terminal({
      cursorBlink: true,
      cursorStyle: 'block',
      fontFamily: '"SFMono-Regular", Menlo, Monaco, Consolas, "Liberation Mono", monospace',
      fontSize: 13.5,
      lineHeight: 1.18,
      letterSpacing: 0,
      scrollback: 6000,
      allowTransparency: false,
      macOptionIsMeta: true,
      theme: {
        background: '#101a32', foreground: '#e9ecef', cursor: '#326ce5', cursorAccent: '#101a32',
        selectionBackground: '#3e5ca8', selectionInactiveBackground: '#2a3c66',
        black: '#0b1220', red: '#ff7b72', green: '#7ee787', yellow: '#ffd166', blue: '#79b8ff',
        magenta: '#d2a8ff', cyan: '#56d4dd', white: '#e9ecef',
        brightBlack: '#6c757d', brightRed: '#ffa198', brightGreen: '#a5d6a7', brightYellow: '#ffe08a',
        brightBlue: '#adc4f5', brightMagenta: '#e2c2ff', brightCyan: '#9bebf0', brightWhite: '#ffffff',
      },
    });
    fitAddon = new window.FitAddon.FitAddon();
    terminal.loadAddon(fitAddon);
    terminal.open(els.terminal);
    terminal.attachCustomKeyEventHandler((event) => {
      if (event.type !== 'keydown') return true;
      const key = event.key.toLowerCase();
      if ((event.metaKey || event.ctrlKey) && !event.shiftKey && key === 'k') {
        event.preventDefault();
        terminal.clear();
        return false;
      }
      if ((event.metaKey || event.ctrlKey) && key === 'c' && terminal.hasSelection()) {
        event.preventDefault();
        if (navigator.clipboard) navigator.clipboard.writeText(terminal.getSelection()).catch(() => {});
        return false;
      }
      return true;
    });
    terminal.onData((data) => {
      if (termSocket && termSocket.readyState === WebSocket.OPEN) termSocket.send(JSON.stringify({ type: 'input', data }));
    });
    terminal.onResize(({ cols, rows }) => sendTerminalResize(cols, rows));
    new ResizeObserver(() => {
      cancelAnimationFrame(terminalFitRaf);
      terminalFitRaf = requestAnimationFrame(fitTerminal);
    }).observe(els.terminalWindow);
    els.terminalCover.addEventListener('click', () => {
      if (els.terminalCover.classList.contains('error')) reconnectTerminal();
    });
    setTimeout(() => { fitTerminal(); connectTerminal(); }, 80);
  }

  function setTerminalCover(text, isError = false) {
    els.terminalCoverText.textContent = text;
    els.terminalCoverTitle.textContent = isError ? 'Terminal disconnected' : 'Opening terminal';
    els.terminalCover.classList.toggle('error', isError);
    els.terminalCover.classList.remove('hidden');
  }

  function setTerminalStatus(connected, label) {
    els.terminalStatus.innerHTML = `<span class="status-dot"></span>${escapeHtml(label)}`;
    const footer = els.terminalStatus.closest('.terminal-footer');
    if (footer) footer.classList.toggle('is-down', !connected);
  }

  function fitTerminal() {
    if (!terminal || !fitAddon || els.terminalWindow.hidden) return;
    try { fitAddon.fit(); } catch (_) { /* window is between layouts */ }
  }

  function sendTerminalResize(cols, rows) {
    if (!termSocket || termSocket.readyState !== WebSocket.OPEN) return;
    if (!cols || !rows) return;
    termSocket.send(JSON.stringify({ type: 'resize', cols, rows }));
  }

  function terminalUrl() {
    return `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}/ws/terminal`;
  }

  function connectTerminal() {
    if (!terminal) return;
    if (termSocket && (termSocket.readyState === WebSocket.OPEN || termSocket.readyState === WebSocket.CONNECTING)) return;
    if (terminalTimer) { clearTimeout(terminalTimer); terminalTimer = null; }
    setTerminalCover('Opening SSH session…', false);
    setTerminalStatus(false, 'SSH · connecting');
    let socket;
    try { socket = new WebSocket(terminalUrl()); } catch (error) { setTerminalCover(error.message, true); return; }
    termSocket = socket;
    socket.binaryType = 'arraybuffer';
    socket.onopen = () => {
      terminalAttempt = 0;
      els.terminalCover.classList.add('hidden');
      els.terminalCover.classList.remove('error');
      setTerminalStatus(true, 'SSH · ready');
      fitTerminal();
      if (terminal.cols && terminal.rows) sendTerminalResize(terminal.cols, terminal.rows);
      try { terminal.focus(); } catch (_) {}
    };
    socket.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        terminal.write(new Uint8Array(event.data));
        return;
      }
      try {
        const message = JSON.parse(event.data);
        if (message.type === 'error') {
          terminal.writeln(`\r\n\x1b[31m[terminal] ${message.message}\x1b[0m`);
        }
      } catch (_) { /* ignore non-JSON text */ }
    };
    socket.onerror = () => { /* onclose will handle the reconnect */ };
    socket.onclose = () => {
      if (termSocket === socket) termSocket = null;
      if (els.terminalWindow.hidden) return;
      setTerminalStatus(false, 'SSH · disconnected');
      setTerminalCover('Terminal disconnected — click to retry', true);
      terminalAttempt += 1;
      const wait = Math.min(15000, 1200 * terminalAttempt);
      terminalTimer = setTimeout(() => connectTerminal(), wait);
    };
  }

  function reconnectTerminal() {
    if (terminalTimer) { clearTimeout(terminalTimer); terminalTimer = null; }
    terminalAttempt = 0;
    if (termSocket) {
      const old = termSocket;
      termSocket = null;
      old.onclose = null;
      old.onerror = null;
      try { old.close(); } catch (_) {}
    }
    setTerminalCover('Opening SSH session…', false);
    setTerminalStatus(false, 'SSH · connecting');
    connectTerminal();
  }

  // Ack: some browsers require the user to click the terminal once before keyboard focus.
  // The shell also gets focus on connect, and on each window focus.
  document.addEventListener('pointerdown', (event) => {
    if (event.target.closest('#terminalWindow') && terminal && !event.target.closest('.window-btn')) {
      setTimeout(() => { try { terminal.focus(); } catch (_) {} }, 0);
    }
  });

  init();
})();
