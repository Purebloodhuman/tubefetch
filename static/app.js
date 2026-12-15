/* TubeFetch MK-I Frontend Controller */

(() => {
  'use strict';

  const LED_COUNT = 24;

  const state = {
    video: null,
    mode: 'video', // 'video' | 'audio' | 'subtitle'
    quality: 1080,
    videoFormat: 'mp4',
    audioFormat: 'mp3',
    audioBitrate: '192',
    subSource: 'manual', // 'manual' | 'auto'
    subLang: null,
    subFormat: 'srt',
    subFilter: '',
    isInspecting: false,
    activeJobId: null,
    activeEventSource: null,
    jobFinished: false,
  };

  // DOM References
  const el = {
    healthYtdlp: document.getElementById('health-ytdlp'),
    healthFfmpeg: document.getElementById('health-ffmpeg'),
    globalAlert: document.getElementById('global-alert'),
    globalAlertText: document.getElementById('global-alert-text'),
    btnDismissAlert: document.getElementById('btn-dismiss-alert'),
    inspectForm: document.getElementById('inspect-form'),
    urlBay: document.getElementById('url-bay'),
    urlInput: document.getElementById('url-input'),
    urlError: document.getElementById('url-error'),
    btnClear: document.getElementById('btn-clear'),
    btnPaste: document.getElementById('btn-paste'),
    btnInspect: document.getElementById('btn-inspect'),
    btnInspectLabel: document.getElementById('btn-inspect-label'),
    idleBay: document.getElementById('idle-bay'),
    skeletonBay: document.getElementById('skeleton-bay'),
    mediaDeck: document.getElementById('media-deck'),
    videoThumb: document.getElementById('video-thumb'),
    videoDuration: document.getElementById('video-duration'),
    signalBadge: document.getElementById('signal-badge'),
    videoExtLink: document.getElementById('video-ext-link'),
    videoTitle: document.getElementById('video-title'),
    videoStats: document.getElementById('video-stats'),
    tabs: Array.from(document.querySelectorAll('.switch-tab')),
    panelOptions: document.getElementById('panel-options'),
    progressBay: document.getElementById('progress-bay'),
    progressLed: document.getElementById('progress-led'),
    progressStage: document.getElementById('progress-stage'),
    progressPct: document.getElementById('progress-pct'),
    ledMeter: document.getElementById('led-meter'),
    progressFile: document.getElementById('progress-file'),
    progressSpeed: document.getElementById('progress-speed'),
    progressEta: document.getElementById('progress-eta'),
    btnAbort: document.getElementById('btn-abort'),
    estSize: document.getElementById('est-size'),
    btnDownload: document.getElementById('btn-download'),
    btnDownloadLabel: document.getElementById('btn-download-label'),
  };

  // ==================== HELPERS ====================
  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return 'Auto';
    const units = ['B', 'KB', 'MB', 'GB'];
    let val = bytes;
    let i = 0;
    while (val >= 1024 && i < units.length - 1) {
      val /= 1024;
      i++;
    }
    return `${val >= 100 ? val.toFixed(0) : val.toFixed(1)} ${units[i]}`;
  }

  function formatViews(count) {
    if (typeof count !== 'number') return null;
    if (count >= 1_000_000_000) return `${(count / 1_000_000_000).toFixed(1)}B views`;
    if (count >= 1_000_000) return `${(count / 1_000_000).toFixed(1)}M views`;
    if (count >= 1_000) return `${(count / 1_000).toFixed(1)}K views`;
    return `${count} views`;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function showGlobalError(message) {
    el.globalAlertText.textContent = message;
    el.globalAlert.classList.remove('hidden');
    el.globalAlert.focus();
  }

  function hideGlobalError() {
    el.globalAlert.classList.add('hidden');
    el.globalAlertText.textContent = '';
  }

  function setUrlError(message) {
    if (message) {
      el.urlError.textContent = message;
      el.urlError.classList.remove('hidden');
      el.urlBay.classList.add('has-error');
      el.urlInput.setAttribute('aria-invalid', 'true');
    } else {
      el.urlError.textContent = '';
      el.urlError.classList.add('hidden');
      el.urlBay.classList.remove('has-error');
      el.urlInput.removeAttribute('aria-invalid');
    }
  }

  function syncClearButton() {
    el.btnClear.classList.toggle('hidden', !el.urlInput.value.trim());
  }

  // ==================== HEALTH CHECK ====================
  async function loadHealth() {
    try {
      const res = await fetch('/api/health');
      if (!res.ok) throw new Error();
      const data = await res.json();

      el.healthYtdlp.querySelector('.led-dot').className = 'led-dot led-ok';
      el.healthYtdlp.querySelector('.led-label').textContent = `YT-DLP ${data.yt_dlp_version}`;

      if (data.ffmpeg_available) {
        el.healthFfmpeg.querySelector('.led-dot').className = 'led-dot led-ok';
        el.healthFfmpeg.querySelector('.led-label').textContent = 'FFMPEG OK';
      } else {
        el.healthFfmpeg.querySelector('.led-dot').className = 'led-dot led-warn';
        el.healthFfmpeg.querySelector('.led-label').textContent = 'FFMPEG MISSING';
      }
    } catch {
      el.healthYtdlp.querySelector('.led-dot').className = 'led-dot led-err';
      el.healthYtdlp.querySelector('.led-label').textContent = 'SERVER OFFLINE';
    }
  }

  // ==================== LED METER ====================
  function initLedMeter() {
    el.ledMeter.innerHTML = '';
    for (let i = 0; i < LED_COUNT; i++) {
      const seg = document.createElement('span');
      seg.className = 'led-seg';
      el.ledMeter.appendChild(seg);
    }
  }

  function updateLedMeter(percent, status) {
    const clamped = Math.max(0, Math.min(100, Number(percent) || 0));
    const litCount = Math.round((clamped / 100) * LED_COUNT);
    const segments = el.ledMeter.children;

    let litClass = 'lit-orange';
    if (status === 'merging') litClass = 'lit-amber';
    else if (status === 'ready') litClass = 'lit-green';
    else if (status === 'error' || status === 'cancelled') litClass = 'lit-red';

    for (let i = 0; i < segments.length; i++) {
      segments[i].className = i < litCount ? `led-seg ${litClass}` : 'led-seg';
    }

    el.ledMeter.setAttribute('aria-valuenow', String(Math.round(clamped)));
    el.progressPct.textContent = `${Math.round(clamped)}%`;
  }

  // ==================== OPTIONS RENDERING ====================
  function computeEstimatedSize() {
    const v = state.video;
    if (!v) return '—';

    if (state.mode === 'video') {
      const q = v.video_qualities.find((item) => item.height === state.quality);
      if (!q) return 'Best Available';
      const bytes = state.videoFormat === 'mp4' ? q.approx_size_mp4 : q.approx_size_webm;
      return bytes ? `~${formatBytes(bytes)} (${state.videoFormat.toUpperCase()})` : state.videoFormat.toUpperCase();
    }

    if (state.mode === 'audio') {
      if (v.duration && state.audioBitrate !== 'best') {
        const kbps = Number(state.audioBitrate);
        const approxBytes = (kbps * 1000 / 8) * v.duration;
        return `~${formatBytes(approxBytes)} (${state.audioFormat.toUpperCase()})`;
      }
      return `Best Quality (${state.audioFormat.toUpperCase()})`;
    }

    if (!state.subLang) return 'No track selected';
    return `Text Track (.${state.subFormat.toUpperCase()})`;
  }

  function updateActionFooter() {
    el.estSize.textContent = computeEstimatedSize();

    const busy = Boolean(state.activeJobId && !state.jobFinished);
    const missingSub = state.mode === 'subtitle' && !state.subLang;
    el.btnDownload.disabled = !state.video || busy || missingSub;

    if (busy) {
      el.btnDownloadLabel.textContent = 'PROCESSING STREAM...';
    } else if (state.mode === 'video') {
      const qText = state.quality ? `${state.quality}P ` : '';
      el.btnDownloadLabel.textContent = `CAPTURE ${qText}${state.videoFormat.toUpperCase()}`;
    } else if (state.mode === 'audio') {
      el.btnDownloadLabel.textContent = `EXTRACT ${state.audioFormat.toUpperCase()}`;
    } else {
      el.btnDownloadLabel.textContent = `DOWNLOAD .${state.subFormat.toUpperCase()}`;
    }
  }

  function renderOptions() {
    const v = state.video;
    if (!v) return;

    el.tabs.forEach((tab) => {
      const active = tab.dataset.mode === state.mode;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
      if (active) el.panelOptions.setAttribute('aria-labelledby', tab.id);
    });

    if (state.mode === 'video') {
      const qualities = v.video_qualities || [];
      const cardsHtml = qualities.length
        ? qualities
            .map((q) => {
              const active = q.height === state.quality;
              const sizeBytes = state.videoFormat === 'mp4' ? q.approx_size_mp4 : q.approx_size_webm;
              const sizeStr = sizeBytes ? formatBytes(sizeBytes) : 'Auto';
              const fpsStr = q.fps && q.fps > 30 ? `<span class="fps-tag">${q.fps}fps</span>` : '';
              return `
                <button type="button" class="hw-btn quality-btn ${active ? 'is-active' : ''}" data-quality="${q.height}">
                  <span class="quality-left tabular">
                    <span>${escapeHtml(q.label)}</span>
                    ${fpsStr}
                    <span class="tier-tag">${escapeHtml(q.tag)}</span>
                  </span>
                  <span class="quality-size tabular">${escapeHtml(sizeStr)}</span>
                </button>
              `;
            })
            .join('')
        : `
          <button type="button" class="hw-btn quality-btn is-active" data-quality="">
            <span class="quality-left"><span>Best Available</span><span class="tier-tag">AUTO</span></span>
            <span class="quality-size">Auto</span>
          </button>
        `;

      el.panelOptions.innerHTML = `
        <div class="options-header">
          <span class="options-label">Resolution &amp; Stream Quality</span>
          <div class="mini-group" role="group" aria-label="Video container format">
            <button type="button" class="hw-btn mini-btn ${state.videoFormat === 'mp4' ? 'is-active' : ''}" data-vfmt="mp4">MP4</button>
            <button type="button" class="hw-btn mini-btn ${state.videoFormat === 'webm' ? 'is-active' : ''}" data-vfmt="webm">WEBM</button>
          </div>
        </div>
        <div class="option-grid-2">${cardsHtml}</div>
      `;
    } else if (state.mode === 'audio') {
      const bitrates = [
        { id: 'best', label: 'Best', sub: 'Source' },
        { id: '320', label: '320 kbps', sub: 'Studio' },
        { id: '192', label: '192 kbps', sub: 'Balanced' },
        { id: '128', label: '128 kbps', sub: 'Compact' },
      ];

      el.panelOptions.innerHTML = `
        <div class="options-header">
          <span class="options-label">Audio Format</span>
        </div>
        <div class="option-grid-2">
          <button type="button" class="hw-btn audio-card-btn ${state.audioFormat === 'mp3' ? 'is-active' : ''}" data-afmt="mp3">
            <span class="audio-card-title">MP3</span>
            <span class="audio-card-desc">Universal compatibility</span>
          </button>
          <button type="button" class="hw-btn audio-card-btn ${state.audioFormat === 'm4a' ? 'is-active' : ''}" data-afmt="m4a">
            <span class="audio-card-title">M4A (AAC)</span>
            <span class="audio-card-desc">High efficiency native audio</span>
          </button>
        </div>
        <div class="options-header">
          <span class="options-label">Target Bitrate</span>
        </div>
        <div class="option-grid-4">
          ${bitrates
            .map(
              (b) => `
            <button type="button" class="hw-btn bitrate-btn ${state.audioBitrate === b.id ? 'is-active' : ''}" data-abit="${b.id}">
              <span class="bitrate-main tabular">${b.label}</span>
              <span class="bitrate-sub">${b.sub}</span>
            </button>
          `
            )
            .join('')}
        </div>
      `;
    } else {
      const manual = v.subtitles?.manual || [];
      const auto = v.subtitles?.auto || [];
      const activeList = state.subSource === 'manual' ? manual : auto;

      const filterLower = state.subFilter.trim().toLowerCase();
      const filtered = filterLower
        ? activeList.filter(
            (t) => t.name.toLowerCase().includes(filterLower) || t.lang.toLowerCase().includes(filterLower)
          )
        : activeList;

      const listHtml = filtered.length
        ? `<div class="sub-list">
            ${filtered
              .map(
                (t) => `
              <button type="button" class="hw-btn sub-btn ${state.subLang === t.lang ? 'is-active' : ''}" data-sublang="${escapeHtml(t.lang)}">
                <span>${escapeHtml(t.name)}</span>
                <span class="sub-lang-code">${escapeHtml(t.lang)}</span>
              </button>
            `
              )
              .join('')}
          </div>`
        : `<div class="empty-sub-state">${
            activeList.length
              ? 'No subtitle languages match your search.'
              : `No ${state.subSource === 'manual' ? 'official' : 'auto-generated'} subtitles available for this video.`
          }</div>`;

      const showFilter = activeList.length > 8;

      el.panelOptions.innerHTML = `
        <div class="options-header">
          <div class="mini-group" role="group" aria-label="Subtitle source">
            <button type="button" class="hw-btn mini-btn ${state.subSource === 'manual' ? 'is-active' : ''}" data-subsrc="manual">OFFICIAL (${manual.length})</button>
            <button type="button" class="hw-btn mini-btn ${state.subSource === 'auto' ? 'is-active' : ''}" data-subsrc="auto">AUTO-GEN (${auto.length})</button>
          </div>
          <div class="mini-group" role="group" aria-label="Subtitle file format">
            <button type="button" class="hw-btn mini-btn ${state.subFormat === 'srt' ? 'is-active' : ''}" data-subfmt="srt">.SRT</button>
            <button type="button" class="hw-btn mini-btn ${state.subFormat === 'vtt' ? 'is-active' : ''}" data-subfmt="vtt">.VTT</button>
          </div>
        </div>
        ${
          showFilter
            ? `<input type="search" id="sub-filter-input" class="sub-filter-input" placeholder="Filter ${activeList.length} languages (e.g. English, ja, ko)..." value="${escapeHtml(state.subFilter)}" aria-label="Filter subtitle languages" />`
            : ''
        }
        ${listHtml}
      `;

      const filterInput = document.getElementById('sub-filter-input');
      if (filterInput) {
        filterInput.addEventListener('input', (ev) => {
          state.subFilter = ev.target.value;
          const cursorPos = ev.target.selectionStart;
          renderOptions();
          const refreshed = document.getElementById('sub-filter-input');
          if (refreshed) {
            refreshed.focus();
            refreshed.setSelectionRange(cursorPos, cursorPos);
          }
        });
      }
    }

    updateActionFooter();
  }

  function renderVideoDeck(video) {
    state.video = video;

    // Pick sensible default quality (prefer 1080p if available, else highest)
    const qualities = video.video_qualities || [];
    const has1080 = qualities.find((q) => q.height === 1080);
    state.quality = has1080 ? 1080 : qualities[0]?.height || null;

    // Pick sensible default subtitle source & track
    const manual = video.subtitles?.manual || [];
    const auto = video.subtitles?.auto || [];
    if (manual.length > 0) {
      state.subSource = 'manual';
      state.subLang = manual[0].lang;
    } else if (auto.length > 0) {
      state.subSource = 'auto';
      state.subLang = auto[0].lang;
    } else {
      state.subSource = 'manual';
      state.subLang = null;
    }
    state.subFilter = '';

    // Populate Preview Card
    el.videoThumb.src = video.thumbnail || '';
    el.videoThumb.alt = `Thumbnail for ${video.title}`;
    el.videoDuration.textContent = video.is_live ? 'LIVE' : video.duration_string || '0:00';
    el.signalBadge.textContent = video.is_live ? 'LIVE STREAM DETECTED' : 'SIGNAL LOCKED // READY';
    el.videoExtLink.href = video.url;
    el.videoTitle.textContent = video.title;

    const statParts = [video.channel];
    const views = formatViews(video.view_count);
    if (views) statParts.push(views);
    if (video.upload_date) statParts.push(video.upload_date);
    el.videoStats.innerHTML = statParts.map((s) => `<span>${escapeHtml(s)}</span>`).join('<span aria-hidden="true">•</span>');

    el.idleBay.classList.add('hidden');
    el.skeletonBay.classList.add('hidden');
    el.mediaDeck.classList.remove('hidden');

    renderOptions();
  }

  // ==================== INSPECT URL ====================
  async function inspectUrl(rawUrl) {
    const url = (rawUrl || '').trim();
    hideGlobalError();
    setUrlError('');

    if (!url) {
      setUrlError('Please paste a YouTube video URL.');
      el.urlInput.focus();
      return;
    }

    closeActiveStream();
    el.progressBay.classList.add('hidden');

    state.isInspecting = true;
    el.btnInspect.disabled = true;
    el.btnInspectLabel.textContent = 'SCANNING...';
    el.idleBay.classList.add('hidden');
    el.mediaDeck.classList.add('hidden');
    el.skeletonBay.classList.remove('hidden');

    try {
      const res = await fetch('/api/info', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        const msg = data.detail || 'Unable to inspect this YouTube link.';
        if (res.status === 400) {
          setUrlError(msg);
          el.urlInput.focus();
        } else {
          showGlobalError(msg);
        }
        el.skeletonBay.classList.add('hidden');
        if (state.video) el.mediaDeck.classList.remove('hidden');
        else el.idleBay.classList.remove('hidden');
        return;
      }

      renderVideoDeck(data);
    } catch {
      showGlobalError('Could not reach the local TubeFetch server. Make sure it is running.');
      el.skeletonBay.classList.add('hidden');
      if (state.video) el.mediaDeck.classList.remove('hidden');
      else el.idleBay.classList.remove('hidden');
    } finally {
      state.isInspecting = false;
      el.btnInspect.disabled = false;
      el.btnInspectLabel.textContent = 'INSPECT URL';
    }
  }

  // ==================== DOWNLOAD & SSE ====================
  function closeActiveStream() {
    if (state.activeEventSource) {
      state.activeEventSource.close();
      state.activeEventSource = null;
    }
    state.activeJobId = null;
    state.jobFinished = false;
  }

  function triggerBrowserSave(jobId) {
    const link = document.createElement('a');
    link.href = `/api/download/${encodeURIComponent(jobId)}/file`;
    link.rel = 'noopener';
    link.style.display = 'none';
    document.body.appendChild(link);
    link.click();
    setTimeout(() => link.remove(), 1000);
  }

  function updateProgressUI(evt) {
    el.progressBay.classList.remove('hidden');
    el.progressStage.textContent = evt.stage || evt.status;
    el.progressSpeed.textContent = `SPD ${evt.speed || '—'}`;
    el.progressEta.textContent = `ETA ${evt.eta || '—'}`;
    el.progressFile.textContent = evt.filename ? `FILE: ${evt.filename}` : 'Preparing output stream...';
    updateLedMeter(evt.percent, evt.status);

    if (evt.status === 'ready') {
      el.progressLed.className = 'led-dot led-ok';
      el.progressStage.textContent = 'SAVED TO BROWSER — TEMP FILES CLEANED';
      el.btnAbort.textContent = 'DONE';
      el.btnAbort.classList.add('is-done');
    } else if (evt.status === 'merging') {
      el.progressLed.className = 'led-dot led-warn';
      el.btnAbort.textContent = 'ABORT';
      el.btnAbort.classList.remove('is-done');
    } else if (evt.status === 'error' || evt.status === 'cancelled') {
      el.progressLed.className = 'led-dot led-err';
      el.btnAbort.textContent = 'DISMISS';
      el.btnAbort.classList.remove('is-done');
    } else {
      el.progressLed.className = 'led-dot led-active';
      el.btnAbort.textContent = 'ABORT';
      el.btnAbort.classList.remove('is-done');
    }
  }

  async function startDownload() {
    if (!state.video) return;
    hideGlobalError();
    closeActiveStream();

    const payload = {
      url: state.video.url,
      mode: state.mode,
      quality: state.mode === 'video' ? state.quality : null,
      video_format: state.videoFormat,
      audio_format: state.audioFormat,
      audio_bitrate: state.audioBitrate,
      subtitle_lang: state.mode === 'subtitle' ? state.subLang : null,
      subtitle_source: state.subSource,
      subtitle_format: state.subFormat,
    };

    try {
      const res = await fetch('/api/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        showGlobalError(data.detail || 'Could not start download.');
        return;
      }

      const jobId = data.job_id;
      state.activeJobId = jobId;
      state.jobFinished = false;
      updateActionFooter();
      updateProgressUI({
        status: 'preparing',
        percent: 2,
        speed: '—',
        eta: '—',
        stage: 'Initializing download job...',
      });

      const es = new EventSource(`/api/progress/${encodeURIComponent(jobId)}`);
      state.activeEventSource = es;

      es.onmessage = (msg) => {
        let evt;
        try {
          evt = JSON.parse(msg.data);
        } catch {
          return;
        }
        updateProgressUI(evt);

        if (evt.status === 'ready') {
          state.jobFinished = true;
          es.close();
          state.activeEventSource = null;
          updateActionFooter();
          triggerBrowserSave(jobId);
        } else if (evt.status === 'error') {
          state.jobFinished = true;
          es.close();
          state.activeEventSource = null;
          updateActionFooter();
          showGlobalError(evt.error || 'Download failed.');
        } else if (evt.status === 'cancelled') {
          state.jobFinished = true;
          es.close();
          state.activeEventSource = null;
          updateActionFooter();
        }
      };

      es.onerror = () => {
        if (!state.jobFinished) {
          es.close();
          state.activeEventSource = null;
          state.jobFinished = true;
          updateActionFooter();
          showGlobalError('Lost connection to download progress stream.');
        }
      };
    } catch {
      showGlobalError('Network error while starting download.');
      updateActionFooter();
    }
  }

  async function handleAbortOrDismiss() {
    if (state.activeJobId && !state.jobFinished) {
      const id = state.activeJobId;
      try {
        await fetch(`/api/download/${encodeURIComponent(id)}`, { method: 'DELETE' });
      } catch {
        // Ignore network errors during cancel
      }
      closeActiveStream();
      updateProgressUI({
        status: 'cancelled',
        percent: 0,
        speed: '—',
        eta: '—',
        stage: 'Download cancelled — temp files cleaned',
      });
      state.jobFinished = true;
      updateActionFooter();
    } else {
      closeActiveStream();
      el.progressBay.classList.add('hidden');
      updateActionFooter();
    }
  }

  // ==================== EVENT LISTENERS ====================
  el.btnDismissAlert.addEventListener('click', hideGlobalError);

  el.urlInput.addEventListener('input', () => {
    setUrlError('');
    syncClearButton();
  });

  el.btnClear.addEventListener('click', () => {
    el.urlInput.value = '';
    setUrlError('');
    syncClearButton();
    el.urlInput.focus();
  });

  el.btnPaste.addEventListener('click', async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        el.urlInput.value = text.trim();
        syncClearButton();
        setUrlError('');
        inspectUrl(el.urlInput.value);
      }
    } catch {
      el.urlInput.focus();
      setUrlError('Clipboard access was blocked — press Ctrl+V to paste.');
    }
  });

  el.inspectForm.addEventListener('submit', (e) => {
    e.preventDefault();
    inspectUrl(el.urlInput.value);
  });

  // Tab selection + keyboard arrow navigation
  el.tabs.forEach((tab, idx) => {
    tab.addEventListener('click', () => {
      state.mode = tab.dataset.mode;
      renderOptions();
    });

    tab.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        const nextIdx = e.key === 'ArrowRight'
          ? (idx + 1) % el.tabs.length
          : (idx - 1 + el.tabs.length) % el.tabs.length;
        el.tabs[nextIdx].focus();
        state.mode = el.tabs[nextIdx].dataset.mode;
        renderOptions();
      }
    });
  });

  // Dynamic options delegation
  el.panelOptions.addEventListener('click', (e) => {
    const qBtn = e.target.closest('[data-quality]');
    if (qBtn) {
      state.quality = qBtn.dataset.quality ? Number(qBtn.dataset.quality) : null;
      renderOptions();
      return;
    }

    const vfmt = e.target.closest('[data-vfmt]');
    if (vfmt) {
      state.videoFormat = vfmt.dataset.vfmt;
      renderOptions();
      return;
    }

    const afmt = e.target.closest('[data-afmt]');
    if (afmt) {
      state.audioFormat = afmt.dataset.afmt;
      renderOptions();
      return;
    }

    const abit = e.target.closest('[data-abit]');
    if (abit) {
      state.audioBitrate = abit.dataset.abit;
      renderOptions();
      return;
    }

    const subsrc = e.target.closest('[data-subsrc]');
    if (subsrc) {
      state.subSource = subsrc.dataset.subsrc;
      state.subFilter = '';
      const list = state.subSource === 'manual' ? state.video.subtitles.manual : state.video.subtitles.auto;
      state.subLang = list[0]?.lang || null;
      renderOptions();
      return;
    }

    const subfmt = e.target.closest('[data-subfmt]');
    if (subfmt) {
      state.subFormat = subfmt.dataset.subfmt;
      renderOptions();
      return;
    }

    const sublang = e.target.closest('[data-sublang]');
    if (sublang) {
      state.subLang = sublang.dataset.sublang;
      renderOptions();
    }
  });

  el.btnDownload.addEventListener('click', startDownload);
  el.btnAbort.addEventListener('click', handleAbortOrDismiss);

  // ==================== INIT ====================
  initLedMeter();
  syncClearButton();
  loadHealth();
})();
