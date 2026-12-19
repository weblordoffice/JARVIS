/* ==========================================================================
   Wesal.ai Dark-Studio Real-Time Voice Call Engine
   - Exact studio equalizer, live YOU / WESAL captions, session notes & history
   - Primary: OpenAI GA Realtime WebRTC (gpt-realtime) + live input transcription
   - Real microphone enumeration/hot-swap, minimize bar, & 96 CRM tools bridge
   ========================================================================== */
(function () {
  "use strict";

  const hud = document.getElementById("wesal-voice-hud");
  if (!hud) return;

  const orbTrigger = document.getElementById("wesal-voice-orb");
  const stateLabel = document.getElementById("wesal-voice-state");
  const subStateLabel = document.getElementById("wesal-voice-substate");
  const modeSub = document.getElementById("wesal-voice-mode-sub");
  const timerEl = document.getElementById("wesal-voice-timer");
  const miniBar = document.getElementById("wesal-voice-mini-bar");
  const miniTimerEl = document.getElementById("wesal-voice-mini-timer");
  const expandBtn = document.getElementById("wesal-voice-expand-btn");
  const miniEndBtn = document.getElementById("wesal-voice-mini-end");
  const minBtn = document.getElementById("wesal-voice-min-btn");
  const moreBtn = document.getElementById("wesal-voice-more-btn");

  const pillBtn = document.getElementById("wesal-voice-pill-btn");
  const pillNameEl = document.getElementById("wesal-voice-pill-name");
  const galleryPopover = document.getElementById("wesal-voice-gallery-popover");
  const galleryEl = document.getElementById("wesal-voice-gallery");

  const waveCanvas = document.getElementById("wesal-voice-wave");
  const stopRespBtn = document.getElementById("wesal-voice-stop-btn");
  const audioUnlockBtn = document.getElementById("wesal-voice-audio-unlock");
  const userMicPulseEl = document.getElementById("wesal-user-mic-pulse");

  const tabBtns = hud.querySelectorAll("[data-voice-tab]");
  const captionsView = document.getElementById("wesal-voice-captions-view");
  const notesView = document.getElementById("wesal-voice-notes-view");
  const historyView = document.getElementById("wesal-voice-history-view");
  const captionsEmpty = document.getElementById("wesal-captions-empty");
  const captionsLive = document.getElementById("wesal-captions-live");
  const notesEmpty = document.getElementById("wesal-notes-empty");
  const notesList = document.getElementById("wesal-notes-list");
  const historyEmpty = document.getElementById("wesal-history-empty");
  const historyList = document.getElementById("wesal-history-list");

  const actionCard = document.getElementById("wesal-voice-action-card");
  const actionTitleEl = document.getElementById("wesal-action-title");
  const actionSubEl = document.getElementById("wesal-action-sub");
  const actionReviewBtn = document.getElementById("wesal-action-review-btn");
  const confirmBar = document.getElementById("wesal-voice-confirm-bar");

  const typeDrawer = document.getElementById("wesal-voice-type-drawer");
  const typeInput = document.getElementById("wesal-voice-type-input");
  const langSelect = document.getElementById("wesal-voice-lang-select");
  const micSelect = document.getElementById("wesal-voice-mic-select");

  const muteBtn = document.getElementById("wesal-voice-mute-btn");
  const muteCaption = document.getElementById("wesal-voice-mute-caption");
  const typeDockBtn = document.getElementById("wesal-voice-type-btn");
  const audioDockBtn = document.getElementById("wesal-voice-audio-btn");
  const closeBtn = document.getElementById("wesal-voice-close");
  const remoteAudioEl = document.getElementById("wesal-voice-remote-audio");

  const triggerBtn = document.getElementById("voice-command");
  const deskTriggerBtn = document.getElementById("desk-voice-launch");
  const sidebarAgentLabel = document.getElementById("voice-state");

  let isOpen = false;
  let isMinimized = false;
  let currentState = "idle"; // idle | listening | thinking | speaking | muted | confirm
  let isMuted = false;
  let realtimeActive = false;
  let activeTab = "captions";

  let selectedPersona = "coral";
  try {
    const saved = localStorage.getItem("wesal_voice_persona");
    if (saved && ["coral", "sage", "verse", "alloy"].includes(saved)) selectedPersona = saved;
  } catch (_e) {}

  let sessionTimerId = 0;
  let sessionStartMs = 0;
  let greetTimerId = 0;

  let peerConn = null;
  let dataChannel = null;
  let micStream = null;
  let remoteStream = null;

  let audioCtx = null;
  let micAnalyser = null;
  let micFreqData = null;
  let remoteAnalyser = null;
  let remoteFreqData = null;
  let activeFallbackSource = null;

  let recognition = null;
  let silenceSubmitTimer = 0;
  let finalTranscriptBuf = "";
  let lastInterimBuf = "";
  let inFlightController = null;
  let speechEpoch = 0;
  let neuralFallbackAvailable = true;

  let waveRafId = 0;
  let wavePhase = 0;
  const smoothedBars = [0.09, 0.09, 0.09, 0.09, 0.09, 0.09, 0.09, 0.09, 0.09];
  let userSpeaking = false;
  let userSilenceHoldTimer = 0;
  let stoppedRevertTimer = 0;

  // Live Real Session Data State (zero static data)
  let sessionTurns = []; // { id, time, userText, aiText, isStreaming, links: [{label, screen}] }
  let sessionNotes = [];
  let activeTurn = null;
  let pendingActionHandler = null;

  function formatNowTime() {
    const d = new Date();
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }

  function escapeText(str) {
    return String(str || "");
  }

  function ensureAudioCtx() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    if (!audioCtx) audioCtx = new Ctx();
    if (audioCtx.state === "suspended") {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  }

  function unlockAudioContext() {
    ensureAudioCtx();
    if (remoteAudioEl) {
      remoteAudioEl.muted = false;
      remoteAudioEl.volume = 1.0;
    }
    if ("speechSynthesis" in window) {
      try {
        const w = new SpeechSynthesisUtterance(" ");
        w.volume = 0;
        w.rate = 2;
        window.speechSynthesis.speak(w);
        window.speechSynthesis.resume();
      } catch (_e) {}
    }
  }

  function syncWorkspaceLabel() {
    if (!modeSub) return;
    const sync = window.WESAL_VOICE_SYNC || {};
    const info = typeof sync.getWorkspaceInfo === "function" ? sync.getWorkspaceInfo() : {};
    const company = String(info.company_name || "").trim();
    modeSub.textContent = company || "Real-time workspace";
  }

  function syncPersonaUi() {
    const labelMap = { coral: "Coral", sage: "Sage", verse: "Verse", alloy: "Alloy" };
    if (pillNameEl) pillNameEl.textContent = labelMap[selectedPersona] || "Coral";
    if (galleryEl) {
      galleryEl.querySelectorAll("[data-voice-persona]").forEach((btn) => {
        const p = btn.getAttribute("data-voice-persona");
        const active = p === selectedPersona;
        btn.classList.toggle("is-selected", active);
        btn.setAttribute("aria-checked", active ? "true" : "false");
      });
    }
  }
  syncPersonaUi();

  function syncMuteUi() {
    const footerText = document.getElementById("wesal-voice-mic-footer-text");
    if (muteBtn) {
      muteBtn.setAttribute("aria-pressed", isMuted ? "true" : "false");
      muteBtn.classList.toggle("is-muted", isMuted);
      muteBtn.innerHTML = isMuted
        ? '<i class="fas fa-microphone-slash"></i>'
        : '<i class="fas fa-microphone"></i>';
    }
    if (muteCaption) muteCaption.textContent = isMuted ? "Unmute" : "Mute";
    if (footerText) {
      footerText.textContent = isMuted ? "Microphone muted" : "Microphone on";
    }
  }
  syncMuteUi();

  function setUserSpeaking(active) {
    const next = Boolean(active) && !isMuted && currentState === "listening";
    if (userSilenceHoldTimer) {
      window.clearTimeout(userSilenceHoldTimer);
      userSilenceHoldTimer = 0;
    }
    if (next) {
      userSpeaking = true;
      hud.setAttribute("data-user-speaking", "true");
      if (userMicPulseEl) userMicPulseEl.setAttribute("aria-hidden", "false");
      userSilenceHoldTimer = window.setTimeout(() => {
        userSpeaking = false;
        hud.setAttribute("data-user-speaking", "false");
        if (userMicPulseEl) userMicPulseEl.setAttribute("aria-hidden", "true");
      }, 480);
    } else {
      userSpeaking = false;
      hud.setAttribute("data-user-speaking", "false");
      if (userMicPulseEl) userMicPulseEl.setAttribute("aria-hidden", "true");
    }
  }

  function showThinkingMirror(stepTitle, detailLine) {
    setUserSpeaking(false);
    setVoiceState("thinking", stepTitle || "Wesal is thinking...", detailLine || "Querying live CRM records...");
  }

  function hideThinkingMirror() {
    // Thinking integrates directly into the top hero visualizer & headline
  }

  function setVoiceState(nextState, labelText, subText) {
    if (stoppedRevertTimer) {
      window.clearTimeout(stoppedRevertTimer);
      stoppedRevertTimer = 0;
    }
    currentState = nextState;
    hud.setAttribute("data-voice-state", nextState);
    if (nextState !== "listening") {
      userSpeaking = false;
      hud.setAttribute("data-user-speaking", "false");
    }
    if (stateLabel && labelText) stateLabel.textContent = labelText;
    if (subStateLabel) {
      if (subText !== undefined) {
        subStateLabel.textContent = subText;
      } else if (nextState === "speaking") {
        subStateLabel.textContent = "Speak anytime to interrupt";
      } else if (nextState === "thinking") {
        subStateLabel.textContent = "Analyzing and fetching live CRM data...";
      } else if (nextState === "stopped") {
        subStateLabel.textContent = "Paused — speak or tap visualizer to continue";
      } else if (nextState === "muted") {
        subStateLabel.textContent = "Tap Mute or visualizer to resume";
      } else {
        subStateLabel.textContent = "Speak anytime — hands-free";
      }
    }
    if (stopRespBtn) {
      stopRespBtn.hidden = nextState !== "speaking";
    }
    if (sidebarAgentLabel) {
      const map = {
        idle: "Voice Ready",
        listening: "Listening...",
        thinking: "Thinking...",
        speaking: "Speaking",
        stopped: "Paused",
        muted: "Mic Muted",
        confirm: "Confirm Action",
      };
      sidebarAgentLabel.textContent = map[nextState] || "Voice Live";
    }
  }

  function startSessionTimer() {
    stopSessionTimer();
    sessionStartMs = Date.now();
    if (timerEl) timerEl.textContent = "00:00";
    if (miniTimerEl) miniTimerEl.textContent = "00:00";
    sessionTimerId = window.setInterval(() => {
      const secs = Math.max(0, Math.floor((Date.now() - sessionStartMs) / 1000));
      const formatted =
        String(Math.floor(secs / 60)).padStart(2, "0") + ":" + String(secs % 60).padStart(2, "0");
      if (timerEl) timerEl.textContent = formatted;
      if (miniTimerEl) miniTimerEl.textContent = formatted;
    }, 1000);
  }

  function stopSessionTimer() {
    if (sessionTimerId) {
      window.clearInterval(sessionTimerId);
      sessionTimerId = 0;
    }
    if (timerEl) timerEl.textContent = "00:00";
    if (miniTimerEl) miniTimerEl.textContent = "00:00";
  }

  /* --------------------------------------------------------------------------
     Live Captions / Session Notes / History & Action Card Rendering (Real Data)
     -------------------------------------------------------------------------- */
  function inferScreenLinks(data) {
    const links = [];
    const seen = new Set();
    function addLink(label, screen) {
      if (!screen || seen.has(screen)) return;
      seen.add(screen);
      links.push({ label, screen });
    }
    if (data && data.ui_action && data.ui_action.screen) {
      addLink(data.ui_action.label || "Open Page", data.ui_action.screen);
    }
    const intent = String((data && data.matched_intent) || "").toLowerCase();
    if (intent.includes("approv")) addLink("Approvals", "approval");
    if (intent.includes("po") || intent.includes("case")) addLink("PO & Cases", "cases");
    if (intent.includes("lead")) addLink("Leads Board", "leads");
    if (intent.includes("overdue") || intent.includes("revenue")) addLink("Activity Reports", "reports");
    if (data && data.source === "crm_copilot") addLink("Command Desk", "desk");
    return links.slice(0, 3);
  }

  function ensureActiveTurn(defaultUserText) {
    if (!activeTurn) {
      activeTurn = {
        id: "vt_" + (sessionTurns.length + 1),
        time: formatNowTime(),
        userText: defaultUserText || "",
        aiText: "",
        isStreaming: true,
        links: [],
      };
      sessionTurns.push(activeTurn);
    }
    return activeTurn;
  }

  function renderCaptionsView() {
    if (!captionsLive || !captionsEmpty) return;
    if (!sessionTurns.length) {
      captionsEmpty.hidden = false;
      captionsLive.hidden = true;
      captionsLive.innerHTML = "";
      return;
    }
    captionsEmpty.hidden = true;
    captionsLive.hidden = false;
    captionsLive.innerHTML = "";

    // Show the latest active/recent turns smoothly inside Live captions
    const visibleTurns = sessionTurns.slice(-2);
    const sync = window.WESAL_VOICE_SYNC || {};

    visibleTurns.forEach((turn) => {
      if (turn.userText) {
        const uBlock = document.createElement("div");
        uBlock.className = "wesal-cap-block";
        const meta = document.createElement("div");
        meta.className = "wesal-cap-meta";
        const uRole = document.createElement("span");
        uRole.textContent = "YOU";
        const uTime = document.createElement("span");
        uTime.textContent = turn.time;
        meta.appendChild(uRole);
        meta.appendChild(uTime);
        const uText = document.createElement("div");
        uText.className = "wesal-cap-user-text";
        uText.textContent = escapeText(turn.userText);
        uBlock.appendChild(meta);
        uBlock.appendChild(uText);
        captionsLive.appendChild(uBlock);
      }

      if (turn.aiText || turn.isStreaming) {
        const aBlock = document.createElement("div");
        aBlock.className = "wesal-cap-block";
        const meta = document.createElement("div");
        meta.className = "wesal-cap-meta";
        const tag = document.createElement("span");
        tag.className = "wesal-cap-ai-tag";
        tag.innerHTML = '<i class="fas fa-wave-square"></i> WESAL';
        meta.appendChild(tag);
        aBlock.appendChild(meta);

        const aText = document.createElement("div");
        aText.className = "wesal-cap-ai-text";
        aText.textContent = escapeText(turn.aiText || "");
        if (turn.isStreaming) {
          const caret = document.createElement("span");
          caret.className = "wesal-cap-caret";
          aText.appendChild(caret);
        }
        aBlock.appendChild(aText);

        if (Array.isArray(turn.links) && turn.links.length) {
          const linkRow = document.createElement("div");
          linkRow.className = "wesal-cap-links";
          turn.links.forEach((lk) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "wesal-cap-link-btn";
            const icon = document.createElement("i");
            icon.className = "fas fa-external-link-alt";
            btn.appendChild(icon);
            btn.appendChild(document.createTextNode(" " + String(lk.label || "Open")));
            btn.addEventListener("click", (e) => {
              e.stopPropagation();
              if (typeof sync.openScreen === "function") {
                minimizeVoiceHud();
                sync.openScreen(lk.screen);
              }
            });
            linkRow.appendChild(btn);
          });
          aBlock.appendChild(linkRow);
        }
        captionsLive.appendChild(aBlock);
      }
    });

    const tabBody = captionsView && captionsView.parentElement;
    if (tabBody) tabBody.scrollTop = tabBody.scrollHeight;
  }

  function renderNotesAndHistory() {
    if (notesList && notesEmpty) {
      notesList.innerHTML = "";
      if (!sessionNotes.length) {
        notesEmpty.hidden = false;
        notesList.hidden = true;
      } else {
        notesEmpty.hidden = true;
        notesList.hidden = false;
        sessionNotes.forEach((n) => {
          const li = document.createElement("li");
          li.textContent = n;
          notesList.appendChild(li);
        });
      }
    }

    if (historyList && historyEmpty) {
      historyList.innerHTML = "";
      if (!sessionTurns.length) {
        historyEmpty.hidden = false;
        historyList.hidden = true;
      } else {
        historyEmpty.hidden = true;
        historyList.hidden = false;
        sessionTurns.forEach((t) => {
          const item = document.createElement("div");
          item.className = "wesal-hist-item";
          const hd = document.createElement("strong");
          hd.textContent = (t.userText ? "YOU: " + t.userText : "Session Greeting") + " · " + t.time;
          const bd = document.createElement("div");
          bd.textContent = t.aiText || "...";
          item.appendChild(hd);
          item.appendChild(bd);
          historyList.appendChild(item);
        });
      }
    }
  }

  function switchStudioTab(tabName) {
    activeTab = tabName;
    tabBtns.forEach((b) => {
      b.classList.toggle("is-active", b.getAttribute("data-voice-tab") === tabName);
    });
    if (captionsView) captionsView.hidden = tabName !== "captions";
    if (notesView) notesView.hidden = tabName !== "notes";
    if (historyView) historyView.hidden = tabName !== "history";
    renderNotesAndHistory();
  }

  function showActionCard(title, subtitle, reviewLabel, onReview) {
    if (!actionCard) return;
    actionCard.hidden = false;
    if (actionTitleEl) actionTitleEl.textContent = title || "CRM Update Ready";
    if (actionSubEl) actionSubEl.textContent = subtitle || "Synced to Command Desk";
    if (actionReviewBtn) actionReviewBtn.textContent = (reviewLabel || "Review") + " \u2197";
    pendingActionHandler = onReview || null;
  }

  function hideActionCard() {
    if (!actionCard) return;
    actionCard.hidden = true;
    pendingActionHandler = null;
  }

  function displayConfirmationOnly(payload) {
    if (!confirmBar) return;
    if (!payload || !window.WesalCopilotCards) {
      confirmBar.hidden = true;
      confirmBar.innerHTML = "";
      return;
    }
    const blocks = Array.isArray(payload.response_blocks) ? payload.response_blocks : [];
    const confirmBlocks = blocks.filter(
      (b) =>
        b &&
        (b.type === "action_confirmation_card" ||
          ["confirmation", "action_confirm", "copilot_confirm"].includes(String(b.renderer_type || "").toLowerCase()))
    );
    confirmBar.hidden = false;
    confirmBar.innerHTML = '<div id="wesal-voice-confirm-slot" class="wesal-copilot-bot-wrap"></div>';
    const slim = Object.assign({}, payload, {
      response_blocks: confirmBlocks.length ? confirmBlocks : blocks.slice(0, 1),
    });
    try {
      window.WesalCopilotCards.renderAiResponse("wesal-voice-confirm-slot", slim, false, { isHistorical: true });
    } catch (_e) {}
  }

  function clearConfirmationBar() {
    if (!confirmBar) return;
    confirmBar.hidden = true;
    confirmBar.innerHTML = "";
  }

  /* --------------------------------------------------------------------------
     State-Driven Top Animation Engine (Distinct per State + Auto User Mic VAD)
     -------------------------------------------------------------------------- */
  function drawWaveformFrame() {
    if (!isOpen || !waveCanvas) {
      waveRafId = 0;
      return;
    }
    const ctx = waveCanvas.getContext("2d");
    if (!ctx) return;

    const w = waveCanvas.width;
    const h = waveCanvas.height;
    ctx.clearRect(0, 0, w, h);

    // Sample live mic energy when listening so mic animation reacts & auto-disappears seamlessly
    let avgMicEnergy = 0;
    if (micAnalyser && micFreqData && currentState === "listening" && !isMuted) {
      micAnalyser.getByteFrequencyData(micFreqData);
      let micSum = 0;
      const bins = Math.max(1, Math.floor(micFreqData.length * 0.55));
      for (let m = 0; m < bins; m++) micSum += micFreqData[m];
      avgMicEnergy = micSum / (bins * 255);
      if (avgMicEnergy > 0.115) {
        setUserSpeaking(true);
      }
    }

    if (currentState === "thinking") {
      wavePhase += 0.12;
    } else if (currentState === "speaking") {
      wavePhase += 0.17;
    } else if (currentState === "listening" && userSpeaking) {
      wavePhase += 0.14;
    }

    const barCount = 9;
    const barW = 7;
    const gap = 10;
    const totalW = barCount * barW + (barCount - 1) * gap;
    const startX = (w - totalW) / 2;
    const scanCenter = ((Math.sin(wavePhase * 0.75) + 1) * 0.5) * (barCount - 1);

    for (let i = 0; i < barCount; i++) {
      let targetAmp = 0.08; // Flat resting dot by default when idle / stopped / muted

      if (currentState === "stopped" || currentState === "idle" || currentState === "muted" || currentState === "confirm") {
        // Explicitly calm & still when stopped, muted, or paused — zero continuous loop motion
        targetAmp = 0.08;
      } else if (currentState === "thinking") {
        // Completely distinct sweeping sequential thinking wave (violet/indigo neural scanner)
        const dist = Math.abs(i - scanCenter);
        const pulse = Math.exp(-(dist * dist) / 2.2);
        targetAmp = 0.16 + pulse * 0.68;
      } else if (currentState === "speaking") {
        // Lush sapphire-to-violet expressive wave driven by real remote AI frequency spectrum
        if (remoteAnalyser && remoteFreqData) {
          remoteAnalyser.getByteFrequencyData(remoteFreqData);
          const idx = Math.min(remoteFreqData.length - 1, Math.floor((i / barCount) * (remoteFreqData.length * 0.62)));
          targetAmp = Math.max(0.18, remoteFreqData[idx] / 195);
        } else {
          targetAmp = 0.34 + Math.abs(Math.sin(wavePhase + i * 0.6)) * 0.58;
        }
      } else if (currentState === "listening") {
        if (userSpeaking && micAnalyser && micFreqData && !isMuted) {
          const idx = Math.min(micFreqData.length - 1, Math.floor((i / barCount) * (micFreqData.length * 0.55)));
          targetAmp = Math.max(0.18, Math.min(0.95, micFreqData[idx] / 175 + avgMicEnergy * 0.35));
        } else if (userSpeaking) {
          targetAmp = 0.28 + Math.abs(Math.sin(wavePhase + i * 0.7)) * 0.45;
        } else {
          // Waiting silently for user speech — subtle flat calm baseline, not noisy bounce
          targetAmp = 0.1;
        }
      }

      const lerpRate = currentState === "stopped" || currentState === "muted" || !userSpeaking ? 0.18 : 0.3;
      smoothedBars[i] += (targetAmp - smoothedBars[i]) * lerpRate;

      const centerWeight = currentState === "thinking" ? 1 : 1 - Math.abs(i - 4) * 0.095;
      const barH = Math.max(6, Math.min(h - 6, smoothedBars[i] * h * centerWeight));
      const x = startX + i * (barW + gap);
      const y = (h - barH) / 2;

      const grad = ctx.createLinearGradient(x, y, x, y + barH);
      if (currentState === "muted") {
        grad.addColorStop(0, "rgba(251, 191, 36, 0.48)");
        grad.addColorStop(1, "rgba(217, 119, 6, 0.22)");
      } else if (currentState === "stopped" || currentState === "idle") {
        grad.addColorStop(0, "rgba(148, 163, 184, 0.38)");
        grad.addColorStop(1, "rgba(100, 116, 139, 0.22)");
      } else if (currentState === "thinking") {
        grad.addColorStop(0, "#DDD6FE");
        grad.addColorStop(0.5, "#8B5CF6");
        grad.addColorStop(1, "#38BDF8");
      } else if (currentState === "listening" && userSpeaking) {
        grad.addColorStop(0, "#6EE7B7");
        grad.addColorStop(0.55, "#10B981");
        grad.addColorStop(1, "#06B6D4");
      } else if (currentState === "listening") {
        grad.addColorStop(0, "rgba(148, 163, 184, 0.45)");
        grad.addColorStop(1, "rgba(56, 189, 248, 0.24)");
      } else {
        // Agent Speaking
        grad.addColorStop(0, "#7DD3FC");
        grad.addColorStop(0.5, "#3B82F6");
        grad.addColorStop(1, "#A855F7");
      }

      ctx.fillStyle = grad;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, barW, barH, 4);
      else ctx.rect(x, y, barW, barH);
      ctx.fill();
    }

    waveRafId = window.requestAnimationFrame(drawWaveformFrame);
  }

  function startWaveformLoop() {
    if (!waveRafId && waveCanvas) {
      waveRafId = window.requestAnimationFrame(drawWaveformFrame);
    }
  }

  function stopWaveformLoop() {
    if (waveRafId) {
      window.cancelAnimationFrame(waveRafId);
      waveRafId = 0;
    }
  }

  function attachMicAnalyser(stream) {
    const ctx = ensureAudioCtx();
    if (!ctx || !stream) return;
    try {
      const src = ctx.createMediaStreamSource(stream);
      micAnalyser = ctx.createAnalyser();
      micAnalyser.fftSize = 64;
      src.connect(micAnalyser);
      micFreqData = new Uint8Array(micAnalyser.frequencyBinCount);
    } catch (_e) {}
  }

  function attachRemoteAnalyser(stream) {
    const ctx = ensureAudioCtx();
    if (!ctx || !stream) return;
    try {
      const src = ctx.createMediaStreamSource(stream);
      remoteAnalyser = ctx.createAnalyser();
      remoteAnalyser.fftSize = 64;
      const silentGain = ctx.createGain();
      silentGain.gain.value = 0;
      src.connect(remoteAnalyser);
      remoteAnalyser.connect(silentGain);
      silentGain.connect(ctx.destination);
      remoteFreqData = new Uint8Array(remoteAnalyser.frequencyBinCount);
    } catch (_e) {}
  }

  async function populateMicrophones() {
    if (!micSelect || !navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const inputs = devices.filter((d) => d.kind === "audioinput");
      if (!inputs.length) return;
      const prev = micSelect.value;
      micSelect.innerHTML = "";
      inputs.forEach((dev, idx) => {
        const opt = document.createElement("option");
        opt.value = dev.deviceId || "default";
        opt.textContent = dev.label || "Microphone " + (idx + 1);
        micSelect.appendChild(opt);
      });
      if (prev && Array.from(micSelect.options).some((o) => o.value === prev)) {
        micSelect.value = prev;
      }
    } catch (_e) {}
  }

  async function switchMicrophoneDevice(deviceId) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    try {
      const constraints = deviceId && deviceId !== "default"
        ? { audio: { deviceId: { exact: deviceId }, echoCancellation: true, noiseSuppression: true, autoGainControl: true } }
        : { audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } };
      const newStream = await navigator.mediaDevices.getUserMedia(constraints);
      const newTrack = newStream.getAudioTracks()[0];
      if (!newTrack) return;
      newTrack.enabled = !isMuted;
      if (peerConn) {
        const sender = peerConn.getSenders().find((s) => s.track && s.track.kind === "audio");
        if (sender) await sender.replaceTrack(newTrack);
      }
      if (micStream) micStream.getTracks().forEach((t) => t.stop());
      micStream = newStream;
      attachMicAnalyser(micStream);
    } catch (_e) {}
  }

  function teardownRealtime() {
    realtimeActive = false;
    if (greetTimerId) {
      window.clearTimeout(greetTimerId);
      greetTimerId = 0;
    }
    if (dataChannel) {
      try {
        dataChannel.close();
      } catch (_e) {}
      dataChannel = null;
    }
    if (peerConn) {
      try {
        peerConn.close();
      } catch (_e) {}
      peerConn = null;
    }
    if (remoteAudioEl) {
      try {
        remoteAudioEl.pause();
        remoteAudioEl.srcObject = null;
      } catch (_e) {}
    }
    if (audioUnlockBtn) audioUnlockBtn.hidden = true;
    remoteStream = null;
    remoteAnalyser = null;
    remoteFreqData = null;
  }

  function teardownFallbackSpeech() {
    speechEpoch += 1;
    if (silenceSubmitTimer) {
      window.clearTimeout(silenceSubmitTimer);
      silenceSubmitTimer = 0;
    }
    if (activeFallbackSource) {
      try {
        activeFallbackSource.onended = null;
        activeFallbackSource.stop();
      } catch (_e) {}
      activeFallbackSource = null;
    }
    if (recognition) {
      try {
        recognition.onresult = null;
        recognition.onerror = null;
        recognition.onend = null;
        recognition.abort();
      } catch (_e) {}
      recognition = null;
    }
    try {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    } catch (_e) {}
  }

  function stopMicStream() {
    if (micStream) {
      try {
        micStream.getTracks().forEach((t) => t.stop());
      } catch (_e) {}
      micStream = null;
    }
    micAnalyser = null;
    micFreqData = null;
  }

  function sendDcEvent(obj) {
    if (dataChannel && dataChannel.readyState === "open") {
      try {
        dataChannel.send(JSON.stringify(obj));
      } catch (_e) {}
    }
  }

  function recordCrmTurnMetadata(queryText, data, sync) {
    const turn = ensureActiveTurn(queryText);
    turn.links = inferScreenLinks(data);
    renderCaptionsView();

    const stepName = (data.tool_steps && data.tool_steps[0]) || "CRM Check";
    const spokenLine = String(data.spoken_reply || data.reply || "").trim();
    if (spokenLine) {
      sessionNotes.push(stepName + ": " + spokenLine.slice(0, 140) + (spokenLine.length > 140 ? "..." : ""));
      renderNotesAndHistory();
    }

    if (data.needs_confirmation && data.payload) {
      showActionCard("Approval Confirmation Ready", "Ready for review · Nothing executed", "Review", () => {
        displayConfirmationOnly(data.payload);
      });
    } else if (data.source === "crm_copilot" && typeof sync.openScreen === "function") {
      showActionCard(stepName, "Synced to Command Desk", "Review", () => {
        minimizeVoiceHud();
        sync.openScreen("desk");
      });
    }
  }

  async function executeRealtimeCrmTool(callId, toolName, rawArgs) {
    const sync = window.WESAL_VOICE_SYNC || {};
    const tok = typeof sync.getToken === "function" ? sync.getToken() : "";
    let args = {};
    try {
      args = rawArgs ? JSON.parse(rawArgs) : {};
    } catch (_e) {}

    if (toolName === "navigate_crm_screen") {
      const screen = String(args.screen || "home");
      showThinkingMirror("Opening Screen", "Switching to " + screen + "...");
      sendDcEvent({
        type: "conversation.item.create",
        item: {
          type: "function_call_output",
          call_id: callId,
          output: JSON.stringify({ ok: true, navigated_to: screen }),
        },
      });
      sendDcEvent({ type: "response.create" });
      if (typeof sync.openScreen === "function") {
        window.setTimeout(() => {
          if (isOpen) minimizeVoiceHud();
          sync.openScreen(screen);
        }, 1100);
      }
      return;
    }

    const queryText = String(args.query || "").trim();
    setVoiceState("thinking", "Wesal is checking CRM...");
    showThinkingMirror("Checking CRM Records", queryText ? 'Looking up "' + queryText + '"' : "Running CRM check...");

    try {
      const res = await fetch("/api/v1/crm/voice/ask", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(tok ? { Authorization: "Bearer " + tok } : {}),
        },
        body: JSON.stringify({
          text: queryText,
          language: (langSelect && langSelect.value) || "auto",
        }),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        showThinkingMirror("CRM Issue", data.detail || "Could not reach CRM right now.");
        sendDcEvent({
          type: "conversation.item.create",
          item: {
            type: "function_call_output",
            call_id: callId,
            output: JSON.stringify({ ok: false, error: data.detail || "Could not reach CRM right now." }),
          },
        });
        sendDcEvent({ type: "response.create" });
        return;
      }

      const stepName = (data.tool_steps && data.tool_steps[0]) || "CRM Check Complete";
      showThinkingMirror(stepName, "Preparing spoken response...");
      recordCrmTurnMetadata(queryText, data, sync);

      try {
        if (typeof sync.onVoiceResult === "function") sync.onVoiceResult(queryText, data);
      } catch (_e) {}

      sendDcEvent({
        type: "conversation.item.create",
        item: {
          type: "function_call_output",
          call_id: callId,
          output: JSON.stringify({
            ok: true,
            crm_answer: String(data.reply || data.spoken_reply || "Done"),
            needs_confirmation: Boolean(data.needs_confirmation),
            auth_expired: Boolean(data.auth_expired),
          }),
        },
      });
      sendDcEvent({ type: "response.create" });
    } catch (_err) {
      showThinkingMirror("Connection Error", "Network error reaching CRM backend.");
      sendDcEvent({
        type: "conversation.item.create",
        item: {
          type: "function_call_output",
          call_id: callId,
          output: JSON.stringify({ ok: false, error: "Network error reaching CRM backend." }),
        },
      });
      sendDcEvent({ type: "response.create" });
    }
  }

  async function startRealtimeVoiceSession() {
    const sync = window.WESAL_VOICE_SYNC || {};
    const tok = typeof sync.getToken === "function" ? sync.getToken() : "";
    const isCrm = typeof sync.isCrmMode === "function" ? sync.isCrmMode() : Boolean(tok);
    if (!tok || !isCrm || typeof window.RTCPeerConnection === "undefined") {
      return false;
    }

    setVoiceState("thinking", "Connecting live voice...", "Establishing real-time audio");
    showThinkingMirror("Connecting", "Starting live voice session...");
    try {
      const sesRes = await fetch("/api/v1/crm/voice/realtime-session", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + tok,
        },
        body: JSON.stringify({
          voice: selectedPersona || "coral",
          language: (langSelect && langSelect.value) || "auto",
        }),
      });
      if (!sesRes.ok) {
        hideThinkingMirror();
        return false;
      }
      const ses = await sesRes.json().catch(() => ({}));
      if (!ses.client_secret) {
        hideThinkingMirror();
        return false;
      }

      if (!micStream) {
        micStream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        attachMicAnalyser(micStream);
        populateMicrophones();
      }
      if (!isOpen) return true;

      const pc = new window.RTCPeerConnection();
      peerConn = pc;

      pc.ontrack = (ev) => {
        if (!ev.streams || !ev.streams[0]) return;
        remoteStream = ev.streams[0];
        if (remoteAudioEl) {
          remoteAudioEl.srcObject = remoteStream;
          remoteAudioEl.muted = false;
          remoteAudioEl.volume = 1.0;
          const p = remoteAudioEl.play();
          if (p && typeof p.catch === "function") {
            p.catch(() => {
              if (audioUnlockBtn && isOpen) audioUnlockBtn.hidden = false;
            });
          }
        }
        attachRemoteAnalyser(remoteStream);
      };

      const micTrack = micStream.getAudioTracks()[0];
      if (micTrack) {
        micTrack.enabled = !isMuted;
        pc.addTrack(micTrack, micStream);
      }

      const dc = pc.createDataChannel("oai-events");
      dataChannel = dc;

      dc.onopen = () => {
        if (!isOpen) return;
        realtimeActive = true;
        hideThinkingMirror();
        syncWorkspaceLabel();
        setVoiceState(isMuted ? "muted" : "listening", isMuted ? "Microphone muted" : "Wesal is listening");
        greetTimerId = window.setTimeout(() => {
          if (!isOpen || !realtimeActive) return;
          activeTurn = {
            id: "vt_" + (sessionTurns.length + 1),
            time: formatNowTime(),
            userText: "",
            aiText: "",
            isStreaming: true,
            links: [],
          };
          sessionTurns.push(activeTurn);
          sendDcEvent({
            type: "conversation.item.create",
            item: {
              type: "message",
              role: "user",
              content: [{ type: "input_text", text: "Hi Wesal, give a very brief friendly greeting and ask how you can help." }],
            },
          });
          sendDcEvent({ type: "response.create" });
        }, 180);
      };

      dc.onmessage = (ev) => {
        if (!isOpen) return;
        let msg = null;
        try {
          msg = JSON.parse(ev.data);
        } catch (_e) {
          return;
        }
        if (!msg || !msg.type) return;

        if (msg.type === "input_audio_buffer.speech_started") {
          hideThinkingMirror();
          activeTurn = {
            id: "vt_" + (sessionTurns.length + 1),
            time: formatNowTime(),
            userText: "",
            aiText: "",
            isStreaming: false,
            links: [],
          };
          sessionTurns.push(activeTurn);
          setVoiceState("listening", "Wesal is listening");
          setUserSpeaking(true);
        } else if (msg.type === "input_audio_buffer.speech_stopped") {
          setUserSpeaking(false);
          showThinkingMirror("Wesal is thinking...", "Understanding your request...");
        } else if (msg.type === "conversation.item.input_audio_transcription.completed") {
          const spoken = String(msg.transcript || "").trim();
          if (spoken) {
            const t = ensureActiveTurn(spoken);
            t.userText = spoken;
            t.time = formatNowTime();
            renderCaptionsView();
            renderNotesAndHistory();
          }
        } else if (
          msg.type === "response.output_audio_transcript.delta" ||
          msg.type === "response.audio_transcript.delta"
        ) {
          const delta = String(msg.delta || "");
          if (delta) {
            const t = ensureActiveTurn("");
            t.isStreaming = true;
            t.aiText += delta;
            renderCaptionsView();
          }
        } else if (
          msg.type === "response.output_audio_transcript.done" ||
          msg.type === "response.audio_transcript.done"
        ) {
          if (activeTurn) {
            if (msg.transcript && !activeTurn.aiText) activeTurn.aiText = String(msg.transcript);
            activeTurn.isStreaming = false;
            renderCaptionsView();
            renderNotesAndHistory();
          }
        } else if (
          msg.type === "output_audio_buffer.started" ||
          msg.type === "response.output_audio.delta" ||
          msg.type === "response.audio.delta"
        ) {
          hideThinkingMirror();
          if (currentState !== "thinking") {
            setVoiceState("speaking", "Wesal is speaking");
          }
        } else if (
          msg.type === "output_audio_buffer.stopped" ||
          msg.type === "response.output_audio.done" ||
          msg.type === "response.done"
        ) {
          if (activeTurn && activeTurn.isStreaming) {
            activeTurn.isStreaming = false;
            renderCaptionsView();
            renderNotesAndHistory();
          }
          if (currentState !== "thinking") {
            hideThinkingMirror();
            setVoiceState(isMuted ? "muted" : "listening", isMuted ? "Microphone muted" : "Wesal is listening");
          }
        } else if (msg.type === "response.function_call_arguments.delta") {
          showThinkingMirror("Thinking", "Preparing CRM lookup...");
        } else if (msg.type === "response.function_call_arguments.done") {
          executeRealtimeCrmTool(msg.call_id, msg.name, msg.arguments);
        } else if (msg.type === "error") {
          const errMsg = (msg.error && msg.error.message) || "Audio channel warning";
          showThinkingMirror("Notice", errMsg);
          window.setTimeout(() => {
            if (isOpen && currentState !== "thinking") hideThinkingMirror();
          }, 2600);
          setVoiceState(isMuted ? "muted" : "listening", isMuted ? "Microphone muted" : "Wesal is listening");
        }
      };

      pc.onconnectionstatechange = () => {
        if (!isOpen) return;
        if (pc.connectionState === "failed" || pc.connectionState === "closed") {
          teardownRealtime();
          startFallbackVoiceLoop();
        }
      };

      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);

      const sdpRes = await fetch(ses.calls_url || "https://api.openai.com/v1/realtime/calls", {
        method: "POST",
        headers: {
          Authorization: "Bearer " + ses.client_secret,
          "Content-Type": "application/sdp",
        },
        body: offer.sdp,
      });
      if (!sdpRes.ok) {
        let fallbackNote = "";
        if (sdpRes.status === 429 || sdpRes.status === 402) {
          fallbackNote = "AI credits exhausted — using standard neural voice";
        }
        teardownRealtime();
        hideThinkingMirror();
        if (fallbackNote && modeSub) modeSub.textContent = fallbackNote;
        return false;
      }
      const answerSdp = await sdpRes.text();
      if (!isOpen) {
        teardownRealtime();
        return true;
      }
      await pc.setRemoteDescription({ type: "answer", sdp: answerSdp });
      return true;
    } catch (_err) {
      teardownRealtime();
      hideThinkingMirror();
      return false;
    }
  }

  /* --------------------------------------------------------------------------
     Graceful Fallback Loop with Real Live Captions & Bridging Speech
     -------------------------------------------------------------------------- */
  async function playFallbackSpeech(text, keepMirror) {
    const clean = String(text || "").trim();
    if (!clean || !isOpen) return;
    const myEpoch = ++speechEpoch;
    const sync = window.WESAL_VOICE_SYNC || {};
    const tok = typeof sync.getToken === "function" ? sync.getToken() : "";

    if (neuralFallbackAvailable && tok) {
      try {
        const res = await fetch("/api/v1/crm/voice/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json", Authorization: "Bearer " + tok },
          body: JSON.stringify({ text: clean, voice: selectedPersona || "coral" }),
        });
        if (res.status === 503) {
          neuralFallbackAvailable = false;
        } else if (res.ok) {
          const buf = await res.arrayBuffer();
          const ctx = ensureAudioCtx();
          if (ctx && buf.byteLength && myEpoch === speechEpoch && isOpen) {
            try {
              if (ctx.state === "suspended") {
                await ctx.resume().catch(() => {});
              }
              const decoded = await ctx.decodeAudioData(buf.slice(0));
              const src = ctx.createBufferSource();
              src.buffer = decoded;
              if (!remoteAnalyser) {
                remoteAnalyser = ctx.createAnalyser();
                remoteAnalyser.fftSize = 64;
                remoteFreqData = new Uint8Array(remoteAnalyser.frequencyBinCount);
                remoteAnalyser.connect(ctx.destination);
              }
              src.connect(remoteAnalyser);
              activeFallbackSource = src;
              if (!keepMirror) hideThinkingMirror();
              setVoiceState("speaking", "Wesal is speaking");
              await new Promise((resolve) => {
                src.onended = () => {
                  if (activeFallbackSource === src) activeFallbackSource = null;
                  resolve();
                };
                src.start(0);
              });
              return;
            } catch (_ctxErr) {
              // Fall through to HTML5 Audio element if AudioContext decoding fails
            }
          }
          if (buf.byteLength && myEpoch === speechEpoch && isOpen) {
            const blobUrl = URL.createObjectURL(new Blob([buf], { type: "audio/mpeg" }));
            await new Promise((resolve) => {
              const a = new Audio(blobUrl);
              if (!keepMirror) hideThinkingMirror();
              setVoiceState("speaking", "Wesal is speaking");
              const cleanup = () => {
                try {
                  URL.revokeObjectURL(blobUrl);
                } catch (_e) {}
                resolve();
              };
              a.onended = cleanup;
              a.onerror = cleanup;
              const playPromise = a.play();
              if (playPromise && typeof playPromise.catch === "function") {
                playPromise.catch(cleanup);
              }
            });
            return;
          }
        }
      } catch (_e) {}
    }

    if ("speechSynthesis" in window && myEpoch === speechEpoch && isOpen) {
      await new Promise((resolve) => {
        try {
          window.speechSynthesis.cancel();
          const u = new SpeechSynthesisUtterance(clean);
          u.lang = "en-IN";
          u.onstart = () => {
            if (!keepMirror) hideThinkingMirror();
            setVoiceState("speaking", "Wesal is speaking");
          };
          u.onend = resolve;
          u.onerror = resolve;
          window.speechSynthesis.speak(u);
          window.setTimeout(resolve, Math.min(18000, Math.max(3000, clean.length * 85)));
        } catch (_e) {
          resolve();
        }
      });
    }
  }

  async function runFallbackQuery(query) {
    const sync = window.WESAL_VOICE_SYNC || {};
    const tok = typeof sync.getToken === "function" ? sync.getToken() : "";
    const isCrm = typeof sync.isCrmMode === "function" ? sync.isCrmMode() : Boolean(tok);
    const headers = { "Content-Type": "application/json" };
    if (tok) headers.Authorization = "Bearer " + tok;

    activeTurn = {
      id: "vt_" + (sessionTurns.length + 1),
      time: formatNowTime(),
      userText: query,
      aiText: "",
      isStreaming: true,
      links: [],
    };
    sessionTurns.push(activeTurn);
    renderCaptionsView();

    setVoiceState("thinking", "Wesal is checking CRM...");
    showThinkingMirror("Checking CRM", 'Looking up "' + query + '"');

    if (inFlightController) {
      try {
        inFlightController.abort();
      } catch (_e) {}
    }
    inFlightController = new AbortController();

    try {
      const endpoint = isCrm && tok ? "/api/v1/crm/voice/ask" : "/message";
      const askPromise = fetch(endpoint, {
        method: "POST",
        headers,
        signal: inFlightController.signal,
        body: JSON.stringify({
          text: query,
          language: (langSelect && langSelect.value) || "auto",
        }),
      });

      const ackLine = /\b(kya|hai|hain|batao|dikhao|kholo|ruko|aaj)\b/i.test(query)
        ? "Haan ruko, main CRM check karke batata hoon."
        : "One second, checking your CRM right now.";
      const ackTask = playFallbackSpeech(ackLine, true);

      const res = await askPromise;
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not complete request.");

      const stepName = (data.tool_steps && data.tool_steps[0]) || "CRM Update";
      showThinkingMirror(stepName, "Speaking answer...");
      await Promise.race([ackTask, new Promise((r) => window.setTimeout(r, 3200))]);
      if (!isOpen) return;

      const replyText = String(data.spoken_reply || data.reply || "Done.");
      if (activeTurn) {
        activeTurn.aiText = replyText;
        activeTurn.isStreaming = false;
      }
      recordCrmTurnMetadata(query, data, sync);

      try {
        if (typeof sync.onVoiceResult === "function") sync.onVoiceResult(query, data);
      } catch (_e) {}

      await playFallbackSpeech(replyText, false);
      hideThinkingMirror();
      setVoiceState(isMuted ? "muted" : "listening", isMuted ? "Microphone muted" : "Wesal is listening");

      if (isOpen && data.ui_action && data.ui_action.screen && typeof sync.openScreen === "function") {
        minimizeVoiceHud();
        sync.openScreen(data.ui_action.screen);
        return;
      }
      if (isOpen && !data.needs_confirmation && !isMuted) {
        startFallbackVoiceLoop();
      }
    } catch (err) {
      hideThinkingMirror();
      if (err && err.name === "AbortError") return;
      const errText = (err && err.message) || "Sorry, CRM se connect nahi ho paya.";
      if (activeTurn) {
        activeTurn.aiText = errText;
        activeTurn.isStreaming = false;
        renderCaptionsView();
      }
      await playFallbackSpeech(errText, false);
      if (isOpen && !isMuted) startFallbackVoiceLoop();
    } finally {
      inFlightController = null;
    }
  }

  function startFallbackVoiceLoop() {
    if (!isOpen || isMuted || realtimeActive) return;
    hideThinkingMirror();

    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Speech) {
      setVoiceState("idle", "Use Type below or Chrome mic");
      return;
    }

    if (recognition) return;
    const rec = new Speech();
    recognition = rec;
    const picked = (langSelect && langSelect.value) || "auto";
    rec.lang = picked === "auto" ? "en-IN" : picked;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    rec.continuous = false;

    finalTranscriptBuf = "";
    lastInterimBuf = "";
    let committed = false;

    function commit() {
      if (committed || !isOpen) return;
      const cmd = (finalTranscriptBuf + " " + lastInterimBuf).trim();
      if (!cmd) return;
      committed = true;
      try {
        rec.abort();
      } catch (_e) {}
      recognition = null;
      runFallbackQuery(cmd);
    }

    setVoiceState("listening", "Wesal is listening");
    rec.onspeechstart = () => {
      if (isOpen && !isMuted) setUserSpeaking(true);
    };
    rec.onspeechend = () => {
      setUserSpeaking(false);
    };
    rec.onresult = (event) => {
      if (isOpen && !isMuted) setUserSpeaking(true);
      let interim = "";
      let finalStr = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const t = event.results[i][0].transcript || "";
        if (event.results[i].isFinal) finalStr += t + " ";
        else interim += t;
      }
      if (finalStr.trim()) {
        finalTranscriptBuf += finalStr;
        lastInterimBuf = "";
      } else {
        lastInterimBuf = interim;
      }
      if (silenceSubmitTimer) window.clearTimeout(silenceSubmitTimer);
      if (finalStr.trim()) silenceSubmitTimer = window.setTimeout(commit, 120);
      else if (lastInterimBuf.trim()) silenceSubmitTimer = window.setTimeout(commit, 950);
    };
    rec.onerror = () => {
      recognition = null;
      setUserSpeaking(false);
      if (isOpen && !isMuted && !committed) {
        setVoiceState("idle", "Tap visualizer to speak");
      }
    };
    rec.onend = () => {
      recognition = null;
      setUserSpeaking(false);
      if (!isOpen || committed) return;
      if ((finalTranscriptBuf + " " + lastInterimBuf).trim()) commit();
      else if (!isMuted) setVoiceState("idle", "Tap visualizer to speak");
    };
    try {
      rec.start();
    } catch (_e) {
      recognition = null;
    }
  }

  /* --------------------------------------------------------------------------
     Open, Minimize, Expand, Close & Controls
     -------------------------------------------------------------------------- */
  async function openVoiceHud() {
    unlockAudioContext();
    if (isOpen && isMinimized) {
      expandVoiceHud();
      return;
    }
    if (isOpen) return;

    isOpen = true;
    isMinimized = false;
    isMuted = false;
    sessionTurns = [];
    sessionNotes = [];
    activeTurn = null;
    switchStudioTab("captions");
    renderCaptionsView();
    renderNotesAndHistory();
    syncWorkspaceLabel();
    syncMuteUi();
    hideActionCard();
    clearConfirmationBar();
    hideThinkingMirror();
    if (galleryPopover) galleryPopover.hidden = true;
    if (typeDrawer) typeDrawer.hidden = true;
    if (audioUnlockBtn) audioUnlockBtn.hidden = true;
    if (miniBar) miniBar.hidden = true;

    hud.hidden = false;
    document.body.classList.add("is-voice-open");
    startWaveformLoop();
    startSessionTimer();

    const startedRealtime = await startRealtimeVoiceSession();
    if (!startedRealtime && isOpen) {
      try {
        if (!micStream && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
          micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
          attachMicAnalyser(micStream);
          populateMicrophones();
        }
      } catch (_e) {}
      startFallbackVoiceLoop();
    }
  }

  function minimizeVoiceHud() {
    if (!isOpen) return;
    isMinimized = true;
    hud.hidden = true;
    document.body.classList.remove("is-voice-open");
    if (miniBar) miniBar.hidden = false;
  }

  function expandVoiceHud() {
    if (!isOpen) return;
    isMinimized = false;
    hud.hidden = false;
    document.body.classList.add("is-voice-open");
    if (miniBar) miniBar.hidden = true;
    startWaveformLoop();
  }

  function closeVoiceHud() {
    if (!isOpen) return;
    isOpen = false;
    isMinimized = false;
    if (userSilenceHoldTimer) {
      window.clearTimeout(userSilenceHoldTimer);
      userSilenceHoldTimer = 0;
    }
    if (stoppedRevertTimer) {
      window.clearTimeout(stoppedRevertTimer);
      stoppedRevertTimer = 0;
    }
    if (inFlightController) {
      try {
        inFlightController.abort();
      } catch (_e) {}
      inFlightController = null;
    }
    teardownRealtime();
    teardownFallbackSpeech();
    stopMicStream();
    stopWaveformLoop();
    stopSessionTimer();
    clearConfirmationBar();
    hideActionCard();
    hideThinkingMirror();
    if (miniBar) miniBar.hidden = true;
    hud.hidden = true;
    document.body.classList.remove("is-voice-open");
    setVoiceState("idle", "");
  }

  function stopCurrentResponse() {
    if (realtimeActive) {
      sendDcEvent({ type: "response.cancel" });
      sendDcEvent({ type: "output_audio_buffer.clear" });
    } else {
      teardownFallbackSpeech();
    }
    setUserSpeaking(false);
    setVoiceState("stopped", "Response stopped", "Speak anytime or tap visualizer to resume");
    stoppedRevertTimer = window.setTimeout(() => {
      if (!isOpen || currentState !== "stopped") return;
      if (isMuted) {
        setVoiceState("muted", "Microphone muted");
      } else if (realtimeActive) {
        setVoiceState("listening", "Wesal is listening");
      } else {
        startFallbackVoiceLoop();
      }
    }, 1800);
  }

  function toggleMute() {
    isMuted = !isMuted;
    syncMuteUi();
    if (micStream) {
      micStream.getAudioTracks().forEach((t) => {
        t.enabled = !isMuted;
      });
    }
    if (isMuted) {
      teardownFallbackSpeech();
      setVoiceState("muted", "Microphone muted");
    } else if (realtimeActive) {
      setVoiceState("listening", "Wesal is listening");
    } else {
      startFallbackVoiceLoop();
    }
  }

  function toggleGalleryPopover() {
    if (!galleryPopover) return;
    galleryPopover.hidden = !galleryPopover.hidden;
    if (pillBtn) pillBtn.setAttribute("aria-expanded", galleryPopover.hidden ? "false" : "true");
  }

  if (tabBtns) {
    tabBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const tab = btn.getAttribute("data-voice-tab") || "captions";
        switchStudioTab(tab);
      });
    });
  }

  if (actionReviewBtn) {
    actionReviewBtn.addEventListener("click", () => {
      if (typeof pendingActionHandler === "function") pendingActionHandler();
    });
  }

  if (audioUnlockBtn) {
    audioUnlockBtn.addEventListener("click", () => {
      unlockAudioContext();
      if (remoteAudioEl) {
        remoteAudioEl.muted = false;
        remoteAudioEl.play().catch(() => {});
      }
      audioUnlockBtn.hidden = true;
    });
  }

  if (stopRespBtn) {
    stopRespBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      stopCurrentResponse();
    });
  }

  if (pillBtn) {
    pillBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleGalleryPopover();
    });
  }
  if (audioDockBtn) audioDockBtn.addEventListener("click", toggleGalleryPopover);
  if (moreBtn) moreBtn.addEventListener("click", toggleGalleryPopover);

  if (galleryEl) {
    galleryEl.addEventListener("click", (event) => {
      event.stopPropagation();
      const card = event.target.closest("[data-voice-persona]");
      if (!card) return;
      const picked = card.getAttribute("data-voice-persona") || "coral";
      selectedPersona = picked;
      syncPersonaUi();
      if (galleryPopover) galleryPopover.hidden = true;
      try {
        localStorage.setItem("wesal_voice_persona", selectedPersona);
      } catch (_e) {}
      if (realtimeActive) {
        sendDcEvent({
          type: "session.update",
          session: {
            type: "realtime",
            audio: { output: { voice: selectedPersona } },
          },
        });
      }
    });
  }

  if (typeDockBtn && typeDrawer) {
    typeDockBtn.addEventListener("click", () => {
      typeDrawer.hidden = !typeDrawer.hidden;
      typeDockBtn.setAttribute("aria-pressed", typeDrawer.hidden ? "false" : "true");
      if (!typeDrawer.hidden && typeInput) typeInput.focus();
    });
  }

  if (typeDrawer && typeInput) {
    typeDrawer.addEventListener("submit", (e) => {
      e.preventDefault();
      const txt = typeInput.value.trim();
      if (!txt) return;
      typeInput.value = "";
      typeDrawer.hidden = true;
      if (realtimeActive) {
        activeTurn = {
          id: "vt_" + (sessionTurns.length + 1),
          time: formatNowTime(),
          userText: txt,
          aiText: "",
          isStreaming: true,
          links: [],
        };
        sessionTurns.push(activeTurn);
        renderCaptionsView();
        sendDcEvent({
          type: "conversation.item.create",
          item: {
            type: "message",
            role: "user",
            content: [{ type: "input_text", text: txt }],
          },
        });
        sendDcEvent({ type: "response.create" });
      } else {
        runFallbackQuery(txt);
      }
    });
  }

  if (micSelect) {
    micSelect.addEventListener("change", () => {
      switchMicrophoneDevice(micSelect.value);
    });
  }

  if (orbTrigger) {
    orbTrigger.addEventListener("click", (e) => {
      if (e.target.closest("#wesal-voice-pill-btn") || e.target.closest("#wesal-voice-gallery-popover") || e.target.closest("button")) {
        return;
      }
      unlockAudioContext();
      if (currentState === "speaking") {
        stopCurrentResponse();
      } else if (!realtimeActive && (currentState === "idle" || currentState === "muted")) {
        isMuted = false;
        syncMuteUi();
        startFallbackVoiceLoop();
      }
    });
  }

  if (muteBtn) muteBtn.addEventListener("click", toggleMute);
  if (minBtn) minBtn.addEventListener("click", minimizeVoiceHud);
  if (expandBtn) expandBtn.addEventListener("click", expandVoiceHud);
  if (miniEndBtn) miniEndBtn.addEventListener("click", closeVoiceHud);
  if (triggerBtn) triggerBtn.addEventListener("click", openVoiceHud);
  if (deskTriggerBtn) deskTriggerBtn.addEventListener("click", openVoiceHud);
  if (closeBtn) closeBtn.addEventListener("click", closeVoiceHud);

  hud.addEventListener("click", (event) => {
    if (galleryPopover && !galleryPopover.hidden && !event.target.closest("#wesal-voice-gallery-popover") && !event.target.closest("#wesal-voice-pill-btn") && !event.target.closest("#wesal-voice-audio-btn") && !event.target.closest("#wesal-voice-more-btn")) {
      galleryPopover.hidden = true;
    }
    if (event.target === hud) minimizeVoiceHud();
  });

  document.addEventListener("keydown", (event) => {
    if (event.altKey && String(event.key).toLowerCase() === "v") {
      event.preventDefault();
      if (isOpen && !isMinimized) closeVoiceHud();
      else openVoiceHud();
    } else if (event.key === "Escape" && isOpen && !isMinimized) {
      minimizeVoiceHud();
    }
  });

  window.WesalVoiceAssistant = {
    open: openVoiceHud,
    close: closeVoiceHud,
    minimize: minimizeVoiceHud,
  };
})();
