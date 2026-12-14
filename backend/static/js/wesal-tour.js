/* ==========================================================================
   Wesal.ai Interactive Glowing Feature Intro & Guided Tour Engine
   - Sidebar glowing hover feature peek cards (all sidebar modules)
   - Spotlight + glowing side popover walkthroughs on every page
   ========================================================================== */
(function () {
  const SEEN_PREFIX = "wesal_tour_seen_";
  const HOVER_MUTED_KEY = "wesal_side_peek_muted";

  const FEATURE_META = {
    home: {
      tag: "Command Center",
      title: "Main Dashboard",
      desc: "See live CRM totals, conversion pipeline, urgent pending approvals, and quick shortcuts across your whole company at a glance."
    },
    desk: {
      tag: "AI Assistant",
      title: "Command Desk",
      desc: "Chat in English or Hinglish, run CRM tools, search quotes/leads, or switch to Live Voice — with confirmation before any CRM edit."
    },
    inbox: {
      tag: "24x7 Automation",
      title: "AI Inbox",
      desc: "Monitors Gmail Inbox & Spam 24x7, blocks marketing junk, creates genuine CRM Leads, detects Referrals, and drafts 1-Tap replies."
    },
    followups: {
      tag: "WhatsApp CRM",
      title: "WhatsApp Follow-Ups",
      desc: "Track customers due today, generate personalized Hinglish/English follow-up drafts, and log replies straight back to CRM."
    },
    appointments: {
      tag: "Meetings & MoM",
      title: "Appointments & 1-2-1s",
      desc: "Share Google Calendar smart links, convert time zones automatically, run 24h & 1h meet reminders, and create AI Minutes of Meeting."
    },
    pitch: {
      tag: "Networking",
      title: "30-Sec Pitch Studio",
      desc: "Generate a fresh zero-repeat 30-second weekly introduction tailored to your profession & ask, complete with timer and voice coaching."
    },
    videos: {
      tag: "Daily Authority",
      title: "Daily Gita Videos",
      desc: "Auto-write 30–60s Bhagavad Gita or Consulting scripts + Instagram/YouTube/LinkedIn captions and track daily posting consistency."
    },
    reports: {
      tag: "Weekly Insights",
      title: "Referrals & Reports",
      desc: "Monitor referrals given vs received, member training attendance, inactive members, and automated Sunday management summaries."
    },
    cases: {
      tag: "Verification",
      title: "Cases & PO Checker",
      desc: "Upload customer Purchase Orders or PDFs — AI cross-checks quantities, prices, and terms against quotes to spot gaps before approval."
    },
    approval: {
      tag: "Safety Gate",
      title: "Approvals Center",
      desc: "Review every sensitive AI-proposed reply, refund, or CRM update in one human-in-the-loop queue before anything reaches customers."
    },
    leads: {
      tag: "CRM Pipeline",
      title: "CRM Leads Board",
      desc: "Filter, search, create, and update live CRM leads in responsive List View or Kanban Board View synced directly with your organization."
    },
    people: {
      tag: "Directory",
      title: "People & Rules",
      desc: "Manage VIP clients, business partners, operational contacts, and custom handling rules synced with your CRM directory."
    },
    work: {
      tag: "Execution",
      title: "Work & Tasks",
      desc: "Manage CRM tasks, projects, meetings, and uploaded business documents in one organized execution hub."
    },
    channels: {
      tag: "Integrations",
      title: "Channel Connections",
      desc: "Verify Gmail OAuth, WhatsApp Business, and Google Calendar connections and inspect real-time message dispatch logs."
    },
    brain: {
      tag: "Knowledge",
      title: "Memory & Drafts",
      desc: "Configure reusable company reply templates, inspect saved drafts, and search the complete AI decision audit trail."
    },
    security: {
      tag: "Governance",
      title: "Security & Stop",
      desc: "Inspect organization role permissions, choose Approval vs Auto mode, or activate Emergency Stop anytime with one click."
    },
    health: {
      tag: "Diagnostics",
      title: "System Status",
      desc: "Monitor backend latency, database connectivity, and run automated CRM connection self-fix diagnostics."
    },
    guide: {
      tag: "Onboarding",
      title: "User Guide",
      desc: "Step-by-step playbook covering how every Wesal.ai automation connects to your sales workflow."
    },
    profile: {
      tag: "Workspace",
      title: "My Profile & Quota",
      desc: "View your connected CRM workspace identity, active subscription tier, monthly AI usage credits, and session status."
    }
  };

  const PAGE_TOURS = {
    home: [
      {
        selector: "#sidebar .side-scroll",
        title: "All AI Features in One Sidebar",
        body: "Hover over any sidebar module anytime for an instant glowing feature popup, or click any screen to jump straight in.",
        side: "right"
      },
      {
        selector: ".dash-hero, #home-hero, .myday-hero",
        title: "Live Workspace Overview",
        body: "See real-time CRM connection status, total messages awaiting approval, and priority actions prepared for you today.",
        side: "bottom"
      },
      {
        selector: "#dash-kpi-grid, .org-kpi-strip",
        title: "Real-Time CRM KPIs",
        body: "Live leads, quotes, proforma invoices, purchase orders, and overdue items stay synced from your CRM backend automatically.",
        side: "bottom"
      },
      {
        selector: "#talk-composer-wrap",
        title: "Ask Wesal.ai from Any Page",
        body: "Click this bottom bar on any screen — it glows interactively and automatically brings you to Command Desk with your prompt answered live!",
        side: "top"
      }
    ],
    desk: [
      {
        selector: ".desk-header-strip",
        title: "Command Desk & Live Voice",
        body: "Ask CRM questions in plain English or Hinglish, launch Live Voice calls, or collapse/reopen the inline Guide anytime.",
        side: "bottom"
      },
      {
        selector: ".desk-view-tabs",
        title: "Switch Between Chat, Tools & Logs",
        body: "Use Conversation for AI answers, Capabilities to browse CRM tools, Saved Drafts for pending replies, and Activity Log for history.",
        side: "bottom"
      },
      {
        selector: "#talk-composer-wrap",
        title: "Smart Slash & Hinglish Composer",
        body: "Type '/' for quick CRM shortcuts or ask naturally like 'Is week ke hot leads dikhao'. Press Send for rich interactive cards.",
        side: "top"
      }
    ],
    inbox: [
      {
        selector: "#inbox-sync-gmail-btn",
        title: "24x7 Gmail Filter & Lead Rescue",
        body: "Click Check Gmail Now anytime — Wesal.ai filters out newsletters & alerts, rescues genuine buyers from Spam, and drafts replies.",
        side: "bottom"
      },
      {
        selector: "#inbox-referral-settings-btn",
        title: "Partner & Group Referral Intelligence",
        body: "Configure your industry and referral partners so AI auto-creates referred CRM leads and drafts thank-you notes automatically.",
        side: "bottom"
      },
      {
        selector: "#inbox-filters",
        title: "Instant Priority & Referral Filters",
        body: "Switch cleanly between Ready to Send, Referrals, Need Review, Sales Enquiries, and Sent history with one click.",
        side: "bottom"
      }
    ],
    followups: [
      {
        selector: "#fu-kpi-grid, .org-kpi-strip",
        title: "Daily WhatsApp Follow-Up Pulse",
        body: "See overdue follow-ups, today's targets, and pending approvals before starting your daily outreach.",
        side: "bottom"
      },
      {
        selector: ".fu-toolbar-card, .crm-toolbar-card",
        title: "1-Click AI Drafts & Sync",
        body: "Sync latest CRM follow-ups and let AI prepare warm Hinglish or English WhatsApp messages ready for review.",
        side: "bottom"
      }
    ],
    appointments: [
      {
        selector: "#ap-copy-link-btn, .ap-header-actions, .page-breadcrumb",
        title: "Smart Booking Link & Reminders",
        body: "Share your Google-Calendar-synced link. Clients pick slots in their own time zone and get automatic 24h & 1h reminders.",
        side: "bottom"
      },
      {
        selector: ".crm-toolbar-card",
        title: "Live Tracker Sheet & Day Agenda",
        body: "Filter upcoming 1-2-1s, inspect sent reminders, or upload meeting notes to auto-generate 5-part Minutes of Meeting (MoM) synced to CRM.",
        side: "bottom"
      }
    ],
    pitch: [
      {
        selector: ".pitch-card, #pitch-form, .crm-card",
        title: "30-Second Zero-Repeat Pitch Studio",
        body: "Pick your profile, enter this week's ask, and generate a crisp 30-second pitch with a live pacing timer and natural AI voice rehearsal.",
        side: "bottom"
      }
    ],
    videos: [
      {
        selector: ".vid-hero, .page-breadcrumb",
        title: "Daily Gita & Consulting Video Studio",
        body: "Generate a fresh 30–60s shloka or consulting script every morning along with ready Instagram, YouTube & LinkedIn captions.",
        side: "bottom"
      }
    ],
    reports: [
      {
        selector: "#reports-kpi-grid, .org-kpi-strip, .crm-card",
        title: "Referrals, Training & Sunday Digest",
        body: "Track referrals given vs received, spot inactive members or missed trainings, and email executive summaries automatically.",
        side: "bottom"
      }
    ],
    leads: [
      {
        selector: "#leads-kpi-total, .org-kpi-strip",
        title: "Full CRM Leads Pipeline",
        body: "Displays your organization's true CRM lead count and stage distribution cached safely on the backend for fast loading.",
        side: "bottom"
      },
      {
        selector: ".leads-toolbar-right",
        title: "Search & List / Board Switcher",
        body: "Search by customer, company, code, or owner, and toggle effortlessly between List View and Kanban Board View.",
        side: "bottom"
      }
    ],
    cases: [
      {
        selector: "#cases-list, .crm-toolbar-card, .page-breadcrumb",
        title: "Cases & PO Checker",
        body: "Upload purchase orders or invoices so AI highlights pricing, tax, or quantity mismatches against CRM quotations before approval.",
        side: "bottom"
      }
    ],
    approval: [
      {
        selector: "#approval-panel, .crm-toolbar-card",
        title: "Human-in-the-Loop Approvals",
        body: "Every sensitive AI action waits here for your 1-tap approval or rejection — keeping your customer communication 100% safe.",
        side: "bottom"
      }
    ],
    channels: [
      {
        selector: ".channel-live-grid, #channels",
        title: "Connected Gmail, WhatsApp & Calendar",
        body: "Check live connection health for Gmail, WhatsApp Business Cloud, and Google Calendar plus outbound delivery receipts.",
        side: "bottom"
      }
    ],
    work: [
      {
        selector: "#crm-task-create-form, #work",
        title: "Tasks, Meetings & Documents",
        body: "Create CRM tasks, inspect upcoming meetings, and extract key fields from uploaded PDFs or invoices.",
        side: "bottom"
      }
    ],
    people: [
      {
        selector: "#people-panel, #crm-directory-card",
        title: "Contacts & Quiet Hours",
        body: "Control approved business contacts, VIP flags, and operational exclusions so AI knows exactly who should get replies.",
        side: "bottom"
      }
    ],
    brain: [
      {
        selector: "#brain-templates-card, #timeline",
        title: "Templates, Memory & Audit Trail",
        body: "Save reusable reply templates and audit every message, draft, and automated CRM decision.",
        side: "bottom"
      }
    ],
    security: [
      {
        selector: "#sec-role-matrix, #commands",
        title: "Governance & Emergency Stop",
        body: "Switch between human Approval Mode and Auto Mode, inspect role permissions, or pause all outbound sends instantly.",
        side: "bottom"
      }
    ],
    health: [
      {
        selector: "#health-services-grid, #health",
        title: "System Diagnostics & Self-Fix",
        body: "Verify database & CRM API latency and auto-diagnose connection issues in one click.",
        side: "bottom"
      }
    ]
  };

  let overlayEl = null;
  let spotlightEl = null;
  let popoverEl = null;
  let sidePeekEl = null;
  let activeSteps = [];
  let activeIndex = 0;
  let activeScreen = "";
  let tourOpen = false;
  let hoverShowTimer = null;
  let hoverHideTimer = null;
  let hoveredNavEl = null;

  function currentScreen() {
    const seg = window.location.pathname.split("/").filter(Boolean);
    if (seg[0] === "admin" && seg[1]) return seg[1];
    return "home";
  }

  function ensureDom() {
    if (!overlayEl) {
      overlayEl = document.createElement("div");
      overlayEl.id = "wt-overlay-root";
      overlayEl.className = "wt-overlay-root";
      overlayEl.hidden = true;
      overlayEl.innerHTML = `
        <div class="wt-click-shield" id="wt-click-shield"></div>
        <div class="wt-spotlight" id="wt-spotlight"></div>
        <div class="wt-popover" id="wt-popover" role="dialog" aria-modal="true" aria-labelledby="wt-pop-title">
          <div class="wt-arrow" id="wt-arrow" data-side="top"></div>
          <div class="wt-pop-head">
            <span class="wt-badge" id="wt-pop-badge"><i class="fas fa-magic"></i> Feature Intro</span>
            <button type="button" class="wt-close-x" id="wt-close-btn" aria-label="Close feature tour">&times;</button>
          </div>
          <h3 class="wt-pop-title" id="wt-pop-title"></h3>
          <p class="wt-pop-body" id="wt-pop-body"></p>
          <div class="wt-pop-foot">
            <div style="display:flex;align-items:center;gap:6px;">
              <div class="wt-dots" id="wt-dots"></div>
              <span class="wt-step-count" id="wt-step-count"></span>
            </div>
            <div class="wt-btn-group">
              <button type="button" class="wt-btn is-ghost" id="wt-skip-btn">Skip</button>
              <button type="button" class="wt-btn" id="wt-prev-btn">&larr; Back</button>
              <button type="button" class="wt-btn is-primary" id="wt-next-btn">Next &rarr;</button>
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(overlayEl);
      spotlightEl = document.getElementById("wt-spotlight");
      popoverEl = document.getElementById("wt-popover");

      document.getElementById("wt-close-btn").addEventListener("click", () => closeTour(true));
      document.getElementById("wt-skip-btn").addEventListener("click", () => closeTour(true));
      document.getElementById("wt-click-shield").addEventListener("click", () => closeTour(true));
      document.getElementById("wt-prev-btn").addEventListener("click", () => goStep(activeIndex - 1));
      document.getElementById("wt-next-btn").addEventListener("click", () => {
        if (activeIndex >= activeSteps.length - 1) closeTour(true);
        else goStep(activeIndex + 1);
      });
    }

    if (!sidePeekEl) {
      sidePeekEl = document.createElement("div");
      sidePeekEl.id = "wt-side-peek";
      sidePeekEl.className = "wt-side-peek";
      sidePeekEl.hidden = true;
      sidePeekEl.innerHTML = `
        <div class="wt-peek-head">
          <span class="wt-peek-tag" id="wt-peek-tag">Feature Intro</span>
          <button type="button" class="wt-close-x" id="wt-peek-close" aria-label="Close hint">&times;</button>
        </div>
        <h4 class="wt-peek-title" id="wt-peek-title"></h4>
        <p class="wt-peek-desc" id="wt-peek-desc"></p>
        <div class="wt-peek-actions">
          <button type="button" class="wt-peek-cta" id="wt-peek-cta">Tour This Feature &rarr;</button>
          <button type="button" class="wt-peek-mute" id="wt-peek-mute">Hide hover tips</button>
        </div>
      `;
      document.body.appendChild(sidePeekEl);

      sidePeekEl.addEventListener("mouseenter", () => {
        if (hoverHideTimer) {
          clearTimeout(hoverHideTimer);
          hoverHideTimer = null;
        }
      });
      sidePeekEl.addEventListener("mouseleave", () => scheduleHidePeek());
      document.getElementById("wt-peek-close").addEventListener("click", () => hideSidePeek());
      document.getElementById("wt-peek-mute").addEventListener("click", () => {
        try { localStorage.setItem(HOVER_MUTED_KEY, "1"); } catch (_e) {}
        hideSidePeek();
      });
    }
  }

  function resolveVisibleTarget(selectorSpec) {
    if (!selectorSpec) return null;
    const parts = String(selectorSpec).split(",").map((s) => s.trim()).filter(Boolean);
    for (const sel of parts) {
      const nodes = document.querySelectorAll(sel);
      for (const el of nodes) {
        if (!el || el.hidden) continue;
        const rect = el.getBoundingClientRect();
        if (rect.width > 8 && rect.height > 8) return el;
      }
    }
    return null;
  }

  function buildStepsForScreen(screen) {
    const raw = PAGE_TOURS[screen] || [];
    const usable = [];
    for (const st of raw) {
      const target = resolveVisibleTarget(st.selector);
      if (target) usable.push({ ...st, targetEl: target });
    }
    if (!usable.length) {
      const fallbackTarget = resolveVisibleTarget("#sidebar .side-scroll, .board, #talk-composer-wrap");
      const meta = FEATURE_META[screen] || FEATURE_META.home;
      if (fallbackTarget) {
        usable.push({
          targetEl: fallbackTarget,
          title: meta.title,
          body: meta.desc,
          side: "bottom"
        });
      }
    }
    return usable;
  }

  function positionStep(step) {
    if (!tourOpen || !step || !step.targetEl || !spotlightEl || !popoverEl) return;
    const rect = step.targetEl.getBoundingClientRect();
    const pad = 6;
    const top = Math.max(6, rect.top - pad);
    const left = Math.max(6, rect.left - pad);
    const width = Math.min(window.innerWidth - left - 6, rect.width + pad * 2);
    const height = Math.min(window.innerHeight - top - 6, rect.height + pad * 2);

    spotlightEl.style.top = `${top}px`;
    spotlightEl.style.left = `${left}px`;
    spotlightEl.style.width = `${width}px`;
    spotlightEl.style.height = `${height}px`;

    const popRect = popoverEl.getBoundingClientRect();
    const gap = 14;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    let pref = step.side || "bottom";
    if (vw < 720 && (pref === "left" || pref === "right")) pref = "bottom";

    let pTop = 0;
    let pLeft = 0;
    let arrowSide = "top";

    if (pref === "right" && left + width + gap + popRect.width < vw - 12) {
      pLeft = left + width + gap;
      pTop = Math.min(vh - popRect.height - 14, Math.max(14, top + height / 2 - 44));
      arrowSide = "left";
    } else if (pref === "left" && left - gap - popRect.width > 12) {
      pLeft = left - gap - popRect.width;
      pTop = Math.min(vh - popRect.height - 14, Math.max(14, top + height / 2 - 44));
      arrowSide = "right";
    } else if (pref === "top" || (top + height + gap + popRect.height > vh - 12 && top - gap - popRect.height > 12)) {
      pLeft = Math.min(vw - popRect.width - 12, Math.max(12, left + width / 2 - popRect.width / 2));
      pTop = Math.max(12, top - gap - popRect.height);
      arrowSide = "bottom";
    } else {
      pLeft = Math.min(vw - popRect.width - 12, Math.max(12, left + width / 2 - popRect.width / 2));
      pTop = Math.min(vh - popRect.height - 12, top + height + gap);
      arrowSide = "top";
    }

    popoverEl.style.top = `${Math.round(pTop)}px`;
    popoverEl.style.left = `${Math.round(pLeft)}px`;

    const arrowEl = document.getElementById("wt-arrow");
    if (arrowEl) {
      arrowEl.setAttribute("data-side", arrowSide);
      if (arrowSide === "top" || arrowSide === "bottom") {
        const arrowX = Math.max(18, Math.min(popRect.width - 28, left + width / 2 - pLeft - 6));
        arrowEl.style.left = `${Math.round(arrowX)}px`;
        arrowEl.style.top = "";
      } else {
        arrowEl.style.left = "";
        const arrowY = Math.max(16, Math.min(popRect.height - 28, top + height / 2 - pTop - 6));
        arrowEl.style.top = `${Math.round(arrowY)}px`;
      }
    }
  }

  function goStep(index) {
    if (!activeSteps.length) {
      closeTour(true);
      return;
    }
    activeIndex = Math.max(0, Math.min(activeSteps.length - 1, index));
    const step = activeSteps[activeIndex];
    try {
      step.targetEl.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
    } catch (_e) {}

    const meta = FEATURE_META[activeScreen] || {};
    document.getElementById("wt-pop-badge").innerHTML =
      `<i class="fas fa-magic"></i> ${(meta.tag || "Feature Intro")}`;
    document.getElementById("wt-pop-title").textContent = step.title;
    document.getElementById("wt-pop-body").textContent = step.body;

    const dotsEl = document.getElementById("wt-dots");
    dotsEl.innerHTML = activeSteps
      .map((_, i) => `<span class="wt-dot ${i === activeIndex ? "is-active" : ""}"></span>`)
      .join("");
    document.getElementById("wt-step-count").textContent = `${activeIndex + 1} / ${activeSteps.length}`;

    const prevBtn = document.getElementById("wt-prev-btn");
    const nextBtn = document.getElementById("wt-next-btn");
    prevBtn.style.display = activeIndex === 0 ? "none" : "";
    nextBtn.textContent = activeIndex === activeSteps.length - 1 ? "Done \u2713" : "Next \u2192";

    positionStep(step);
    setTimeout(() => positionStep(step), 140);
  }

  function startPageTour(screenName, markSeen = true) {
    ensureDom();
    hideSidePeek();
    activeScreen = screenName || currentScreen();
    activeSteps = buildStepsForScreen(activeScreen);
    if (!activeSteps.length) return;
    tourOpen = true;
    overlayEl.hidden = false;
    goStep(0);
    if (markSeen) {
      try { localStorage.setItem(SEEN_PREFIX + activeScreen, "1"); } catch (_e) {}
    }
  }

  function closeTour(markSeen = true) {
    tourOpen = false;
    if (overlayEl) overlayEl.hidden = true;
    if (markSeen && activeScreen) {
      try { localStorage.setItem(SEEN_PREFIX + activeScreen, "1"); } catch (_e) {}
    }
  }

  function hideSidePeek() {
    if (hoverShowTimer) { clearTimeout(hoverShowTimer); hoverShowTimer = null; }
    if (hoverHideTimer) { clearTimeout(hoverHideTimer); hoverHideTimer = null; }
    if (hoveredNavEl) {
      hoveredNavEl.classList.remove("wt-hover-glow");
      hoveredNavEl = null;
    }
    if (sidePeekEl) sidePeekEl.hidden = true;
  }

  function scheduleHidePeek() {
    if (hoverHideTimer) clearTimeout(hoverHideTimer);
    hoverHideTimer = setTimeout(() => hideSidePeek(), 200);
  }

  function showSidePeek(navEl, screenKey) {
    if (tourOpen) return;
    try {
      if (localStorage.getItem(HOVER_MUTED_KEY) === "1") return;
    } catch (_e) {}
    const info = FEATURE_META[screenKey];
    if (!info || !navEl) return;
    ensureDom();
    if (hoveredNavEl && hoveredNavEl !== navEl) hoveredNavEl.classList.remove("wt-hover-glow");
    hoveredNavEl = navEl;
    hoveredNavEl.classList.add("wt-hover-glow");

    document.getElementById("wt-peek-tag").textContent = info.tag;
    document.getElementById("wt-peek-title").textContent = info.title;
    document.getElementById("wt-peek-desc").textContent = info.desc;

    const cta = document.getElementById("wt-peek-cta");
    const onSamePage = currentScreen() === screenKey;
    cta.textContent = onSamePage ? "Start Spotlight Tour \u2192" : "Open & Tour Feature \u2192";
    cta.onclick = () => {
      hideSidePeek();
      if (onSamePage) {
        startPageTour(screenKey, true);
      } else {
        try { sessionStorage.setItem("wesal_run_tour_next", screenKey); } catch (_e) {}
        navEl.click();
      }
    };

    const navRect = navEl.getBoundingClientRect();
    const sidebarEl = document.getElementById("sidebar");
    const sideRect = sidebarEl ? sidebarEl.getBoundingClientRect() : navRect;
    sidePeekEl.hidden = false;
    const cardHeight = sidePeekEl.offsetHeight || 160;
    const topPos = Math.max(12, Math.min(window.innerHeight - cardHeight - 12, navRect.top - 8));
    sidePeekEl.style.left = `${Math.round(sideRect.right + 12)}px`;
    sidePeekEl.style.top = `${Math.round(topPos)}px`;
  }

  function bindSidebarHoverPeeks() {
    const sidebar = document.getElementById("sidebar");
    if (!sidebar) return;
    const items = sidebar.querySelectorAll("[data-screen]");
    items.forEach((item) => {
      const scr = item.getAttribute("data-screen");
      if (!scr || !FEATURE_META[scr]) return;
      item.addEventListener("mouseenter", () => {
        if (window.innerWidth <= 900 || tourOpen) return;
        if (hoverHideTimer) { clearTimeout(hoverHideTimer); hoverHideTimer = null; }
        if (hoverShowTimer) clearTimeout(hoverShowTimer);
        hoverShowTimer = setTimeout(() => showSidePeek(item, scr), 260);
      });
      item.addEventListener("mouseleave", () => {
        if (hoverShowTimer) { clearTimeout(hoverShowTimer); hoverShowTimer = null; }
        scheduleHidePeek();
      });
      item.addEventListener("click", () => hideSidePeek());
    });
  }

  function initBindings() {
    bindSidebarHoverPeeks();
    const topLaunchBtn = document.getElementById("ws-tour-launch-btn");
    if (topLaunchBtn) {
      topLaunchBtn.addEventListener("click", () => {
        try { localStorage.removeItem(HOVER_MUTED_KEY); } catch (_e) {}
        startPageTour(currentScreen(), true);
      });
    }
    window.addEventListener("resize", () => {
      if (tourOpen && activeSteps[activeIndex]) positionStep(activeSteps[activeIndex]);
      hideSidePeek();
    });
    window.addEventListener("scroll", () => {
      if (tourOpen && activeSteps[activeIndex]) positionStep(activeSteps[activeIndex]);
    }, true);
    document.addEventListener("keydown", (ev) => {
      if (!tourOpen) return;
      if (ev.key === "Escape") {
        ev.preventDefault();
        closeTour(true);
      } else if (ev.key === "ArrowRight") {
        ev.preventDefault();
        if (activeIndex >= activeSteps.length - 1) closeTour(true);
        else goStep(activeIndex + 1);
      } else if (ev.key === "ArrowLeft") {
        ev.preventDefault();
        if (activeIndex > 0) goStep(activeIndex - 1);
      }
    });
  }

  let autoTriggered = false;
  function onWorkspaceReady(screenName) {
    if (autoTriggered) return;
    autoTriggered = true;
    const scr = screenName || currentScreen();
    let forceTour = false;
    try {
      const queued = sessionStorage.getItem("wesal_run_tour_next");
      if (queued && queued === scr) {
        sessionStorage.removeItem("wesal_run_tour_next");
        forceTour = true;
      }
    } catch (_e) {}
    let alreadySeen = false;
    try {
      alreadySeen = localStorage.getItem(SEEN_PREFIX + scr) === "1";
    } catch (_e) {}
    if (forceTour || (!alreadySeen && !window.__wesalSendingPendingPrompt)) {
      setTimeout(() => {
        const shell = document.getElementById("app-shell");
        if (shell && !shell.hidden) startPageTour(scr, true);
      }, 750);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initBindings);
  } else {
    initBindings();
  }

  window.WesalTour = {
    startPageTour,
    closeTour,
    onWorkspaceReady,
    features: FEATURE_META
  };
})();
