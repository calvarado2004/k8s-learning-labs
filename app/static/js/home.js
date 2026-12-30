/* K8s Learning Labs — lab launcher */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));

  const els = {
    clusterPill: $('#clusterPill'),
    clusterPillText: $('#clusterPillText'),
    refreshButton: $('#refreshButton'),
    consoleState: $('#consoleState'),
    consoleStateText: $('#consoleStateText'),
    consoleVersion: $('#consoleVersion'),
    consoleActive: $('#consoleActive'),
    consoleNodes: $('#consoleNodes'),
    nodeList: $('#nodeList'),
    labGrid: $('#labGrid'),
    heroNote: $('#heroNote'),
    switchBackdrop: $('#switchBackdrop'),
    switchTitle: $('#switchTitle'),
    switchEyebrow: $('#switchEyebrow'),
    switchBody: $('#switchBody'),
    switchConfirm: $('#switchConfirm'),
    switchCancel: $('#switchCancel'),
    switchStay: $('#switchStay'),
    busyOverlay: $('#busyOverlay'),
    busyTitle: $('#busyTitle'),
    busyText: $('#busyText'),
    homeToast: $('#homeToast'),
    labsSection: $('#labs'),
    destroyClusterButton: $('#destroyClusterButton'),
    setupPanel: $('#setupPanel'),
    setupKicker: $('#setupKicker'),
    setupTitle: $('#setupTitle'),
    setupText: $('#setupText'),
    setupControls: $('#setupControls'),
    setupLabSelect: $('#setupLabSelect'),
    setupDeployButton: $('#setupDeployButton'),
    setupProgress: $('#setupProgress'),
    setupStep: $('#setupStep'),
    setupDetail: $('#setupDetail'),
    setupProgressBar: $('#setupProgressBar'),
  };

  let labs = [];
  let activeLabId = null;
  let health = null;
  let vmRunning = false;
  let vmExists = true;
  let setup = null;
  let pendingTargetId = null;
  let busy = false;
  let modalMode = 'activate';
  let toastTimer = null;
  let buildPollTimer = null;
  let deployInFlight = false;

  function showToast(message) {
    if (!els.homeToast) return;
    if (toastTimer) clearTimeout(toastTimer);
    els.homeToast.textContent = message;
    els.homeToast.hidden = false;
    toastTimer = setTimeout(() => { els.homeToast.hidden = true; }, 4200);
  }

  async function api(path, options = {}) {
    const response = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...options });
    let data = null;
    try { data = await response.json(); } catch (_) { /* no body */ }
    if (!response.ok) {
      const detail = data && (data.detail || data.message) ? (data.detail || data.message) : `HTTP ${response.status}`;
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    return data;
  }

  function clock(ms) {
    const total = Math.max(0, Math.floor(Number(ms || 0) / 1000));
    const minutes = Math.floor(total / 60);
    const seconds = total % 60;
    return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
  }

  function activeLab() {
    return labs.find((lab) => lab.id === activeLabId) || null;
  }

  function supervisorFor(lab) {
    if (!lab) return '';
    if (lab.id === 'cka') return 'CKA · Administrator';
    if (lab.id === 'cks') return 'CKS · Security Specialist';
    return 'CKAD · Application Developer';
  }

  function renderHealth() {
    if (!health) {
      els.clusterPill.classList.add('down');
      els.clusterPillText.textContent = 'Cluster unavailable';
      els.consoleState.classList.add('down');
      els.consoleStateText.textContent = 'Unavailable';
      els.consoleVersion.textContent = '—';
      els.consoleNodes.textContent = '—';
      els.nodeList.innerHTML = '';
      return;
    }
    const ready = health.cluster === 'ready';
    const building = health.cluster === 'provisioning';
    const absent = health.vm === 'absent';
    const readyNodes = Number(health.readyNodes || 0);
    const totalNodes = Number(health.totalNodes || 0);
    els.clusterPill.classList.toggle('down', !ready);
    els.clusterPillText.textContent = ready
      ? `${readyNodes}/${totalNodes} nodes ready`
      : (building ? 'Building cluster…' : (absent ? 'No cluster' : (health.vm === 'stopped' ? 'Lab VM stopped' : 'Cluster waiting')));
    els.clusterPill.title = health.detail || '';
    els.consoleState.classList.toggle('down', !ready);
    els.consoleStateText.textContent = ready
      ? 'Ready'
      : (building ? 'Building' : (absent ? 'No cluster' : (health.vm === 'stopped' ? 'Offline' : 'Waiting')));
    els.consoleVersion.textContent = health.version || '—';
    els.consoleNodes.textContent = totalNodes ? `${readyNodes} / ${totalNodes}` : '—';
    const current = activeLab();
    els.consoleActive.textContent = current ? `${current.code} ${current.number}` : (health.activeLab ? health.activeLab.toUpperCase() : '—');
    els.nodeList.innerHTML = (health.nodes || []).map((node) => `
      <span class="node-chip ${node.ready ? '' : 'not-ready'} ${node.controlPlane ? 'control' : ''}" title="${esc(node.version || '')}">
        <i></i>${esc(node.name || 'node')}${node.controlPlane ? ' · control plane' : ''}
      </span>`).join('');
  }

  function progressMarkup(lab) {
    if (!lab.active) return '';
    const p = lab.progress || {};
    const passed = Number(p.passed || 0);
    const total = Number(lab.scenarios || 17);
    const pct = Math.round((passed / Math.max(1, total)) * 100);
    let timeLabel = clock(p.elapsedMs);
    if (lab.active && !vmRunning) timeLabel = 'stopped';
    else if (p.finished) timeLabel = 'finished';
    else if (p.paused) timeLabel = 'paused';
    return `
      <div class="lab-progress">
        <div class="lab-progress-label"><span>Scorecard <b>${passed} of ${total} passed</b></span><span>${timeLabel}</span></div>
        <div class="progress-rail" aria-hidden="true"><i style="width: ${pct}%"></i></div>
      </div>`;
  }

  function cardMarkup(lab, index) {
    const active = Boolean(lab.active);
    const running = active && vmRunning;
    const stopped = active && !vmRunning;
    const buttonLabel = `Start ${lab.code} ${lab.number}`;
    const actionLabel = running ? `Open ${lab.code} ${lab.number}` : buttonLabel;
    const progress = progressMarkup(lab);
    const note = active
      ? (vmRunning
        ? `<b>${lab.progress && lab.progress.paused ? 'Timer paused' : 'Cluster loaded'}</b>Results stay on this machine`
        : `<b>Lab VM stopped</b>Progress and timer preserved`)
      : `<b>Fresh start</b>Switching reseeds the cluster`;
    const status = active ? (vmRunning ? 'active' : 'stopped') : '';
    const statusLabel = active ? (vmRunning ? 'Active lab' : 'Stopped') : 'Available';
    const stopButton = running
      ? `<button class="lab-stop-button" type="button" data-lab-stop="${esc(lab.id)}" aria-label="Stop the ${esc(lab.code)} ${esc(lab.number)} lab" title="Stop the lab VM"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/></svg><span>Stop</span></button>`
      : '';
    return `
      <article class="lab-card ${active ? 'is-active' : ''} ${stopped ? 'is-stopped' : ''}" data-accent="${esc(lab.accent || 'cyan')}" data-index="${String(index + 1).padStart(2, '0')}" data-lab="${esc(lab.id)}">
        <div class="lab-top">
          <span class="lab-code"><span>${esc(lab.code)}</span><span class="lab-number">${esc(lab.number)}</span></span>
          <span class="lab-status ${status}"><i></i>${statusLabel}</span>
        </div>
        <div class="lab-copy">
          <span class="lab-track">${esc(lab.track)}</span>
          <h3 class="lab-name">${esc(lab.name)}</h3>
          <p class="lab-tagline">${esc(lab.tagline)}</p>
          <p class="lab-description">${esc(lab.description)}</p>
        </div>
        <div class="lab-skills">${(lab.skills || []).map((skill) => `<span class="lab-skill">${esc(skill)}</span>`).join('')}</div>
        <div class="lab-meta">
          <span><i class="meta-dot"></i><b>${esc(lab.scenarios)}</b> scenarios</span>
          <span><i class="meta-dot"></i><b>${esc(lab.timeLimitMinutes || 120)}</b> min</span>
          <span><i class="meta-dot"></i><b>Kubernetes</b> 1.37.4</span>
        </div>
        ${progress}
        <div class="lab-actions">
          <div class="lab-action-buttons">
            <button class="lab-button" type="button" data-lab-action="${esc(lab.id)}">${esc(actionLabel)} <span aria-hidden="true">→</span></button>
            ${stopButton}
          </div>
          <span class="lab-actions-note">${note}</span>
        </div>
      </article>`;
  }

  function renderLabs() {
    els.labGrid.innerHTML = labs.map(cardMarkup).join('');
    const total = labs.reduce((sum, lab) => sum + Number(lab.scenarios || 0), 0);
    els.heroNote.textContent = `${total} scenarios · ${labs.length} labs · 1 local cluster`;
  }

  function setupBuilding() {
    return Boolean(setup && (setup.state === 'starting' || setup.state === 'provisioning'));
  }

  function setupFailed() {
    return Boolean(setup && setup.state === 'failed');
  }

  function setupTargetLab() {
    const selected = els.setupLabSelect.value;
    return labs.find((lab) => lab.id === selected)
      || labs.find((lab) => lab.id === activeLabId)
      || labs[0] || null;
  }

  function syncSetupControls() {
    if (!els.setupLabSelect) return;
    const ids = labs.map((lab) => lab.id).join(',');
    if (els.setupLabSelect.dataset.ids !== ids) {
      els.setupLabSelect.innerHTML = labs.map((lab) =>
        `<option value="${esc(lab.id)}">${esc(lab.code)} ${esc(lab.number)} — ${esc(lab.name)}</option>`).join('');
      els.setupLabSelect.dataset.ids = ids;
      els.setupLabSelect.value = activeLabId || (labs[0] && labs[0].id) || '';
    }
    const valid = new Set(labs.map((lab) => lab.id));
    if (!els.setupLabSelect.value || !valid.has(els.setupLabSelect.value)) {
      els.setupLabSelect.value = activeLabId || (labs[0] && labs[0].id) || '';
    }
    const target = setupTargetLab();
    if (target) {
      els.setupDeployButton.textContent = `${setupFailed() ? 'Destroy and redeploy' : 'Deploy'} ${target.code} ${target.number} from scratch →`;
    }
  }

  function renderSetup() {
    const show = setupBuilding() || setupFailed() || !vmExists || deployInFlight;
    els.setupPanel.hidden = !show;
    els.labsSection.hidden = show;
    els.destroyClusterButton.hidden = !(vmExists && !setupBuilding() && !deployInFlight);
    if (!show) {
      els.setupProgress.hidden = true;
      els.setupControls.hidden = false;
      return;
    }
    syncSetupControls();
    if (setupBuilding() || deployInFlight) {
      const s = setup || {};
      const total = Math.max(1, Number(s.total) || 6);
      const step = Math.min(total, Math.max(0, Number(s.step) || 0));
      els.setupKicker.textContent = 'BUILDING CLUSTER';
      els.setupTitle.textContent = s.title || 'Deploying the lab';
      els.setupText.textContent = 'Kubernetes 1.37.4 and the lab tooling are being installed. Leave this page open — it switches back automatically.';
      els.setupControls.hidden = true;
      els.setupProgress.hidden = false;
      els.setupStep.textContent = `STEP ${Math.max(1, step)} OF ${total}`;
      els.setupDetail.textContent = s.detail || 'Preparing the deployment…';
      els.setupProgressBar.style.width = `${Math.max(5, Math.round((Math.max(1, step) / total) * 100))}%`;
      return;
    }
    if (setupFailed()) {
      els.setupKicker.textContent = 'BUILD FAILED';
      els.setupTitle.textContent = setup.title || 'Deployment failed';
      els.setupText.textContent = setup.detail || 'The build stopped. Inspect the terminal log, then destroy and redeploy.';
      els.setupControls.hidden = false;
      els.setupProgress.hidden = true;
      return;
    }
    els.setupKicker.textContent = 'NO CLUSTER';
    els.setupTitle.textContent = 'Deploy a lab from scratch';
    els.setupText.textContent = 'No lab VM exists. Choose a track and deploy a fresh Kubernetes 1.37.4 cluster. First boot takes 10–20 minutes.';
    els.setupControls.hidden = false;
    els.setupProgress.hidden = true;
  }

  function showModalFor(lab) {
    const current = activeLab();
    if (!current) return;
    modalMode = 'activate';
    pendingTargetId = lab.id;
    els.switchEyebrow.textContent = 'SWITCH LAB';
    els.switchTitle.textContent = `Start ${lab.code} ${lab.number}?`;
    els.switchBody.innerHTML = `
      <p>${vmRunning ? '' : 'The lab VM is currently stopped. '}You're currently in <strong>${esc(current.code)} ${esc(current.number)}</strong>. Switching to <strong>${esc(lab.code)} ${esc(lab.number)}</strong> replaces the cluster's current lab setup with the ${esc(lab.code)} scenarios.</p>
      <div class="switch-pair">
        <div class="switch-side"><span>Current lab</span><strong>${esc(current.code)} ${esc(current.number)}</strong></div>
        <span class="switch-arrow" aria-hidden="true">→</span>
        <div class="switch-side"><span>Next lab</span><strong>${esc(lab.code)} ${esc(lab.number)}</strong></div>
      </div>
      <div class="switch-warning"><strong>This is a full switch.</strong> Kubernetes resources, <code>/course</code> files, the current timer and scorecard will be reseeded for ${esc(lab.code)} ${esc(lab.number)}. The new lab starts at 0 / ${esc(lab.scenarios)} with a fresh 120-minute clock.</div>
      <p id="switchError" role="alert" style="display:none;color:#f0a095;margin:11px 0 0"></p>`;
    els.switchConfirm.textContent = `Start ${lab.code} ${lab.number}`;
    els.switchStay.textContent = `Stay in ${current.code} ${current.number}`;
    els.switchBackdrop.hidden = false;
    document.body.classList.add('modal-open');
    setTimeout(() => els.switchConfirm.focus(), 40);
  }

  function showStopModal(lab) {
    const current = activeLab();
    if (!current || current.id !== lab.id || !vmRunning) return;
    modalMode = 'stop';
    pendingTargetId = lab.id;
    els.switchEyebrow.textContent = 'STOP LAB';
    els.switchTitle.textContent = `Stop ${lab.code} ${lab.number}?`;
    els.switchBody.innerHTML = `
      <p>This shuts down the shared lab VM and ends its open terminal sessions. The cluster disk, your scorecard and the elapsed timer are preserved.</p>
      <div class="switch-pair">
        <div class="switch-side"><span>Now</span><strong>${esc(lab.code)} ${esc(lab.number)} · running</strong></div>
        <span class="switch-arrow" aria-hidden="true">→</span>
        <div class="switch-side"><span>After stop</span><strong>${esc(lab.code)} ${esc(lab.number)} · stopped</strong></div>
      </div>
      <div class="switch-warning"><strong>No work is lost.</strong> Starting this lab again from this card resumes the preserved session and timer. Choosing a different lab instead will reseed the cluster for that track.</div>
      <p id="switchError" role="alert" style="display:none;color:#f0a095;margin:11px 0 0"></p>`;
    els.switchConfirm.textContent = `Stop ${lab.code} ${lab.number}`;
    els.switchStay.textContent = 'Keep it running';
    els.switchBackdrop.hidden = false;
    document.body.classList.add('modal-open');
    setTimeout(() => els.switchStay.focus(), 40);
  }

  function showDestroyModal() {
    const current = activeLab();
    if (!current || !vmExists) return;
    const uiPlatform = window.__labUiConfig && window.__labUiConfig.platform;
    const vmKind = uiPlatform === 'openshift' ? 'KubeVirt VM' : (uiPlatform === 'kvm' ? 'KVM VM' : 'Lima VM');
    modalMode = 'destroy';
    pendingTargetId = current.id;
    els.switchEyebrow.textContent = 'DESTROY CLUSTER';
    els.switchTitle.textContent = `Destroy the ${current.code} ${current.number} cluster?`;
    els.switchBody.innerHTML = `
      <p>This deletes the ${vmKind} <code>k8s-learning-lab</code>: the Kubernetes cluster, every lab's disk state, the course trees, the current scorecard and the timer.</p>
      <div class="switch-warning"><strong>This cannot be undone.</strong> The launcher stays online and switches to the <strong>Deploy from scratch</strong> screen, where you can choose a track and rebuild the VM and Kubernetes again.</div>
      <p id="switchError" role="alert" style="display:none;color:#f0a095;margin:11px 0 0"></p>`;
    els.switchConfirm.textContent = 'Destroy cluster';
    els.switchStay.textContent = 'Keep my cluster';
    els.switchBackdrop.hidden = false;
    document.body.classList.add('modal-open');
    setTimeout(() => els.switchStay.focus(), 40);
  }

  function closeSwitchModal() {
    if (els.switchBackdrop.hidden) return;
    els.switchBackdrop.hidden = true;
    document.body.classList.remove('modal-open');
    pendingTargetId = null;
    modalMode = 'activate';
  }

  function setBusy(visible, title, text) {
    if (title) els.busyTitle.textContent = title;
    if (text) els.busyText.textContent = text;
    els.busyOverlay.hidden = !visible;
  }

  async function activatePendingLab() {
    if (busy || !pendingTargetId) return;
    const target = labs.find((lab) => lab.id === pendingTargetId);
    if (!target) return;
    const current = activeLab();
    busy = true;
    els.switchConfirm.disabled = true;
    els.switchStay.disabled = true;
    setBusy(true, `Starting ${target.code} ${target.number}…`,
      vmRunning
        ? 'Reseeding the Kubernetes cluster, course files and scorecard. This can take a minute.'
        : 'Waking the lab VM, then reseeding the cluster for the new track. This can take a couple of minutes.');
    try {
      const result = await api(`/api/labs/${target.id}/activate`, { method: 'POST' });
      if (!result || !result.ok) throw new Error('Activation did not complete');
      window.location.href = `/lab/${target.id}`;
    } catch (error) {
      setBusy(false);
      busy = false;
      els.switchConfirm.disabled = false;
      els.switchStay.disabled = false;
      const errorBox = $('#switchError');
      if (errorBox) {
        errorBox.style.display = 'block';
        errorBox.textContent = `Could not switch labs: ${error.message}`;
      }
    }
  }

  async function stopPendingLab() {
    if (busy || !pendingTargetId) return;
    const target = labs.find((lab) => lab.id === pendingTargetId);
    if (!target) return;
    busy = true;
    els.switchConfirm.disabled = true;
    els.switchStay.disabled = true;
    setBusy(true, `Stopping ${target.code} ${target.number}…`,
      'Shutting down the lab VM. Your cluster disk, progress and timer are preserved.');
    try {
      const result = await api(`/api/labs/${target.id}/stop`, { method: 'POST' });
      if (!result || !result.ok) throw new Error('Stop did not complete');
      busy = false;
      els.switchConfirm.disabled = false;
      els.switchStay.disabled = false;
      setBusy(false);
      closeSwitchModal();
      await loadAll();
      showToast(`${target.code} ${target.number} stopped. Progress and timer are preserved.`);
    } catch (error) {
      busy = false;
      setBusy(false);
      els.switchConfirm.disabled = false;
      els.switchStay.disabled = false;
      const errorBox = $('#switchError');
      if (errorBox) {
        errorBox.style.display = 'block';
        errorBox.textContent = `Could not stop the lab VM: ${error.message}`;
      }
    }
  }

  async function startStoppedLab(lab) {
    if (busy) return;
    busy = true;
    setBusy(true, `Starting ${lab.code} ${lab.number}…`,
      'Waking the lab VM and its Kubernetes cluster. Your progress and timer are preserved.');
    try {
      const result = await api(`/api/labs/${lab.id}/activate`, { method: 'POST' });
      if (!result || !result.ok) throw new Error('Start did not complete');
      window.location.href = `/lab/${lab.id}`;
    } catch (error) {
      busy = false;
      setBusy(false);
      await loadAll();
      showToast(`Could not start ${lab.code} ${lab.number}: ${error.message}`);
    }
  }

  async function destroyPendingCluster() {
    if (busy || !pendingTargetId) return;
    const target = labs.find((lab) => lab.id === pendingTargetId);
    if (!target) return;
    busy = true;
    els.switchConfirm.disabled = true;
    els.switchStay.disabled = true;
    setBusy(true, `Destroying ${target.code} ${target.number}…`,
      `Stopping and deleting the ${vmKind}. The launcher stays online.`);
    try {
      const result = await api(`/api/labs/${target.id}/destroy`, { method: 'POST' });
      if (!result || !result.ok) throw new Error('Destroy did not complete');
      busy = false;
      els.switchConfirm.disabled = false;
      els.switchStay.disabled = false;
      setBusy(false);
      closeSwitchModal();
      await loadAll();
      showToast(`${target.code} ${target.number} cluster destroyed. Deploy a fresh lab from scratch.`);
    } catch (error) {
      busy = false;
      setBusy(false);
      els.switchConfirm.disabled = false;
      els.switchStay.disabled = false;
      const errorBox = $('#switchError');
      if (errorBox) {
        errorBox.style.display = 'block';
        errorBox.textContent = `Could not destroy the cluster: ${error.message}`;
      }
    }
  }

  async function deployFromScratch() {
    if (busy) return;
    const lab = setupTargetLab();
    if (!lab) return;
    const failedBuild = setupFailed();
    deployInFlight = true;
    busy = true;
    setup = {
      state: 'provisioning', step: 0, total: 6,
      title: `Deploying ${lab.code} ${lab.number}`,
      detail: 'Starting the deployment…',
    };
    renderSetup();
    startBuildPoll();
    try {
      if (failedBuild) {
        const failedLab = activeLab();
        if (!failedLab) throw new Error('No active lab to clear');
        const destroyed = await api(`/api/labs/${failedLab.id}/destroy`, { method: 'POST' });
        if (!destroyed || !destroyed.ok) throw new Error('Could not clear the failed cluster');
      }
      const result = await api(`/api/labs/${lab.id}/activate`, { method: 'POST' });
      if (!result || !result.ok) throw new Error('Deployment did not complete');
      window.location.href = `/lab/${lab.id}`;
    } catch (error) {
      deployInFlight = false;
      busy = false;
      stopBuildPoll();
      await loadAll();
      showToast(`Could not deploy ${lab.code} ${lab.number}: ${error.message}`);
    }
  }

  function startBuildPoll() {
    if (buildPollTimer) return;
    buildPollTimer = setInterval(async () => {
      try {
        const [labsPayload, healthPayload] = await Promise.all([api('/api/labs'), api('/api/health')]);
        applyPayload(labsPayload, healthPayload);
      } catch (_) {
        // Keep polling during a transient boot-time disconnect.
      }
    }, 1500);
  }

  function stopBuildPoll() {
    if (buildPollTimer) clearInterval(buildPollTimer);
    buildPollTimer = null;
  }

  function applyPayload(labsPayload, healthPayload) {
    labs = labsPayload.labs || [];
    activeLabId = labsPayload.active || null;
    vmRunning = labsPayload.vmRunning !== false;
    vmExists = labsPayload.vmExists !== false;
    if (labsPayload.setup) setup = labsPayload.setup;
    else if (!deployInFlight) setup = null;
    health = healthPayload;
    renderHealth();
    renderLabs();
    renderSetup();
    if (setupBuilding() || deployInFlight) startBuildPoll();
    else stopBuildPoll();
  }

  async function loadAll() {
    try {
      const [labsPayload, healthPayload] = await Promise.all([api('/api/labs'), api('/api/health')]);
      applyPayload(labsPayload, healthPayload);
    } catch (error) {
      els.clusterPill.classList.add('down');
      els.clusterPillText.textContent = 'K8s Learning Labs offline';
      els.labGrid.innerHTML = `<div class="lab-card" style="grid-column:1/-1;min-height:220px"><div class="lab-copy"><span class="lab-track">Connection problem</span><h3 class="lab-name">The lab service is not answering.</h3><p class="lab-description">${esc(error.message)}<br>Run <code>./lab.sh up</code> on the host, then refresh this page.</p></div></div>`;
    }
  }

  els.refreshButton.addEventListener('click', async () => {
    els.refreshButton.disabled = true;
    await loadAll();
    els.refreshButton.disabled = false;
  });

  els.labGrid.addEventListener('click', (event) => {
    const stopButton = event.target.closest('[data-lab-stop]');
    if (stopButton) {
      const stoppedLab = labs.find((item) => item.id === stopButton.dataset.labStop);
      if (stoppedLab && stoppedLab.active && vmRunning) showStopModal(stoppedLab);
      return;
    }
    const button = event.target.closest('[data-lab-action]');
    if (!button) return;
    const lab = labs.find((item) => item.id === button.dataset.labAction);
    if (!lab) return;
    if (lab.active) {
      if (vmRunning) window.location.href = `/lab/${lab.id}`;
      else void startStoppedLab(lab);
    } else {
      showModalFor(lab);
    }
  });

  els.switchConfirm.addEventListener('click', () => {
    if (modalMode === 'stop') void stopPendingLab();
    else if (modalMode === 'destroy') void destroyPendingCluster();
    else void activatePendingLab();
  });
  els.destroyClusterButton.addEventListener('click', () => {
    if (vmExists && !setupBuilding() && !deployInFlight) showDestroyModal();
  });
  els.setupDeployButton.addEventListener('click', () => void deployFromScratch());
  els.setupLabSelect.addEventListener('change', syncSetupControls);
  els.switchStay.addEventListener('click', closeSwitchModal);
  els.switchCancel.addEventListener('click', closeSwitchModal);
  els.switchBackdrop.addEventListener('click', (event) => { if (event.target === els.switchBackdrop) closeSwitchModal(); });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !els.switchBackdrop.hidden && !busy) closeSwitchModal();
  });

  loadAll().then(() => {
    const select = new URLSearchParams(window.location.search).get('select');
    if (!select) return;
    const lab = labs.find((item) => item.id === select);
    if (!lab) return;
    window.history.replaceState(null, '', window.location.pathname);
    if (lab.active) window.location.href = `/lab/${lab.id}`;
    else if (!els.switchBackdrop.hidden) return;
    else showModalFor(lab);
  });
})();
