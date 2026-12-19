function el(id) {
  const found = document.getElementById(id);
  if (found) return found;
  const blank = {
    textContent: "",
    innerHTML: "",
    value: "",
    hidden: false,
    classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } },
    style: {},
    dataset: {},
    addEventListener() {},
    querySelector() { return blank; },
    querySelectorAll() { return []; },
    focus() {},
    reset() {},
    requestSubmit() {},
    setAttribute() {},
    getAttribute() { return null; },
  };
  blank.closest = () => blank;
  return blank;
}


    const statusLabel = el("status-label");
    const dot = el("dot");
    const errorBox = el("error");
    const savedBox = el("saved");
    const list = el("list");
    const search = el("search");
    let messages = [];
    let contacts = [];
    let inbox = [];
    let projects = [];
    let tasks = [];
    let meetings = [];
    let documents = [];
    let followups = [];
    let moduleName = "home";
    let settingsReady = false;
    let emergencyOn = false;
    let selectedId = null;
    let inboxFilter = "all";
    let inboxPriorityFilter = "all";
    let inboxChannelFilter = "all";
    let inboxIdentityFilter = "all";
    let inboxPage = 1;
    let inboxPageSize = 10;
    let inboxSort = "ready_newest";
    const recentlySyncedInboxIds = new Set();
    let lastObservedSyncAt = "";
    let inboxActiveContext = null;
    let inboxActiveTone = "formal_english";
    let inboxStreamingId = null;
    let inboxStreamController = null;
    let companyTemplatesCache = [];
    let companyTemplatesCanEdit = false;
    let activeCasePdfBlobUrl = "";
    let peoplePage = 1;
    let peoplePageSize = 10;
    let quietPage = 1;
    let quietPageSize = 10;
    let peopleChannelFilter = "all";
    let peopleReplyFilter = "all";
    let peopleSearchTerm = "";
    let crmDirItems = [];
    let crmDirPage = 1;
    let crmDirPageSize = 9;
    let crmDirStatus = "";
    let crmDirSearch = "";
    let crmDirSearchTimer = null;
    let leadsPage = 1;
    let leadsPageSize = 15;
    let leadsStageFilter = "all";
    let leadsChannelFilter = "all";
    let leadsSearchTerm = "";
    let leadsViewMode = "list";
    let crmLeadsBoardItems = null;
    let crmLeadsSummary = null;
    let selectedBrainTemplateKey = "";
    let lastMs = null;
    let lastError = "";
    const tokenKey = "wesal_token";
    const legacyTokenKey = "jarvis_token";
    let casesListData = [];
    let selectedCaseId = "";
    let casesFilterStatus = "all";
    let casesChannelFilter = "all";
    let casesStageFilter = "all";
    let casesSearchTerm = "";
    let casesPage = 1;
    let casesPageSize = 8;
    let crmQuotesCatalog = [];
    let crmApprovalsCache = [];
    let crmApprovalPage = 1;
    let crmApprovalPageSize = 5;
    let crmApprovalActionFilter = "all";
    let crmApprovalSearch = "";
    let caseDetailPayload = null;
    let caseFindingsFilter = "all";
    let caseFindingsSearch = "";
    let caseFindingsPage = 1;
    let caseFindingsPageSize = 6;
    let caseMessagesPage = 1;
    let deskCopilotAllTurns = [];
    let deskCopilotVisibleLimit = 6;
    let deskCopilotSearchTerm = "";
    let auditAllItems = [];
    let draftsSearchTerm = "";
    let draftsPage = 1;
    let draftsPageSize = 6;

    function formatUptime(seconds) {
      const h = Math.floor(seconds / 3600);
      const m = Math.floor((seconds % 3600) / 60);
      const s = seconds % 60;
      return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
    }

    function showError(message) {
      errorBox.style.display = message ? "block" : "none";
      errorBox.textContent = message || "";
      if (message) {
        savedBox.style.display = "none";
        lastError = message;
      }
    }

    function showSaved(message) {
      if (!savedBox) return;
      savedBox.style.display = message ? "block" : "none";
      savedBox.textContent = message || "Saved.";
      if (message && errorBox) {
        errorBox.style.display = "none";
      }
    }

    function escapeHtml(value) {
      if (value === null || value === undefined) return "";
      return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
    }

    function safeUrl(raw) {
      const s = String(raw || "").trim();
      if (!s) return "";
      if ((s.startsWith("/") && !s.startsWith("//")) || /^https?:\/\//i.test(s)) return s;
      return "";
    }

    async function withBusyBtn(btn, loadingText, fn) {
      if (!btn) return await fn();
      if (btn.disabled) return;
      const prevText = btn.textContent;
      btn.disabled = true;
      if (loadingText) btn.textContent = loadingText;
      try {
        return await fn();
      } finally {
        btn.disabled = false;
        if (loadingText) btn.textContent = prevText;
      }
    }

    let alogPage = 1;
    let alogPageSize = 10;
    let alogSource = "all";
    let alogSearchQuery = "";
    let alogExpandedKeys = new Set();
    let alogSearchTimer = null;

    function humanizeCardType(rawType) {
      return String(rawType || "")
        .replace(/_card$/i, "")
        .replaceAll("_", " ")
        .replace(/\b\w/g, (ch) => ch.toUpperCase())
        .trim();
    }

    function formatLogTimestamp(isoStr) {
      if (!isoStr) return "";
      const dt = new Date(isoStr);
      if (Number.isNaN(dt.getTime())) return String(isoStr);
      const today = new Date();
      const sameDay = dt.toDateString() === today.toDateString();
      return sameDay
        ? dt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
        : dt.toLocaleDateString([], { month: "short", day: "numeric" }) + " · " + dt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    }

    function getSourceBadge(source) {
      const s = String(source || "").toLowerCase();
      if (s.includes("error")) return { cls: "is-error", label: "Alert" };
      if (s === "crm_copilot" || s === "crm_api") return { cls: "is-crm", label: "CRM Copilot" };
      return { cls: "is-local", label: "System" };
    }

    function buildPageNumbers(page, totalPages) {
      const pageNums = [];
      if (totalPages <= 7) {
        for (let i = 1; i <= totalPages; i++) pageNums.push(i);
      } else {
        pageNums.push(1);
        if (page > 3) pageNums.push("...");
        for (let i = Math.max(2, page - 1); i <= Math.min(totalPages - 1, page + 1); i++) {
          pageNums.push(i);
        }
        if (page < totalPages - 2) pageNums.push("...");
        pageNums.push(totalPages);
      }
      return pageNums;
    }

    function slicePage(items, page, pageSize) {
      const list = Array.isArray(items) ? items : [];
      const total = list.length;
      const safeSize = Math.max(1, Number(pageSize) || 10);
      const totalPages = Math.max(1, Math.ceil(total / safeSize));
      const safePage = Math.min(Math.max(1, Number(page) || 1), totalPages);
      const start = (safePage - 1) * safeSize;
      return {
        items: list.slice(start, start + safeSize),
        total,
        page: safePage,
        pageSize: safeSize,
        totalPages
      };
    }

    function renderPagerInto(pagEl, opts) {
      if (!pagEl) return;
      const total = Number(opts.total || 0);
      const pageSize = Math.max(1, Number(opts.pageSize || 10));
      const totalPages = Math.max(1, Number(opts.totalPages || 1));
      const page = Math.min(Math.max(1, Number(opts.page || 1)), totalPages);
      const unitLabel = opts.unitLabel || "entries";
      if (total <= 0) {
        pagEl.hidden = true;
        pagEl.innerHTML = "";
        return;
      }
      pagEl.hidden = false;
      const startNum = (page - 1) * pageSize + 1;
      const endNum = Math.min(page * pageSize, total);
      const pageNums = buildPageNumbers(page, totalPages);
      const sizes = Array.isArray(opts.sizeOptions) ? opts.sizeOptions : null;
      pagEl.innerHTML = `
        <div class="alog-page-info">Showing <strong>${startNum}&ndash;${endNum}</strong> of <strong>${total}</strong> ${escapeHtml(unitLabel)}</div>
        <div class="alog-page-controls">
          ${sizes ? `<select class="ws-pager-size" aria-label="Items per page">${sizes.map((s) => `<option value="${s}"${s === pageSize ? " selected" : ""}>${s} / page</option>`).join("")}</select>` : ""}
          <button type="button" class="alog-page-btn" data-goto-page="1" ${page <= 1 ? "disabled" : ""} title="First Page">&laquo;</button>
          <button type="button" class="alog-page-btn" data-goto-page="${page - 1}" ${page <= 1 ? "disabled" : ""} title="Previous Page">&lsaquo; Prev</button>
          ${pageNums.map((p) => p === "..."
            ? `<span class="alog-page-ellipsis">&hellip;</span>`
            : `<button type="button" class="alog-page-btn${p === page ? " is-active" : ""}" data-goto-page="${p}">${p}</button>`
          ).join("")}
          <button type="button" class="alog-page-btn" data-goto-page="${page + 1}" ${page >= totalPages ? "disabled" : ""} title="Next Page">Next &rsaquo;</button>
          <button type="button" class="alog-page-btn" data-goto-page="${totalPages}" ${page >= totalPages ? "disabled" : ""} title="Last Page">&raquo;</button>
        </div>
      `;
      pagEl.querySelectorAll("[data-goto-page]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const next = parseInt(btn.getAttribute("data-goto-page"), 10);
          if (!Number.isNaN(next) && next >= 1 && next <= totalPages && next !== page && typeof opts.onPage === "function") {
            opts.onPage(next);
          }
        });
      });
      const sizeSel = pagEl.querySelector(".ws-pager-size");
      if (sizeSel && typeof opts.onSize === "function") {
        sizeSel.addEventListener("change", () => {
          opts.onSize(parseInt(sizeSel.value, 10) || pageSize);
        });
      }
    }

    function renderPaginationBar(total, page, pageSize, totalPages) {
      renderPagerInto(document.getElementById("alog-pagination"), {
        total,
        page,
        pageSize,
        totalPages,
        unitLabel: "entries",
        onPage: (next) => {
          alogPage = next;
          loadActivityLog();
        }
      });
    }

    const alogSearchEl = document.getElementById("alog-search");
    if (alogSearchEl) {
      alogSearchEl.addEventListener("input", () => {
        alogSearchQuery = alogSearchEl.value.trim();
        alogPage = 1;
        if (alogSearchTimer) clearTimeout(alogSearchTimer);
        alogSearchTimer = setTimeout(() => loadActivityLog(), 160);
      });
    }

    const alogSizeEl = document.getElementById("alog-page-size");
    if (alogSizeEl) {
      alogSizeEl.addEventListener("change", () => {
        alogPageSize = parseInt(alogSizeEl.value, 10) || 10;
        alogPage = 1;
        loadActivityLog();
      });
    }

    function fillSettings(settings) {
      const editing = document.activeElement && document.activeElement.closest("#settings-form");
      if (!settingsReady && !editing && settings) {
        el("name").value = settings.name || "Wesal.ai";
        settingsReady = true;
      }
    }

    function render(data) {
      showError("");
      const stopped = Boolean(data.settings && data.settings.emergency_stop);
      emergencyOn = stopped;
      const connStopBtn = document.getElementById("conn-emergency-toggle");
      if (connStopBtn) {
        connStopBtn.textContent = stopped
          ? "Resume Automation (Emergency Stop Is ON)"
          : "Pause All Automation (Emergency Stop)";
      }
      const online = data.status === "online";
      const statusPill = el("status-pill");
      statusPill.classList.toggle("is-offline", !online);
      statusPill.classList.toggle("is-stopped", online && stopped);
      statusLabel.textContent = !online ? "OFFLINE" : stopped ? "STOPPED" : "OPTIMAL";
      dot.classList.toggle("off", !online || stopped);
      if (el("voice-state")) el("voice-state").textContent = !online || stopped ? "Standby" : "Listening";
      el("title").textContent = data.assistant === "JARVIS" ? "Wesal.ai" : (data.assistant || "Wesal.ai");
      el("uptime").textContent = formatUptime(data.uptime_seconds);
      el("handled").textContent = data.handled;
      el("mode").textContent = (activeAccount && activeAccount.auth_mode === "crm") ? "CRM SYNCED" : "ACTIVE";
      messages = data.messages || [];
      contacts = data.contacts || [];
      inbox = data.inbox || [];
      projects = data.projects || [];
      tasks = data.tasks || [];
      meetings = data.meetings || [];
      documents = data.documents || [];
      followups = data.followups || [];
      renderWork(data.report || {});
      fillSettings(data.settings);
      const mode = data.settings.reply_mode || "approval";
      if (document.activeElement !== el("reply-mode")) {
        el("reply-mode").value = mode;
      }
      el("emergency").textContent = stopped ? "Resume Replies" : "Emergency Stop";
      el("control-hint").textContent = stopped
        ? "Emergency stop is active. Outbound replies are paused."
        : "AI checks new emails automatically, creates CRM Leads for real buyers, and prepares replies — nothing goes out until you click 1-Tap Send.";
      const urgent = inbox.filter((item) => item.priority === "urgent").length;
      const normal = inbox.filter((item) => item.priority === "business").length;
      const pending = inbox.filter((item) => item.status === "pending").length;
      const replied = inbox.filter((item) => item.status === "replied").length;
      const held = inbox.filter((item) => item.status === "held").length;
      const skipped = inbox.filter((item) => item.status === "skipped").length;
      el("rep-total").textContent = inbox.length;
      el("rep-pending").textContent = pending;
      el("rep-replied").textContent = replied;
      el("rep-held").textContent = held;
      el("rep-skipped").textContent = skipped;
      el("rep-handled").textContent = data.handled ?? 0;
      el("health-backend").textContent = online ? "Running" : "Offline";
      const database = data.database || {};
      el("health-db").textContent = database.ok ? "Connected" : "Offline";
      el("health-db-hint").textContent = database.ok
        ? "Saving history, contacts, and settings safely."
        : "Storage connection interrupted.";
      el("health-uptime").textContent = formatUptime(data.uptime_seconds);
      el("health-ms").textContent = lastMs == null ? "—" : `${lastMs} ms`;
      el("health-error").textContent = lastError || "None";
      const ruleState = el("rule-state");
      if (ruleState) ruleState.textContent = stopped ? "Automation is paused by Emergency Stop." : `Current mode: ${mode === "auto" ? "Auto-Reply Approved Contacts" : "Approval-First Mode"}.`;
      const btnRuleAppr = document.getElementById("rule-approval");
      const btnRuleAuto = document.getElementById("rule-auto");
      if (btnRuleAppr && btnRuleAuto) {
        btnRuleAppr.className = mode === "auto" ? "chip" : "save";
        btnRuleAuto.className = mode === "auto" ? "save" : "chip";
      }
      const badge = el("nav-pending");
      const totalBadgeCount = pending + (Array.isArray(crmApprovalsCache) ? crmApprovalsCache.filter((a) => a.decision === "pending").length : 0);
      badge.hidden = totalBadgeCount === 0;
      badge.textContent = totalBadgeCount ? String(totalBadgeCount) : "";
      const topBellBadge = document.getElementById("top-pending");
      if (topBellBadge) {
        topBellBadge.hidden = totalBadgeCount === 0;
        topBellBadge.textContent = totalBadgeCount ? String(totalBadgeCount) : "";
      }
      el("assist-line").textContent = stopped
        ? "Emergency stop is on. No reply can be sent."
        : "Drafts remain approval-gated until confirmed.";
      el("brief").textContent = stopped
        ? `Emergency stop is on · ${inbox.length} logged · ${pending} pending approval.`
        : `${inbox.length} total messages · ${pending} pending approval · ${normal + urgent} business priority.`;
      const sync = el("sync-time");
      if (sync) sync.textContent = `Last sync ${new Date(data.synced_at || Date.now()).toLocaleTimeString()}.`;
      const audit = data.audit || [];
      auditAllItems = audit;
      renderDraftsList();
      renderPeople();
      renderInbox();
      renderLeads();
      renderPendingCrmApprovals();
      renderLog();
    }

    function channelName(channel) {
      if (channel === "gmail") return "Gmail";
      if (channel === "whatsapp") return "WhatsApp";
      return "Alert";
    }

    function statusClass(status) {
      if (status === "skipped") return "skip";
      if (status === "held") return "hold";
      if (status === "replied") return "sent";
      return "";
    }

    function contactAutoState(person) {
      if (!person || person.role !== "business") return person && person.role ? person.role : "blocked";
      const until = person.reply_until ? new Date(person.reply_until) : null;
      if (until && !Number.isNaN(until.getTime())) {
        return until.getTime() > Date.now() ? "auto_active" : "expired";
      }
      return "manual_only";
    }

    function filterContactsList(list) {
      const q = peopleSearchTerm.trim().toLowerCase();
      return list.filter((person) => {
        if (peopleChannelFilter !== "all" && person.channel !== peopleChannelFilter) return false;
        const st = contactAutoState(person);
        if (peopleReplyFilter !== "all" && st !== peopleReplyFilter) return false;
        if (q) {
          const hay = `${person.name || ""} ${person.handle || ""} ${person.channel || ""} ${person.role || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
    }

    function renderPeople() {
      const replyAll = contacts.filter((person) => person.role === "business");
      const quietAll = contacts.filter((person) => person.role !== "business");
      const autoActiveCount = replyAll.filter((p) => contactAutoState(p) === "auto_active").length;
      const reply = filterContactsList(replyAll);
      const quiet = filterContactsList(quietAll);
      if (el("people-count")) el("people-count").textContent = String(reply.length);
      if (el("quiet-count")) el("quiet-count").textContent = String(quiet.length);
      if (document.getElementById("ppl-kpi-approved")) document.getElementById("ppl-kpi-approved").textContent = String(replyAll.length);
      if (document.getElementById("ppl-kpi-auto")) document.getElementById("ppl-kpi-auto").textContent = String(autoActiveCount);
      if (document.getElementById("ppl-kpi-quiet")) document.getElementById("ppl-kpi-quiet").textContent = String(quietAll.length);

      const replyPaged = slicePage(reply, peoplePage, peoplePageSize);
      peoplePage = replyPaged.page;
      el("people").innerHTML = replyPaged.items.length
        ? replyPaged.items.map(personCard).join("")
        : `<div class="empty">${replyAll.length ? "No approved contacts match your search/filter." : "Nobody on the reply list yet."}</div>`;
      renderPagerInto(document.getElementById("people-pagination"), {
        total: replyPaged.total,
        page: replyPaged.page,
        pageSize: replyPaged.pageSize,
        totalPages: replyPaged.totalPages,
        unitLabel: "contacts",
        sizeOptions: [10, 20, 50],
        onPage: (next) => { peoplePage = next; renderPeople(); },
        onSize: (sz) => { peoplePageSize = sz; peoplePage = 1; renderPeople(); }
      });

      const quietPaged = slicePage(quiet, quietPage, quietPageSize);
      quietPage = quietPaged.page;
      el("quiet").innerHTML = quietPaged.items.length
        ? quietPaged.items.map(personCard).join("")
        : `<div class="empty">${quietAll.length ? "No muted/blocked contacts match your search/filter." : "No operational contacts."}</div>`;
      renderPagerInto(document.getElementById("quiet-pagination"), {
        total: quietPaged.total,
        page: quietPaged.page,
        pageSize: quietPaged.pageSize,
        totalPages: quietPaged.totalPages,
        unitLabel: "contacts",
        sizeOptions: [10, 20, 50],
        onPage: (next) => { quietPage = next; renderPeople(); },
        onSize: (sz) => { quietPageSize = sz; quietPage = 1; renderPeople(); }
      });
      renderCrmDirectory();
    }

    function isContactAllowed(email, mobile) {
      const normEmail = String(email || "").trim().toLowerCase();
      const normPhone = String(mobile || "").replace(/\D/g, "").slice(-10);
      return contacts.some((c) => {
        if (c.role !== "business") return false;
        const h = String(c.handle || "").trim().toLowerCase();
        if (normEmail && h === normEmail) return true;
        if (normPhone && h.replace(/\D/g, "").slice(-10) === normPhone) return true;
        return false;
      });
    }

    function renderCrmDirectory() {
      const grid = document.getElementById("crm-dir-list");
      const countEl = document.getElementById("crm-dir-count");
      if (!grid) return;
      if (countEl) countEl.textContent = String(crmDirItems.length);
      if (document.getElementById("ppl-kpi-crm")) document.getElementById("ppl-kpi-crm").textContent = String(crmDirItems.length);
      if (!crmDirItems.length) {
        const msg = readSavedToken()
          ? "No CRM customers/leads match your current search or stage filter."
          : "Sign in via CRM to browse your company's live CRM customer directory.";
        grid.innerHTML = `<div class="empty">${msg}</div>`;
        renderPagerInto(document.getElementById("crm-dir-pagination"), { total: 0 });
        return;
      }
      const paged = slicePage(crmDirItems, crmDirPage, crmDirPageSize);
      crmDirPage = paged.page;
      grid.innerHTML = paged.items.map((lead) => {
        const name = escapeHtml(lead.name || lead.company || lead.lead_code || "Customer");
        const company = lead.company ? `${escapeHtml(lead.company)} · ` : "";
        const st = escapeHtml(lead.status || "New");
        const mobile = String(lead.mobile || "").trim();
        const email = String(lead.email || "").trim();
        const already = isContactAllowed(email, mobile);
        const preferredHandle = mobile || email;
        const preferredChannel = mobile ? "whatsapp" : "gmail";
        const channelPills = [
          email ? '<span class="crm-pill is-blue">Email Ready</span>' : "",
          mobile ? '<span class="crm-pill is-green">WhatsApp Ready</span>' : "",
        ].filter(Boolean).join(" ");
        return `
          <article class="ws-crm-dir-card">
            <div>
              <div class="ws-crm-dir-head">
                <div>
                  <strong style="font-size:13.5px;color:#0f172a;">${name}</strong>
                  <div class="meta">${company}${escapeHtml(lead.lead_code || "")}</div>
                </div>
                <span class="ws-badge-soft">${st}</span>
              </div>
              <div class="hint" style="margin-top:6px;">
                ${mobile ? `Phone: ${escapeHtml(mobile)}` : ""}
                ${mobile && email ? " · " : ""}
                ${email ? `Email: ${escapeHtml(email)}` : ""}
                ${lead.assigned_to_name ? `<br>Owner: ${escapeHtml(lead.assigned_to_name)}` : ""}
              </div>
              ${channelPills ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;">${channelPills}</div>` : ""}
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:8px;">
              ${lead.city ? `<span class="hint">${escapeHtml(lead.city)}</span>` : "<span></span>"}
              <div style="display:flex;gap:6px;align-items:center;">
                ${already
                  ? '<span class="ws-badge-soft is-green">In Reply List</span>'
                  : preferredHandle
                    ? `<button type="button" class="secondary-btn js-crm-allow-contact" data-role="business" data-name="${escapeHtml(lead.name || lead.company || "Customer")}" data-handle="${escapeHtml(preferredHandle)}" data-channel="${preferredChannel}" style="padding:4px 10px;font-size:12px;">Allow Replies</button><button type="button" class="secondary-btn js-crm-mute-contact" data-role="operational" data-name="${escapeHtml(lead.name || lead.company || "Customer")}" data-handle="${escapeHtml(preferredHandle)}" data-channel="${preferredChannel}" style="padding:4px 8px;font-size:12px;" title="Mark as silent/operational">Mute</button>`
                    : '<span class="hint">No phone/email</span>'}
              </div>
            </div>
          </article>
        `;
      }).join("");
      renderPagerInto(document.getElementById("crm-dir-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "CRM customers",
        sizeOptions: [9, 18, 36],
        onPage: (next) => { crmDirPage = next; renderCrmDirectory(); },
        onSize: (sz) => { crmDirPageSize = sz; crmDirPage = 1; renderCrmDirectory(); }
      });
    }

    async function loadCrmDirectory() {
      const grid = document.getElementById("crm-dir-list");
      const token = readSavedToken();
      if (!grid || !token) return;
      grid.innerHTML = '<div class="empty">Syncing CRM customers...</div>';
      const params = new URLSearchParams({ limit: "100" });
      if (crmDirStatus) params.set("status", crmDirStatus);
      if (crmDirSearch.trim()) params.set("q", crmDirSearch.trim());
      try {
        const res = await fetch(`/api/v1/crm/leads?${params.toString()}`, {
          headers: { Authorization: "Bearer " + token }
        });
        if (!res.ok) {
          grid.innerHTML = '<div class="empty">Could not load live CRM customer directory right now.</div>';
          return;
        }
        const json = await res.json();
        const data = json.data || json;
        crmDirItems = Array.isArray(data.items) ? data.items : [];
        crmDirPage = 1;
        renderCrmDirectory();
      } catch (_e) {
        grid.innerHTML = '<div class="empty">Could not reach CRM customer directory.</div>';
      }
    }

    function personCard(person) {
      const days = person.role === "business"
        ? [1, 7, 15, 30].map((day) => `<button type="button" data-days="${day}" data-id="${person.id}">${day}d</button>`).join("") + `<button type="button" data-days="0" data-id="${person.id}">Off</button>`
        : "";
      const until = person.reply_until ? new Date(person.reply_until) : null;
      const open = until && !Number.isNaN(until.getTime()) && until.getTime() > Date.now();
      const permit = person.role !== "business"
        ? "Automatic reply is disabled for this contact."
        : open
          ? `Wesal.ai may reply within this window until ${until.toLocaleDateString()}.`
          : person.reply_until
            ? "Auto-reply window expired. Re-enable or approve replies manually."
            : "Timed auto-reply is off. Select 1d, 7d, 15d, or 30d to enable a window.";
      return `
        <article class="person">
          <div>
            <strong>${escapeHtml(person.name)}</strong>
            <div class="meta">${escapeHtml(person.handle)} · ${channelName(person.channel)}${person.reply_until ? ` · reply till ${escapeHtml(String(person.reply_until).slice(0, 10))}` : ""}</div>
            <div class="filters">${days}</div>
            <p class="hint">${escapeHtml(permit)}</p>
          </div>
          <button class="clear" type="button" data-remove="${person.id}">Remove</button>
        </article>
      `;
    }

    function inboxBaseForModule() {
      let rows = inbox.slice();
      if (moduleName === "gmail") rows = rows.filter((item) => item.channel === "gmail");
      else if (moduleName === "whatsapp") rows = rows.filter((item) => item.channel === "whatsapp");
      else if (moduleName === "alerts") rows = rows.filter((item) => item.channel === "notification");
      return rows;
    }

    function filteredInbox() {
      let rows = inboxBaseForModule();
      if (inboxFilter === "pending") rows = rows.filter((item) => item.status === "pending");
      else if (inboxFilter === "referral") rows = rows.filter((item) => Boolean(item.is_referral));
      else if (inboxFilter === "held") rows = rows.filter((item) => item.status === "held");
      else if (inboxFilter === "enquiry") rows = rows.filter((item) => Boolean(item.lead_status) || item.topic_category === "enquiry" || item.topic_category === "quote_order");
      else if (inboxFilter === "history") rows = rows.filter((item) => item.status === "replied" || item.status === "skipped");

      if (inboxPriorityFilter !== "all") {
        rows = rows.filter((item) => String(item.priority_level || "normal") === inboxPriorityFilter);
      }

      if (inboxChannelFilter !== "all") {
        rows = rows.filter((item) => String(item.channel || "") === inboxChannelFilter);
      }

      if (inboxIdentityFilter === "crm_or_approved") {
        rows = rows.filter((item) => item.crm_identity && item.crm_identity.matched);
      } else if (inboxIdentityFilter === "unknown") {
        rows = rows.filter((item) => !item.crm_identity || !item.crm_identity.matched);
      }

      const query = (el("inbox-search").value || "").trim().toLowerCase();
      if (query) {
        rows = rows.filter((item) => {
          const idMeta = item.crm_identity || {};
          return `${item.sender || ""} ${item.handle || ""} ${item.body || ""} ${item.draft || ""} ${item.summary || ""} ${item.reason || ""} ${idMeta.lead_code || ""} ${idMeta.company || ""} ${item.topic_label || ""}`.toLowerCase().includes(query);
        });
      }

      const tsOf = (row) => {
        const parsed = Date.parse(String(row && row.time ? row.time : ""));
        return Number.isNaN(parsed) ? 0 : parsed;
      };
      const cmpNewest = (a, b) => {
        const diff = tsOf(b) - tsOf(a);
        if (diff !== 0) return diff;
        return Number(b.id || 0) - Number(a.id || 0);
      };

      if (inboxSort === "oldest") {
        rows.sort((a, b) => -cmpNewest(a, b));
      } else if (inboxSort === "newest") {
        rows.sort(cmpNewest);
      } else if (inboxSort === "priority") {
        const pRank = { urgent: 0, high: 1, normal: 2, low: 3 };
        const sRank = { pending: 0, held: 1, replied: 2, skipped: 3 };
        rows.sort((a, b) => {
          const sa = sRank[a.status] ?? 4;
          const sb = sRank[b.status] ?? 4;
          if (sa !== sb) return sa - sb;
          const pa = pRank[a.priority_level || "normal"] ?? 2;
          const pb = pRank[b.priority_level || "normal"] ?? 2;
          if (pa !== pb) return pa - pb;
          return cmpNewest(a, b);
        });
      } else {
        const bucketOf = (row) => {
          if (row.status === "pending" && Boolean(String(row.draft || "").trim())) return 0;
          if (row.is_referral && row.referral_status === "leads_created") return 0;
          if (row.status === "pending") return 1;
          if (row.is_referral && Array.isArray((row.referral_meta || {}).outreach_drafts) && row.referral_meta.outreach_drafts.some((o) => !o.sent)) return 1;
          if (row.status === "held") return 2;
          if (row.status === "replied") return 3;
          return 4;
        };
        rows.sort((a, b) => {
          const ba = bucketOf(a);
          const bb = bucketOf(b);
          if (ba !== bb) return ba - bb;
          return cmpNewest(a, b);
        });
      }
      return rows;
    }

    function updateInboxCategoryBadges() {
      const base = inboxBaseForModule();
      const totalBadge = document.getElementById("inbox-total-badge");
      if (totalBadge) totalBadge.textContent = `${base.length} Message${base.length === 1 ? "" : "s"}`;

      const catBox = document.getElementById("inbox-filters");
      if (catBox) {
        const counts = {
          all: base.length,
          pending: base.filter((i) => i.status === "pending").length,
          referral: base.filter((i) => Boolean(i.is_referral)).length,
          held: base.filter((i) => i.status === "held").length,
          enquiry: base.filter((i) => Boolean(i.lead_status) || i.topic_category === "enquiry" || i.topic_category === "quote_order").length,
          history: base.filter((i) => i.status === "replied" || i.status === "skipped").length
        };
        const labels = {
          all: "All Inbox",
          pending: "Ready to Send",
          referral: "Referrals",
          held: "Need Review",
          enquiry: "Sales Enquiries",
          history: "Sent & Done"
        };
        catBox.querySelectorAll("[data-inbox-filter]").forEach((btn) => {
          const key = btn.getAttribute("data-inbox-filter") || "all";
          btn.innerHTML = `${escapeHtml(labels[key] || key)} <span class="ws-count-chip">${counts[key] ?? 0}</span>`;
        });
      }

      const prioBox = document.getElementById("inbox-priority-pills");
      if (prioBox) {
        const pCounts = {
          all: base.length,
          urgent: base.filter((i) => i.priority_level === "urgent").length,
          high: base.filter((i) => i.priority_level === "high").length,
          normal: base.filter((i) => (i.priority_level || "normal") === "normal").length
        };
        const pLabels = {
          all: "All",
          urgent: "Urgent",
          high: "Sales Lead",
          normal: "Regular"
        };
        prioBox.querySelectorAll("[data-inbox-priority]").forEach((btn) => {
          const k = btn.getAttribute("data-inbox-priority") || "all";
          btn.innerHTML = `${escapeHtml(pLabels[k] || k)} <span class="ws-count-chip">${pCounts[k] ?? 0}</span>`;
        });
      }
    }

    let crmTasksCache = [];
    let activeWorkModalKey = "";

    function renderWorkPreviewList(targetId, items, renderItemHtml, modalKey, emptyHtml) {
      const target = document.getElementById(targetId);
      if (!target) return;
      const list = Array.isArray(items) ? items : [];
      if (!list.length) {
        target.innerHTML = emptyHtml;
        return;
      }
      const previewHtml = list.slice(0, 2).map(renderItemHtml).join("");
      const moreHtml = list.length > 2
        ? `<button type="button" class="secondary-btn work-more-btn" data-work-modal="${escapeHtml(modalKey)}">View All (${list.length}) &rarr;</button>`
        : "";
      target.innerHTML = previewHtml + moreHtml;
    }

    function renderCrmTaskItemHtml(item) {
      const done = ["completed", "cancelled"].includes(String(item.status || "").toLowerCase());
      const prio = String(item.priority || "medium").toLowerCase();
      const prioPill = statusTonePill(prio === "urgent" ? "error" : prio === "high" ? "amber" : "blue", prio.toUpperCase());
      const stPill = statusTonePill(item.status || "pending", String(item.status || "pending").replaceAll("_", " "));
      const dueTxt = item.due_at ? ` · Due ${fmtOrgShortDate(item.due_at)}` : "";
      const codeTxt = item.task_code ? `${escapeHtml(item.task_code)} · ` : "";
      const ownerTxt = item.assigned_to_name ? ` · ${escapeHtml(item.assigned_to_name)}` : "";
      const doneBtn = done
        ? ""
        : `<button class="save js-crm-task-done" type="button" data-task-id="${escapeHtml(String(item.id || ""))}" data-version="${escapeHtml(String(item.record_version || 1))}" style="margin-top:8px;padding:4px 10px;font-size:12px;">Mark Done</button>`;
      return `<article class="note">
        <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;">
          <strong>${escapeHtml(item.title || "CRM Task")}</strong>
          <div style="display:flex;gap:4px;flex-wrap:wrap;">${prioPill}${stPill}</div>
        </div>
        <p class="hint" style="margin:4px 0 0;">${codeTxt}${escapeHtml(item.entity_type || "general")}${ownerTxt}${dueTxt}</p>
        ${item.description ? `<p class="hint" style="margin:4px 0 0;">${escapeHtml(item.description)}</p>` : ""}
        ${doneBtn}
      </article>`;
    }

    function getWorkSectionSpec(key) {
      const specs = {
        crm_tasks: {
          title: "All CRM Follow-up Tasks",
          subtitle: "Live tasks synced with your organization's CRM",
          items: crmTasksCache,
          searchHay: (i) => `${i.title || ""} ${i.task_code || ""} ${i.description || ""} ${i.status || ""} ${i.priority || ""} ${i.assigned_to_name || ""}`,
          render: renderCrmTaskItemHtml,
          empty: '<div class="empty">No CRM tasks created yet. Click + New CRM Task above.</div>',
        },
        projects: {
          title: "All Saved Projects",
          subtitle: "Workspace project deliverables and verified budgets",
          items: projects,
          searchHay: (i) => `${i.client || ""} ${i.name || ""} ${i.budget || ""} ${i.deadline || ""}`,
          render: (item) => `<article class="note"><strong>${escapeHtml(item.client)} · ${escapeHtml(item.name)}</strong><p class="hint">Budget ${escapeHtml(item.budget || "not set")} · Deadline ${escapeHtml(item.deadline || "not set")}</p></article>`,
          empty: '<div class="empty">No projects saved yet.</div>',
        },
        tasks: {
          title: "Workspace Checklist Items",
          subtitle: "Personal and team action checklist",
          items: tasks,
          searchHay: (i) => `${i.title || ""} ${i.client || ""} ${i.due || ""}`,
          render: (item) => `<article class="note"><strong>${escapeHtml(item.title)}</strong><p class="hint">${escapeHtml(item.client || "General")} · ${item.done ? "Completed" : "Open"}${item.due ? ` · Due ${escapeHtml(item.due)}` : ""}</p>${item.done ? "" : `<button class="save" type="button" data-done="${item.id}" style="margin-top:8px;">Mark Done</button>`}</article>`,
          empty: '<div class="empty">No open tasks yet.</div>',
        },
        meetings: {
          title: "All Scheduled Meetings",
          subtitle: "Upcoming and logged client meetings",
          items: meetings,
          searchHay: (i) => `${i.title || ""} ${i.client || ""} ${i.when || ""}`,
          render: (item) => `<article class="note"><strong>${escapeHtml(item.title)}</strong><p class="hint">${escapeHtml(item.client || "General")} · ${escapeHtml(item.when || "")}</p></article>`,
          empty: '<div class="empty">No meetings scheduled.</div>',
        },
        documents: {
          title: "All Parsed POs & Documents",
          subtitle: "Extracted commercial amounts and key dates",
          items: documents,
          searchHay: (i) => `${i.title || ""} ${i.kind || ""} ${i.summary || ""} ${i.note || ""}`,
          render: (item) => `<article class="note"><strong>${escapeHtml(item.title)} · ${escapeHtml(item.kind || "")}</strong><p class="hint">${escapeHtml(item.summary || "")}</p><p class="hint">Amounts: ${escapeHtml((item.amounts || []).join(", ") || "none detected")}</p><p class="hint">Dates: ${escapeHtml((item.dates || []).join(", ") || "none detected")}</p><p class="hint">${escapeHtml(item.note || "")}</p></article>`,
          empty: '<div class="empty">No documents parsed yet.</div>',
        },
        followups: {
          title: "All Silent Contact Follow-ups",
          subtitle: "Business contacts awaiting a reply for 2+ days",
          items: followups,
          searchHay: (i) => `${i.client || ""} ${i.draft || ""}`,
          render: (item) => `<article class="note"><strong>${escapeHtml(item.client)} · ${item.days}d silent</strong><p class="hint">${escapeHtml(item.draft || "")}</p></article>`,
          empty: '<div class="empty">No contacts silent for 2+ days.</div>',
        },
      };
      return specs[key] || null;
    }

    async function createCrmTaskAndSync(payload) {
      const res = await casesApiFetch("/api/v1/crm/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const createdTask = (res && res.data) || {
        id: (res && res.id) || Date.now(),
        title: payload.title,
        entity_type: payload.entity_type || "general",
        priority: payload.priority || "medium",
        status: "pending",
        due_at: payload.due_at || null,
        description: payload.description || "",
      };
      crmTasksCache = [createdTask, ...crmTasksCache.filter((t) => String(t.id) !== String(createdTask.id))];
      updateWorkTasksDisplay();
      return createdTask;
    }

    function updateWorkTasksDisplay() {
      const openLocal = tasks.filter((t) => !t.done).length;
      const openCrm = crmTasksCache.filter((t) => !["completed", "cancelled"].includes(String(t.status || "").toLowerCase())).length;
      setNodeText("work-kpi-tasks", openLocal + openCrm);
      setNodeText("crm-tasks-count", crmTasksCache.length);
      const spec = getWorkSectionSpec("crm_tasks");
      if (spec) {
        const emptyMsg = (!activeAccount || activeAccount.auth_mode !== "crm")
          ? '<div class="empty">Launch via CRM to sync organization CRM tasks, or use Workspace Checklist below.</div>'
          : spec.empty;
        renderWorkPreviewList("crm-task-list", spec.items, spec.render, "crm_tasks", emptyMsg);
      }
      if (activeWorkModalKey === "crm_tasks") renderWorkModalContent();
    }

    function renderWorkModalContent() {
      const modal = document.getElementById("work-all-modal");
      const bodyEl = document.getElementById("work-modal-body");
      const searchEl = document.getElementById("work-modal-search");
      if (!modal || modal.hidden || !bodyEl || !activeWorkModalKey) return;
      const spec = getWorkSectionSpec(activeWorkModalKey);
      if (!spec) return;
      setNodeText("work-modal-title", `${spec.title} (${spec.items.length})`);
      setNodeText("work-modal-subtitle", spec.subtitle);
      const q = (searchEl ? searchEl.value : "").trim().toLowerCase();
      const filtered = q
        ? spec.items.filter((it) => spec.searchHay(it).toLowerCase().includes(q))
        : spec.items;
      bodyEl.innerHTML = filtered.length
        ? filtered.map(spec.render).join("")
        : '<div class="empty">No matching items found.</div>';
    }

    function openWorkSectionModal(key) {
      const modal = document.getElementById("work-all-modal");
      const searchEl = document.getElementById("work-modal-search");
      if (!modal || !getWorkSectionSpec(key)) return;
      activeWorkModalKey = key;
      if (searchEl) searchEl.value = "";
      modal.hidden = false;
      renderWorkModalContent();
      if (searchEl) searchEl.focus();
    }

    function closeWorkSectionModal() {
      const modal = document.getElementById("work-all-modal");
      if (modal) modal.hidden = true;
      activeWorkModalKey = "";
    }

    function renderWork(report) {
      const lines = el("report-lines");
      if (!lines) return;
      updateWorkTasksDisplay();
      if (document.getElementById("work-kpi-silent")) document.getElementById("work-kpi-silent").textContent = String(followups.length);
      if ((!activeAccount || activeAccount.auth_mode !== "crm") && document.getElementById("work-kpi-pos")) {
        document.getElementById("work-kpi-pos").textContent = String(documents.length);
      }
      const text = (report.lines || []);
      lines.innerHTML = text.length
        ? text.slice(0, 3).map((line) => `<p class="hint">${escapeHtml(line)}</p>`).join("")
        : '<p class="hint">No daily summary metrics recorded yet.</p>';
      ["projects", "tasks", "meetings", "documents", "followups"].forEach((key) => {
        const spec = getWorkSectionSpec(key);
        const domMap = {
          projects: "project-list",
          tasks: "task-list",
          meetings: "meeting-list",
          documents: "document-list",
          followups: "followup-list",
        };
        if (spec) renderWorkPreviewList(domMap[key], spec.items, spec.render, key, spec.empty);
      });
      if (activeWorkModalKey && activeWorkModalKey !== "crm_tasks") {
        renderWorkModalContent();
      }
      if ((!activeAccount || activeAccount.auth_mode !== "crm") && typeof renderCrmWorkDocs === "function") {
        renderCrmWorkDocs();
      }
    }

    function renderLeadsStagePills(pillEntries, totalCount, activeFilterKey) {
      const container = document.getElementById("leads-stage-pills");
      if (!container) return;
      const pills = [
        { key: "all", label: "All Leads", count: totalCount },
        ...pillEntries,
      ];
      container.innerHTML = pills
        .map((p) => {
          const isAct = String(p.key).toLowerCase() === String(activeFilterKey || "all").toLowerCase();
          return `<button type="button" class="leads-stage-pill${isAct ? " is-active" : ""}" data-leads-pill="${escapeHtml(p.key)}">
            <span>${escapeHtml(p.label)}</span>
            <span class="leads-stage-pill-cnt">${Number(p.count || 0)}</span>
          </button>`;
        })
        .join("");
    }

    function renderLeads() {
      const board = el("leads-board");
      const count = el("lead-count");
      if (!board || !count) return;
      if (activeAccount && activeAccount.auth_mode === "crm") {
        if (crmLeadsBoardItems === null) {
          count.textContent = "—";
          if (document.getElementById("leads-kpi-total")) document.getElementById("leads-kpi-total").textContent = "—";
          if (document.getElementById("leads-kpi-total-sub")) document.getElementById("leads-kpi-total-sub").textContent = "Syncing live CRM leads...";
          board.innerHTML = '<p class="hint" style="padding:14px;">Syncing live CRM leads...</p>';
          return;
        }
        if (typeof renderCrmLeadsBoard === "function") {
          renderCrmLeadsBoard();
          return;
        }
      }
      const stages = [
        ["new", "New Lead"],
        ["interested", "Interested"],
        ["followup", "Follow-up"],
        ["negotiation", "Negotiation"],
        ["converted", "Converted"],
        ["lost", "Lost"]
      ];
      const q = leadsSearchTerm.trim().toLowerCase();
      let rows = inbox.filter((item) => item.lead_status);
      if (leadsChannelFilter !== "all") rows = rows.filter((item) => item.channel === leadsChannelFilter);
      if (q) {
        rows = rows.filter((item) =>
          `${item.sender || ""} ${item.handle || ""} ${item.summary || ""} ${item.body || ""} ${item.lead_status || ""}`.toLowerCase().includes(q)
        );
      }
      count.textContent = String(rows.length);
      if (document.getElementById("leads-kpi-total")) document.getElementById("leads-kpi-total").textContent = String(rows.length);
      if (document.getElementById("leads-kpi-value")) document.getElementById("leads-kpi-value").textContent = "Standalone";
      if (document.getElementById("leads-kpi-followup")) {
        document.getElementById("leads-kpi-followup").textContent = String(rows.filter((r) => ["new", "interested", "followup"].includes(r.lead_status)).length);
      }
      if (document.getElementById("leads-kpi-won")) {
        document.getElementById("leads-kpi-won").textContent = String(rows.filter((r) => r.lead_status === "converted").length);
      }

      renderLeadsStagePills(
        stages.map(([k, label]) => ({
          key: k,
          label,
          count: rows.filter((r) => r.lead_status === k).length,
        })),
        rows.length,
        leadsStageFilter
      );

      if (leadsViewMode === "list") {
        board.className = "ws-table-wrap";
        const filteredRows = leadsStageFilter === "all" ? rows : rows.filter((r) => r.lead_status === leadsStageFilter);
        const paged = slicePage(filteredRows, leadsPage, leadsPageSize);
        leadsPage = paged.page;
        board.innerHTML = paged.items.length
          ? `<table class="ws-table">
              <thead>
                <tr>
                  <th>Customer / Contact</th>
                  <th>Channel</th>
                  <th>Summary</th>
                  <th>Stage</th>
                </tr>
              </thead>
              <tbody>
                ${paged.items.map((item) => {
                  const stageOpts = stages.map(([stKey, stLabel]) =>
                    `<option value="${escapeHtml(stKey)}"${stKey === item.lead_status ? " selected" : ""}>${escapeHtml(stLabel)}</option>`
                  ).join("");
                  return `<tr>
                    <td><strong>${escapeHtml(item.sender || "")}</strong>${item.handle ? `<div class="hint">${escapeHtml(item.handle)}</div>` : ""}</td>
                    <td>${statusTonePill(item.channel || "gmail", channelName(item.channel))}</td>
                    <td>${escapeHtml(String(item.summary || item.body || "").slice(0, 95))}</td>
                    <td><select class="lead-stage-select js-local-lead-stage" data-local-lead="${item.id}" aria-label="Stage">${stageOpts}</select></td>
                  </tr>`;
                }).join("")}
              </tbody>
            </table>`
          : '<div class="empty" style="padding:18px;">No leads match your filter.</div>';

        renderPagerInto(document.getElementById("leads-pagination"), {
          total: paged.total,
          page: paged.page,
          pageSize: paged.pageSize,
          totalPages: paged.totalPages,
          unitLabel: "leads",
          sizeOptions: [15, 30, 50, 100],
          onPage: (next) => { leadsPage = next; renderLeads(); },
          onSize: (sz) => { leadsPageSize = sz; leadsPage = 1; renderLeads(); }
        });
        return;
      }

      board.className = "lead-board";
      const visibleStages = leadsStageFilter === "all"
        ? stages
        : stages.filter(([k]) => k === leadsStageFilter);
      const maxColCount = visibleStages.reduce((mx, [k]) => Math.max(mx, rows.filter((r) => r.lead_status === k).length), 0);
      const colSize = Math.min(leadsPageSize, 20);
      const totalPages = Math.max(1, Math.ceil(maxColCount / colSize));
      leadsPage = Math.min(Math.max(1, leadsPage), totalPages);
      const startIdx = (leadsPage - 1) * colSize;

      board.innerHTML = visibleStages.map(([key, title]) => {
        const allCards = rows.filter((item) => item.lead_status === key);
        const cards = allCards.slice(startIdx, startIdx + colSize);
        const body = cards.length
          ? cards.map((item) => {
              const moves = stages
                .filter(([stage]) => stage !== key)
                .map(([stage, label]) => `<button type="button" data-lead="${item.id}" data-status="${stage}">${label}</button>`)
                .join("");
              return `<article class="lead-card"><strong>${escapeHtml(item.sender || "")}</strong><div class="meta">${escapeHtml(channelName(item.channel))}${item.handle ? ` · ${escapeHtml(item.handle)}` : ""}</div><p class="hint">${escapeHtml(item.summary || item.body || "")}</p>${item.followup ? `<p class="hint">${escapeHtml(item.followup)}</p>` : ""}<div class="filters">${moves}</div></article>`;
            }).join("")
          : `<div class="empty">${allCards.length ? "None on this page" : "Empty stage"}</div>`;
        return `<div class="lead-col"><div class="lead-col-head"><span class="label">${title}</span><span class="kpi-pill">${allCards.length}</span></div>${body}</div>`;
      }).join("");

      renderPagerInto(document.getElementById("leads-pagination"), {
        total: maxColCount,
        page: leadsPage,
        pageSize: colSize,
        totalPages,
        unitLabel: "per stage column",
        sizeOptions: [5, 10, 20],
        onPage: (next) => { leadsPage = next; renderLeads(); },
        onSize: (sz) => { leadsPageSize = sz; leadsPage = 1; renderLeads(); }
      });
    }

    function priorityPillHtml(item) {
      const lvl = String((item && item.priority_level) || "normal").toLowerCase();
      const lbl = escapeHtml((item && item.priority_label) || (lvl === "urgent" ? "Urgent" : lvl === "high" ? "Enquiry" : "Normal"));
      if (lvl === "urgent") return `<span class="crm-pill is-danger">${lbl}</span>`;
      if (lvl === "high") return `<span class="crm-pill is-warning">${lbl}</span>`;
      if (lvl === "low") return `<span class="crm-pill is-slate">${lbl}</span>`;
      return `<span class="crm-pill is-info">${lbl}</span>`;
    }

    function inboxStatusPillHtml(item) {
      if (item && item.is_referral) {
        const rs = String(item.referral_status || "");
        if (rs === "thank_you_sent") return '<span class="crm-pill is-success">Thank-You Auto-Sent</span>';
        if (rs === "leads_created") return '<span class="crm-pill is-info">Referral Lead Ready</span>';
        if (rs === "off_target") return '<span class="crm-pill is-warning">Off-Target Industry</span>';
        return '<span class="crm-pill is-purple">Referral Detected</span>';
      }
      const st = String((item && item.status) || "pending");
      const sentCnt = Array.isArray(item && item.sent_history) ? item.sent_history.length : 0;
      const hasDraft = Boolean(String((item && item.draft) || "").trim());
      if (st === "pending") {
        return hasDraft
          ? '<span class="crm-pill is-success">AI Reply Ready</span>'
          : '<span class="crm-pill is-warning">Drafting Reply</span>';
      }
      if (st === "held") return '<span class="crm-pill is-purple">Need Review</span>';
      if (st === "replied") {
        const lbl = sentCnt > 1 ? `Replied (${sentCnt} sent)` : "Sent";
        return `<span class="crm-pill is-success">${lbl}</span>`;
      }
      if (st === "skipped") return '<span class="crm-pill is-slate">Ignored</span>';
      return `<span class="crm-pill is-slate">${escapeHtml(st)}</span>`;
    }

    function crmIdentityBadgeHtml(item) {
      const id = (item && item.crm_identity) || {};
      if (id.source === "referral_partner" || (item && item.is_referral)) {
        const grp = id.partner_group || "Partner Referral";
        const codePart = id.lead_code ? ` <span class="crm-pill is-success" style="font-size:10.5px;">${escapeHtml(id.lead_code)}</span>` : "";
        return `<span class="crm-pill inbox-referral-pill" title="Partner / Group Referral">${escapeHtml(grp)}</span>${codePart}`;
      }
      if (id.source === "crm_lead") {
        const autoTag = id.auto_created ? ' <span class="inbox-auto-tag">Auto Lead</span>' : "";
        return `<span class="crm-pill is-success" title="Verified CRM Lead">${escapeHtml(id.badge || "CRM Lead")}</span>${autoTag}`;
      }
      if (id.source === "approved_contact") {
        return '<span class="crm-pill is-info">Approved Contact</span>';
      }
      if (id.source === "operational" || id.source === "blocked") {
        return `<span class="crm-pill is-slate">${escapeHtml(id.badge || "Muted")}</span>`;
      }
      return '<span class="crm-pill is-warning">New Sender</span>';
    }

    function draftStatsText(txt) {
      const raw = String(txt || "");
      const trimmed = raw.trim();
      const words = trimmed ? trimmed.split(/\s+/).length : 0;
      return `${raw.length} chars \u00B7 ${words} ${words === 1 ? "word" : "words"}`;
    }

    function closeInboxDrawer() {
      if (inboxStreamController) {
        try { inboxStreamController.abort(); } catch (_e) {}
        inboxStreamController = null;
      }
      inboxStreamingId = null;
      selectedId = null;
      inboxActiveContext = null;
      const panel = document.getElementById("inbox-right-panel");
      if (panel) panel.hidden = true;
      document.querySelectorAll("#inbox tr.is-selected").forEach((tr) => tr.classList.remove("is-selected"));
    }

    function renderInboxDrawer(item) {
      const panel = document.getElementById("inbox-right-panel");
      if (!panel) return;
      if (!item) {
        panel.hidden = true;
        return;
      }
      panel.hidden = false;
      const ctx = inboxActiveContext && Number(inboxActiveContext.item && inboxActiveContext.item.id) === Number(item.id)
        ? inboxActiveContext
        : null;
      const identity = (ctx && ctx.identity) || item.crm_identity || {};
      const thread = (ctx && Array.isArray(ctx.thread) && ctx.thread.length) ? ctx.thread : [item];

      const nameEl = document.getElementById("drawer-customer-name");
      if (nameEl) nameEl.textContent = identity.name || item.sender || "Customer";
      const prioEl = document.getElementById("drawer-priority-pill");
      if (prioEl) prioEl.outerHTML = priorityPillHtml(item).replace("<span ", '<span id="drawer-priority-pill" ');
      const handleEl = document.getElementById("drawer-customer-handle");
      if (handleEl) {
        const companyPart = identity.company ? `${identity.company} · ` : "";
        handleEl.textContent = `${companyPart}${item.handle || item.sender || ""} · ${channelName(item.channel)}`;
      }

      const idBox = document.getElementById("inbox-identity-box");
      if (idBox) {
        const q = identity.latest_quote || null;
        const quoteLine = q
          ? `<div style="margin-top:4px;">Linked Quote: <strong>${escapeHtml(q.quote_number || "")}</strong>${q.status ? ` (${escapeHtml(q.status)})` : ""}</div>`
          : "";
        const autoTag = identity.auto_created ? ' <span class="crm-pill is-green" style="font-size:10.5px;">Auto-Created by AI</span>' : "";
        const leadLine = identity.lead_code
          ? `<div style="margin-top:4px;">CRM Lead: <strong>${escapeHtml(identity.lead_code)}</strong> · Stage: ${escapeHtml(identity.lead_status || "New")}${identity.assigned_to ? ` · Rep: ${escapeHtml(identity.assigned_to)}` : ""}${autoTag}</div>`
          : "";
        const aiLead = item.ai_lead_analysis && typeof item.ai_lead_analysis === "object" ? item.ai_lead_analysis : null;
        const aiPct = aiLead ? Math.round(Number(aiLead.confidence || 0) * 100) : 0;
        const aiInsightLine = aiLead
          ? `<div style="margin-top:5px;font-size:12px;">
              <span class="crm-pill ${aiLead.is_genuine_lead ? "is-blue" : "is-slate"}">${aiLead.is_genuine_lead ? `AI Qualified Lead · ${aiPct}%` : `Non-Lead / General (${aiPct}%)`}</span>
              ${aiLead.reason ? `<span class="hint" style="margin-left:6px;">${escapeHtml(aiLead.reason)}</span>` : ""}
            </div>`
          : "";
        const canCreateCrmLead =
          activeAccount &&
          activeAccount.auth_mode === "crm" &&
          !item.is_referral &&
          identity.source !== "crm_lead" &&
          item.channel !== "notification" &&
          item.status !== "skipped";
        const aiExt = (aiLead && aiLead.extracted) || {};
        const createLeadBox = canCreateCrmLead
          ? `<details style="margin-top:8px;"${aiLead && aiLead.is_genuine_lead ? " open" : ""}>
              <summary style="cursor:pointer;font-size:12px;font-weight:700;color:#1d4ed8;">+ Add Sender as CRM Lead</summary>
              <form class="js-drawer-create-lead-form stack" data-lead-item-id="${item.id}" style="margin-top:8px;gap:6px;">
                <div class="crm-inline-grid is-2col">
                  <input name="name" placeholder="Contact Name *" value="${escapeHtml(aiExt.name || item.sender || "")}" required maxlength="100" style="font-size:12px;padding:6px 8px;" />
                  <input name="company" placeholder="Company Name" value="${escapeHtml(aiExt.company || "")}" maxlength="120" style="font-size:12px;padding:6px 8px;" />
                </div>
                <div class="crm-inline-grid is-2col">
                  <input name="mobile" placeholder="Mobile (10 digits)" value="${escapeHtml(aiExt.mobile || "")}" maxlength="15" style="font-size:12px;padding:6px 8px;" />
                  <input name="email" placeholder="Email Address" value="${escapeHtml(aiExt.email || item.handle || "")}" maxlength="120" style="font-size:12px;padding:6px 8px;" />
                </div>
                <button type="submit" class="primary-btn" style="padding:5px 10px;font-size:12px;">Save New CRM Lead</button>
              </form>
            </details>`
          : "";
        const refMeta = item.is_referral && item.referral_meta && typeof item.referral_meta === "object" ? item.referral_meta : null;
        const refDrawerHtml = refMeta ? (() => {
          const refObj = refMeta.referrer || {};
          const prospects = Array.isArray(refMeta.referred_prospects) ? refMeta.referred_prospects : [];
          const outreaches = Array.isArray(refMeta.outreach_drafts) ? refMeta.outreach_drafts : [];
          const tyStatus = refMeta.thank_you_auto_sent
            ? `<span class="crm-pill is-green" style="font-size:10.5px;">Thank-You Auto-Sent ${refMeta.thank_you_sent_at ? `(${escapeHtml(new Date(refMeta.thank_you_sent_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }))})` : ""}</span>`
            : `<span class="crm-pill is-warning" style="font-size:10.5px;">Thank-You Pending 1-Tap Send</span>`;
          const indBadge = refMeta.industry_match
            ? `<span class="crm-pill is-blue" style="font-size:10.5px;">Matched: ${escapeHtml(refMeta.industry_label || "Industry")}</span>`
            : `<span class="crm-pill is-slate" style="font-size:10.5px;">Outside Target Industry</span>`;
          const prospectCards = prospects.length
            ? prospects.map((pr, idx) => {
                const out = outreaches[idx] || {};
                const hasLead = Boolean(pr.lead_code || pr.lead_id);
                const leadBadge = hasLead
                  ? `<span class="crm-pill is-success" style="font-size:10.5px;">CRM ${escapeHtml(pr.lead_code || "Lead")}</span>`
                  : `<span class="crm-pill is-warning" style="font-size:10.5px;">Lead Not Saved Yet</span>`;
                const addLeadForm = !hasLead && activeAccount && activeAccount.auth_mode === "crm"
                  ? `<form class="js-ref-create-lead-form stack" data-ref-item-id="${item.id}" data-prospect-index="${idx}" style="margin-top:8px;gap:6px;">
                      <div class="crm-inline-grid is-2col">
                        <input name="name" placeholder="Client Name *" value="${escapeHtml(pr.name || "")}" required style="font-size:12px;padding:5px 8px;" />
                        <input name="company" placeholder="Company" value="${escapeHtml(pr.company || "")}" style="font-size:12px;padding:5px 8px;" />
                      </div>
                      <div class="crm-inline-grid is-2col">
                        <input name="mobile" placeholder="Mobile" value="${escapeHtml(pr.mobile || "")}" style="font-size:12px;padding:5px 8px;" />
                        <input name="email" placeholder="Email" value="${escapeHtml(pr.email || "")}" style="font-size:12px;padding:5px 8px;" />
                      </div>
                      <button type="submit" class="primary-btn" style="padding:5px 10px;font-size:11.5px;">+ Create CRM Lead for Client</button>
                    </form>`
                  : "";
                const outEmail = String(pr.email || out.email || "").trim();
                const outMobile = String(pr.mobile || out.mobile || "").trim();
                const prefCh = out.preferred_channel || (outMobile && !outEmail ? "whatsapp" : "email");
                const isWaPref = prefCh === "whatsapp";
                const refContactHint = isWaPref ? (outMobile || outEmail) : (outEmail || outMobile);
                const emailBtnCls = isWaPref ? "secondary-btn" : "primary-btn";
                const waBtnCls = isWaPref ? "primary-btn" : "secondary-btn";
                const outStatus = out.sent
                  ? `<div class="hint" style="margin-top:6px;color:#047857;font-weight:600;">Intro Sent via ${escapeHtml(out.sent_channel || "email")} at ${escapeHtml(out.sent_at ? new Date(out.sent_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "")}</div>`
                  : (out.draft && (outEmail || outMobile) && activeAccount && activeAccount.auth_mode === "crm"
                      ? `<div style="margin-top:8px;">
                          <div class="crm-draft-composer">
                            <div class="crm-draft-head">
                              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0;">
                                <span class="crm-pill ${isWaPref ? "is-success" : "is-info"}" style="font-size:10.5px;">${isWaPref ? "WhatsApp Draft" : "Email Draft"}</span>
                                <span style="font-weight:600;color:#0F172A;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">To ${escapeHtml(pr.name || "Client")}${refContactHint ? ` (${escapeHtml(refContactHint)})` : ""}</span>
                              </div>
                              <div class="crm-draft-head-actions">
                                <button type="button" class="crm-draft-tool-btn js-draft-copy" title="Copy intro message">Copy</button>
                                <button type="button" class="crm-draft-tool-btn js-draft-expand" data-expand-kind="referral" data-ref-item-id="${item.id}" data-prospect-index="${idx}" title="Open full readable message editor">&#x2922; Expand</button>
                              </div>
                            </div>
                            <textarea class="crm-draft-textarea js-ref-outreach-text" data-prospect-index="${idx}" data-subject="${escapeHtml(out.subject || "")}" rows="5" maxlength="2000">${escapeHtml(out.draft)}</textarea>
                            <div class="crm-draft-foot">
                              <span class="js-draft-count">${escapeHtml(draftStatsText(out.draft))}</span>
                              <span>Editable &middot; Sends with CRM Delivery Progress</span>
                            </div>
                          </div>
                          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:7px;">
                            ${isWaPref && outMobile ? `<button type="button" class="${waBtnCls} js-ref-send-outreach" data-ref-item-id="${item.id}" data-prospect-index="${idx}" data-channel="whatsapp" style="padding:5px 11px;font-size:11.5px;">1-Tap Send WhatsApp to ${escapeHtml(pr.name || "Client")}</button>` : ""}
                            ${outEmail ? `<button type="button" class="${emailBtnCls} js-ref-send-outreach" data-ref-item-id="${item.id}" data-prospect-index="${idx}" data-channel="email" style="padding:5px 11px;font-size:11.5px;">1-Tap Send Email to ${escapeHtml(pr.name || "Client")}</button>` : ""}
                            ${!isWaPref && outMobile ? `<button type="button" class="${waBtnCls} js-ref-send-outreach" data-ref-item-id="${item.id}" data-prospect-index="${idx}" data-channel="whatsapp" style="padding:5px 11px;font-size:11.5px;">1-Tap Send WhatsApp</button>` : ""}
                          </div>
                        </div>`
                      : "");
                return `<div class="ref-prospect-card">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
                    <strong>${escapeHtml(pr.name || "Referred Client")}${pr.company ? ` · ${escapeHtml(pr.company)}` : ""}</strong>
                    ${leadBadge}
                  </div>
                  <div class="hint" style="margin:3px 0 0 0;font-size:11.5px;">
                    ${pr.email ? `Email: ${escapeHtml(pr.email)}` : ""}${pr.email && pr.mobile ? " · " : ""}${pr.mobile ? `Mobile: ${escapeHtml(pr.mobile)}` : ""}
                    ${!pr.email && !pr.mobile ? "No direct email/phone found in referral text — enter below to save CRM Lead." : ""}
                  </div>
                  ${pr.requirement ? `<div style="font-size:11.5px;color:#334155;margin-top:4px;">Need: ${escapeHtml(pr.requirement)}</div>` : ""}
                  ${addLeadForm}
                  ${outStatus}
                </div>`;
              }).join("")
            : '<div class="hint" style="margin-top:6px;">No structured client contact details extracted yet.</div>';
          return `<div class="ref-drawer-box">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
              <strong>Partner / Group Referral Summary</strong>
              <div style="display:flex;gap:5px;flex-wrap:wrap;">${indBadge}${tyStatus}</div>
            </div>
            <div class="hint" style="margin:4px 0 0 0;font-size:11.5px;">
              Referred By: <strong>${escapeHtml(refObj.name || item.sender || "Partner")}</strong> (${escapeHtml(refObj.group_tag || "Partner")})
              ${refMeta.reason ? ` · ${escapeHtml(refMeta.reason)}` : ""}
            </div>
            ${prospectCards}
          </div>`;
        })() : "";
        const ms = item.meeting_suggestion && typeof item.meeting_suggestion === "object" ? item.meeting_suggestion : null;
        let bkSugDrawerHtml = "";
        if (ms && ms.booked) {
          const safeMeetUrl = ms.booked_meeting_url ? safeUrl(ms.booked_meeting_url) : "";
          bkSugDrawerHtml = `<div class="inbox-ready-preview" style="margin-top:6px;background:#ECFDF5;border-color:#A7F3D0;color:#065F46;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
              <strong>1-2-1 Booked (${escapeHtml(ms.booked_ref || "")})</strong>
              <a href="/admin/appointments" style="font-size:11px;font-weight:700;color:#047857;">Open Tracker &rarr;</a>
            </div>
            <div style="font-size:12px;margin-top:2px;">${escapeHtml(ms.booked_display_time || "")}${safeMeetUrl ? ` · <a href="${escapeHtml(safeMeetUrl)}" target="_blank" rel="noopener" style="color:#047857;font-weight:700;">Join Google Meet</a>` : ""}</div>
          </div>`;
        } else if (ms && ms.wants_meeting && activeAccount && activeAccount.auth_mode === "crm") {
          const rec = ms.recommended_slot || null;
          const slotLine = rec && rec.date_label && rec.label
            ? `<div style="font-size:11.5px;margin-top:2px;">AI Best Slot: <strong>${escapeHtml(rec.date_label)} at ${escapeHtml(rec.label)}</strong> · ${escapeHtml(rec.ai_reason || "")}</div>`
            : "";
          bkSugDrawerHtml = `<div class="inbox-ready-preview" style="margin-top:6px;background:#EEF2FF;border-color:#C7D2FE;color:#312E81;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
              <strong>AI Recommends Booking a ${escapeHtml(String(ms.meeting_type || "1-2-1").toUpperCase())}</strong>
              <span class="crm-pill is-info" style="font-size:10.5px;">Meeting Intent</span>
            </div>
            <div style="font-size:11.5px;margin-top:2px;">${escapeHtml(ms.reason || "Customer wants to schedule a call or demo.")}</div>
            ${slotLine}
            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:7px;">
              <button type="button" class="primary-btn js-inbox-book-btn" data-book-item="${item.id}" style="padding:5px 11px;font-size:11.5px;">Book 1-2-1 Now</button>
              ${ms.booking_url ? `<button type="button" class="secondary-btn js-inbox-copy-book" data-copy-book-url="${escapeHtml(ms.booking_url)}" style="padding:5px 10px;font-size:11.5px;">Copy Booking Link</button>` : ""}
            </div>
          </div>`;
        } else if (activeAccount && activeAccount.auth_mode === "crm" && !item.is_referral && item.channel !== "notification" && item.status !== "skipped") {
          bkSugDrawerHtml = `<div style="margin-top:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <button type="button" class="secondary-btn js-inbox-book-btn" data-book-item="${item.id}" style="padding:4px 10px;font-size:11.5px;">+ Book 1-2-1 Appointment</button>
          </div>`;
        }
        idBox.innerHTML = `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
            <strong>Customer Identity</strong>
            ${crmIdentityBadgeHtml({ is_referral: item.is_referral, crm_identity: identity })}
          </div>
          ${leadLine}
          ${quoteLine}
          ${aiInsightLine}
          ${item.booking_sync && item.booking_sync.detected ? `<div class="inbox-ready-preview" style="margin-top:6px;background:#ECFDF5;border-color:#A7F3D0;color:#065F46;"><strong>Calendar Slot Synced:</strong> ${escapeHtml(item.booking_sync.booking_ref || "")} · ${escapeHtml(item.booking_sync.host_display_time || "")} (${escapeHtml(item.booking_sync.status || "confirmed")})${item.booking_sync.meeting_url ? ` · <a href="${escapeHtml(safeUrl(item.booking_sync.meeting_url) || "#")}" target="_blank" rel="noopener" style="color:#047857;font-weight:700;">Join Meet</a>` : ""}</div>` : ""}
          ${bkSugDrawerHtml}
          ${refDrawerHtml}
          ${createLeadBox}
          ${identity.source === "unknown" && !canCreateCrmLead && !item.is_referral ? '<div class="hint" style="margin-top:4px;">Sender is not yet on your Approved Business Contacts list. Approve or click below to draft with AI.</div>' : ""}
        `;
      }

      const chat = el("chat-pane");
      const leadNames = { new: "New Lead", interested: "Interested", followup: "Follow-up", negotiation: "Negotiation", converted: "Converted", lost: "Lost" };
      const fallbackTimeline = [
        ...thread.map((msg) => ({
          direction: "inbound",
          sender: msg.sender || item.sender || "Customer",
          body: msg.body || "",
          time: msg.time || "",
          status: msg.status || "",
          channel: msg.channel || item.channel || "",
        })),
        ...((Array.isArray(item.sent_history) ? item.sent_history : []).map((sent) => ({
          direction: "outbound",
          sender: sent.sent_by || "You",
          organization: sent.organization || "",
          body: sent.body || "",
          time: sent.time || sent.sent_at || "",
          crm_channel: sent.crm_channel || sent.channel || "",
          from_account: sent.from_account || "",
          provider_message_id: sent.provider_message_id || "",
          status: "replied",
        }))),
      ];
      if (!fallbackTimeline.some((r) => r.direction === "outbound") && item.status === "replied" && item.draft) {
        fallbackTimeline.push({
          direction: "outbound",
          sender: "Team",
          body: item.draft,
          time: item.delivered_at || item.time || "",
          crm_channel: item.delivery_channel || item.channel || "",
          provider_message_id: item.provider_message_id || "",
          status: "replied",
        });
      }
      const timelineRows = (ctx && Array.isArray(ctx.timeline) && ctx.timeline.length)
        ? ctx.timeline
        : fallbackTimeline;
      const sentCount = timelineRows.filter((r) => r.direction === "outbound").length;
      chat.innerHTML = `
        <div class="label" style="margin-bottom:6px;display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <span>Conversation History (${timelineRows.length})</span>
          ${sentCount ? `<span class="hint" style="margin:0;font-weight:600;color:#1D4ED8;">${sentCount} sent repl${sentCount === 1 ? "y" : "ies"} preserved</span>` : ""}
        </div>
        <div class="crm-thread-list">
          ${timelineRows.map((msg) => {
            const isOut = String(msg.direction || "inbound") === "outbound";
            const when = msg.time ? new Date(msg.time).toLocaleString() : "";
            const whoLabel = isOut
              ? `Sent by ${msg.sender || "You"}${msg.organization ? ` (${msg.organization})` : ""}`
              : (msg.sender || item.sender || "Customer");
            const viaLabel = msg.crm_channel ? channelName(msg.crm_channel) : (msg.channel ? channelName(msg.channel) : "");
            return `
              <div class="crm-thread-msg ${isOut ? "is-outbound" : "is-inbound"}">
                <div class="meta">
                  <span><span class="crm-thread-dir-badge">${isOut ? "Sent" : "Customer"}</span><strong>${escapeHtml(whoLabel)}</strong></span>
                  <span>${escapeHtml(when)}</span>
                </div>
                <p class="text" style="margin:6px 0;white-space:pre-line;">${escapeHtml(msg.body || "")}</p>
                <div class="crm-thread-submeta">
                  ${viaLabel ? `<span>Via ${escapeHtml(viaLabel)}${msg.from_account ? ` (${escapeHtml(msg.from_account)})` : ""}</span>` : ""}
                  ${msg.provider_message_id ? `<span>Ref: <code>${escapeHtml(String(msg.provider_message_id).slice(0, 28))}</code></span>` : ""}
                  ${!isOut && msg.status ? `<span>${inboxStatusPillHtml(msg)}</span>` : ""}
                </div>
              </div>
            `;
          }).join("")}
        </div>
        ${item.lead_status ? `<p class="hint" style="margin-top:6px;">Lead Stage: <strong>${escapeHtml(leadNames[item.lead_status] || item.lead_status)}</strong></p>` : ""}
        ${item.reason ? `<p class="hint" style="margin-top:4px;">Status Note: ${escapeHtml(item.reason)}</p>` : ""}
      `;

      const reply = el("reply-pane");
      const draftBox = el("draft-edit");
      const isStreaming = Number(inboxStreamingId) === Number(item.id);
      const keepDraft = draftBox && (document.activeElement === draftBox || isStreaming) ? draftBox.value : null;
      let autoSavedDraft = "";
      if (keepDraft == null && !item.draft && item.status !== "replied" && !isStreaming && item.id) {
        try { autoSavedDraft = localStorage.getItem(draftStorageKey("inbox", item.id)) || ""; } catch (_e) {}
      }
      const draftText = keepDraft != null ? keepDraft : (item.status === "replied" ? "" : (item.draft || autoSavedDraft || ""));
      const canSend = item.decision === "reply" && item.status !== "skipped";
      const tones = [
        ["formal_english", "Formal English"],
        ["friendly_hinglish", "Friendly Hinglish"],
        ["short_whatsapp", "Short WhatsApp"],
        ["payment_po_followup", "Payment / PO Follow-up"]
      ];
      const tplOpts = companyTemplatesCache
        .map((t) => `<option value="${escapeHtml(t.template_key || "")}">${escapeHtml(t.title || t.template_key || "")} (${escapeHtml(t.category || "General")})</option>`)
        .join("");
      reply.innerHTML = `
        <div class="crm-ai-box">
          <div class="crm-ai-status-line">
            <span><i class="crm-ai-dot${isStreaming ? " is-live" : ""}"></i><span id="ai-stream-status-text">${isStreaming ? "AI is reading CRM context & writing reply in real time..." : (item.status === "replied" ? "Follow-up AI Reply Studio" : "Real-Time AI Reply Studio")}</span></span>
            ${item.status !== "skipped" ? `<button type="button" class="crm-tone-btn js-ai-regenerate" data-id="${item.id}" ${isStreaming ? "disabled" : ""}><i class="fas fa-magic"></i> ${isStreaming ? "Writing..." : (item.status === "replied" ? "Draft Follow-Up" : "Regenerate")}</button>` : ""}
          </div>
          ${item.status !== "skipped" ? `
            <div class="crm-tone-bar">
              ${tones.map(([tKey, tLbl]) => `<button type="button" class="crm-tone-btn js-ai-tone${inboxActiveTone === tKey ? " is-active" : ""}" data-tone="${tKey}" data-id="${item.id}">${tLbl}</button>`).join("")}
            </div>
            <div class="tpl-bar">
              <select id="inbox-template-select" class="tpl-select" aria-label="Choose company message template">
                <option value="">Insert saved company template...</option>
                ${tplOpts}
              </select>
              <button type="button" id="inbox-apply-template-btn" class="secondary-btn myday-btn-sm" data-id="${item.id}">Insert Template</button>
            </div>
          ` : ""}
          <div class="crm-draft-composer">
            <div class="crm-draft-head">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0;">
                <span class="crm-pill ${String(item.channel || "").toLowerCase() === "whatsapp" ? "is-success" : "is-info"}" style="font-size:10.5px;">${escapeHtml(channelName(item.channel || "gmail"))} Draft</span>
                <span style="font-weight:600;color:#0F172A;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">To ${escapeHtml(item.sender || "Customer")}${item.handle ? ` (${escapeHtml(item.handle)})` : ""}</span>
              </div>
              <div class="crm-draft-head-actions">
                <button type="button" class="crm-draft-tool-btn js-draft-copy" title="Copy reply text">Copy</button>
                <button type="button" class="crm-draft-tool-btn js-draft-expand" data-expand-kind="inbox" data-id="${item.id}" title="Open full readable message editor">&#x2922; Expand</button>
              </div>
            </div>
            <textarea id="draft-edit" class="crm-draft-textarea" rows="5" maxlength="2000" placeholder="${item.status === "replied" ? "Write a follow-up or click Draft Follow-Up to generate one with AI..." : "Click Regenerate to draft a live AI reply..."}">${escapeHtml(draftText)}</textarea>
            <div class="crm-draft-foot">
              <span id="draft-edit-count" class="js-draft-count">${escapeHtml(draftStatsText(draftText))}</span>
              <span>Editable &middot; Sent via CRM Progress Modal</span>
            </div>
          </div>
          ${item.status !== "skipped" && companyTemplatesCanEdit ? `
            <details style="margin-top:6px;">
              <summary style="cursor:pointer;font-size:12px;color:#1d4ed8;font-weight:600;">Edit Shared Company Templates (Admin / Manager)</summary>
              <div class="tpl-editor-box">
                <div class="tpl-bar" style="margin-top:0;">
                  <select id="inbox-edit-tpl-key" class="tpl-select">${tplOpts}</select>
                  <button type="button" id="inbox-save-tpl-btn" class="secondary-btn myday-btn-sm">Save Current Draft as Template</button>
                </div>
                <p class="hint" style="margin:4px 0 0;">Tip: Use <code>{{customer_name}}</code>, <code>{{quote_number}}</code>, <code>{{amount}}</code>, <code>{{differences}}</code>.</p>
              </div>
            </details>
          ` : ""}
          <div class="actions" style="margin-top:10px;display:flex;flex-wrap:wrap;gap:8px;">
            ${canSend ? `<button class="save" type="button" data-send="${item.id}">${item.status === "replied" ? "Send Follow-Up Reply" : "Approve &amp; Queue"}</button>` : ""}
            ${item.status === "held" ? `<button class="save" type="button" data-allow="${item.id}">Add to Reply List &amp; Draft</button>` : ""}
            ${item.status !== "replied" && item.status !== "skipped" ? `<button class="secondary-btn js-inbox-open-case" type="button" data-id="${item.id}" style="padding:7px 11px;font-size:12px;">Open Case / Check PO</button>` : ""}
            ${item.status !== "replied" && item.status !== "skipped" ? `<button class="clear" type="button" data-skip="${item.id}">Reject</button>` : ""}
          </div>
          ${item.status === "replied" ? '<p class="hint" style="margin-top:6px;">Previous reply is saved in Conversation History above. You can still send a follow-up anytime.</p>' : ""}
          ${item.status === "skipped" ? '<p class="hint" style="margin-top:6px;">Rejected. No reply will be sent.</p>' : ""}
        </div>
      `;
    }

    async function streamInboxDraft(itemId, opts = {}) {
      if (inboxStreamController) {
        try { inboxStreamController.abort(); } catch (_e) {}
      }
      const myController = new AbortController();
      inboxStreamController = myController;
      inboxStreamingId = Number(itemId);
      const item = inbox.find((r) => Number(r.id) === Number(itemId));
      if (item) renderInboxDrawer(item);
      const draftArea = document.getElementById("draft-edit");
      if (draftArea) draftArea.value = "";
      let wasAborted = false;
      try {
        const headers = { "Content-Type": "application/json" };
        const token = readSavedToken();
        if (token) headers.Authorization = "Bearer " + token;
        const res = await fetch(`/api/inbox/${encodeURIComponent(itemId)}/generate-draft`, {
          method: "POST",
          headers,
          signal: myController.signal,
          body: JSON.stringify({
            tone: opts.tone || inboxActiveTone || "professional",
            instruction: opts.instruction || "",
            allow_sender: Boolean(opts.allow_sender)
          })
        });
        if (!res.ok || !res.body) {
          throw new Error("Could not generate AI reply right now.");
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buf = "";
        let assembled = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const lines = buf.split("\n");
          buf = lines.pop() || "";
          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            let ev = null;
            try { ev = JSON.parse(line.slice(6)); } catch (_e) { continue; }
            if (ev.type === "identity" && ev.identity) {
              if (!inboxActiveContext) inboxActiveContext = { item: item || { id: itemId }, identity: ev.identity, thread: item ? [item] : [] };
              else inboxActiveContext.identity = ev.identity;
            } else if (ev.type === "delta" && ev.chunk) {
              assembled += ev.chunk;
              const liveTextarea = document.getElementById("draft-edit");
              if (liveTextarea) liveTextarea.value = assembled;
              const liveCount = document.getElementById("draft-edit-count");
              if (liveCount) liveCount.textContent = draftStatsText(assembled);
            } else if (ev.type === "done") {
              inboxStreamingId = null;
              if (ev.item) {
                if (ev.draft && !ev.item.draft) ev.item.draft = ev.draft;
                const idx = inbox.findIndex((r) => Number(r.id) === Number(itemId));
                if (idx >= 0) inbox[idx] = ev.item;
                renderInbox();
                renderInboxDrawer(ev.item);
              }
              if (opts.allow_sender) {
                await refresh();
              }
            }
          }
        }
      } catch (err) {
        if (err && err.name === "AbortError") {
          wasAborted = true;
          return;
        }
        showError((err && err.message) || "AI draft streaming failed.");
      } finally {
        if (!wasAborted && inboxStreamController === myController) {
          inboxStreamingId = null;
          inboxStreamController = null;
          const statusEl = document.getElementById("ai-stream-status-text");
          if (statusEl) statusEl.textContent = "Real-Time AI Reply Ready";
          document.querySelectorAll(".crm-ai-dot.is-live").forEach((d) => d.classList.remove("is-live"));
        }
      }
    }

    async function openInboxDrawer(itemId) {
      selectedId = Number(itemId);
      const item = inbox.find((row) => Number(row.id) === Number(itemId));
      renderInbox();
      if (!item) return;
      if (!companyTemplatesCache.length && activeAccount && activeAccount.auth_mode === "crm") {
        await loadCompanyTemplates().catch(() => {});
      }
      renderInboxDrawer(item);

      const headers = {};
      const token = readSavedToken();
      if (token) headers.Authorization = "Bearer " + token;
      try {
        const res = await fetch(`/api/inbox/${encodeURIComponent(itemId)}/context`, { headers });
        if (res.ok) {
          const ctx = await res.json();
          if (Number(selectedId) === Number(itemId)) {
            inboxActiveContext = ctx;
            const idx = inbox.findIndex((r) => Number(r.id) === Number(itemId));
            if (idx >= 0 && ctx.item) inbox[idx] = ctx.item;
            const currentlyStreaming = Number(inboxStreamingId) === Number(itemId);
            if (!currentlyStreaming) {
              renderInbox();
              renderInboxDrawer(ctx.item || item);
              const st = String((ctx.item || item).status || "");
              const hasDraft = Boolean((ctx.item || item).draft);
              if ((st === "pending" || st === "held") && !hasDraft) {
                streamInboxDraft(itemId, { tone: inboxActiveTone });
              }
            }
          }
        }
      } catch (_e) {
        // Fallback smoothly to already-loaded inbox row
      }
    }

    function renderInbox() {
      const box = el("inbox");
      if (!box) return;
      updateInboxCategoryBadges();
      const rows = filteredInbox();
      const titles = { gmail: "Gmail Messages", whatsapp: "WhatsApp Messages", alerts: "Workspace Alerts" };
      el("live-title").textContent = titles[moduleName] || "AI Inbox";
      const notes = {
        gmail: "Newest customer emails with ready AI replies appear first. Click 1-Tap Send or View & Edit.",
        whatsapp: "Customer WhatsApp chats sorted with ready AI replies first.",
        alerts: "Workspace notifications and system reminders.",
        inbox: "Newest emails & chats with ready AI replies appear first and stay highlighted until you send or edit."
      };
      el("module-note").textContent = notes[moduleName] || notes.inbox;
      const paged = slicePage(rows, inboxPage, inboxPageSize);
      inboxPage = paged.page;

      box.innerHTML = paged.items.length
        ? paged.items.map((item) => {
            const isSel = Number(item.id) === Number(selectedId) ? "is-selected" : "";
            const hasReadyDraft = item.status === "pending" && Boolean(String(item.draft || "").trim());
            const isFreshSync =
              recentlySyncedInboxIds.has(Number(item.id)) ||
              (item.synced_from_email &&
                item.time &&
                Date.now() - Date.parse(item.time) < 10 * 60 * 1000 &&
                hasReadyDraft);
            const rowClasses = [
              isSel,
              hasReadyDraft ? "is-draft-ready" : "",
              isFreshSync ? "is-just-arrived" : ""
            ]
              .filter(Boolean)
              .join(" ");
            const name = item.sender || "Customer";
            const initial = escapeHtml((name.trim()[0] || "C").toUpperCase());
            const when = item.time ? new Date(item.time).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "";
            const threadCnt = Number(item.thread_count || 1);
            const subjectLine = item.subject ? `<div style="font-size:12.5px;font-weight:600;color:#0f172a;margin-bottom:2px;">${escapeHtml(item.subject)}</div>` : "";
            const newTag = isFreshSync ? '<span class="inbox-new-pill">New</span> ' : "";
            const spamTag = item.from_spam_folder || item.folder === "spam" ? '<span class="inbox-spam-tag" title="Rescued by AI from Gmail Spam folder">From Spam</span> ' : "";
            const refMeta = item.is_referral && item.referral_meta ? item.referral_meta : null;
            const refSummaryBox = refMeta && Array.isArray(refMeta.referred_prospects) && refMeta.referred_prospects.length
              ? `<div class="inbox-ready-preview" style="background:#F5F3FF;border-color:#DDD6FE;color:#4C1D95;"><strong>Referred Client(s):</strong> ${escapeHtml(refMeta.referred_prospects.map((p) => `${p.name || "Client"}${p.lead_code ? ` (${p.lead_code})` : ""}`).join(" · "))}</div>`
              : "";
            const bkSync = item.booking_sync && item.booking_sync.detected ? item.booking_sync : null;
            const bkSummaryBox = bkSync
              ? `<div class="inbox-ready-preview" style="background:#ECFDF5;border-color:#A7F3D0;color:#065F46;"><strong>1-2-1 Slot Auto-Synced:</strong> ${escapeHtml(bkSync.booking_ref || "")} · ${escapeHtml(bkSync.host_display_time || "")} (${escapeHtml(bkSync.status || "confirmed")})</div>`
              : "";
            const ms = item.meeting_suggestion && typeof item.meeting_suggestion === "object" ? item.meeting_suggestion : null;
            const bkSugBox = ms && ms.wants_meeting
              ? (ms.booked
                  ? `<div class="inbox-ready-preview" style="background:#ECFDF5;border-color:#A7F3D0;color:#065F46;"><strong>1-2-1 Booked:</strong> ${escapeHtml(ms.booked_ref || "")} · ${escapeHtml(ms.booked_display_time || "")}</div>`
                  : `<div class="inbox-ready-preview" style="background:#EEF2FF;border-color:#C7D2FE;color:#312E81;"><strong>AI Suggests 1-2-1:</strong> ${escapeHtml(ms.reason || "Customer requested a call")}${ms.recommended_slot && ms.recommended_slot.label ? ` · Top slot: ${escapeHtml(ms.recommended_slot.date_label || "")} ${escapeHtml(ms.recommended_slot.label)}` : ""}</div>`)
              : "";
            const draftBox = hasReadyDraft
              ? `<div class="inbox-ready-preview"><strong>${item.is_referral ? "Thank-You Draft Ready:" : "AI Reply Ready:"}</strong> ${escapeHtml(String(item.draft).replace(/\s+/g, " ").slice(0, 96))}${String(item.draft).length > 96 ? "..." : ""}</div>`
              : item.draft
                ? `<div class="hint" style="margin-top:4px;font-size:11px;color:#0369a1;">${item.is_referral && refMeta && refMeta.thank_you_auto_sent ? "Thank-You Auto-Sent:" : "Reply:"} ${escapeHtml(String(item.draft).slice(0, 68))}...</div>`
                : "";
            return `<tr data-pick="${item.id}" class="${rowClasses}">
              <td>
                <div style="display:flex;align-items:center;gap:4px;flex-wrap:wrap;">
                  ${newTag}${spamTag}${priorityPillHtml(item)}
                </div>
                <div class="hint" style="margin-top:4px;font-size:11px;">${escapeHtml(channelName(item.channel))}${when ? ` · ${escapeHtml(when)}` : ""}</div>
              </td>
              <td>
                <div class="crm-identity-cell">
                  <span class="crm-lead-avatar">${initial}</span>
                  <div style="min-width:0;">
                    <strong style="display:block;font-size:13px;color:#0f172a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(name)}</strong>
                    <div class="hint" style="margin:0;font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(item.handle || "")}</div>
                    <div style="margin-top:3px;">${crmIdentityBadgeHtml(item)}</div>
                  </div>
                </div>
              </td>
              <td>
                <span class="crm-pill is-slate">${escapeHtml(item.topic_label || "General")}</span>
                ${threadCnt > 1 ? `<div class="hint" style="margin-top:4px;font-size:11px;">${threadCnt} msgs in thread</div>` : ""}
              </td>
              <td>
                ${subjectLine}
                <div style="font-size:12.5px;color:#334155;line-height:1.35;max-width:360px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;">${escapeHtml(item.body || "")}</div>
                ${bkSummaryBox}
                ${bkSugBox}
                ${refSummaryBox}
                ${draftBox}
              </td>
              <td>${inboxStatusPillHtml(item)}</td>
              <td style="text-align:right;white-space:nowrap;">
                ${activeAccount && activeAccount.auth_mode === "crm" && !item.is_referral && ms && ms.wants_meeting && !ms.booked && item.status !== "skipped"
                  ? `<button type="button" class="secondary-btn js-inbox-book-btn" data-book-item="${item.id}" style="padding:5px 10px;font-size:11.5px;margin-right:4px;border-color:#6366F1;color:#3730A3;background:#EEF2FF;" title="Book 1-2-1 appointment &amp; send Google Meet invite">Book 1-2-1</button>`
                  : ""}
                ${activeAccount && activeAccount.auth_mode === "crm" && !item.is_referral && (!item.crm_identity || item.crm_identity.source !== "crm_lead") && item.channel !== "notification" && item.status !== "skipped"
                  ? `<button type="button" class="secondary-btn js-inbox-create-lead" data-create-lead="${item.id}" style="padding:5px 9px;font-size:11.5px;margin-right:4px;" title="Save sender as a CRM Lead">+ Add Lead</button>`
                  : ""}
                ${hasReadyDraft
                  ? `<button type="button" class="primary-btn js-inbox-one-tap" data-one-tap-send="${item.id}" style="padding:5px 11px;font-size:11.5px;margin-right:4px;" title="Approve AI draft and send immediately">1-Tap Send</button>`
                  : ""}
                <button type="button" class="secondary-btn js-inbox-open" data-pick="${item.id}" style="padding:5px 10px;font-size:11.5px;">View &amp; Edit</button>
              </td>
            </tr>`;
          }).join("")
        : '<tr><td colspan="6" class="empty" style="text-align:center;padding:24px;">No emails or chats match this filter yet. Click Check Gmail Now to sync incoming customer emails.</td></tr>';

      renderPagerInto(document.getElementById("inbox-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "messages",
        sizeOptions: [10, 20, 50],
        onPage: (next) => { inboxPage = next; renderInbox(); },
        onSize: (sz) => { inboxPageSize = sz; inboxPage = 1; renderInbox(); }
      });

      const selectedItem = selectedId != null ? inbox.find((row) => Number(row.id) === Number(selectedId)) : null;
      const panel = document.getElementById("inbox-right-panel");
      if (panel) {
        if (selectedItem) renderInboxDrawer(selectedItem);
        else panel.hidden = true;
      }
      const history = el("history-list");
      if (history) history.innerHTML = "";
    }

    async function postJson(url, payload) {
      const headers = { "Content-Type": "application/json" };
      const token = readSavedToken();
      if (token) headers.Authorization = "Bearer " + token;
      const response = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify(payload)
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || "Request failed.");
      }
    }

    let refreshInFlight = false;
    async function refresh() {
      if (refreshInFlight || isPageUnloading) return;
      if (document.hidden && poll) return;
      refreshInFlight = true;
      try {
        const started = performance.now();
        const headers = {};
        const token = readSavedToken();
        if (token) headers.Authorization = "Bearer " + token;
        const response = await fetch("/api/admin/overview", { headers });
        lastMs = Math.round(performance.now() - started);
        if (!response.ok) throw new Error("Could not load the admin overview.");
        render(await response.json());
      } catch (error) {
        if (isPageUnloading) return;
        el("status-pill").classList.add("is-offline");
        statusLabel.textContent = "OFFLINE";
        dot.classList.add("off");
        if (el("voice-state")) el("voice-state").textContent = "Standby";
        if (activeAccount) showError(error.message);
      } finally {
        refreshInFlight = false;
      }
    }

    let activeAccount = null;
    let copilotToolsCache = [];
    let copilotCategoryFilter = "all";
    let copilotRenderSeq = 0;
    let activeDeskTab = "chat";

    function crmLaunchUrl() {
      const base = (window.WESAL_ENV && window.WESAL_ENV.crmBaseUrl)
        || (window.WESAL_COPILOT_BRIDGE && window.WESAL_COPILOT_BRIDGE.crmBaseUrl)
        || "/";
      return String(base).replace(/\/+$/, "") + "/wesal-ai/launch?sso=1";
    }

    function setActiveDeskTab(tabName) {
      activeDeskTab = tabName || "chat";
      const tabButtons = document.querySelectorAll("[data-desk-tab]");
      tabButtons.forEach((btn) => {
        btn.classList.toggle("is-active", btn.getAttribute("data-desk-tab") === activeDeskTab);
      });
      const panes = {
        chat: document.getElementById("desk-pane-chat"),
        tools: document.getElementById("desk-pane-tools"),
        drafts: document.getElementById("desk-pane-drafts"),
        log: document.getElementById("desk-pane-log")
      };
      Object.entries(panes).forEach(([key, pane]) => {
        if (!pane) return;
        const active = key === activeDeskTab;
        pane.hidden = !active;
        pane.classList.toggle("is-active", active);
      });

      const clearCopilot = document.getElementById("desk-clear-copilot");
      const clearMem = document.getElementById("clear-memory");
      const clearLog = document.getElementById("clear");
      const chatToolbar = document.getElementById("desk-chat-toolbar");
      const isCrm = Boolean(activeAccount && activeAccount.auth_mode === "crm");
      if (clearCopilot) clearCopilot.style.display = activeDeskTab === "chat" && isCrm ? "" : "none";
      if (clearMem) clearMem.style.display = activeDeskTab === "drafts" ? "" : "none";
      if (clearLog) clearLog.style.display = activeDeskTab === "log" ? "" : "none";
      if (chatToolbar) chatToolbar.hidden = activeDeskTab !== "chat";

      if (activeDeskTab === "tools" && isCrm && !copilotToolsCache.length) {
        loadCopilotTools();
      }
      if (activeDeskTab === "log") {
        loadActivityLog();
      }
    }

    const deskActionsToggle = document.getElementById("desk-toggle-actions");
    function setDeskActionsHidden(hidden, persist = false) {
      const board = document.querySelector(".board");
      if (board) board.classList.toggle("is-desk-actions-hidden", Boolean(hidden));
      if (deskActionsToggle) {
        deskActionsToggle.setAttribute("aria-expanded", hidden ? "false" : "true");
        deskActionsToggle.textContent = hidden ? "Show Actions" : "Hide Actions";
      }
      if (persist) {
        try { localStorage.setItem("wesal_desk_actions_hidden", hidden ? "1" : "0"); } catch {}
      }
    }
    if (deskActionsToggle) {
      try {
        if (localStorage.getItem("wesal_desk_actions_hidden") === "1") setDeskActionsHidden(true, false);
      } catch {}
      deskActionsToggle.addEventListener("click", () => {
        const board = document.querySelector(".board");
        setDeskActionsHidden(!Boolean(board && board.classList.contains("is-desk-actions-hidden")), true);
      });
    }

    const deskGuideBoxEl = document.getElementById("desk-guide-box");
    const deskGuideCloseBtn = document.getElementById("desk-guide-close");
    const deskGuideOpenBtn = document.getElementById("desk-guide-open-btn");
    function setDeskGuideClosed(closed, persist = false) {
      if (deskGuideBoxEl) {
        deskGuideBoxEl.hidden = Boolean(closed);
        if (!closed) deskGuideBoxEl.open = true;
      }
      if (deskGuideOpenBtn) deskGuideOpenBtn.hidden = !Boolean(closed);
      if (persist) {
        try { localStorage.setItem("wesal_desk_guide_closed", closed ? "1" : "0"); } catch {}
      }
    }
    if (deskGuideBoxEl) {
      try {
        if (localStorage.getItem("wesal_desk_guide_closed") === "1") setDeskGuideClosed(true, false);
      } catch {}
    }
    if (deskGuideCloseBtn) {
      deskGuideCloseBtn.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        setDeskGuideClosed(true, true);
      });
    }
    if (deskGuideOpenBtn) {
      deskGuideOpenBtn.addEventListener("click", () => {
        setDeskGuideClosed(false, true);
      });
    }

    document.querySelectorAll("[data-desk-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setActiveDeskTab(btn.getAttribute("data-desk-tab") || "chat");
      });
    });

    function renderCopilotEmptyWelcome(threadEl) {
      const starters = [
        { title: "Leads & Follow-Ups", desc: "Inspect hot opportunities or rescue overdue leads", prompt: "Show me our hot leads" },
        { title: "Quotations & Pricing", desc: "Review pending quotes, revisions, and approval drafts", prompt: "Show all pending quotations" },
        { title: "Orders & Collections", desc: "Track dispatch status, receivables, and aging balance", prompt: "Show overdue receivables and aging summary" },
        { title: "Deals & Forecast", desc: "Analyze monthly revenue projections and team performance", prompt: "Forecast monthly revenue" }
      ];
      threadEl.innerHTML = `
        <div class="desk-welcome-wrap">
          <div class="desk-welcome-head">
            <h3>How can I help your CRM workspace today?</h3>
            <p>Choose a starting workflow below or ask any question in English or Hinglish.</p>
          </div>
          <div class="desk-welcome-grid">
            ${starters.map((s) => `
              <button type="button" class="desk-starter-card" data-starter-prompt="${escapeHtml(s.prompt)}">
                <strong>${escapeHtml(s.title)}</strong>
                <span>${escapeHtml(s.desc)}</span>
              </button>
            `).join("")}
          </div>
        </div>
      `;
      threadEl.querySelectorAll("[data-starter-prompt]").forEach((card) => {
        card.addEventListener("click", () => {
          const p = card.getAttribute("data-starter-prompt");
          if (p) sendText(p).catch((err) => showError(err.message));
        });
      });
    }

    function renderCrmReconnectCard(containerId, message) {
      const container = document.getElementById(containerId);
      const sideReconnect = document.getElementById("desk-reconnect-crm");
      if (sideReconnect) sideReconnect.style.display = "flex";
      if (!container) return;
      container.innerHTML = `
        <div class="desk-reconnect-card">
          <strong>CRM Session Reconnection Required</strong>
          <p>${escapeHtml(message || "Your CRM connection timed out for security. Reconnect cleanly in one click without losing your workspace settings.")}</p>
          <a href="${escapeHtml(crmLaunchUrl())}" class="btn btn-primary btn-sm">Reconnect CRM Workspace &rarr;</a>
        </div>
      `;
    }

    function resolveCopilotConfirmBanner(payload, turn) {
      if (!turn || !turn.confirm_status || turn.confirm_status === "pending") return payload;
      const cloned = Object.assign({}, payload);
      const statusText = turn.confirm_status === "dismissed"
        ? "Dismissed — no CRM changes were saved."
        : (turn.confirm_message || "Action executed and saved to CRM.");
      if (Array.isArray(cloned.response_blocks)) {
        cloned.response_blocks = cloned.response_blocks.map((blk) => {
          if (blk && blk.type === "widget" && blk.renderer_type === "action_confirmation_card") {
            return {
              type: "callout",
              tone: turn.confirm_status === "dismissed" ? "cautionary" : "celebratory",
              title: turn.confirm_status === "dismissed" ? "Action Cancelled" : "CRM Action Confirmed",
              summary: statusText,
              bullets: []
            };
          }
          return blk;
        });
      }
      if (cloned.renderer_type === "action_confirmation_card") {
        cloned.renderer_type = null;
        cloned.answer = (cloned.answer ? cloned.answer + "\n\n" : "") + "**Status:** " + statusText;
      }
      return cloned;
    }

    function renderDraftsList() {
      const box = el("audit");
      if (!box) return;
      const needle = draftsSearchTerm.trim().toLowerCase();
      const filtered = auditAllItems.filter((item) => {
        if (!needle) return true;
        const hay = `${item.sender || ""} ${item.channel || ""} ${item.draft || ""}`.toLowerCase();
        return hay.includes(needle);
      });
      if (!filtered.length) {
        box.innerHTML = '<div class="empty">No matching saved drafts found.</div>';
        renderPagerInto(document.getElementById("drafts-pagination"), { total: 0 });
        return;
      }
      const paged = slicePage(filtered, draftsPage, draftsPageSize);
      draftsPage = paged.page;
      box.innerHTML = paged.items
        .map((item) => `<article class="note"><p class="text"><strong>${escapeHtml(item.sender || "")}</strong> · ${escapeHtml(item.channel || "")}</p><p class="reply">${escapeHtml(item.draft || "")}</p></article>`)
        .join("");
      renderPagerInto(document.getElementById("drafts-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "drafts",
        sizeOptions: [6, 12, 24],
        onPage: (next) => { draftsPage = next; renderDraftsList(); },
        onSize: (sz) => { draftsPageSize = sz; draftsPage = 1; renderDraftsList(); }
      });
    }

    function renderCopilotTurnList(turns, { scrollToBottom = true } = {}) {
      const threadEl = document.getElementById("desk-copilot-thread");
      if (!threadEl) return;
      deskCopilotAllTurns = Array.isArray(turns) ? turns : [];
      const q = deskCopilotSearchTerm.trim().toLowerCase();
      const matched = q
        ? deskCopilotAllTurns.filter((t) => {
            const p = t.payload || {};
            const hay = `${t.query || ""} ${p.answer || ""} ${p.message || ""}`.toLowerCase();
            return hay.includes(q);
          })
        : deskCopilotAllTurns;

      const loadMoreBtn = document.getElementById("desk-chat-load-more");
      const jumpBottomBtn = document.getElementById("desk-chat-jump-bottom");
      const countEl = document.getElementById("desk-chat-count");

      if (!deskCopilotAllTurns.length) {
        if (loadMoreBtn) loadMoreBtn.hidden = true;
        if (jumpBottomBtn) jumpBottomBtn.hidden = true;
        if (countEl) countEl.textContent = "";
        renderCopilotEmptyWelcome(threadEl);
        return;
      }
      if (!matched.length) {
        if (loadMoreBtn) loadMoreBtn.hidden = true;
        if (jumpBottomBtn) jumpBottomBtn.hidden = true;
        if (countEl) countEl.textContent = `0 of ${deskCopilotAllTurns.length} turns`;
        threadEl.innerHTML = '<div class="empty">No conversation turns match your search.</div>';
        return;
      }

      const startIdx = q ? 0 : Math.max(0, matched.length - deskCopilotVisibleLimit);
      const visible = matched.slice(startIdx);
      const hiddenCnt = startIdx;
      if (countEl) {
        countEl.textContent = hiddenCnt > 0
          ? `Showing latest ${visible.length} of ${matched.length} turns`
          : `${matched.length} turn${matched.length === 1 ? "" : "s"}`;
      }
      if (loadMoreBtn) {
        loadMoreBtn.hidden = hiddenCnt <= 0;
        if (hiddenCnt > 0) loadMoreBtn.textContent = `Show Earlier (${hiddenCnt})`;
      }
      if (jumpBottomBtn) jumpBottomBtn.hidden = visible.length < 2;

      threadEl.innerHTML = "";
      visible.forEach((turn) => appendRenderedCopilotTurn(turn, false));
      const scrollHost = document.getElementById("desk-pane-chat") || threadEl;
      if (scrollToBottom && scrollHost) {
        requestAnimationFrame(() => { scrollHost.scrollTop = scrollHost.scrollHeight; });
      }
    }

    function appendRenderedCopilotTurn(turn, animate) {
      const threadEl = document.getElementById("desk-copilot-thread");
      if (!threadEl || !turn) return;
      const welcome = threadEl.querySelector(".desk-welcome-wrap");
      if (welcome) welcome.remove();

      const turnWrap = document.createElement("div");
      turnWrap.className = "wesal-copilot-turn";

      const userBubble = document.createElement("div");
      userBubble.className = "wesal-copilot-user-bubble";
      userBubble.textContent = String(turn.query || "");
      turnWrap.appendChild(userBubble);

      const botWrap = document.createElement("div");
      botWrap.className = "wesal-copilot-bot-wrap";
      const cid = "wesal-cp-msg-" + (++copilotRenderSeq);
      botWrap.id = cid;
      turnWrap.appendChild(botWrap);
      threadEl.appendChild(turnWrap);

      const payload = resolveCopilotConfirmBanner(turn.payload || {}, turn);
      if (window.WesalCopilotCards && typeof window.WesalCopilotCards.renderAiResponse === "function") {
        window.WesalCopilotCards.renderAiResponse(cid, payload, Boolean(animate), { isHistorical: !animate });
      } else {
        botWrap.textContent = String(payload.answer || payload.message || "Response ready.");
      }
    }

    async function loadCopilotHistory() {
      const threadEl = document.getElementById("desk-copilot-thread");
      const token = readSavedToken();
      if (!threadEl || !token) return;
      const res = await fetch("/api/v1/crm/copilot/history?limit=25", {
        headers: { Authorization: "Bearer " + token }
      }).catch(() => null);
      if (!res || !res.ok) return;
      const data = await res.json().catch(() => null);
      if (data && Array.isArray(data.turns)) {
        renderCopilotTurnList(data.turns, { scrollToBottom: true });
      }
    }

    const deskChatSearch = document.getElementById("desk-chat-search");
    if (deskChatSearch) {
      deskChatSearch.addEventListener("input", () => {
        deskCopilotSearchTerm = deskChatSearch.value || "";
        renderCopilotTurnList(deskCopilotAllTurns, { scrollToBottom: false });
      });
    }
    const deskChatLoadMore = document.getElementById("desk-chat-load-more");
    if (deskChatLoadMore) {
      deskChatLoadMore.addEventListener("click", () => {
        deskCopilotVisibleLimit += 6;
        renderCopilotTurnList(deskCopilotAllTurns, { scrollToBottom: false });
      });
    }
    const deskChatJumpBottom = document.getElementById("desk-chat-jump-bottom");
    if (deskChatJumpBottom) {
      deskChatJumpBottom.addEventListener("click", () => {
        const scrollHost = document.getElementById("desk-pane-chat") || document.getElementById("desk-copilot-thread");
        if (scrollHost) scrollHost.scrollTo({ top: scrollHost.scrollHeight, behavior: "smooth" });
      });
    }
    const draftsSearchEl = document.getElementById("drafts-search");
    if (draftsSearchEl) {
      draftsSearchEl.addEventListener("input", () => {
        draftsSearchTerm = draftsSearchEl.value || "";
        draftsPage = 1;
        renderDraftsList();
      });
    }

    function renderCopilotToolsDrawer() {
      const gridEl = document.getElementById("desk-tools-grid");
      const catsEl = document.getElementById("desk-tools-cats");
      if (!gridEl || !catsEl) return;

      const filterText = ((document.getElementById("desk-tools-filter") || {}).value || "").trim().toLowerCase();
      const categories = [
        ["all", "All"],
        ["leads", "Leads"],
        ["quotations", "Quotations"],
        ["proformainvoice", "Proforma"],
        ["orders", "Orders"],
        ["products", "Products"],
        ["cadence", "Cadence"],
        ["pipeline", "Sales Stages"],
        ["reports", "Reports"]
      ];
      catsEl.innerHTML = categories.map(([cat, label]) => {
        const activeStyle = copilotCategoryFilter === cat ? ' style="background:#2563eb;color:#fff;border-color:#2563eb;"' : "";
        return `<button class="chip" type="button" data-tool-cat="${cat}"${activeStyle}>${escapeHtml(label)}</button>`;
      }).join("");

      catsEl.querySelectorAll("[data-tool-cat]").forEach((btn) => {
        btn.addEventListener("click", () => {
          copilotCategoryFilter = btn.getAttribute("data-tool-cat") || "all";
          renderCopilotToolsDrawer();
        });
      });

      const visible = copilotToolsCache.filter((tool) => {
        if ((tool.status || "") !== "implemented") return false;
        const domain = String(tool.domain || "").toLowerCase();
        if (copilotCategoryFilter !== "all" && !domain.includes(copilotCategoryFilter)) return false;
        if (!filterText) return true;
        return `${tool.name || ""} ${tool.title || ""} ${tool.description || ""} ${domain}`.toLowerCase().includes(filterText);
      });

      if (!visible.length) {
        gridEl.innerHTML = '<div class="empty">No matching capabilities found for your role or search query.</div>';
        return;
      }

      gridEl.innerHTML = visible.map((tool) => {
        const allowed = tool.user_allowed !== false;
        const modeBadge = tool.mode === "mutating" ? "Action (Confirmed)" : "Insights";
        const prompt = tool.sample_prompt || tool.title || String(tool.name || "").replaceAll("-", " ");
        return `
          <button type="button" class="wesal-tool-chip-card${allowed ? "" : " is-locked"}" ${allowed ? `data-tool-prompt="${escapeHtml(prompt)}"` : "disabled"}>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px;">
              <strong style="font-size:12px;color:#0f172a;">${escapeHtml(tool.title || tool.name || "")}</strong>
              <span class="pill" style="font-size:10px;">${allowed ? escapeHtml(modeBadge) : "Restricted"}</span>
            </div>
            <div style="font-size:11px;color:#64748b;line-height:1.35;">${escapeHtml(tool.description || prompt)}</div>
          </button>
        `;
      }).join("");

      gridEl.querySelectorAll("[data-tool-prompt]").forEach((cardBtn) => {
        cardBtn.addEventListener("click", async () => {
          const prompt = cardBtn.getAttribute("data-tool-prompt");
          if (!prompt) return;
          setActiveDeskTab("chat");
          await sendText(prompt).catch((err) => showError(err.message));
        });
      });
    }

    async function loadCopilotTools() {
      const gridEl = document.getElementById("desk-tools-grid");
      const token = readSavedToken();
      if (!token || !gridEl) return;
      const res = await fetch("/api/v1/crm/copilot/tools", {
        headers: { Authorization: "Bearer " + token }
      }).catch(() => null);
      if (!res || !res.ok) {
        if (res && res.status === 401) {
          gridEl.innerHTML = `<div class="desk-reconnect-card"><strong>CRM Session Expired</strong><p>Reconnect your CRM account to browse role capabilities.</p><a href="${escapeHtml(crmLaunchUrl())}" class="btn btn-primary btn-sm">Reconnect CRM Workspace &rarr;</a></div>`;
        }
        return;
      }
      const body = await res.json().catch(() => null);
      const data = (body && body.data) || {};
      copilotToolsCache = Array.isArray(data.tools) ? data.tools : [];
      renderCopilotToolsDrawer();
    }

    window.WESAL_COPILOT_BRIDGE = {
      crmBaseUrl: (window.WESAL_ENV && window.WESAL_ENV.crmBaseUrl) || "/",
      sendPrompt: async (promptText) => {
        if (!promptText) return;
        setActiveDeskTab("chat");
        await sendText(String(promptText));
      },
      confirmAction: async (body) => {
        const headers = { "Content-Type": "application/json" };
        const token = readSavedToken();
        if (token) headers.Authorization = "Bearer " + token;
        const response = await fetch("/api/v1/crm/copilot/confirm", {
          method: "POST",
          headers,
          body: JSON.stringify(body)
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          return { success: false, message: data.detail || "Action confirmation blocked." };
        }
        return data.result || data;
      }
    };

    const reconnectBtn = document.getElementById("desk-reconnect-crm");
    if (reconnectBtn) {
      reconnectBtn.addEventListener("click", () => {
        window.location.href = crmLaunchUrl();
      });
    }
    const toolsFilterInput = document.getElementById("desk-tools-filter");
    if (toolsFilterInput) {
      toolsFilterInput.addEventListener("input", () => renderCopilotToolsDrawer());
    }
    const clearCopilotBtn = document.getElementById("desk-clear-copilot");
    if (clearCopilotBtn) {
      clearCopilotBtn.addEventListener("click", async () => {
        const token = readSavedToken();
        if (!token) return;
        if (!window.confirm("Clear all Command Desk chat history for your account?")) return;
        await withBusyBtn(clearCopilotBtn, "Clearing...", async () => {
          const r = await fetch("/api/v1/crm/copilot/history", {
            method: "DELETE",
            headers: { Authorization: "Bearer " + token }
          });
          if (!r.ok) {
            showError("Could not clear chat history right now.");
            return;
          }
          renderCopilotTurnList([]);
          showSaved("Chat history cleared.");
        });
      });
    }

    function scrollDeskChatToLatest(targetEl = null, smooth = true) {
      const scrollHost = document.getElementById("desk-pane-chat") || document.getElementById("desk-copilot-thread");
      requestAnimationFrame(() => {
        if (targetEl && typeof targetEl.scrollIntoView === "function") {
          targetEl.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "end" });
        }
        if (scrollHost) {
          if (typeof scrollHost.scrollTo === "function") {
            scrollHost.scrollTo({ top: scrollHost.scrollHeight, behavior: smooth ? "smooth" : "auto" });
          } else {
            scrollHost.scrollTop = scrollHost.scrollHeight;
          }
        }
      });
    }

    function formatInrShort(val) {
      const n = Number(val || 0);
      if (!Number.isFinite(n) || n <= 0) return "₹0";
      return "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 0 });
    }

    async function sendText(text) {
      const cleanText = String(text || "").trim();
      if (!cleanText) return;
      const headers = { "Content-Type": "application/json" };
      const token = readSavedToken();
      if (token) headers.Authorization = "Bearer " + token;

      const threadEl = document.getElementById("desk-copilot-thread");
      const copilotSection = document.getElementById("desk-copilot-section");
      const useCopilotFeed = Boolean(threadEl && activeAccount && activeAccount.auth_mode === "crm");
      if (useCopilotFeed) {
        if (copilotSection) copilotSection.style.display = "block";
        if (activeDeskTab !== "chat") setActiveDeskTab("chat");
      }

      let pendingWrap = null;
      let pendingId = "";

      if (useCopilotFeed) {
        const welcome = threadEl.querySelector(".desk-welcome-wrap");
        if (welcome) welcome.remove();
        pendingWrap = document.createElement("div");
        pendingWrap.className = "wesal-copilot-turn";
        const ub = document.createElement("div");
        ub.className = "wesal-copilot-user-bubble";
        ub.textContent = cleanText;
        pendingId = "wesal-cp-pending-" + (++copilotRenderSeq);
        const bw = document.createElement("div");
        bw.className = "wesal-copilot-bot-wrap";
        bw.id = pendingId;
        bw.innerHTML = `<div class="copilot-agent-header"><span class="copilot-agent-name">Copilot</span></div><div style="font-size:12.5px;color:#64748b;"><i class="fa fa-spinner fa-spin mr-1"></i> Querying CRM workspace &amp; preparing insights...</div>`;
        pendingWrap.appendChild(ub);
        pendingWrap.appendChild(bw);
        threadEl.appendChild(pendingWrap);
        scrollDeskChatToLatest(pendingWrap, true);
      }

      const response = await fetch("/message", {
        method: "POST",
        headers,
        body: JSON.stringify({ text: cleanText })
      });
      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        const errMsg = (errData && (errData.detail || errData.message)) || "Wesal.ai could not process that request.";
        if (pendingWrap && pendingId && window.WesalCopilotCards) {
          window.WesalCopilotCards.renderAiError(pendingId, errMsg, cleanText);
          scrollDeskChatToLatest(pendingWrap, true);
        }
        throw new Error(errMsg);
      }

      const data = await response.json().catch(() => ({}));
      if (data && data.normalized_query && data.normalized_query !== cleanText) {
        showSaved(`Understood command: "${data.normalized_query}"`);
      }
      if (pendingWrap && pendingId && data) {
        if (data.auth_expired || (data.payload && data.payload.auth_expired)) {
          renderCrmReconnectCard(pendingId, data.reply);
        } else if (data.source === "crm_copilot" && data.payload && window.WesalCopilotCards) {
          window.WesalCopilotCards.renderAiResponse(pendingId, data.payload, true, {});
        } else if (data.source === "crm_copilot_error" && window.WesalCopilotCards) {
          window.WesalCopilotCards.renderAiError(pendingId, data.reply || "CRM Copilot error", cleanText);
        } else {
          const bw = document.getElementById(pendingId);
          if (bw) bw.textContent = data.reply || "Done.";
        }
        if (data.turn && Array.isArray(deskCopilotAllTurns)) {
          deskCopilotAllTurns.push(data.turn);
          const countEl = document.getElementById("desk-chat-count");
          if (countEl) countEl.textContent = `${deskCopilotAllTurns.length} turn${deskCopilotAllTurns.length === 1 ? "" : "s"}`;
        }
        scrollDeskChatToLatest(pendingWrap, true);
      } else if (data && data.reply) {
        showSaved(data.reply);
      }
      await refresh();
    }

    const talkComposerWrap = document.getElementById("talk-composer-wrap");
    const talkRedirectHint = document.getElementById("talk-redirect-hint");
    function updateCrosspageComposerGlow(isFocused) {
      const inputEl = el("text");
      const hasVal = Boolean(inputEl && (inputEl.value || "").trim().length > 0);
      const activeGlow = moduleName !== "desk" && (Boolean(isFocused) || hasVal);
      if (talkComposerWrap) talkComposerWrap.classList.toggle("is-crosspage-glow", activeGlow);
      if (talkRedirectHint) talkRedirectHint.hidden = !activeGlow;
    }
    if (el("text")) {
      el("text").addEventListener("focus", () => updateCrosspageComposerGlow(true));
      el("text").addEventListener("click", () => updateCrosspageComposerGlow(true));
      el("text").addEventListener("input", () => updateCrosspageComposerGlow(document.activeElement === el("text")));
      el("text").addEventListener("blur", () => updateCrosspageComposerGlow(false));
    }

    el("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = el("text");
      const rawText = (input.value || "").trim();
      if (!rawText) {
        input.focus();
        return;
      }
      if (typeof hideSlashMenu === "function") hideSlashMenu();
      if (moduleName !== "desk") {
        try {
          sessionStorage.setItem("wesal_pending_desk_prompt", rawText);
          sessionStorage.setItem("wesal_nav_target", "Command Desk");
        } catch (_e) {}
        input.value = "";
        updateCrosspageComposerGlow(false);
        beginGlobalSync("Opening Command Desk · Sending prompt...", 30);
        isPageUnloading = true;
        location.assign("/admin/desk");
        return;
      }
      input.value = "";
      const button = event.currentTarget.querySelector('button[type="submit"], button.send') || event.currentTarget.querySelector("button");
      await withBusyBtn(button, "Sending...", async () => {
        try {
          await sendText(rawText);
        } catch (error) {
          showError(error.message);
        } finally {
          input.focus();
        }
      });
    });

    document.querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", async () => {
        if (!chip.dataset.text) return;
        chip.disabled = true;
        try {
          await sendText(chip.dataset.text);
        } catch (error) {
          showError(error.message);
        } finally {
          chip.disabled = false;
        }
      });
    });

    el("save-mode").addEventListener("click", async () => {
      const btn = el("save-mode");
      await withBusyBtn(btn, "Saving...", async () => {
        try {
          await postJson("/api/control", {
            reply_mode: el("reply-mode").value,
            emergency_stop: emergencyOn
          });
          await refresh();
          showSaved("Reply policy saved.");
        } catch (error) {
          showError(error.message);
        }
      });
    });

    el("emergency").addEventListener("click", async () => {
      const btn = el("emergency");
      await withBusyBtn(btn, "Updating...", async () => {
        try {
          await postJson("/api/control", {
            reply_mode: el("reply-mode").value,
            emergency_stop: !emergencyOn
          });
          await refresh();
        } catch (error) {
          showError(error.message);
        }
      });
    });

    el("person-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = event.currentTarget.querySelector("button");
      button.disabled = true;
      try {
        await postJson("/api/contacts", {
          name: el("person-name").value,
          handle: el("person-handle").value,
          channel: el("person-channel").value,
          role: el("person-role").value,
          auto_reply: false
        });
        event.currentTarget.reset();
        await refresh();
      } catch (error) {
        showError(error.message);
      } finally {
        button.disabled = false;
      }
    });

    async function saveWork(event, url, payload) {
      event.preventDefault();
      const form = event.currentTarget;
      const button = form.querySelector('button[type="submit"]') || form.querySelector("button");
      if (button) button.disabled = true;
      try {
        await postJson(url, payload());
        form.reset();
        const drawer = form.closest("[data-work-drawer]");
        if (drawer) drawer.hidden = true;
        showSaved("Saved to workspace.");
        await refresh();
      } catch (error) {
        showError(error.message);
      } finally {
        if (button) button.disabled = false;
      }
    }

    el("project-form").addEventListener("submit", (event) => saveWork(event, "/api/projects", () => ({
      client: el("project-client").value,
      name: el("project-name").value,
      budget: el("project-budget").value,
      deadline: el("project-deadline").value
    })));
    el("task-form").addEventListener("submit", (event) => saveWork(event, "/api/tasks", () => ({
      title: el("task-title").value,
      client: el("task-client").value,
      due: el("task-due").value
    })));
    el("meeting-form").addEventListener("submit", (event) => saveWork(event, "/api/meetings", () => ({
      title: el("meeting-title").value,
      client: el("meeting-client").value,
      when: el("meeting-when").value
    })));
    if (document.getElementById("document-file")) {
      document.getElementById("document-file").addEventListener("change", (event) => {
        const f = event.target.files && event.target.files[0];
        const statusEl = document.getElementById("document-file-status");
        const titleEl = document.getElementById("document-title");
        if (!f) {
          if (statusEl) statusEl.textContent = "Upload a document directly, or paste text below.";
          return;
        }
        if (statusEl) statusEl.textContent = `Selected: ${f.name} (${Math.max(1, Math.round(f.size / 1024))} KB)`;
        if (titleEl && !titleEl.value.trim()) {
          titleEl.value = f.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
        }
      });
    }
    el("document-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const btn = document.getElementById("document-submit") || form.querySelector('button[type="submit"]');
      const fileInp = document.getElementById("document-file");
      const fileObj = fileInp && fileInp.files && fileInp.files[0] ? fileInp.files[0] : null;
      const titleVal = (el("document-title").value || "").trim();
      const kindVal = el("document-kind").value || "invoice";
      const textVal = (el("document-text").value || "").trim();

      if (!fileObj && !textVal) {
        showError("Please upload a PDF/text document or paste PO text to extract.");
        return;
      }
      if (!fileObj && !titleVal) {
        showError("Please enter a Document / PO Title.");
        el("document-title").focus();
        return;
      }
      if (fileObj && fileObj.size > 10 * 1024 * 1024) {
        showError("File is larger than 10 MB. Please upload a smaller document.");
        return;
      }

      await withBusyBtn(btn, "Extracting...", async () => {
        try {
          if (fileObj) {
            const fd = new FormData();
            fd.append("file", fileObj);
            fd.append("title", titleVal);
            fd.append("kind", kindVal);
            fd.append("text", textVal);
            await casesApiFetch("/api/documents/upload", { method: "POST", body: fd });
          } else {
            await postJson("/api/documents", { title: titleVal, kind: kindVal, text: textVal });
          }
          form.reset();
          const stEl = document.getElementById("document-file-status");
          if (stEl) stEl.textContent = "Upload a document directly, or paste text below.";
          const drawer = form.closest("[data-work-drawer]");
          if (drawer) drawer.hidden = true;
          showSaved("Document extracted and saved.");
          await refresh();
        } catch (err) {
          showError((err && err.message) || "Could not extract document details.");
        }
      });
    });
    el("work").addEventListener("click", async (event) => {
      const toggleBtn = event.target.closest("[data-work-toggle]");
      if (toggleBtn) {
        const drawer = document.getElementById(toggleBtn.getAttribute("data-work-toggle") || "");
        if (drawer) {
          drawer.hidden = !drawer.hidden;
          if (!drawer.hidden) {
            const firstInp = drawer.querySelector("input, textarea, select");
            if (firstInp) firstInp.focus();
          }
        }
        return;
      }
      const cancelBtn = event.target.closest("[data-work-cancel]");
      if (cancelBtn) {
        const drawer = document.getElementById(cancelBtn.getAttribute("data-work-cancel") || "");
        if (drawer) drawer.hidden = true;
        return;
      }
      const modalTrigger = event.target.closest("[data-work-modal]");
      if (modalTrigger) {
        openWorkSectionModal(modalTrigger.getAttribute("data-work-modal") || "");
        return;
      }
      const crmTaskDoneBtn = event.target.closest(".js-crm-task-done");
      if (crmTaskDoneBtn) {
        const taskId = crmTaskDoneBtn.getAttribute("data-task-id");
        const ver = Number(crmTaskDoneBtn.getAttribute("data-version") || 1);
        if (!taskId) return;
        await withBusyBtn(crmTaskDoneBtn, "Completing...", async () => {
          try {
            const res = await casesApiFetch(`/api/v1/crm/tasks/${encodeURIComponent(taskId)}`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ status: "completed", expected_version: ver }),
            });
            const updated = (res && res.data) || null;
            crmTasksCache = crmTasksCache.map((t) =>
              String(t.id) === String(taskId) ? (updated || { ...t, status: "completed" }) : t
            );
            updateWorkTasksDisplay();
            showSaved("CRM task marked as completed.");
          } catch (err) {
            showError(err.message || "Could not complete CRM task right now.");
          }
        });
        return;
      }
      const button = event.target.closest("[data-done]");
      if (!button) return;
      await withBusyBtn(button, "Saving...", async () => {
        try {
          const tok = readSavedToken();
          const r = await fetch(`/api/tasks/${button.dataset.done}/done`, {
            method: "POST",
            headers: tok ? { Authorization: "Bearer " + tok } : {}
          });
          if (!r.ok) throw new Error("Could not update task right now.");
          await refresh();
        } catch (err) {
          showError(err.message);
        }
      });
    });
    el("voice-command").addEventListener("click", (event) => {
      if (window.WesalVoiceAssistant && typeof window.WesalVoiceAssistant.open === "function") {
        event.preventDefault();
        window.WesalVoiceAssistant.open(true);
      }
    });

    window.WESAL_VOICE_SYNC = {
      getToken: () => readSavedToken(),
      isCrmMode: () => Boolean(activeAccount && activeAccount.auth_mode === "crm"),
      getWorkspaceInfo: () => ({
        company_name: (activeAccount && activeAccount.company_name) || "",
        role_name: (activeAccount && activeAccount.role_name) || "",
        fullname: (activeAccount && activeAccount.fullname) || "",
      }),
      openScreen: (scr) => openScreen(scr),
      onVoiceResult: (rawText, data) => {
        const threadEl = document.getElementById("desk-copilot-thread");
        if (threadEl && activeAccount && activeAccount.auth_mode === "crm" && data) {
          const welcome = threadEl.querySelector(".desk-welcome-wrap");
          if (welcome) welcome.remove();
          const wrap = document.createElement("div");
          wrap.className = "wesal-copilot-turn";
          const ub = document.createElement("div");
          ub.className = "wesal-copilot-user-bubble";
          ub.textContent = rawText;
          const bwId = "wesal-cp-voice-" + (++copilotRenderSeq);
          const bw = document.createElement("div");
          bw.className = "wesal-copilot-bot-wrap";
          bw.id = bwId;
          wrap.appendChild(ub);
          wrap.appendChild(bw);
          threadEl.appendChild(wrap);
          if (data.source === "crm_copilot" && data.payload && window.WesalCopilotCards) {
            window.WesalCopilotCards.renderAiResponse(bwId, data.payload, true, {});
          } else {
            bw.textContent = data.reply || "Done.";
          }
          threadEl.scrollTop = threadEl.scrollHeight;
        }
        refresh().catch(() => {});
      },
    };

    el("inbox-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = event.currentTarget.querySelector("button");
      button.disabled = true;
      try {
        await postJson("/api/inbox", {
          sender: el("in-sender").value,
          handle: el("in-handle").value,
          channel: el("in-channel").value,
          body: el("in-body").value
        });
        event.currentTarget.reset();
        await refresh();
      } catch (error) {
        showError(error.message);
      } finally {
        button.disabled = false;
      }
    });

    el("leads").addEventListener("click", async (event) => {
      const button = event.target.closest("button[data-lead][data-status]");
      if (!button) return;
      await withBusyBtn(button, "Saving...", async () => {
        try {
          await postJson(`/api/inbox/${button.dataset.lead}/lead`, { status: button.dataset.status });
          await refresh();
        } catch (error) {
          showError(error.message);
        }
      });
    });

    el("leads").addEventListener("change", async (event) => {
      const sel = event.target.closest("select.js-local-lead-stage[data-local-lead]");
      if (!sel) return;
      sel.disabled = true;
      try {
        await postJson(`/api/inbox/${sel.dataset.localLead}/lead`, { status: sel.value });
        showSaved(`Lead stage updated to ${sel.value}.`);
        await refresh();
      } catch (error) {
        showError(error.message);
        sel.disabled = false;
      }
    });

    el("people").addEventListener("click", async (event) => {
      const daysButton = event.target.closest("[data-days]");
      if (daysButton) {
        const person = contacts.find((item) => String(item.id) === daysButton.dataset.id);
        if (!person) return;
        const days = Number(daysButton.dataset.days);
        await withBusyBtn(daysButton, null, async () => {
          try {
            await postJson("/api/contacts", {
              name: person.name,
              handle: person.handle,
              channel: person.channel,
              role: person.role,
              auto_reply: days > 0,
              reply_days: days
            });
            await refresh();
          } catch (error) {
            showError(error.message);
          }
        });
        return;
      }
      const button = event.target.closest("[data-remove]");
      if (!button) return;
      if (!window.confirm("Remove this contact from your workspace list?")) return;
      await withBusyBtn(button, "Removing...", async () => {
        const tok = readSavedToken();
        const r = await fetch(`/api/contacts/${button.dataset.remove}`, {
          method: "DELETE",
          headers: tok ? { Authorization: "Bearer " + tok } : {}
        });
        if (!r.ok) showError("Could not remove contact right now.");
        await refresh();
      });
    });
    el("quiet").addEventListener("click", async (event) => {
      const button = event.target.closest("[data-remove]");
      if (!button) return;
      if (!window.confirm("Remove this contact from your blocked list?")) return;
      await withBusyBtn(button, "Removing...", async () => {
        const tok = readSavedToken();
        const r = await fetch(`/api/contacts/${button.dataset.remove}`, {
          method: "DELETE",
          headers: tok ? { Authorization: "Bearer " + tok } : {}
        });
        if (!r.ok) showError("Could not remove contact right now.");
        await refresh();
      });
    });
    el("live").addEventListener("click", async (event) => {
      const applyTplBtn = event.target.closest("#inbox-apply-template-btn");
      if (applyTplBtn) {
        const keySel = document.getElementById("inbox-template-select");
        const key = keySel ? keySel.value : "";
        if (!key) {
          showError("Pick a template from the dropdown first.");
          return;
        }
        const msg = inbox.find((m) => Number(m.id) === Number(applyTplBtn.dataset.id));
        const qObj = (inboxActiveContext && inboxActiveContext.identity && inboxActiveContext.identity.latest_quote) || {};
        await withBusyBtn(applyTplBtn, "Applying...", async () => {
          try {
            const res = await casesApiFetch(`/api/v1/crm/templates/${encodeURIComponent(key)}/apply`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                customer_name: (inboxActiveContext && inboxActiveContext.identity && inboxActiveContext.identity.name) || (msg && msg.sender) || "",
                quote_number: qObj.quote_number || "",
                amount: qObj.grand_total ? `₹${qObj.grand_total}` : "",
              }),
            });
            const draftBox = document.getElementById("draft-edit");
            if (draftBox && res && res.rendered_body) {
              draftBox.value = res.rendered_body;
              draftBox.focus();
            }
          } catch (err) {
            showError(err.message);
          }
        });
        return;
      }
      const saveTplBtn = event.target.closest("#inbox-save-tpl-btn");
      if (saveTplBtn) {
        const keySel = document.getElementById("inbox-edit-tpl-key");
        const draftBox = document.getElementById("draft-edit");
        const key = keySel ? keySel.value : "";
        const bodyText = draftBox ? draftBox.value.trim() : "";
        if (!key || !bodyText) {
          showError("Choose a template slot and keep non-empty message text in the reply box.");
          return;
        }
        await withBusyBtn(saveTplBtn, "Saving...", async () => {
          try {
            const res = await casesApiFetch(`/api/v1/crm/templates/${encodeURIComponent(key)}`, {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ body: bodyText }),
            });
            if (res && Array.isArray(res.templates)) companyTemplatesCache = res.templates;
            showSaved("Company template updated cleanly!");
          } catch (err) {
            showError(err.message);
          }
        });
        return;
      }
      const toneBtn = event.target.closest(".js-ai-tone");
      if (toneBtn) {
        inboxActiveTone = toneBtn.dataset.tone || "formal_english";
        await streamInboxDraft(Number(toneBtn.dataset.id), { tone: inboxActiveTone });
        return;
      }
      const regenBtn = event.target.closest(".js-ai-regenerate");
      if (regenBtn) {
        await streamInboxDraft(Number(regenBtn.dataset.id), { tone: inboxActiveTone });
        return;
      }
      const openCaseBtn = event.target.closest(".js-inbox-open-case");
      if (openCaseBtn) {
        const msg = inbox.find((m) => Number(m.id) === Number(openCaseBtn.dataset.id));
        if (msg && readSavedToken()) {
          openCaseBtn.disabled = true;
          try {
            const fd = new FormData();
            fd.append("channel", msg.channel || "whatsapp");
            fd.append("sender_name", msg.sender || "Customer");
            fd.append("sender_handle", msg.handle || "");
            fd.append("text", msg.body || "");
            const tok = readSavedToken();
            const cRes = await fetch("/api/v1/crm/cases/intake", {
              method: "POST",
              headers: { Authorization: "Bearer " + tok },
              body: fd
            });
            if (cRes.ok) {
              const cData = await cRes.json().catch(() => null);
              const cid = cData && cData.case && cData.case.case_id ? cData.case.case_id : "";
              location.assign(cid ? `/admin/cases?case_id=${encodeURIComponent(cid)}` : "/admin/cases");
              return;
            }
          } catch (_e) {
            showError("Could not open this message as a case right now.");
          }
          openCaseBtn.disabled = false;
          return;
        }
        openScreen("cases");
        return;
      }

      const pick = event.target.closest("[data-pick]");
      if (pick && !event.target.closest("[data-send], [data-skip], [data-allow], [data-one-tap-send], [data-create-lead], [data-book-item], [data-copy-book-url]")) {
        await openInboxDrawer(Number(pick.dataset.pick));
        return;
      }
      const bookBtn = event.target.closest("[data-book-item]");
      if (bookBtn) {
        await openInboxBookModal(Number(bookBtn.dataset.bookItem));
        return;
      }
      const copyBookBtn = event.target.closest("[data-copy-book-url]");
      if (copyBookBtn) {
        const bUrl = copyBookBtn.getAttribute("data-copy-book-url") || "";
        if (bUrl && navigator.clipboard) {
          navigator.clipboard.writeText(bUrl).then(() => showSaved("Booking link copied!")).catch(() => {});
        }
        return;
      }
      const button = event.target.closest("button");
      if (!button) return;
      try {
        if (button.dataset.createLead) {
          await createCrmLeadFromInboxItem(Number(button.dataset.createLead), {}, button);
          return;
        }
        if (button.dataset.oneTapSend) {
          const itemIdNum = Number(button.dataset.oneTapSend);
          const targetItem = inbox.find((r) => Number(r.id) === itemIdNum);
          const readyDraft = targetItem ? String(targetItem.draft || "").trim() : "";
          if (!readyDraft) {
            await openInboxDrawer(itemIdNum);
            return;
          }
          await sendInboxReplyWithProgress(itemIdNum, readyDraft, async () => {
            showSaved("One-tap reply approved and sent.");
          });
          return;
        }
        if (button.dataset.send) {
          const itemIdNum = Number(button.dataset.send);
          const draft = el("draft-edit");
          await sendInboxReplyWithProgress(itemIdNum, draft ? draft.value : "", async (updated) => {
            if (updated) {
              try { localStorage.removeItem(draftStorageKey("inbox", itemIdNum)); } catch (_e) {}
              const draftArea = el("draft-edit");
              if (draftArea) draftArea.value = "";
              await openInboxDrawer(itemIdNum);
            }
          });
        }
        if (button.dataset.skip) {
          try { localStorage.removeItem(draftStorageKey("inbox", button.dataset.skip)); } catch (_e) {}
          await postJson(`/api/inbox/${button.dataset.skip}/skip`, {});
          await refresh();
          closeInboxDrawer();
        }
        if (button.dataset.allow) {
          await streamInboxDraft(Number(button.dataset.allow), { tone: inboxActiveTone, allow_sender: true });
        }
      } catch (error) {
        showError(error.message);
      }
    });

    let inboxBookAiBestSlot = null;

    async function loadInboxBookSlots(dateIso, preselectUtc) {
      const wrap = document.getElementById("inbox-book-slots-wrap");
      const hiddenStart = document.getElementById("inbox-book-start-utc");
      if (!wrap) return;
      if (hiddenStart) hiddenStart.value = "";
      if (!dateIso) {
        wrap.innerHTML = '<span class="hint">Select a date to load available slots...</span>';
        return;
      }
      wrap.innerHTML = '<span class="hint">Checking Google Calendar &amp; Office Hours...</span>';
      try {
        const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata";
        const data = await casesApiFetch(
          `/api/v1/crm/appointments/slots?date_iso=${encodeURIComponent(dateIso)}&customer_tz=${encodeURIComponent(tz)}`
        );
        const slots = Array.isArray(data && data.slots) ? data.slots : [];
        if (!slots.length) {
          wrap.innerHTML = `<span class="hint">${escapeHtml((data && data.closed_reason) || "No open slots on this date — try another date.")}</span>`;
          return;
        }
        const chosenUtc = preselectUtc || (data.ai_best_slot && data.ai_best_slot.start_utc) || slots[0].start_utc;
        if (hiddenStart) hiddenStart.value = chosenUtc;
        wrap.innerHTML = slots
          .map((s) => {
            const active = s.start_utc === chosenUtc;
            const isBest = Boolean(s.ai_recommended);
            return `<button type="button" class="${active ? "primary-btn" : "secondary-btn"} js-inbox-pick-slot" data-slot-utc="${escapeHtml(s.start_utc)}" style="padding:5px 10px;font-size:12px;">${isBest ? "★ " : ""}${escapeHtml(s.label)}</button>`;
          })
          .join("");
      } catch (err) {
        wrap.innerHTML = `<span class="hint" style="color:#B91C1C;">${escapeHtml((err && err.message) || "Could not load open slots.")}</span>`;
      }
    }

    async function openInboxBookModal(itemId) {
      const modal = document.getElementById("inbox-book-modal");
      const item = inbox.find((r) => Number(r.id) === Number(itemId));
      if (!modal || !item) return;
      const crmId = item.crm_identity && typeof item.crm_identity === "object" ? item.crm_identity : {};
      const aiExt = item.ai_lead_analysis && item.ai_lead_analysis.extracted ? item.ai_lead_analysis.extracted : {};
      const ms = item.meeting_suggestion && typeof item.meeting_suggestion === "object" ? item.meeting_suggestion : {};
      const handle = String(item.handle || "").trim();
      const isEmail = handle.includes("@");

      const idEl = document.getElementById("inbox-book-item-id");
      const nameEl = document.getElementById("inbox-book-name");
      const compEl = document.getElementById("inbox-book-company");
      const emailEl = document.getElementById("inbox-book-email");
      const phoneEl = document.getElementById("inbox-book-phone");
      const titleEl = document.getElementById("inbox-book-title-input");
      const typeEl = document.getElementById("inbox-book-type");
      const dateEl = document.getElementById("inbox-book-date");
      const noteEl = document.getElementById("inbox-book-note");
      const aiText = document.getElementById("inbox-book-ai-text");
      const aiBtn = document.getElementById("inbox-book-use-ai");

      if (idEl) idEl.value = String(item.id);
      if (nameEl) nameEl.value = crmId.name || aiExt.name || item.sender || "";
      if (compEl) compEl.value = crmId.company || aiExt.company || "";
      if (emailEl) emailEl.value = crmId.email || aiExt.email || (isEmail ? handle : "");
      if (phoneEl) phoneEl.value = crmId.phone || aiExt.mobile || (isEmail ? "" : handle);
      if (titleEl) titleEl.value = ms.suggested_title || (item.subject && item.subject !== "(No Subject)" ? item.subject : "1-2-1 Business Discussion");
      if (typeEl) typeEl.value = ms.meeting_type || "1-2-1";
      if (noteEl) noteEl.value = item.subject ? `AI Inbox inquiry: ${item.subject}` : String(item.body || "").slice(0, 180);

      inboxBookAiBestSlot = ms.recommended_slot || null;
      const todayIso = new Date().toISOString().slice(0, 10);
      const targetDate = (inboxBookAiBestSlot && inboxBookAiBestSlot.date_iso) || todayIso;
      if (dateEl) dateEl.value = targetDate;

      if (aiText && aiBtn) {
        if (inboxBookAiBestSlot && inboxBookAiBestSlot.label) {
          aiText.textContent = `${inboxBookAiBestSlot.date_label || targetDate} at ${inboxBookAiBestSlot.label} — ${inboxBookAiBestSlot.ai_reason || "Calmest open slot"}`;
          aiBtn.hidden = false;
        } else {
          aiText.textContent = "Checking calmest upcoming Google Calendar window...";
          aiBtn.hidden = true;
          casesApiFetch("/api/v1/crm/appointments/slots/ai-best?days_ahead=5&count=1")
            .then((res) => {
              const best = res && Array.isArray(res.picks) && res.picks[0] ? res.picks[0] : null;
              if (best) {
                inboxBookAiBestSlot = best;
                aiText.textContent = `${best.date_label} at ${best.label} — ${best.ai_reason || "Best calm open slot"}`;
                aiBtn.hidden = false;
                if (dateEl && !dateEl.dataset.userEdited) {
                  dateEl.value = best.date_iso;
                  loadInboxBookSlots(best.date_iso, best.start_utc);
                }
              } else {
                aiText.textContent = "Pick any available slot below.";
              }
            })
            .catch(() => {
              aiText.textContent = "Pick any available slot below.";
            });
        }
      }

      if (dateEl) delete dateEl.dataset.userEdited;
      modal.hidden = false;
      await loadInboxBookSlots(targetDate, inboxBookAiBestSlot ? inboxBookAiBestSlot.start_utc : "");
    }

    const inboxBookModalEl = document.getElementById("inbox-book-modal");
    if (inboxBookModalEl) {
      document.getElementById("inbox-book-close")?.addEventListener("click", () => {
        inboxBookModalEl.hidden = true;
      });
      document.getElementById("inbox-book-cancel")?.addEventListener("click", () => {
        inboxBookModalEl.hidden = true;
      });
      inboxBookModalEl.addEventListener("click", (ev) => {
        if (ev.target === inboxBookModalEl) inboxBookModalEl.hidden = true;
      });
      document.getElementById("inbox-book-date")?.addEventListener("change", (ev) => {
        ev.target.dataset.userEdited = "1";
        loadInboxBookSlots(ev.target.value, "");
      });
      document.getElementById("inbox-book-use-ai")?.addEventListener("click", () => {
        if (!inboxBookAiBestSlot) return;
        const dateEl = document.getElementById("inbox-book-date");
        if (dateEl && inboxBookAiBestSlot.date_iso) {
          dateEl.value = inboxBookAiBestSlot.date_iso;
          loadInboxBookSlots(inboxBookAiBestSlot.date_iso, inboxBookAiBestSlot.start_utc);
        }
      });
      document.getElementById("inbox-book-slots-wrap")?.addEventListener("click", (ev) => {
        const slotBtn = ev.target.closest(".js-inbox-pick-slot");
        if (!slotBtn) return;
        const utc = slotBtn.getAttribute("data-slot-utc") || "";
        const hiddenStart = document.getElementById("inbox-book-start-utc");
        if (hiddenStart) hiddenStart.value = utc;
        document.querySelectorAll("#inbox-book-slots-wrap .js-inbox-pick-slot").forEach((b) => {
          b.classList.toggle("primary-btn", b === slotBtn);
          b.classList.toggle("secondary-btn", b !== slotBtn);
        });
      });
      document.getElementById("inbox-book-form")?.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const itemIdNum = Number(document.getElementById("inbox-book-item-id")?.value || 0);
        const startUtc = document.getElementById("inbox-book-start-utc")?.value || "";
        if (!itemIdNum || !startUtc) {
          showError("Please pick an open time slot first.");
          return;
        }
        const submitBtn = document.getElementById("inbox-book-submit");
        await withBusyBtn(submitBtn, "Booking...", async () => {
          try {
            const payload = {
              attendee_name: document.getElementById("inbox-book-name")?.value?.trim() || "Guest",
              attendee_company: document.getElementById("inbox-book-company")?.value?.trim() || "",
              attendee_email: document.getElementById("inbox-book-email")?.value?.trim() || "",
              attendee_phone: document.getElementById("inbox-book-phone")?.value?.trim() || "",
              title: document.getElementById("inbox-book-title-input")?.value?.trim() || "1-2-1 Business Discussion",
              meeting_type: document.getElementById("inbox-book-type")?.value || "1-2-1",
              start_utc: startUtc,
              attendee_timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata",
              note: document.getElementById("inbox-book-note")?.value?.trim() || "",
              auto_send_confirmation: Boolean(document.getElementById("inbox-book-send-confirm")?.checked),
            };
            const res = await casesApiFetch(`/api/inbox/${itemIdNum}/book-appointment`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            });
            inboxBookModalEl.hidden = true;
            const ref = res && res.appointment && res.appointment.booking_ref ? res.appointment.booking_ref : "Confirmed";
            showSaved(`1-2-1 Booked (${ref}) & synced with CRM & Google Calendar!`);
            await refresh();
            if (Number(selectedId) === itemIdNum) {
              await openInboxDrawer(itemIdNum);
            }
          } catch (err) {
            showError((err && err.message) || "Could not book appointment.");
          }
        });
      });
    }

    let lastDeliveryAttempt = null;
    let deliveryInFlight = false;

    function updateDeliveryStepUi(activeStep, stateMode) {
      const order = ["validate", "channel_check", "dispatch"];
      const idx = order.indexOf(activeStep);
      document.querySelectorAll("#deliv-steps [data-deliv-step]").forEach((row) => {
        const s = row.getAttribute("data-deliv-step");
        const sIdx = order.indexOf(s);
        const iconEl = row.querySelector(".crm-deliv-icon");
        row.classList.remove("is-active", "is-done", "is-error");
        if (stateMode === "done") {
          row.classList.add("is-done");
          if (iconEl) iconEl.innerHTML = '<i class="fas fa-check-circle"></i>';
        } else if (stateMode === "error" && s === activeStep) {
          row.classList.add("is-error");
          if (iconEl) iconEl.innerHTML = '<i class="fas fa-times-circle"></i>';
        } else if (sIdx < idx) {
          row.classList.add("is-done");
          if (iconEl) iconEl.innerHTML = '<i class="fas fa-check-circle"></i>';
        } else if (sIdx === idx) {
          row.classList.add("is-active");
          if (iconEl) iconEl.innerHTML = '<i class="fas fa-spinner fa-spin"></i>';
        } else if (iconEl) {
          iconEl.innerHTML = '<i class="far fa-circle"></i>';
        }
      });
    }

    function closeDeliveryModal() {
      if (deliveryInFlight) return;
      const modal = document.getElementById("delivery-progress-modal");
      if (modal) modal.hidden = true;
    }

    async function runCrmDeliveryStream(opts) {
      const {
        mode,
        itemId,
        url,
        payload,
        modalTitle,
        modalSub,
        initialStepLabel,
        recipientFallback,
        onDelivered,
        fallbackJsonUrl,
      } = opts;
      const modal = document.getElementById("delivery-progress-modal");
      if (!modal) {
        if (fallbackJsonUrl) {
          await postJson(fallbackJsonUrl, payload);
          await refresh();
        }
        return;
      }

      lastDeliveryAttempt = { mode, opts };
      deliveryInFlight = true;
      const titleEl = document.getElementById("deliv-modal-title");
      const subEl = document.getElementById("deliv-modal-sub");
      const labelEl = document.getElementById("deliv-step-label");
      const pctEl = document.getElementById("deliv-percent");
      const barEl = document.getElementById("deliv-progress-bar");
      const resBox = document.getElementById("deliv-result-box");
      const closeX = document.getElementById("deliv-modal-close");
      const doneBtn = document.getElementById("deliv-done-btn");
      const retryBtn = document.getElementById("deliv-retry-btn");
      const connectBtn = document.getElementById("deliv-connect-btn");
      const noteEl = document.getElementById("deliv-sending-note");

      if (titleEl) titleEl.textContent = modalTitle || "Sending Message";
      if (subEl) subEl.textContent = modalSub || "Preparing CRM delivery...";
      if (labelEl) labelEl.textContent = initialStepLabel || "Checking safety rules & message...";
      if (pctEl) pctEl.textContent = "10%";
      if (barEl) {
        barEl.style.width = "10%";
        barEl.classList.remove("is-success", "is-error");
      }
      if (resBox) {
        resBox.hidden = true;
        resBox.classList.remove("is-success", "is-error");
        resBox.innerHTML = "";
      }
      if (closeX) closeX.disabled = true;
      if (doneBtn) doneBtn.hidden = true;
      if (retryBtn) retryBtn.hidden = true;
      if (connectBtn) connectBtn.hidden = true;
      if (noteEl) noteEl.hidden = false;
      updateDeliveryStepUi("validate", "running");
      modal.hidden = false;

      const finishWithError = (errPayload) => {
        deliveryInFlight = false;
        if (closeX) closeX.disabled = false;
        if (noteEl) noteEl.hidden = true;
        if (doneBtn) {
          doneBtn.hidden = false;
          doneBtn.className = "secondary-btn";
          doneBtn.textContent = "Close";
        }
        const pct = Number(errPayload.progress || 50);
        if (pctEl) pctEl.textContent = `${pct}%`;
        if (barEl) {
          barEl.style.width = `${pct}%`;
          barEl.classList.remove("is-success");
          barEl.classList.add("is-error");
        }
        if (labelEl) labelEl.textContent = errPayload.title || "Could not send message";
        updateDeliveryStepUi(errPayload.step || "channel_check", "error");
        if (resBox) {
          resBox.hidden = false;
          resBox.classList.remove("is-success");
          resBox.classList.add("is-error");
          resBox.innerHTML = `
            <strong>${escapeHtml(errPayload.title || "Could not send message")}</strong>
            <div style="margin-top:4px;">${escapeHtml(errPayload.message || "Please check your CRM connection and try again.")}</div>
          `;
        }
        const safeConnectHref = safeUrl(errPayload.action_url);
        if (connectBtn && safeConnectHref) {
          connectBtn.href = safeConnectHref;
          connectBtn.textContent = errPayload.action_label || "Connect Channel in CRM";
          connectBtn.hidden = false;
        }
        if (retryBtn) retryBtn.hidden = !errPayload.retryable;
      };

      try {
        const headers = { "Content-Type": "application/json" };
        const token = readSavedToken();
        if (token) headers.Authorization = "Bearer " + token;
        const res = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify(payload || {})
        });
        if (!res.ok || !res.body) {
          const errJson = await res.json().catch(() => ({}));
          finishWithError({
            title: "Unable to Send Message",
            message: errJson.detail || "Something went wrong while sending your message. Please try again.",
            retryable: res.status >= 500,
            step: "validate",
            progress: 20
          });
          return;
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buf = "";
        let sawTerminal = false;
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const lines = buf.split("\n");
          buf = lines.pop() || "";
          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            let ev = null;
            try { ev = JSON.parse(line.slice(6)); } catch (_e) { continue; }
            if (ev.type === "progress") {
              const pct = Number(ev.progress || 0);
              if (pctEl) pctEl.textContent = `${pct}%`;
              if (barEl) barEl.style.width = `${pct}%`;
              if (labelEl) labelEl.textContent = ev.label || "Sending...";
              updateDeliveryStepUi(ev.step || "validate", "running");
            } else if (ev.type === "error") {
              sawTerminal = true;
              finishWithError(ev);
            } else if (ev.type === "done") {
              sawTerminal = true;
              deliveryInFlight = false;
              if (closeX) closeX.disabled = false;
              if (noteEl) noteEl.hidden = true;
              if (pctEl) pctEl.textContent = "100%";
              if (barEl) {
                barEl.style.width = "100%";
                barEl.classList.remove("is-error");
                barEl.classList.add("is-success");
              }
              if (labelEl) labelEl.textContent = ev.label || "Message Sent Successfully!";
              updateDeliveryStepUi("dispatch", "done");
              if (resBox) {
                resBox.hidden = false;
                resBox.classList.remove("is-error");
                resBox.classList.add("is-success");
                resBox.innerHTML = `
                  <strong>Message Sent Successfully!</strong>
                  <div style="margin-top:4px;">Delivered to <strong>${escapeHtml(ev.recipient || recipientFallback || "")}</strong> via CRM ${escapeHtml(ev.channel === "email" ? "Gmail / Email" : "WhatsApp")}${ev.from_account ? ` (${escapeHtml(ev.from_account)})` : ""}.</div>
                  ${ev.provider_message_id ? `<div class="hint" style="margin-top:4px;color:#065f46;">Reference ID: ${escapeHtml(ev.provider_message_id)}</div>` : ""}
                `;
              }
              if (doneBtn) {
                doneBtn.hidden = false;
                doneBtn.className = "success-btn";
                doneBtn.textContent = "Done";
              }
              await refresh();
              const latest = ev.item || inbox.find((r) => Number(r.id) === Number(itemId));
              if (typeof onDelivered === "function") await onDelivered(latest);
            }
          }
        }
        if (!sawTerminal) {
          finishWithError({
            title: "Connection Closed Unexpectedly",
            message: "Delivery status stream ended before confirmation. Check CRM Delivery Log before retrying.",
            retryable: true,
            step: "dispatch",
            progress: 80
          });
        }
      } catch (err) {
        finishWithError({
          title: "Network Error",
          message: "Could not reach Wesal.ai backend while sending.",
          detail: (err && err.message) || "",
          retryable: true,
          step: "dispatch",
          progress: 50
        });
      }
    }

    async function sendInboxReplyWithProgress(itemId, draftText, onDelivered) {
      const item = inbox.find((r) => Number(r.id) === Number(itemId)) || {};
      const chLabel = channelName(item.channel || "whatsapp");
      return runCrmDeliveryStream({
        mode: "inbox",
        itemId,
        url: `/api/inbox/${encodeURIComponent(itemId)}/send-stream`,
        fallbackJsonUrl: `/api/inbox/${encodeURIComponent(itemId)}/send`,
        payload: { draft: draftText || "" },
        modalTitle: `Sending ${chLabel} Reply`,
        modalSub: `To ${item.sender || "Customer"}${item.handle ? ` (${item.handle})` : ""}`,
        initialStepLabel: "Checking safety rules & reply draft...",
        recipientFallback: item.handle || "",
        onDelivered,
      });
    }

    async function sendReferralOutreachWithProgress({
      itemId,
      prospectIndex = 0,
      channel = "email",
      bodyText = "",
      subject = "",
      recipientName = "Referred Client",
      recipientHandle = "",
      onDelivered,
    }) {
      const isWa = String(channel || "").toLowerCase() === "whatsapp";
      const chLabel = isWa ? "WhatsApp" : "Gmail / Email";
      return runCrmDeliveryStream({
        mode: "referral",
        itemId,
        url: `/api/inbox/${encodeURIComponent(itemId)}/send-referral-outreach-stream`,
        payload: {
          prospect_index: Number(prospectIndex || 0),
          channel: isWa ? "whatsapp" : "email",
          body: (bodyText || "").trim() || null,
          subject: (subject || "").trim() || null,
        },
        modalTitle: `Sending Client Intro via CRM ${chLabel}`,
        modalSub: `To ${recipientName || "Referred Client"}${recipientHandle ? ` (${recipientHandle})` : ""}`,
        initialStepLabel: `Checking safety rules & ${chLabel} intro draft...`,
        recipientFallback: recipientHandle || "",
        onDelivered,
      });
    }

    if (document.getElementById("deliv-modal-close")) {
      document.getElementById("deliv-modal-close").addEventListener("click", closeDeliveryModal);
    }
    if (document.getElementById("deliv-done-btn")) {
      document.getElementById("deliv-done-btn").addEventListener("click", closeDeliveryModal);
    }
    if (document.getElementById("deliv-retry-btn")) {
      document.getElementById("deliv-retry-btn").addEventListener("click", async () => {
        if (!lastDeliveryAttempt || deliveryInFlight) return;
        await runCrmDeliveryStream(lastDeliveryAttempt.opts);
      });
    }
    if (document.getElementById("inbox-drawer-close")) {
      document.getElementById("inbox-drawer-close").addEventListener("click", closeInboxDrawer);
    }
    if (document.getElementById("toggle-log-modal")) {
      document.getElementById("toggle-log-modal").addEventListener("click", () => {
        const wrap = document.getElementById("inbox-manual-wrap");
        if (wrap) wrap.hidden = !wrap.hidden;
      });
    }
    if (document.getElementById("close-log-modal")) {
      document.getElementById("close-log-modal").addEventListener("click", () => {
        const wrap = document.getElementById("inbox-manual-wrap");
        if (wrap) wrap.hidden = true;
      });
    }
    el("inbox-filters").addEventListener("click", (event) => {
      const button = event.target.closest("[data-inbox-filter]");
      if (!button) return;
      inboxFilter = button.dataset.inboxFilter || "all";
      inboxPage = 1;
      document.querySelectorAll("[data-inbox-filter]").forEach((item) => item.classList.toggle("on", item === button));
      renderInbox();
    });
    if (document.getElementById("inbox-priority-pills")) {
      document.getElementById("inbox-priority-pills").addEventListener("click", (event) => {
        const btn = event.target.closest("[data-inbox-priority]");
        if (!btn) return;
        inboxPriorityFilter = btn.dataset.inboxPriority || "all";
        inboxPage = 1;
        document.querySelectorAll("[data-inbox-priority]").forEach((b) => b.classList.toggle("on", b === btn));
        renderInbox();
      });
    }
    if (document.getElementById("inbox-channel-filter")) {
      document.getElementById("inbox-channel-filter").addEventListener("change", (event) => {
        inboxChannelFilter = event.target.value || "all";
        inboxPage = 1;
        renderInbox();
      });
    }
    if (document.getElementById("inbox-identity-filter")) {
      document.getElementById("inbox-identity-filter").addEventListener("change", (event) => {
        inboxIdentityFilter = event.target.value || "all";
        inboxPage = 1;
        renderInbox();
      });
    }
    el("inbox-search").addEventListener("input", () => {
      inboxPage = 1;
      renderInbox();
    });
    if (document.getElementById("inbox-sort")) {
      document.getElementById("inbox-sort").addEventListener("change", (event) => {
        inboxSort = event.target.value || "priority";
        inboxPage = 1;
        renderInbox();
      });
    }
    window.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        if (document.getElementById("inbox-right-panel") && !document.getElementById("inbox-right-panel").hidden) {
          closeInboxDrawer();
        }
        if (document.getElementById("approval-right-panel") && !document.getElementById("approval-right-panel").hidden) {
          closeApprovalDrawer();
        }
      }
    });

    if (document.getElementById("people-channel-filter")) {
      document.getElementById("people-channel-filter").addEventListener("change", (event) => {
        peopleChannelFilter = event.target.value || "all";
        peoplePage = 1;
        quietPage = 1;
        renderPeople();
      });
    }
    if (document.getElementById("people-reply-filter")) {
      document.getElementById("people-reply-filter").addEventListener("change", (event) => {
        peopleReplyFilter = event.target.value || "all";
        peoplePage = 1;
        quietPage = 1;
        renderPeople();
      });
    }
    if (document.getElementById("people-search")) {
      document.getElementById("people-search").addEventListener("input", (event) => {
        peopleSearchTerm = event.target.value || "";
        peoplePage = 1;
        quietPage = 1;
        renderPeople();
      });
    }
    if (document.getElementById("crm-dir-status")) {
      document.getElementById("crm-dir-status").addEventListener("change", (event) => {
        crmDirStatus = event.target.value || "";
        crmDirPage = 1;
        loadCrmDirectory();
      });
    }
    if (document.getElementById("crm-dir-search")) {
      document.getElementById("crm-dir-search").addEventListener("input", (event) => {
        crmDirSearch = event.target.value || "";
        crmDirPage = 1;
        if (crmDirSearchTimer) clearTimeout(crmDirSearchTimer);
        crmDirSearchTimer = setTimeout(() => loadCrmDirectory(), 220);
      });
    }
    if (document.getElementById("crm-dir-refresh")) {
      document.getElementById("crm-dir-refresh").addEventListener("click", () => loadCrmDirectory());
    }
    if (document.getElementById("crm-dir-list")) {
      document.getElementById("crm-dir-list").addEventListener("click", async (event) => {
        const allowBtn = event.target.closest(".js-crm-allow-contact, .js-crm-mute-contact");
        if (!allowBtn) return;
        allowBtn.disabled = true;
        const role = allowBtn.classList.contains("js-crm-mute-contact") ? "operational" : "business";
        try {
          await postJson("/api/contacts", {
            name: allowBtn.dataset.name || "Customer",
            handle: allowBtn.dataset.handle || "",
            channel: allowBtn.dataset.channel || "whatsapp",
            role,
            auto_reply: false,
            reply_days: 0
          });
          showSaved(role === "operational" ? "Added to silent operational list." : "Customer added to Approved Contacts.");
          await refresh();
        } catch (err) {
          showError(err.message);
          allowBtn.disabled = false;
        }
      });
    }

    if (document.getElementById("leads-stage-filter")) {
      document.getElementById("leads-stage-filter").addEventListener("change", (event) => {
        leadsStageFilter = event.target.value || "all";
        leadsPage = 1;
        renderLeads();
      });
    }
    if (document.getElementById("leads-channel-filter")) {
      document.getElementById("leads-channel-filter").addEventListener("change", (event) => {
        leadsChannelFilter = event.target.value || "all";
        leadsPage = 1;
        renderLeads();
      });
    }
    if (document.getElementById("leads-search")) {
      document.getElementById("leads-search").addEventListener("input", (event) => {
        leadsSearchTerm = event.target.value || "";
        leadsPage = 1;
        renderLeads();
      });
    }

    search.addEventListener("input", () => {
      const qVal = search.value || "";
      const activeSearchMap = {
        cases: "cases-search",
        monitoring: "sla-search",
        exceptions: "exc-search",
        inbox: "inbox-search",
        leads: "leads-search",
        approval: "approval-search",
      };
      const targetId = activeSearchMap[moduleName];
      const targetInput = targetId ? document.getElementById(targetId) : null;
      if (targetInput && targetInput !== search) {
        targetInput.value = qVal;
        targetInput.dispatchEvent(new Event("input", { bubbles: true }));
      }
      alogPage = 1;
      loadActivityLog();
    });
    el("clear").addEventListener("click", async () => {
      if (!window.confirm("Clear all activity logs? This cannot be undone.")) return;
      const headers = {};
      const token = readSavedToken();
      if (token) headers.Authorization = "Bearer " + token;
      const response = await fetch("/api/admin/log", { method: "DELETE", headers });
      if (!response.ok) {
        showError("Could not clear the log.");
        return;
      }
      alogPage = 1;
      await refresh();
      if (activeAccount && activeAccount.auth_mode === "crm") {
        loadCopilotHistory();
      }
    });
    el("clear-memory").addEventListener("click", async () => {
      if (!window.confirm("Delete all saved draft history? This cannot be undone.")) return;
      const tok = readSavedToken();
      const response = await fetch("/api/admin/audit", {
        method: "DELETE",
        headers: tok ? { Authorization: "Bearer " + tok } : {}
      });
      if (!response.ok) {
        showError("Could not delete saved drafts.");
        return;
      }
      await refresh();
    });
    let crmChannelConnectUrls = { email: "", whatsapp: "" };
    el("gmail-connect").addEventListener("click", () => {
      const target = safeUrl(crmChannelConnectUrls.email);
      if (target) {
        window.open(target, "_blank", "noopener,noreferrer");
        return;
      }
      showSaved("Open CRM Settings -> Integrations to connect Gmail safely with your company account.");
    });
    el("whatsapp-connect").addEventListener("click", () => {
      const target = safeUrl(crmChannelConnectUrls.whatsapp);
      if (target) {
        window.open(target, "_blank", "noopener,noreferrer");
        return;
      }
      showSaved("Open CRM Settings -> Integrations to connect your company WhatsApp Business number.");
    });

    const board = document.querySelector(".board");
    const pageTitles = {
      home: "Main Dashboard",
      inbox: "AI Inbox",
      followups: "WhatsApp Follow-Ups",
      appointments: "Appointments & 1-2-1s",
      pitch: "30-Sec Pitch",
      videos: "Daily Gita Videos",
      approval: "Approvals Center",
      monitoring: "SLA Monitoring",
      exceptions: "Exception Recovery",
      channels: "Gmail & WhatsApp",
      rules: "Safety Rules",
      brain: "Memory & Drafts",
      security: "Security & Emergency Stop",
      devices: "Connected Channels",
      health: "System Status",
      people: "Approved Contacts",
      leads: "Leads Board",
      cases: "Cases & PO Checker",
      work: "Tasks & Documents",
      desk: "Command Desk",
      guide: "User Guide",
      profile: "Account & Profile",
      reports: "Referrals, Training & Reports",
      stop: "Emergency Stop",
      gmail: "Gmail",
      whatsapp: "WhatsApp",
      alerts: "Alerts",
    };
    function pathFor(screen) {
      return screen === "home" ? "/admin" : `/admin/${screen}`;
    }
    function screenFromPath() {
      const page = location.pathname.split("/").filter(Boolean)[1] || "home";
      return pageTitles[page] ? page : "home";
    }
    const SECONDARY_SCREENS = new Set([
      "monitoring", "exceptions", "leads", "work",
      "people", "channels", "rules", "brain", "security", "health",
    ]);
    function setMoreToolsExpanded(expanded, persist = false) {
      const grp = el("side-more-group");
      const btn = el("side-more-toggle");
      const lbl = el("side-more-label");
      if (!grp || !btn) return;
      grp.hidden = !expanded;
      btn.setAttribute("aria-expanded", expanded ? "true" : "false");
      if (lbl) lbl.textContent = expanded ? "Hide Extra Tools" : "More Tools (10)";
      if (persist) {
        try { localStorage.setItem("wesal_sidebar_more_open", expanded ? "1" : "0"); } catch {}
      }
    }
    if (el("side-more-toggle")) {
      let savedMore = false;
      try { savedMore = localStorage.getItem("wesal_sidebar_more_open") === "1"; } catch {}
      setMoreToolsExpanded(savedMore, false);
      el("side-more-toggle").addEventListener("click", () => {
        const grp = el("side-more-group");
        setMoreToolsExpanded(Boolean(grp && grp.hidden), true);
      });
    }

    let isPageUnloading = false;
    window.addEventListener("beforeunload", () => { isPageUnloading = true; });
    window.addEventListener("pagehide", () => { isPageUnloading = true; });

    const _wsSyncState = {
      activeIds: new Set(),
      nextSeq: 1,
      pct: 0,
      trickleTimer: null,
      slowTimer: null,
      hideTimer: null,
      baseLabel: "Syncing with CRM..."
    };

    function syncLabelForUrl(url) {
      const u = String(url || "").toLowerCase();
      if (u.includes("/api/account/me")) return "Verifying CRM workspace...";
      if (u.includes("/api/v1/crm/leads")) return "Syncing live leads from CRM...";
      if (u.includes("/api/v1/crm/appointments")) return "Syncing appointments & calendar...";
      if (u.includes("/api/v1/crm/followups")) return "Syncing WhatsApp follow-ups...";
      if (u.includes("/api/v1/crm/cases")) return "Syncing CRM cases & PO checker...";
      if (u.includes("/api/v1/crm/approvals")) return "Syncing approvals queue...";
      if (u.includes("/api/v1/crm/reports") || u.includes("/monitoring")) return "Syncing CRM analytics & reports...";
      if (u.includes("/api/v1/crm/pitch")) return "Loading 30-sec pitch studio...";
      if (u.includes("/api/v1/crm/videos")) return "Loading daily video studio...";
      if (u.includes("/api/inbox")) return "Syncing messages with CRM...";
      if (u.includes("/api/v1/crm/people") || u.includes("/directory")) return "Syncing CRM directory...";
      if (u.includes("/api/v1/connection")) return "Checking CRM link status...";
      return "Syncing with CRM...";
    }

    function _renderGlobalSyncUi(mode, labelText, pctVal) {
      const bar = el("ws-global-progress");
      const fill = el("ws-global-progress-fill");
      const pill = el("ws-global-sync-pill");
      const lbl = el("ws-global-sync-label");
      const pct = el("ws-global-sync-pct");
      const clamped = Math.max(0, Math.min(100, Math.round(Number(pctVal || 0))));
      if (bar) {
        bar.classList.toggle("is-active", mode !== "hide");
        bar.classList.toggle("is-done", mode === "done");
        bar.classList.toggle("is-warn", mode === "warn");
      }
      if (fill) fill.style.width = `${clamped}%`;
      if (pill) {
        if (mode === "hide") {
          pill.classList.remove("is-visible", "is-done", "is-warn");
          pill.hidden = true;
        } else {
          pill.hidden = false;
          pill.classList.add("is-visible");
          pill.classList.toggle("is-done", mode === "done");
          pill.classList.toggle("is-warn", mode === "warn");
        }
      }
      if (lbl && labelText) lbl.textContent = labelText;
      if (pct) pct.textContent = `${clamped}%`;
    }

    function beginGlobalSync(labelText = "Syncing with CRM...", minPct = 24) {
      if (isPageUnloading) return 0;
      if (_wsSyncState.hideTimer) {
        clearTimeout(_wsSyncState.hideTimer);
        _wsSyncState.hideTimer = null;
      }
      const syncId = _wsSyncState.nextSeq++;
      _wsSyncState.activeIds.add(syncId);
      _wsSyncState.baseLabel = labelText || _wsSyncState.baseLabel || "Syncing with CRM...";
      if (_wsSyncState.pct < minPct || _wsSyncState.activeIds.size === 1) {
        _wsSyncState.pct = Math.max(_wsSyncState.pct, minPct);
      } else {
        _wsSyncState.pct = Math.min(84, _wsSyncState.pct + 8);
      }
      _renderGlobalSyncUi("active", _wsSyncState.baseLabel, _wsSyncState.pct);
      if (!_wsSyncState.trickleTimer) {
        _wsSyncState.trickleTimer = setInterval(() => {
          if (_wsSyncState.activeIds.size === 0) return;
          if (_wsSyncState.pct < 88) {
            const step = _wsSyncState.pct < 55 ? 6 : _wsSyncState.pct < 75 ? 3 : 1.5;
            _wsSyncState.pct = Math.min(89, _wsSyncState.pct + step);
            _renderGlobalSyncUi("active", _wsSyncState.baseLabel, _wsSyncState.pct);
          }
        }, 320);
      }
      if (_wsSyncState.slowTimer) clearTimeout(_wsSyncState.slowTimer);
      _wsSyncState.slowTimer = setTimeout(() => {
        if (_wsSyncState.activeIds.size > 0 && !isPageUnloading) {
          _renderGlobalSyncUi("warn", "CRM response taking longer — still syncing...", _wsSyncState.pct);
        }
      }, 4500);
      setTimeout(() => {
        if (_wsSyncState.activeIds.has(syncId)) {
          endGlobalSync(true, "Synced with CRM", syncId);
        }
      }, 28000);
      return syncId;
    }

    function setGlobalSyncWarn(message) {
      if (_wsSyncState.hideTimer) {
        clearTimeout(_wsSyncState.hideTimer);
        _wsSyncState.hideTimer = null;
      }
      _renderGlobalSyncUi("warn", message || "Reconnecting to CRM...", Math.max(35, _wsSyncState.pct));
    }

    function endGlobalSync(success = true, finalLabel = "", syncId = null) {
      if (syncId !== null && syncId !== undefined) {
        if (syncId === 0) return;
        _wsSyncState.activeIds.delete(syncId);
      } else if (_wsSyncState.activeIds.size > 0) {
        const firstId = _wsSyncState.activeIds.values().next().value;
        _wsSyncState.activeIds.delete(firstId);
      }
      if (_wsSyncState.activeIds.size > 0) {
        _wsSyncState.pct = Math.min(92, Math.max(_wsSyncState.pct, 48) + 10);
        _renderGlobalSyncUi("active", _wsSyncState.baseLabel, _wsSyncState.pct);
        return;
      }
      if (_wsSyncState.trickleTimer) {
        clearInterval(_wsSyncState.trickleTimer);
        _wsSyncState.trickleTimer = null;
      }
      if (_wsSyncState.slowTimer) {
        clearTimeout(_wsSyncState.slowTimer);
        _wsSyncState.slowTimer = null;
      }
      _wsSyncState.pct = 100;
      const doneText = finalLabel || (success ? "Synced with CRM" : "Sync completed with warnings");
      _renderGlobalSyncUi(success ? "done" : "warn", doneText, 100);
      _wsSyncState.hideTimer = setTimeout(() => {
        if (_wsSyncState.activeIds.size > 0) return;
        _wsSyncState.pct = 0;
        _renderGlobalSyncUi("hide", "", 0);
      }, success ? 650 : 1600);
    }

    function resetGlobalSync() {
      _wsSyncState.activeIds.clear();
      _wsSyncState.pct = 0;
      if (_wsSyncState.trickleTimer) { clearInterval(_wsSyncState.trickleTimer); _wsSyncState.trickleTimer = null; }
      if (_wsSyncState.slowTimer) { clearTimeout(_wsSyncState.slowTimer); _wsSyncState.slowTimer = null; }
      if (_wsSyncState.hideTimer) { clearTimeout(_wsSyncState.hideTimer); _wsSyncState.hideTimer = null; }
      _renderGlobalSyncUi("hide", "", 0);
    }

    function runModuleLoaders(targetScreen) {
      if (!readSavedToken() || !activeAccount) return;
      const pageLabel = pageTitles[targetScreen] || "Workspace";
      const loaderSyncId = beginGlobalSync(`Loading ${pageLabel} · Syncing with CRM...`, 40);
      try {
        if (targetScreen === "home") { loadMyDaySummary(); loadDashboardLiveOverview(); loadSelfFixDiagnostics(); }
        if (targetScreen === "cases") { loadCases(); loadCompanyTemplates().catch(() => {}); }
        if (targetScreen === "inbox" || targetScreen === "gmail") {
          loadCompanyTemplates().catch(() => {});
          if (typeof triggerAutoEmailSyncOnOpen === "function") triggerAutoEmailSyncOnOpen();
        }
        if (targetScreen === "monitoring") loadSlaMonitoring();
        if (targetScreen === "exceptions") loadExceptionsQueue();
        if (targetScreen === "rules") loadAutomationPolicies();
        if (targetScreen === "reports") {
          loadReferralReportingWorkspace();
          loadBusinessMetrics();
          loadDailyDigest();
          loadReportsCrmFeed();
        }
        if (targetScreen === "people") loadCrmDirectory();
        if (targetScreen === "leads") loadCrmLeadsBoard();
        if (targetScreen === "followups") loadFollowupSheet();
        if (targetScreen === "appointments") loadAppointmentsTracker();
        if (targetScreen === "pitch") loadPitchWorkspace();
        if (targetScreen === "videos") loadVideoWorkspace();
        if (targetScreen === "work") loadCrmWorkHub();
        if (targetScreen === "channels") loadCrmChannelsScreen();
        if (targetScreen === "brain") loadBrainScreen();
        if (targetScreen === "security") loadSecurityScreen();
        if (targetScreen === "health") loadHealthScreen();
      } finally {
        setTimeout(() => endGlobalSync(true, `${pageLabel} synced`, loaderSyncId), 220);
      }
    }

    function openScreen(screen, push = true) {
      if (!pageTitles[screen]) screen = "home";
      moduleName = screen;
      if (SECONDARY_SCREENS.has(screen)) setMoreToolsExpanded(true, false);
      document.querySelectorAll(".nav, .who, .head-who, .mobile-bottom-dock a").forEach((item) => {
        item.classList.toggle("active", item.dataset.screen === screen);
      });
      if (screen === "home") board.removeAttribute("data-screen");
      else board.dataset.screen = screen;
      document.title = `Wesal.ai · ${pageTitles[screen]}`;
      const appShell = el("app-shell");
      if (appShell) appShell.classList.remove("is-mobile-nav-open");
      const path = pathFor(screen);
      if (push && location.pathname !== path) {
        const nextTitle = pageTitles[screen] || "Workspace";
        try { sessionStorage.setItem("wesal_nav_target", nextTitle); } catch (_e) {}
        beginGlobalSync(`Opening ${nextTitle} · Syncing with CRM...`, 26);
        isPageUnloading = true;
        location.assign(path);
        return;
      }
      if (screen === "desk" || screen === "stop") el("text").focus();
      if (screen !== "videos" && typeof stopVideoCameraTracks === "function") stopVideoCameraTracks();
      runModuleLoaders(screen);
      renderInbox();
    }
    document.querySelectorAll("[data-screen], [data-jump]").forEach((link) => {
      link.addEventListener("click", (event) => {
        const screen = link.dataset.screen || link.dataset.jump;
        if (!screen || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        openScreen(screen);
      });
    });
    if (el("focus-talk")) el("focus-talk").addEventListener("click", () => openScreen("desk"));
    window.addEventListener("popstate", () => openScreen(screenFromPath(), false));
    openScreen(screenFromPath(), false);
    async function setMode(mode) {
      await postJson("/api/control", { reply_mode: mode, emergency_stop: emergencyOn });
      await refresh();
    }
    el("rule-approval").addEventListener("click", () => setMode("approval").catch((error) => showError(error.message)));
    el("rule-auto").addEventListener("click", () => setMode("auto").catch((error) => showError(error.message)));

    function paintClock() {
      const now = new Date();
      el("clock-date").textContent = now.toLocaleDateString(undefined, {
        weekday: "long", day: "numeric", month: "short"
      });
      el("clock-time").textContent = now.toLocaleTimeString(undefined, {
        hour: "numeric", minute: "2-digit"
      });
    }
    paintClock();
    setInterval(paintClock, 30000);

    let poll = null;
    function readSavedToken() {
      return (
        localStorage.getItem(tokenKey) ||
        sessionStorage.getItem(tokenKey) ||
        localStorage.getItem(legacyTokenKey) ||
        sessionStorage.getItem(legacyTokenKey)
      );
    }
    function paintAccount(account) {
      activeAccount = account;
      const name = (account.name || "Account").trim();
      const email = account.email || "";
      const companyName = account.company_name || (account.auth_mode === "crm" ? "CRM Workspace" : "Wesal.ai Standalone");
      const roleName = account.role_name || "Workspace Owner";
      const mark = (name[0] || "W").toUpperCase();
      el("profile-avatar").textContent = mark;
      el("head-mark").textContent = mark;
      el("head-name").textContent = name;
      el("head-email").textContent = email;
      el("side-mark").textContent = mark;
      el("side-name").textContent = name;
      if (el("side-company")) {
        el("side-company").textContent = `${companyName} · ${roleName}`;
      }
      el("welcome-name").textContent = name;
      if (el("dash-breadcrumb-org")) {
        el("dash-breadcrumb-org").textContent = companyName;
      }
      if (el("dash-org-badge")) {
        el("dash-org-badge").textContent = `${companyName} · Wesal.ai Agent`;
      }
      if (el("dash-org-name")) {
        el("dash-org-name").textContent = companyName;
      }
      if (el("dash-user-name")) {
        el("dash-user-name").textContent = name;
      }
      if (el("dash-role-name")) {
        el("dash-role-name").textContent = roleName;
      }
      el("session-line").textContent = `${name} (${roleName}) · ${companyName} · ${email}`;
      el("profile-heading").textContent = name;
      el("profile-mail").textContent = email;
      el("profile-detail-name").textContent = name;
      el("profile-detail-email").textContent = email;
      if (el("profile-detail-workspace")) {
        el("profile-detail-workspace").textContent = companyName;
      }
      if (el("profile-detail-role")) {
        el("profile-detail-role").textContent = account.auth_mode === "crm" ? `${roleName} (CRM Synced)` : roleName;
      }
    }
    async function loadProfile(prefetchedAccount = null) {
      const token = readSavedToken();
      if (!token) return;
      let accountData = prefetchedAccount;
      if (!accountData) {
        try {
          const response = await fetch("/api/account/me", { headers: { Authorization: "Bearer " + token } });
          if (response.status === 401) {
            localStorage.removeItem(tokenKey);
            sessionStorage.removeItem(tokenKey);
            localStorage.removeItem(legacyTokenKey);
            sessionStorage.removeItem(legacyTokenKey);
            if (el("gate-error")) el("gate-error").textContent = "Your session expired. Please sign in to continue.";
            showGate();
            return;
          }
          if (!response.ok) return;
          accountData = await response.json().catch(() => null);
        } catch (_err) {
          return;
        }
      }
      if (!accountData) return;
      paintAccount(accountData);
      loadPendingCrmApprovals();
      loadTopNotifications().catch(() => {});
      runModuleLoaders(moduleName);
      const connRes = await fetch("/api/v1/connection/status", { headers: { Authorization: "Bearer " + token } }).catch(() => null);
      if (connRes && connRes.ok) {
        const conn = await connRes.json().catch(() => null);
        if (conn) {
          if (el("profile-detail-connection")) {
            el("profile-detail-connection").textContent = conn.connected
              ? `Connected (${conn.workspace_id || "CRM"}) · Active`
              : (conn.mode === "standalone" ? "Standalone Mode (No CRM Link)" : `Status: ${conn.status}`);
          }
          if (el("profile-detail-entitlement")) {
            const limitLabel = conn.monthly_run_limit ? ` · ${conn.monthly_run_limit} runs/mo` : "";
            el("profile-detail-entitlement").textContent = `${String(conn.plan_slug || "local").toUpperCase()} · ${(conn.selected_ai || "wesal_ai").replace("_", " ")}${limitLabel}`;
          }
          const q = conn.quota || {};
          if (document.getElementById("conn-quota-label")) {
            const usedM = Number(q.used_month || 0);
            const limM = Number(q.limit_month || conn.monthly_run_limit || 500);
            const usedT = Number(q.used_today || 0);
            const limT = Number(q.limit_today || 25);
            document.getElementById("conn-quota-label").textContent = `${usedM} of ${limM} monthly credits used`;
            if (document.getElementById("conn-daily-label")) {
              document.getElementById("conn-daily-label").textContent = `${usedT} of ${limT} used today`;
            }
            if (document.getElementById("conn-quota-bar")) {
              const pct = limM > 0 ? Math.min(100, Math.round((usedM / limM) * 100)) : 0;
              document.getElementById("conn-quota-bar").style.width = `${pct}%`;
            }
          }
          if (document.getElementById("conn-policy-status")) {
            const ps = String(conn.policy_status || "paused");
            document.getElementById("conn-policy-status").textContent = ps === "active" ? `Rules Active (v${conn.policy_version || 1})` : "Rules Paused";
            document.getElementById("conn-policy-status").className = `crm-pill ${ps === "active" ? "is-green" : "is-slate"}`;
          }
          if (document.getElementById("conn-emergency-toggle")) {
            const stopped = Boolean(conn.emergency_stop || emergencyOn);
            document.getElementById("conn-emergency-toggle").textContent = stopped
              ? "Resume Automation (Emergency Stop Is ON)"
              : "Pause All Automation (Emergency Stop)";
          }
        }
      }
      const copilotSection = document.getElementById("desk-copilot-section");
      const standaloneFeed = document.getElementById("desk-standalone-feed");
      const toolsTabBtn = document.getElementById("desk-tab-tools");
      if (copilotSection && activeAccount && activeAccount.auth_mode === "crm") {
        copilotSection.style.display = "block";
        if (standaloneFeed) standaloneFeed.style.display = "none";
        if (toolsTabBtn) toolsTabBtn.hidden = false;
        setActiveDeskTab(activeDeskTab);
        await loadCopilotHistory();
      } else if (copilotSection) {
        copilotSection.style.display = "none";
        if (standaloneFeed) standaloneFeed.style.display = "block";
        if (toolsTabBtn) toolsTabBtn.hidden = true;
        setActiveDeskTab(activeDeskTab === "tools" ? "chat" : activeDeskTab);
      }
      if (moduleName === "desk") {
        let pendingPrompt = "";
        try {
          pendingPrompt = (sessionStorage.getItem("wesal_pending_desk_prompt") || "").trim();
          if (pendingPrompt) sessionStorage.removeItem("wesal_pending_desk_prompt");
        } catch (_e) {}
        if (pendingPrompt) {
          window.__wesalSendingPendingPrompt = true;
          setTimeout(() => {
            sendText(pendingPrompt).catch((err) => showError((err && err.message) || "Could not send prompt."));
          }, 80);
        }
      }
    }

    // ---- Day 4 Cases & PO Checker ----

    function readinessClass(state) {
      const s = String(state || "").toLowerCase();
      if (s === "ready") return "is-ready";
      if (s === "blocked") return "is-blocked";
      if (s === "missing_information") return "is-missing";
      return "is-review";
    }

    function readinessLabel(state) {
      const s = String(state || "").toLowerCase();
      if (s === "ready") return "Ready";
      if (s === "blocked") return "Blocked";
      if (s === "missing_information") return "Missing Info";
      return "Needs Review";
    }

    function findingBadgeClass(status) {
      const s = String(status || "").toLowerCase();
      if (s === "matched") return "finding-badge-matched";
      if (s === "different") return "finding-badge-different";
      if (s === "missing") return "finding-badge-missing";
      return "finding-badge-uncertain";
    }

    async function casesApiFetch(url, options = {}) {
      const tok = readSavedToken();
      const forceRefresh = Boolean(options.forceRefresh);
      const trackSync = options.background !== true;
      const syncLabel = options.syncLabel || syncLabelForUrl(url);
      const syncId = trackSync ? beginGlobalSync(syncLabel, 32) : 0;
      const headers = new Headers(options.headers || {});
      if (tok) headers.set("Authorization", "Bearer " + tok);
      if (forceRefresh) headers.set("X-Bypass-Cache", "1");
      const timeoutMs = Number(options.timeoutMs || 35000);
      const controller = new AbortController();
      const timer = setTimeout(() => {
        try { controller.abort(); } catch (_e) {}
      }, timeoutMs);
      let res;
      let syncOk = true;
      try {
        try {
          res = await fetch(url, { ...options, headers, signal: options.signal || controller.signal });
        } catch (err) {
          syncOk = false;
          if (isPageUnloading) {
            throw new Error("Navigation in progress.");
          }
          if (err && err.name === "AbortError") {
            throw new Error("CRM sync took longer than expected. Please retry in a moment.");
          }
          throw new Error("Could not connect to Wesal.ai server. Please ensure the server is running and try again.");
        } finally {
          clearTimeout(timer);
        }
        const data = await res.json().catch(() => ({}));
        let errDetail = "";
        if (Array.isArray(data.detail)) {
          errDetail = data.detail.map((item) => (item && item.msg) || String(item || "")).filter(Boolean).join("; ");
        } else if (typeof data.detail === "string") {
          errDetail = data.detail;
        }
        if (res.status === 401) {
          syncOk = false;
          throw new Error(errDetail || "Your session expired. Please refresh or reconnect from CRM.");
        }
        if (!res.ok) {
          syncOk = false;
          throw new Error(errDetail || "Something went wrong. Please try again.");
        }
        return data;
      } finally {
        if (trackSync && syncId) endGlobalSync(syncOk, syncOk ? "Synced with CRM" : "CRM sync delayed", syncId);
      }
    }

    function updateCasesKpis() {
      const total = casesListData.length;
      let ready = 0;
      let blocked = 0;
      let review = 0;
      casesListData.forEach((c) => {
        const st = String((c.readiness && c.readiness.readiness) || c.status || "needs_review").toLowerCase();
        if (st === "ready") ready += 1;
        else if (st === "blocked" || st === "missing_information") blocked += 1;
        else review += 1;
      });
      if (document.getElementById("cases-kpi-total")) document.getElementById("cases-kpi-total").textContent = String(total);
      if (document.getElementById("cases-kpi-ready")) document.getElementById("cases-kpi-ready").textContent = String(ready);
      if (document.getElementById("cases-kpi-blocked")) document.getElementById("cases-kpi-blocked").textContent = String(blocked);
      if (document.getElementById("cases-kpi-review")) document.getElementById("cases-kpi-review").textContent = String(review);
    }

    function caseWorkflowBucket(c) {
      const wf = String(c.workflow_stage || "").toLowerCase();
      const hs = String(c.handoff_task_status || "").toLowerCase();
      if (wf === "completed" || hs === "completed") return "completed";
      if (c.handoff_task_id || c.order_id || wf === "waiting_handoff") return "handoff";
      if (wf.includes("waiting")) return "waiting_approval";
      return "check_only";
    }

    function renderCasesList() {
      const container = document.getElementById("cases-list");
      const countEl = document.getElementById("cases-count");
      if (countEl) countEl.textContent = String(casesListData.length);
      updateCasesKpis();
      const pillBox = document.getElementById("cases-filter-pills");
      if (pillBox) {
        const counts = {
          all: casesListData.length,
          blocked: casesListData.filter((c) => {
            const st = String((c.readiness && c.readiness.readiness) || c.status || "").toLowerCase();
            return st === "blocked" || st === "missing_information";
          }).length,
          needs_review: casesListData.filter((c) => String((c.readiness && c.readiness.readiness) || c.status || "needs_review").toLowerCase() === "needs_review").length,
          ready: casesListData.filter((c) => String((c.readiness && c.readiness.readiness) || c.status || "").toLowerCase() === "ready").length
        };
        const pillLabels = { all: "All", blocked: "Blocked", needs_review: "Needs Review", ready: "Ready" };
        pillBox.querySelectorAll("[data-case-filter]").forEach((btn) => {
          const k = btn.getAttribute("data-case-filter") || "all";
          btn.innerHTML = `${pillLabels[k] || k} <span class="ws-count-chip">${counts[k] || 0}</span>`;
        });
      }
      if (!container) return;
      const needle = casesSearchTerm.trim().toLowerCase();
      const filtered = casesListData.filter((c) => {
        const st = String((c.readiness && c.readiness.readiness) || c.status || "needs_review").toLowerCase();
        if (casesFilterStatus !== "all") {
          if (casesFilterStatus === "blocked" && st !== "blocked" && st !== "missing_information") return false;
          if (casesFilterStatus === "needs_review" && st !== "needs_review") return false;
          if (casesFilterStatus === "ready" && st !== "ready") return false;
        }
        if (casesChannelFilter !== "all" && String(c.channel || "manual_upload") !== casesChannelFilter) return false;
        if (casesStageFilter !== "all" && caseWorkflowBucket(c) !== casesStageFilter) return false;
        if (needle) {
          const hay = `${c.title || ""} ${c.sender_name || ""} ${c.sender_handle || ""} ${c.case_id || ""}`.toLowerCase();
          if (!hay.includes(needle)) return false;
        }
        return true;
      });
      const shownBadge = document.getElementById("cases-filtered-count-badge");
      if (shownBadge) shownBadge.textContent = `${filtered.length} shown`;
      if (!filtered.length) {
        container.innerHTML = '<p class="empty">No matching cases found. Try changing filters or upload a new PO above.</p>';
        renderPagerInto(document.getElementById("cases-pagination"), { total: 0 });
        return;
      }
      const paged = slicePage(filtered, casesPage, casesPageSize);
      casesPage = paged.page;
      container.innerHTML = paged.items
        .map((c) => {
          const cid = escapeHtml(c.case_id || "");
          const selected = c.case_id === selectedCaseId ? " is-selected" : "";
          const state = (c.readiness && c.readiness.readiness) || c.status || "needs_review";
          const channelLbl = escapeHtml(String(c.channel || "manual").replaceAll("_", " "));
          const title = escapeHtml(c.title || c.request_type || cid);
          const sender = escapeHtml(c.sender_name || c.sender_handle || "Customer");
          return `<button type="button" class="case-row-card${selected}" data-case-id="${cid}">
            <div class="case-row-top">
              <span class="case-row-title">${title}</span>
              <span class="case-status-pill ${readinessClass(state)}">${escapeHtml(readinessLabel(state))}</span>
            </div>
            <div class="case-row-meta">${channelLbl} &middot; ${sender}</div>
          </button>`;
        })
        .join("");
      renderPagerInto(document.getElementById("cases-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "cases",
        sizeOptions: [8, 15, 30],
        onPage: (next) => { casesPage = next; renderCasesList(); },
        onSize: (sz) => { casesPageSize = sz; casesPage = 1; renderCasesList(); }
      });
    }

    function readinessExplanation(state) {
      const s = String(state || "").toLowerCase();
      if (s === "ready") return "Ready to Proceed — Customer PO matches your CRM Quotation cleanly.";
      if (s === "blocked") return "Action Needed (Blocked) — Price or quantity does not match your CRM Quotation.";
      if (s === "missing_information") return "Missing Details — Some required PO fields (like date or payment terms) are missing.";
      return "Needs Human Review — Please confirm the matching CRM customer/quote or verify unclear details.";
    }

    function formatApprovalSummary(a) {
      const act = String(a && a.action ? a.action : "");
      const diff = (a && a.diff && typeof a.diff === "object") ? a.diff : {};
      if (act === "create_proforma_invoice") {
        const totals = diff.proposed_totals || {};
        const gt = totals.grand_total !== undefined ? `₹${Number(totals.grand_total).toLocaleString("en-IN")}` : "—";
        const qn = diff.quote_number ? `Quote ${diff.quote_number}` : "Linked Quote";
        const reuse = diff.existing_pi ? ` · Existing PI #${diff.existing_pi.pi_number || diff.existing_pi.id} will be reused` : "";
        return `${qn} · Total Amount (with GST): ${gt}${reuse}`;
      }
      if (act === "create_sales_order") {
        const pi = diff.pi_number ? `PI #${diff.pi_number}` : "Proforma Invoice";
        const po = diff.customer_po_ref ? `PO Ref: ${diff.customer_po_ref}` : "No PO ref";
        return `${pi} · ${po} · Payment status starts Pending`;
      }
      if (act === "approve_po_mismatch_override") {
        const list = Array.isArray(diff.discrepancies) ? diff.discrepancies : [];
        return list.length
          ? list.map((d) => `${d.label || d.field}: CRM ${d.crm_expected || "—"} vs PO ${d.po_actual || "—"}`).join(" | ")
          : "Customer PO has price or item differences that need Manager approval.";
      }
      if (act === "send_customer_reply" || act === "send_clarification") {
        const ch = String(diff.channel || "message").toUpperCase();
        const to = diff.to ? `To ${diff.to}` : "";
        const msg = diff.message || diff.proposed_message || "";
        return `${ch} ${to}${msg ? `: "${msg.slice(0, 140)}"` : ""}`.trim();
      }
      if (act === "enquiry_sales_ready") {
        const mode = diff.matched_lead_id ? `Update existing CRM Lead #${diff.matched_lead_id}` : "Create new CRM Lead";
        return `${mode} + create Sales follow-up task`;
      }
      return "";
    }

    function caseNextActionGuidance(c, linked, pendingApprovals, handoffStatus, canResume, canStartWorkflow) {
      if (c.is_supplier_po) {
        return "This looks like a Supplier/Vendor Purchase Order. Keep it in Purchasing — do not create a Customer Order here.";
      }
      if (!linked) {
        return "Step 1: Click Link Record above to confirm the right CRM customer or quotation first.";
      }
      if (pendingApprovals.length) {
        return "Next Step: Review the blue Approval box below and click Approve & Execute to save this step in CRM.";
      }
      if (canResume) {
        return "Order paused after saving your Proforma Invoice. Click Resume From Saved PI — no duplicate PI will be created.";
      }
      if (c.workflow_stage === "waiting_clarification_approval" || c.workflow_stage === "waiting_clarification_reply") {
        return "Waiting for customer clarification before preparing the quotation.";
      }
      if (c.handoff_task_id && handoffStatus !== "completed") {
        return handoffStatus === "pending"
          ? "Order saved! Next Step: Click Accept Handoff and then Mark Handoff Done once the team finishes."
          : "Team accepted this handoff. Next Step: Click Mark Handoff Done when fulfillment is complete.";
      }
      if (handoffStatus === "completed" || c.workflow_stage === "completed") {
        return "All done! Quote, Proforma Invoice, Sales Order, and Team Handoff are complete in CRM.";
      }
      if (canStartWorkflow) {
        return "Next Step: Click Start Order / Enquiry Workflow below to prepare the Proforma Invoice (or Lead update) for approval.";
      }
      return "Review the comparison table above or send a customer reply below.";
    }

    function isCurrencyFinding(fieldKey, actualVal) {
      const k = String(fieldKey || "").toLowerCase();
      if (["subtotal", "tax_amount", "grand_total", "total_amount", "rate", "unit_price", "price"].some((tok) => k.includes(tok))) {
        return true;
      }
      return /^\s*(?:₹|rs\.?|inr)/i.test(String(actualVal || ""));
    }

    function stripCurrencyFormatting(val) {
      const m = String(val || "").replace(/,/g, "").match(/-?\d+(?:\.\d+)?/);
      return m ? m[0] : "";
    }

    function approvalActionButtonLabel(action) {
      const act = String(action || "");
      if (act === "approve_po_mismatch_override") return "Approve Mismatch Override";
      if (act === "create_proforma_invoice") return "Approve & Create Proforma Invoice";
      if (act === "create_sales_order") return "Approve & Create Sales Order";
      if (act === "send_customer_reply" || act === "send_clarification") return "Approve & Send Reply";
      return "Approve & Execute";
    }

    function filterCaseFindingsList(findings) {
      const q = caseFindingsSearch.trim().toLowerCase();
      const statusRank = (f) => {
        const st = String(f.status || "").toLowerCase();
        if (st === "different" || st === "uncertain") return 0;
        if (st === "missing") return 1;
        return 2;
      };
      return (findings || [])
        .filter((f) => {
          const st = String(f.status || "").toLowerCase();
          if (caseFindingsFilter === "action" && st === "matched") return false;
          if (caseFindingsFilter === "matched" && st !== "matched") return false;
          if (q) {
            const hay = `${f.label || ""} ${f.field || ""} ${f.expected || ""} ${f.actual || ""} ${f.detail || ""}`.toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        })
        .map((f, idx) => ({ f, idx }))
        .sort((a, b) => (statusRank(a.f) - statusRank(b.f)) || (a.idx - b.idx))
        .map((x) => x.f);
    }

    async function loadCompanyTemplates() {
      if (!readSavedToken()) return;
      if (activeAccount && activeAccount.auth_mode !== "crm") return;
      try {
        const res = await casesApiFetch("/api/v1/crm/templates");
        if (res && Array.isArray(res.templates)) {
          companyTemplatesCache = res.templates;
          companyTemplatesCanEdit = Boolean(res.can_edit);
        }
      } catch (_e) {
        // Keep cached defaults seamlessly if unavailable
      }
    }

    async function loadCasePdfPreview(caseId) {
      if (activeCasePdfBlobUrl) {
        try { URL.revokeObjectURL(activeCasePdfBlobUrl); } catch (_e) {}
        activeCasePdfBlobUrl = "";
      }
      const frame = document.getElementById("case-pdf-frame");
      const openBtn = document.getElementById("case-pdf-open-btn");
      const statusEl = document.getElementById("case-pdf-status");
      const tok = readSavedToken();
      if (!frame || !tok || !caseId) return;
      if (statusEl) statusEl.textContent = "Loading uploaded PO PDF...";
      try {
        const res = await fetch(`/api/v1/crm/cases/${encodeURIComponent(caseId)}/document`, {
          headers: { Authorization: "Bearer " + tok },
        });
        if (!res.ok) throw new Error("PO PDF preview not available.");
        const blob = await res.blob();
        activeCasePdfBlobUrl = URL.createObjectURL(blob);
        frame.src = activeCasePdfBlobUrl;
        if (openBtn) {
          openBtn.href = activeCasePdfBlobUrl;
          openBtn.hidden = false;
        }
        if (statusEl) statusEl.textContent = "";
      } catch (_err) {
        if (statusEl) statusEl.textContent = "Could not load original PDF preview — text findings are still shown on the right.";
      }
    }

    function renderCaseFindingsRowsHtml(caseId, pageItems) {
      if (!pageItems.length) {
        return '<tr><td colspan="6" class="hint">No comparison rows match this filter or search.</td></tr>';
      }
      return pageItems
        .map((f) => {
          const fid = escapeHtml(f.finding_id || "");
          const ev = f.evidence && (f.evidence.page || f.evidence.line)
            ? `Page ${escapeHtml(String(f.evidence.page || 1))}, Line ${escapeHtml(String(f.evidence.line || 1))}`
            : "Text / System";
          const fieldKey = String(f.field || "");
          const stLow = String(f.status || "").toLowerCase();
          const canEdit = Boolean(fid) && !["document_readability", "quotation_link", "quotation_status"].includes(fieldKey);
          const currentActual = f.actual || "";
          const rawExpected = String(f.expected || "").trim();
          const isCurr = isCurrencyFinding(fieldKey, currentActual || rawExpected);
          const isQty = fieldKey.includes("_qty");
          const cleanNum = isCurr ? stripCurrencyFormatting(currentActual) : currentActual;
          const cleanExpectedVal = isCurr ? stripCurrencyFormatting(rawExpected) : rawExpected;
          const canQuickCopy = canEdit && stLow !== "matched" && Boolean(cleanExpectedVal) && !["—", "-", "as quoted"].includes(rawExpected.toLowerCase());
          const quickBtnHtml = canQuickCopy
            ? `<button type="button" class="case-quick-fix-btn js-quick-copy-quote" data-case-id="${escapeHtml(caseId)}" data-finding-id="${fid}" data-value="${escapeHtml(cleanExpectedVal)}" title="Copy CRM Quote value into this field">Use Quote Value</button>`
            : "";
          const editControlHtml = isCurr
            ? `<div class="js-currency-input-wrap"><span class="js-currency-symbol">₹</span><input type="number" step="0.01" min="0" class="js-finding-input" data-currency="1" value="${escapeHtml(cleanNum)}" placeholder="0.00" /></div>`
            : `<input type="${isQty ? "number" : "text"}"${isQty ? ' step="any" min="0"' : ""} class="js-finding-input" value="${escapeHtml(currentActual)}" style="padding:4px 6px;font-size:12px;border:1px solid #cbd5e1;border-radius:6px;max-width:140px;" />`;
          return `<tr class="fnd-row-card">
            <td class="fnd-cell-check"><strong>${escapeHtml(f.label || f.field || "")}</strong><div class="hint">${escapeHtml(f.detail || "")}</div></td>
            <td class="fnd-cell-crm" data-label="Your CRM Quotation"><small class="fnd-field-cap">Your CRM Quotation</small><div>${escapeHtml(f.expected || "—")}</div></td>
            <td class="fnd-cell-po" data-label="Customer / PO Value">
              <small class="fnd-field-cap">Customer / PO Value</small>
              <div class="js-finding-val">${escapeHtml(currentActual || "Missing")}</div>
              ${canEdit ? `<div class="js-finding-edit-row" style="display:none;margin-top:6px;gap:6px;align-items:center;flex-wrap:wrap;">
                ${editControlHtml}
                <button type="button" class="primary-btn js-save-finding" data-case-id="${escapeHtml(caseId)}" data-finding-id="${fid}" style="padding:4px 10px;font-size:11.5px;">Save</button>
              </div>` : ""}
            </td>
            <td class="fnd-cell-status" data-label="Result"><span class="${findingBadgeClass(f.status)}">${escapeHtml(f.status || "")}</span></td>
            <td class="fnd-cell-action">${canEdit ? `<button type="button" class="secondary-btn js-toggle-edit-finding" style="padding:4px 9px;font-size:11.5px;">Fix Value</button>${quickBtnHtml}` : ""}</td>
            <td class="fnd-cell-proof" data-label="Proof"><span class="hint">Source: ${ev}</span></td>
          </tr>`;
        })
        .join("");
    }

    function updateCaseFindingsTable() {
      if (!caseDetailPayload || !caseDetailPayload.case) return;
      const c = caseDetailPayload.case;
      const findings = Array.isArray(caseDetailPayload.findings) ? caseDetailPayload.findings : [];
      const tbody = document.getElementById("case-findings-tbody");
      const pager = document.getElementById("case-findings-pagination");
      const filtered = filterCaseFindingsList(findings);
      const paged = slicePage(filtered, caseFindingsPage, caseFindingsPageSize);
      caseFindingsPage = paged.page;
      if (tbody) tbody.innerHTML = renderCaseFindingsRowsHtml(c.case_id, paged.items);
      if (pager) {
        renderPagerInto(pager, {
          total: paged.total,
          page: paged.page,
          pageSize: paged.pageSize,
          totalPages: paged.totalPages,
          unitLabel: "checks",
          sizeOptions: [6, 10, 20],
          onPage: (next) => { caseFindingsPage = next; updateCaseFindingsTable(); },
          onSize: (sz) => { caseFindingsPageSize = sz; caseFindingsPage = 1; updateCaseFindingsTable(); }
        });
      }
    }

    function renderCaseDetail(payload) {
      const pane = document.getElementById("case-detail-pane");
      if (!pane) return;
      const c = (payload && payload.case) || {};
      if (!c.case_id) {
        caseDetailPayload = null;
        pane.innerHTML = '<div class="crm-card-body"><p class="empty">Step 2: Click any checked case on the left (or submit a new Customer PO) to see the live CRM quotation comparison, blockers, and readiness report here.</p></div>';
        return;
      }
      if (c.case_id !== selectedCaseId) {
        caseFindingsFilter = "all";
        caseFindingsSearch = "";
        caseFindingsPage = 1;
        caseMessagesPage = 1;
      }
      selectedCaseId = c.case_id;
      caseDetailPayload = payload;
      const findings = Array.isArray(payload.findings) ? payload.findings : [];
      const readinessObj = c.readiness || {};
      const state = readinessObj.readiness || c.status || "needs_review";
      const linked = c.linked_candidate || null;
      const candidates = Array.isArray(c.candidates) ? c.candidates : [];
      const nextSteps = Array.isArray(readinessObj.next_steps) ? readinessObj.next_steps : [];

      const linkedSummary = linked
        ? `${escapeHtml(String(linked.entity_type || "").toUpperCase())} ${escapeHtml(linked.ref_code || "#" + linked.entity_id)} (${escapeHtml(linked.customer_name || linked.customer_company || "CRM Match")})`
        : "Not linked yet — pick a match below";

      const candidateHtml = (!linked || c.ambiguous) && candidates.length
        ? `<div class="case-next-steps" style="background:#eff6ff;border-color:#bfdbfe;">
            <strong>Possible Matches in Your CRM Company &mdash; Click "Link Record" to Confirm:</strong>
            <div style="margin-top:8px;">
              ${candidates
                .map((cand) => {
                  const etype = escapeHtml(cand.entity_type || "");
                  const eid = escapeHtml(String(cand.entity_id || ""));
                  const label = escapeHtml(cand.ref_code || cand.customer_name || `${etype} #${eid}`);
                  const cname = escapeHtml(cand.customer_name || "");
                  const comp = escapeHtml(cand.customer_company || "");
                  const statusTxt = escapeHtml(cand.status || "");
                  const score = Number(cand.score || 0);
                  return `<div class="candidate-choice-card">
                    <div>
                      <strong>${label}</strong>${cname ? ` &mdash; ${cname}` : ""}${comp ? ` (${comp})` : ""}
                      <div class="hint">${escapeHtml(etype)} #${eid}${statusTxt ? ` &middot; ${statusTxt}` : ""} &middot; match score ${score}%</div>
                    </div>
                    <button type="button" class="primary-btn js-select-candidate" style="padding:6px 12px;font-size:12px;" data-case-id="${escapeHtml(c.case_id)}" data-entity-type="${etype}" data-entity-id="${eid}">Link Record</button>
                  </div>`;
                })
                .join("")}
            </div>
          </div>`
        : "";

      const stepsHtml = nextSteps.length
        ? `<div class="case-next-steps">
            <strong>What To Do Next</strong>
            <ul>${nextSteps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>
          </div>`
        : "";

      const fndAllCnt = findings.length;
      const fndActionCnt = findings.filter((f) => String(f.status || "").toLowerCase() !== "matched").length;
      const fndMatchCnt = findings.filter((f) => String(f.status || "").toLowerCase() === "matched").length;
      const filteredFindings = filterCaseFindingsList(findings);
      const pagedFindings = slicePage(filteredFindings, caseFindingsPage, caseFindingsPageSize);
      caseFindingsPage = pagedFindings.page;
      const rowsHtml = findings.length
        ? renderCaseFindingsRowsHtml(c.case_id, pagedFindings.items)
        : '<tr><td colspan="6" class="hint">No comparison findings recorded for this request yet.</td></tr>';

      const quoteRef = c.quote_number || (linked && linked.ref_code) || (c.quote_id ? `#${c.quote_id}` : "—");
      const piRef = c.pi_number || (c.pi_id ? `#${c.pi_id}` : "Not created yet");
      const ordRef = c.order_number || (c.order_id ? `#${c.order_id}` : "Not created yet");
      const handoffStatus = c.handoff_task_id ? (c.handoff_task_status || "pending") : "None yet";

      const approvals = Array.isArray(payload.approvals) ? payload.approvals : [];
      const pendingApprovals = approvals.filter((a) => String(a.decision || "").toLowerCase() === "pending");
      const messagesLog = Array.isArray(payload.messages) ? payload.messages : [];

      const canStartWorkflow = !c.is_supplier_po && (!c.workflow_stage || ["rejected", "waiting_clarification_reply"].includes(c.workflow_stage)) && !pendingApprovals.length;
      const canResume = Boolean(c.pi_id && !c.order_id && c.workflow_stage === "order_failed_resumable");
      const defaultReplyTo = escapeHtml(c.sender_handle || "");
      const defaultChannel = String(c.channel || "").includes("gmail") || String(c.channel || "").includes("email") ? "email" : "whatsapp";
      const nextGuideText = caseNextActionGuidance(c, linked, pendingApprovals, handoffStatus, canResume, canStartWorkflow);

      const pendingAction = pendingApprovals.length ? String(pendingApprovals[0].action || "") : "";
      const wfS1Cls = (c.workflow_stage && pendingAction !== "approve_po_mismatch_override") ? "is-done" : "is-current";
      const wfS2Cls = c.pi_id ? "is-done" : (pendingAction === "create_proforma_invoice" ? "is-current" : "");
      const wfS3Cls = c.order_id ? "is-done" : (pendingAction === "create_sales_order" || canResume ? "is-current" : "");
      const wfS4Cls = handoffStatus === "completed" ? "is-done" : (c.handoff_task_id ? "is-current" : "");
      const wfStepperHtml = `<div class="case-wf-stepper">
        <div class="case-wf-step ${wfS1Cls}"><span>Step 1</span><strong>${wfS1Cls === "is-done" ? "✓ Quote Checked" : (pendingAction === "approve_po_mismatch_override" ? "Manager Approval" : "Start Check")}</strong></div>
        <div class="case-wf-step ${wfS2Cls}"><span>Step 2</span><strong>${c.pi_id ? `✓ ${escapeHtml(piRef)}` : (pendingAction === "create_proforma_invoice" ? "Admin: Create PI" : "Proforma Invoice")}</strong></div>
        <div class="case-wf-step ${wfS3Cls}"><span>Step 3</span><strong>${c.order_id ? `✓ ${escapeHtml(ordRef)}` : (pendingAction === "create_sales_order" ? "Admin: Create Order" : "Sales Order")}</strong></div>
        <div class="case-wf-step ${wfS4Cls}"><span>Step 4</span><strong>${handoffStatus === "completed" ? "✓ Handoff Done" : (c.handoff_task_id ? "Finish Handoff" : "Team Handoff")}</strong></div>
      </div>`;

      const approvalCardsHtml = pendingApprovals.length
        ? pendingApprovals
            .map((a) => {
              const aid = escapeHtml(a.approval_id || "");
              const title = escapeHtml(a.title || a.action || "Approval Required");
              const roleReq = escapeHtml(String(a.eligible_role || "Admin").replaceAll("_", " "));
              const summaryTxt = escapeHtml(formatApprovalSummary(a));
              const btnLbl = escapeHtml(approvalActionButtonLabel(a.action));
              return `<div class="case-approval-card">
                <div class="case-approval-head">
                  <strong>${title}</strong>
                  <span class="case-status-pill is-review">Needs ${roleReq} Approval</span>
                </div>
                ${summaryTxt ? `<div class="hint" style="margin-bottom:8px;">${summaryTxt}</div>` : ""}
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                  <button type="button" class="primary-btn js-decide-approval" data-case-id="${escapeHtml(c.case_id)}" data-approval-id="${aid}" data-decision="approved" style="padding:5px 12px;font-size:12px;">${btnLbl}</button>
                  <button type="button" class="secondary-btn js-decide-approval" data-case-id="${escapeHtml(c.case_id)}" data-approval-id="${aid}" data-decision="rejected" style="padding:5px 12px;font-size:12px;">Reject</button>
                </div>
              </div>`;
            })
            .join("")
        : "";

      const handoffHtml = c.handoff_task_id
        ? `<div class="case-approval-card" style="border-left-color:#10b981;border-color:#a7f3d0;">
            <div class="case-approval-head">
              <strong>Team Handoff Task #${escapeHtml(String(c.handoff_task_id))}</strong>
              <span class="case-status-pill ${handoffStatus === "completed" ? "is-ready" : "is-missing"}">${escapeHtml(handoffStatus)}</span>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              ${handoffStatus === "pending" ? `<button type="button" class="secondary-btn js-handoff-status" data-case-id="${escapeHtml(c.case_id)}" data-task-id="${escapeHtml(String(c.handoff_task_id))}" data-status="accepted" style="padding:5px 10px;font-size:12px;">Accept Handoff</button>` : ""}
              ${handoffStatus !== "completed" ? `<button type="button" class="primary-btn js-handoff-status" data-case-id="${escapeHtml(c.case_id)}" data-task-id="${escapeHtml(String(c.handoff_task_id))}" data-status="completed" style="padding:5px 10px;font-size:12px;">Mark Handoff Done</button>` : '<span class="hint">Verified completed in CRM.</span>'}
            </div>
          </div>`
        : "";

      const pagedMsgs = slicePage(messagesLog, caseMessagesPage, 4);
      caseMessagesPage = pagedMsgs.page;
      const msgsHtml = messagesLog.length
        ? `<div style="margin-top:10px;">
            <strong style="font-size:12.5px;color:#0f172a;">Channel Delivery Log (${messagesLog.length})</strong>
            <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
              ${pagedMsgs.items.map((m) => `<div class="case-summary-stat" style="padding:7px 10px;">
                <small>${escapeHtml(String(m.channel || "").toUpperCase())} (${escapeHtml(m.direction || "")}) &middot; ${escapeHtml(m.delivery_status || "")}</small>
                <div style="font-size:12.5px;color:#0f172a;">${escapeHtml(m.body || "")}</div>
              </div>`).join("")}
            </div>
            <div id="case-msgs-pagination" class="alog-pagination" hidden></div>
          </div>`
        : "";

      const slaTimer = payload.sla_timer || null;
      const slaBadgeHtml = slaTimer
        ? `<span class="sla-timer-pill ${slaTimer.sla_state === "breached" ? "is-breached" : (slaTimer.sla_state === "warning" ? "is-warning" : "")}">${slaTimer.timer_kind === "waiting_customer" ? "Customer Wait" : "Internal Wait"}: ${escapeHtml(String(slaTimer.elapsed_business_minutes || 0))}m (${escapeHtml(slaTimer.sla_state || "on_track")})</span>`
        : "";
      const chImp = (c.change_impact && !c.change_impact.resolved) ? c.change_impact : null;
      const changeImpactHtml = chImp
        ? `<div class="case-change-impact-box">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
              <strong style="color:#92400e;font-size:13px;">CRM Quotation Changed — Workflow Paused for Review</strong>
              <span class="case-status-pill is-missing">${chImp.cancelled ? "Cancelled in CRM" : "Needs Re-check"}</span>
            </div>
            <div class="case-change-impact-cols">
              <div>
                <small class="fnd-field-cap">What Changed</small>
                <ul style="margin:4px 0 0 16px;padding:0;font-size:12px;color:#78350f;">
                  ${(chImp.what_changed || []).map((w) => `<li>${escapeHtml(w)}</li>`).join("") || "<li>Quotation commercial details updated.</li>"}
                </ul>
              </div>
              <div>
                <small class="fnd-field-cap">What Needs Review</small>
                <ul style="margin:4px 0 0 16px;padding:0;font-size:12px;color:#78350f;">
                  ${(chImp.what_needs_review || []).map((r) => `<li>${escapeHtml(r)}</li>`).join("") || "<li>Click Re-check Against CRM below.</li>"}
                </ul>
              </div>
            </div>
          </div>`
        : "";
      const caseExcs = Array.isArray(payload.exceptions) ? payload.exceptions : [];
      const caseExcHtml = caseExcs.length
        ? caseExcs.map((ex) => `<div class="case-approval-card" style="border-color:#fca5a5;border-left-color:#dc2626;background:#fef2f2;">
            <div class="case-approval-head">
              <strong>Recoverable Step Failure (${escapeHtml(ex.category || "error")})</strong>
              <span class="case-status-pill is-blocked">Open Exception</span>
            </div>
            <div class="hint" style="margin-bottom:8px;color:#7f1d1d;">${escapeHtml(ex.readable_reason || "")}${ex.operation_id ? ` · Op Ref: <code>${escapeHtml(ex.operation_id)}</code>` : ""}</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              ${ex.operation_id ? `<button type="button" class="secondary-btn js-case-reconcile-exc" data-exc-id="${escapeHtml(ex.exception_id)}" data-case-id="${escapeHtml(c.case_id)}" style="padding:5px 10px;font-size:12px;">Check CRM Status (Reconcile)</button>` : ""}
              ${ex.retryable ? `<button type="button" class="primary-btn js-case-retry-exc" data-exc-id="${escapeHtml(ex.exception_id)}" data-case-id="${escapeHtml(c.case_id)}" style="padding:5px 10px;font-size:12px;">Retry Failed Step</button>` : ""}
            </div>
          </div>`).join("")
        : "";

      const comparisonBlockHtml = `
        <div class="cases-findings-toolbar">
          <h3 style="margin:0;font-size:14px;color:#0f172a;">Side-by-Side Comparison (CRM Quotation vs Customer PO)</h3>
          <div class="cases-findings-controls">
            <div class="cases-filter-pills" id="case-findings-filter-pills">
              <button type="button" class="${caseFindingsFilter === "all" ? "is-active" : ""}" data-fnd-filter="all">All (${fndAllCnt})</button>
              <button type="button" class="${caseFindingsFilter === "action" ? "is-active" : ""}" data-fnd-filter="action">Mismatch / Gap (${fndActionCnt})</button>
              <button type="button" class="${caseFindingsFilter === "matched" ? "is-active" : ""}" data-fnd-filter="matched">Matched (${fndMatchCnt})</button>
            </div>
            <input id="case-findings-search" type="search" class="desk-search-input cases-findings-search" value="${escapeHtml(caseFindingsSearch)}" placeholder="Search item or check..." />
          </div>
        </div>
        <div class="findings-table-wrap">
          <table class="findings-table">
            <thead>
              <tr>
                <th>Check</th>
                <th>Your CRM Quotation</th>
                <th>Customer / PO Value</th>
                <th>Result</th>
                <th>Action</th>
                <th>Proof</th>
              </tr>
            </thead>
            <tbody id="case-findings-tbody">${rowsHtml}</tbody>
          </table>
        </div>
        <div id="case-findings-pagination" class="alog-pagination" hidden></div>
      `;
      const docAndCompareHtml = c.has_document
        ? `<div class="case-doc-split">
            <div class="case-pdf-box" id="case-pdf-preview-box">
              <div class="case-pdf-head">
                <strong>Uploaded PO PDF Proof</strong>
                <a id="case-pdf-open-btn" class="secondary-btn" href="#" target="_blank" rel="noopener" hidden style="padding:3px 9px;font-size:11.5px;text-decoration:none;">Open Full PDF</a>
              </div>
              <div id="case-pdf-status" class="hint" style="padding:8px 12px;"></div>
              <iframe id="case-pdf-frame" class="case-pdf-frame" title="Uploaded Customer PO PDF"></iframe>
            </div>
            <div>${comparisonBlockHtml}</div>
          </div>`
        : comparisonBlockHtml;
      const caseTplOpts = companyTemplatesCache
        .map((t) => `<option value="${escapeHtml(t.template_key || "")}">${escapeHtml(t.title || t.template_key || "")}</option>`)
        .join("");

      pane.innerHTML = `
        <div class="crm-card-header">
          <div>
            <h2 class="crm-card-title">${escapeHtml(c.title || c.case_id)}</h2>
            <div class="hint">Source: ${escapeHtml(String(c.channel || "manual").replaceAll("_", " "))} &middot; ${escapeHtml(String(c.request_type || "").replaceAll("_", " "))}</div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            ${slaBadgeHtml}
            <span class="case-status-pill ${readinessClass(state)}">${escapeHtml(readinessLabel(state))}</span>
            <button type="button" id="case-recheck-btn" class="secondary-btn" data-case-id="${escapeHtml(c.case_id)}">Re-check Against CRM</button>
          </div>
        </div>
        <div class="crm-card-body">
          <div class="case-status-banner ${readinessClass(state)}">${escapeHtml(readinessExplanation(state))}</div>
          ${changeImpactHtml}
          ${caseExcHtml}
          <div class="case-summary-grid">
            <div class="case-summary-stat"><small>Linked CRM Record</small><strong>${linkedSummary}</strong></div>
            <div class="case-summary-stat"><small>Customer / Sender</small><strong>${escapeHtml(c.sender_name || c.sender_handle || "Not provided")}</strong></div>
            <div class="case-summary-stat"><small>CRM Safety Guard</small><strong>Read-Only Until Approved</strong></div>
          </div>
          ${candidateHtml}
          ${stepsHtml}
          ${docAndCompareHtml}
          <div class="case-action-panel">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
              <strong style="font-size:13.5px;color:#0f172a;">Step 3: Take Next Action (Approval Protected)</strong>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                ${canStartWorkflow ? `<button type="button" id="case-start-workflow-btn" class="primary-btn" data-case-id="${escapeHtml(c.case_id)}">Start Order / Enquiry Workflow</button>` : ""}
                ${canResume ? `<button type="button" id="case-resume-workflow-btn" class="primary-btn" data-case-id="${escapeHtml(c.case_id)}">Resume From Saved PI</button>` : ""}
              </div>
            </div>
            ${wfStepperHtml}
            <div id="case-next-guide" class="hint" style="margin-bottom:10px;padding:7px 10px;background:#ffffff;border:1px solid #e2e8f0;border-radius:8px;color:#1e293b;"><strong>What To Do Next:</strong> ${escapeHtml(nextGuideText)}</div>
            <div class="case-chain-badges">
              <span class="case-chain-badge">Quote: ${escapeHtml(quoteRef)}</span>
              <span class="case-chain-badge">PI: ${escapeHtml(piRef)}</span>
              <span class="case-chain-badge">Order: ${escapeHtml(ordRef)}</span>
              <span class="case-chain-badge">Handoff: ${escapeHtml(handoffStatus)}</span>
            </div>
            ${approvalCardsHtml}
            ${handoffHtml}
            ${fndActionCnt > 0 ? `
              <div class="case-mismatch-bar">
                <div>
                  <strong style="font-size:12.5px;color:#92400e;">${fndActionCnt} mismatch / missing field${fndActionCnt > 1 ? "s" : ""} found</strong>
                  <div class="hint" style="margin:0;">Auto-write a polite message listing exact PO differences (still requires approval to send).</div>
                </div>
                <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                  <select id="case-mismatch-lang" style="padding:5px 8px;border:1px solid #cbd5e1;border-radius:7px;font-size:12px;">
                    <option value="english">Formal English</option>
                    <option value="hinglish">Friendly Hinglish</option>
                    <option value="short_whatsapp">Short WhatsApp</option>
                  </select>
                  <button type="button" id="case-draft-mismatch-btn" class="primary-btn myday-btn-sm" data-case-id="${escapeHtml(c.case_id)}">Ask Customer About Mismatch</button>
                </div>
              </div>
            ` : ""}
            <details id="case-reply-details" style="margin-top:10px;">
              <summary style="cursor:pointer;font-size:12.5px;font-weight:600;color:#1d4ed8;">Send Customer Reply via WhatsApp / Email (Requires Approval)</summary>
              <div class="tpl-bar">
                <select id="case-reply-tpl-select" class="tpl-select" aria-label="Insert company template">
                  <option value="">Or insert a saved template...</option>
                  ${caseTplOpts}
                </select>
                <button type="button" id="case-reply-tpl-apply" class="secondary-btn myday-btn-sm" data-case-id="${escapeHtml(c.case_id)}">Insert Template</button>
              </div>
              <div class="po-reply-grid">
                <select id="case-reply-channel" style="padding:6px 8px;border:1px solid #cbd5e1;border-radius:7px;font-size:12.5px;">
                  <option value="whatsapp"${defaultChannel === "whatsapp" ? " selected" : ""}>WhatsApp</option>
                  <option value="email"${defaultChannel === "email" ? " selected" : ""}>Email</option>
                </select>
                <input id="case-reply-to" type="text" value="${defaultReplyTo}" placeholder="Customer phone or email..." style="padding:6px 8px;border:1px solid #cbd5e1;border-radius:7px;font-size:12.5px;" />
              </div>
              <textarea id="case-reply-body" rows="4" placeholder="Write customer update message..." style="width:100%;box-sizing:border-box;margin-top:6px;padding:7px 9px;border:1px solid #cbd5e1;border-radius:7px;font-size:12.5px;"></textarea>
              <button type="button" id="case-stage-reply-btn" class="secondary-btn" data-case-id="${escapeHtml(c.case_id)}" style="margin-top:6px;font-size:12px;">Prepare Reply for Approval</button>
            </details>
            ${msgsHtml}
          </div>
        </div>
      `;
      if (c.has_document) {
        loadCasePdfPreview(c.case_id);
      } else if (activeCasePdfBlobUrl) {
        try { URL.revokeObjectURL(activeCasePdfBlobUrl); } catch (_e) {}
        activeCasePdfBlobUrl = "";
      }
      const replyBodyRestoredEl = document.getElementById("case-reply-body");
      if (replyBodyRestoredEl && !replyBodyRestoredEl.value.trim()) {
        try {
          const savedCaseDraft = localStorage.getItem(draftStorageKey("case", c.case_id));
          if (savedCaseDraft) replyBodyRestoredEl.value = savedCaseDraft;
        } catch (_e) {}
      }

      renderPagerInto(document.getElementById("case-findings-pagination"), {
        total: pagedFindings.total,
        page: pagedFindings.page,
        pageSize: pagedFindings.pageSize,
        totalPages: pagedFindings.totalPages,
        unitLabel: "checks",
        sizeOptions: [6, 10, 20],
        onPage: (next) => { caseFindingsPage = next; updateCaseFindingsTable(); },
        onSize: (sz) => { caseFindingsPageSize = sz; caseFindingsPage = 1; updateCaseFindingsTable(); }
      });
      if (messagesLog.length > 4) {
        renderPagerInto(document.getElementById("case-msgs-pagination"), {
          total: pagedMsgs.total,
          page: pagedMsgs.page,
          pageSize: pagedMsgs.pageSize,
          totalPages: pagedMsgs.totalPages,
          unitLabel: "messages",
          sizeOptions: [4, 10],
          onPage: (next) => { caseMessagesPage = next; renderCaseDetail(caseDetailPayload); }
        });
      }
    }

    let crmQuoteSearchTimer = null;
    let crmQuoteCatalogAll = [];

    function quoteMatchList(queryText) {
      const q = String(queryText || "").trim().toLowerCase();
      const source = crmQuoteCatalogAll.length ? crmQuoteCatalogAll : crmQuotesCatalog;
      if (!q) return source;
      return source.filter((row) => {
        const hay = `${row.id || ""} ${row.quote_number || ""} ${row.customer_name || ""} ${row.customer_company || ""} ${row.status || ""} ${row.totals ? row.totals.grand_total : ""}`.toLowerCase();
        return hay.includes(q);
      });
    }

    function renderQuoteSelectOptions(items, queryText = "") {
      const sel = document.getElementById("case-quote-select");
      if (!sel) return;
      const currentVal = sel.value;
      const list = Array.isArray(items) ? items : quoteMatchList(queryText);
      const headLabel = queryText && queryText.trim()
        ? `Matching CRM Quotations (${list.length})...`
        : "Auto-detect from message or PDF...";
      sel.innerHTML = `<option value="">${headLabel}</option>` +
        list.map((q) => {
          const qid = escapeHtml(String(q.id || ""));
          const qno = escapeHtml(String(q.quote_number || `#${qid}`));
          const cname = escapeHtml(String(q.customer_name || "Customer"));
          const comp = q.customer_company ? ` (${escapeHtml(String(q.customer_company))})` : "";
          const total = q.totals && q.totals.grand_total !== undefined ? ` · ₹${Number(q.totals.grand_total).toLocaleString("en-IN")}` : "";
          const st = q.status && String(q.status).toLowerCase() !== "pending" ? ` [${escapeHtml(String(q.status))}]` : "";
          return `<option value="${qid}">${qno} — ${cname}${comp}${total}${st}</option>`;
        }).join("");
      if (currentVal && list.some((q) => String(q.id) === currentVal)) {
        sel.value = currentVal;
      }
    }

    function renderQuoteDropdown(items, showDropdown) {
      const dd = document.getElementById("case-quote-dropdown");
      if (!dd) return;
      if (!showDropdown) {
        dd.hidden = true;
        return;
      }
      const list = Array.isArray(items) ? items : [];
      const curId = document.getElementById("case-quote-select")?.value || "";
      const autoOpt = `<button type="button" class="cases-quote-opt${!curId ? " is-active" : ""}" data-pick-quote="">
        <span class="cases-quote-opt-top"><span>Auto-detect from message or PDF...</span></span>
        <span class="cases-quote-opt-sub"><span>Clear quotation lock</span></span>
      </button>`;
      const cards = list.slice(0, 30).map((q) => {
        const qid = String(q.id || "");
        const qno = String(q.quote_number || `#${qid}`);
        const cname = String(q.customer_name || "Customer");
        const comp = q.customer_company ? ` · ${String(q.customer_company)}` : "";
        const totalVal = q.totals && q.totals.grand_total !== undefined ? `₹${Number(q.totals.grand_total).toLocaleString("en-IN")}` : "";
        const itemCnt = q.totals && q.totals.item_count !== undefined ? `${q.totals.item_count} item${Number(q.totals.item_count) === 1 ? "" : "s"}` : "";
        const stRaw = String(q.status || "Pending");
        const stLow = stRaw.toLowerCase();
        const badgeCls = stLow.includes("cancel") ? "is-cancel" : (stLow.includes("done") ? "is-done" : "");
        return `<button type="button" class="cases-quote-opt${curId === qid ? " is-active" : ""}" data-pick-quote="${escapeHtml(qid)}">
          <span class="cases-quote-opt-top">
            <span>${escapeHtml(qno)} · ${escapeHtml(cname)}</span>
            <span class="cases-quote-badge ${badgeCls}">${escapeHtml(stRaw)}</span>
          </span>
          <span class="cases-quote-opt-sub">
            <span>${escapeHtml(q.customer_company || "Individual")} ${itemCnt ? `· ${escapeHtml(itemCnt)}` : ""}</span>
            <strong>${escapeHtml(totalVal)}</strong>
          </span>
        </button>`;
      }).join("");
      dd.innerHTML = autoOpt + (cards || '<div class="hint" style="padding:8px 10px;">No matching CRM quotation found.</div>');
      dd.hidden = false;
    }

    async function loadCrmQuotationsDropdown(queryText = "") {
      const sel = document.getElementById("case-quote-select");
      const hintEl = document.getElementById("case-quote-load-hint");
      const retryBtn = document.getElementById("po-quote-retry-btn");
      if (!sel || !readSavedToken()) return;
      try {
        const qParam = queryText ? `&q=${encodeURIComponent(queryText)}` : "";
        const res = await casesApiFetch(`/api/v1/crm/quotations?limit=50${qParam}`);
        const items = (res && res.data && Array.isArray(res.data.items)) ? res.data.items : [];
        if (!queryText) {
          crmQuoteCatalogAll = items;
        } else {
          const byId = new Map(crmQuoteCatalogAll.map((x) => [String(x.id), x]));
          items.forEach((x) => byId.set(String(x.id), x));
          crmQuoteCatalogAll = Array.from(byId.values());
        }
        crmQuotesCatalog = crmQuoteCatalogAll;
        renderQuoteSelectOptions(queryText ? items : crmQuoteCatalogAll, queryText);
        if (document.activeElement && document.activeElement.id === "case-quote-search") {
          renderQuoteDropdown(queryText ? items : crmQuoteCatalogAll, true);
        }
        if (hintEl) {
          hintEl.hidden = items.length > 0 || Boolean(queryText);
          if (!items.length && !queryText) hintEl.textContent = "No active CRM quotations found yet — you can still enter details manually.";
        }
        if (retryBtn) retryBtn.hidden = true;
      } catch (err) {
        if (hintEl) {
          hintEl.hidden = false;
          hintEl.textContent = `Could not load CRM quotations (${err.message || "network error"}). Auto-detect still works.`;
        }
        if (retryBtn) retryBtn.hidden = false;
      }
    }

    let poCheckerSettings = {
      setup_mode: "automated",
      auto_ingest_whatsapp: true,
      auto_ingest_text_po: true,
      strict_pdf_only: false,
      notify_on_ready: true,
      notify_on_mismatch: true,
    };
    let poCanEditSettings = true;
    let poManualDrawerOpen = false;
    let poActiveViewMode = "automated";

    function showPoFeedback(el, msg, kind = "info") {
      if (!el) return;
      if (!msg) {
        el.hidden = true;
        el.textContent = "";
        el.className = "po-feedback-banner";
        return;
      }
      el.hidden = false;
      el.textContent = msg;
      el.className = `po-feedback-banner ${kind === "error" ? "is-error" : (kind === "success" ? "is-success" : "")}`;
    }

    function applyPoModeUi(settingsObj = poCheckerSettings, viewModeOverride = null) {
      if (settingsObj && typeof settingsObj === "object") {
        poCheckerSettings = { ...poCheckerSettings, ...settingsObj };
      }
      const savedMode = String(poCheckerSettings.setup_mode || "automated").toLowerCase() === "manual" ? "manual" : "automated";
      poActiveViewMode = viewModeOverride || savedMode;
      const isManual = poActiveViewMode === "manual";

      const badge = document.getElementById("po-active-mode-badge");
      if (badge) {
        badge.textContent = savedMode === "manual" ? "Manual Mode" : "Automated Mode";
        badge.className = `ws-badge-soft ${savedMode === "manual" ? "is-amber" : "is-green"}`;
      }
      const tabAuto = document.getElementById("po-tab-automated");
      const tabManual = document.getElementById("po-tab-manual");
      if (tabAuto) {
        tabAuto.classList.toggle("is-active", !isManual);
        tabAuto.setAttribute("aria-selected", !isManual ? "true" : "false");
      }
      if (tabManual) {
        tabManual.classList.toggle("is-active", isManual);
        tabManual.setAttribute("aria-selected", isManual ? "true" : "false");
      }

      const autoPanel = document.getElementById("po-panel-automated");
      const manualShell = document.getElementById("po-manual-check-shell");
      const manualNote = document.getElementById("po-manual-mode-note");
      const toggleBtn = document.getElementById("po-toggle-manual-drawer");
      if (autoPanel) autoPanel.hidden = isManual;
      if (manualShell) manualShell.hidden = isManual ? false : !poManualDrawerOpen;
      if (manualNote) manualNote.hidden = savedMode !== "manual";
      if (toggleBtn) {
        toggleBtn.setAttribute("aria-expanded", poManualDrawerOpen ? "true" : "false");
        toggleBtn.innerHTML = poManualDrawerOpen
          ? '<i class="fas fa-chevron-up"></i> Hide Quick Upload'
          : '<i class="fas fa-plus"></i> Quick Manual Check';
      }

      const setChk = (id, val) => {
        const el = document.getElementById(id);
        if (el) {
          el.checked = Boolean(val);
          el.disabled = !poCanEditSettings;
        }
      };
      setChk("po-opt-whatsapp", poCheckerSettings.auto_ingest_whatsapp);
      setChk("po-opt-text", poCheckerSettings.auto_ingest_text_po);
      setChk("po-opt-strict-pdf", poCheckerSettings.strict_pdf_only);
      setChk("po-opt-notify-mismatch", poCheckerSettings.notify_on_mismatch);
      setChk("po-opt-notify-ready", poCheckerSettings.notify_on_ready);

      const saveBtn = document.getElementById("po-save-settings-btn");
      if (saveBtn) saveBtn.hidden = !poCanEditSettings;
      const autoStatusMsg = document.getElementById("po-auto-status-msg");
      if (autoStatusMsg) {
        autoStatusMsg.textContent = savedMode === "manual"
          ? "Workspace is currently saved in Manual Mode. Turn Automated Setup back on and click Save Automated Setup to resume auto-checking WhatsApp PO PDFs."
          : "Incoming customer PO PDFs on WhatsApp are automatically downloaded, matched against CRM quotations, and flagged with bell alerts.";
      }
    }

    async function loadPoCheckerSettings() {
      if (!readSavedToken()) return;
      try {
        const res = await casesApiFetch("/api/v1/crm/cases/settings", { background: true });
        if (typeof res.can_edit === "boolean") poCanEditSettings = res.can_edit;
        if (res.settings) applyPoModeUi(res.settings);
        const healthPill = document.getElementById("po-webhook-health-pill");
        if (healthPill && res.automation_health) {
          const ok = res.automation_health.crm_base_configured && res.automation_health.internal_service_key_ready;
          healthPill.textContent = ok ? "Webhook Ready" : "Check CRM Setup";
          healthPill.className = `ws-badge-soft ${ok ? "is-green" : "is-amber"}`;
        }
      } catch (_err) {
        // Non-fatal; default mode UI stays interactive
      }
    }

    async function savePoCheckerMode(nextMode, feedbackEl) {
      if (!poCanEditSettings) {
        showPoFeedback(feedbackEl, "Switched view locally. Only Managers or Workspace Admins can change the workspace default.", "info");
        return false;
      }
      const payload = {
        setup_mode: nextMode,
        auto_ingest_whatsapp: document.getElementById("po-opt-whatsapp")?.checked ?? true,
        auto_ingest_text_po: document.getElementById("po-opt-text")?.checked ?? true,
        strict_pdf_only: document.getElementById("po-opt-strict-pdf")?.checked ?? false,
        notify_on_mismatch: document.getElementById("po-opt-notify-mismatch")?.checked ?? true,
        notify_on_ready: document.getElementById("po-opt-notify-ready")?.checked ?? true,
      };
      const res = await casesApiFetch("/api/v1/crm/cases/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res.settings) applyPoModeUi(res.settings, nextMode);
      return true;
    }

    async function loadCases(reloadSelected = true) {
      if (!readSavedToken()) return;
      loadCrmQuotationsDropdown();
      loadPoCheckerSettings();
      const errBanner = document.getElementById("cases-list-error");
      if (errBanner) errBanner.hidden = true;
      try {
        const res = await casesApiFetch("/api/v1/crm/cases");
        casesListData = Array.isArray(res.cases) ? res.cases : [];
        if (res.settings) applyPoModeUi(res.settings);
        renderCasesList();
        if (!reloadSelected) return;
        const urlCaseId = new URLSearchParams(window.location.search).get("case_id");
        if (!selectedCaseId && urlCaseId && casesListData.some((c) => c.case_id === urlCaseId)) {
          selectedCaseId = urlCaseId;
        }
        if (selectedCaseId) {
          const exists = casesListData.some((c) => c.case_id === selectedCaseId);
          if (exists) await openCaseDetail(selectedCaseId);
        } else if (casesListData.length) {
          await openCaseDetail(casesListData[0].case_id);
        }
      } catch (err) {
        if (errBanner) {
          errBanner.hidden = false;
          errBanner.innerHTML = `<span>${escapeHtml(err.message || "Could not load checked cases.")}</span><button type="button" id="cases-retry-load-btn" class="ws-clear-link">Retry</button>`;
          const retryBtn = document.getElementById("cases-retry-load-btn");
          if (retryBtn) retryBtn.addEventListener("click", () => loadCases(reloadSelected));
        }
      }
    }

    const caseQuoteSearch = document.getElementById("case-quote-search");
    const caseQuoteDropdown = document.getElementById("case-quote-dropdown");
    const caseQuoteSelect = document.getElementById("case-quote-select");
    const caseQuoteHidden = document.getElementById("case-quote-id");
    const caseSampleBar = document.getElementById("case-sample-bar");
    const caseSampleLbl = document.getElementById("case-sample-quote-label");

    function applySelectedCaseQuote(qidVal, { syncSearchLabel = false } = {}) {
      const qid = String(qidVal || "");
      if (caseQuoteSelect) {
        if (qid && !Array.from(caseQuoteSelect.options).some((o) => o.value === qid)) {
          renderQuoteSelectOptions(crmQuoteCatalogAll, "");
        }
        caseQuoteSelect.value = qid;
      }
      if (caseQuoteHidden) caseQuoteHidden.value = qid;
      const found = (crmQuoteCatalogAll.length ? crmQuoteCatalogAll : crmQuotesCatalog).find((q) => String(q.id) === qid);
      if (found) {
        const nameInput = document.getElementById("case-sender-name");
        const handleInput = document.getElementById("case-sender-handle");
        if (nameInput) nameInput.value = found.customer_name || "";
        if (handleInput) handleInput.value = found.customer_mobile || found.customer_email || "";
        if (syncSearchLabel && caseQuoteSearch) {
          caseQuoteSearch.value = `${found.quote_number || "#" + qid} — ${found.customer_name || "Customer"}`;
        }
        if (caseSampleBar) caseSampleBar.hidden = false;
        if (caseSampleLbl) caseSampleLbl.textContent = `${found.quote_number || "#" + qid} (${found.customer_name || "Customer"})`;
      } else {
        if (syncSearchLabel && caseQuoteSearch) caseQuoteSearch.value = "";
        if (caseSampleBar) caseSampleBar.hidden = true;
      }
    }

    if (caseQuoteSelect) {
      caseQuoteSelect.addEventListener("change", () => {
        applySelectedCaseQuote(caseQuoteSelect.value, { syncSearchLabel: false });
      });
    }
    if (caseQuoteSearch) {
      caseQuoteSearch.addEventListener("focus", () => {
        const matched = quoteMatchList(caseQuoteSearch.value);
        renderQuoteDropdown(matched, true);
      });
      caseQuoteSearch.addEventListener("input", () => {
        const q = caseQuoteSearch.value.trim();
        const localMatched = quoteMatchList(q);
        renderQuoteSelectOptions(localMatched, q);
        renderQuoteDropdown(localMatched, true);
        if (crmQuoteSearchTimer) clearTimeout(crmQuoteSearchTimer);
        if (q.length >= 2) {
          crmQuoteSearchTimer = setTimeout(() => loadCrmQuotationsDropdown(q), 220);
        } else if (!q) {
          renderQuoteSelectOptions(crmQuoteCatalogAll, "");
        }
      });
      caseQuoteSearch.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && caseQuoteDropdown) {
          caseQuoteDropdown.hidden = true;
        }
      });
    }
    if (caseQuoteDropdown) {
      caseQuoteDropdown.addEventListener("mousedown", (event) => {
        const opt = event.target.closest("[data-pick-quote]");
        if (!opt) return;
        event.preventDefault();
        applySelectedCaseQuote(opt.dataset.pickQuote || "", { syncSearchLabel: true });
        caseQuoteDropdown.hidden = true;
      });
    }
    document.addEventListener("click", (event) => {
      if (caseQuoteDropdown && !event.target.closest(".cases-quote-search-wrap")) {
        caseQuoteDropdown.hidden = true;
      }
    });

    async function downloadSamplePoPdf(mode) {
      const qid = caseQuoteSelect ? caseQuoteSelect.value : "";
      if (!qid) return;
      const tok = readSavedToken();
      if (!tok) return;
      try {
        const res = await fetch(`/api/v1/crm/cases/sample-po/${encodeURIComponent(qid)}?mode=${encodeURIComponent(mode)}`, {
          headers: { Authorization: "Bearer " + tok },
        });
        if (!res.ok) {
          const d = await res.json().catch(() => ({}));
          throw new Error(d.detail || "Could not generate sample PO PDF.");
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `PO-${mode === "ready" ? "Ready" : "Mismatch"}-${qid}.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      } catch (err) {
        showError(err.message);
      }
    }

    const dlMismatchBtn = document.getElementById("case-dl-mismatch");
    if (dlMismatchBtn) dlMismatchBtn.addEventListener("click", () => downloadSamplePoPdf("mismatch"));
    const dlReadyBtn = document.getElementById("case-dl-ready");
    if (dlReadyBtn) dlReadyBtn.addEventListener("click", () => downloadSamplePoPdf("ready"));

    const casesFilterPills = document.getElementById("cases-filter-pills");
    if (casesFilterPills) {
      casesFilterPills.addEventListener("click", (event) => {
        const btn = event.target.closest("[data-case-filter]");
        if (!btn) return;
        casesFilterStatus = btn.dataset.caseFilter || "all";
        casesPage = 1;
        casesFilterPills.querySelectorAll("button").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderCasesList();
      });
    }

    const casesChannelSel = document.getElementById("cases-channel-filter");
    if (casesChannelSel) {
      casesChannelSel.addEventListener("change", () => {
        casesChannelFilter = casesChannelSel.value || "all";
        casesPage = 1;
        renderCasesList();
      });
    }

    const casesStageSel = document.getElementById("cases-stage-filter");
    if (casesStageSel) {
      casesStageSel.addEventListener("change", () => {
        casesStageFilter = casesStageSel.value || "all";
        casesPage = 1;
        renderCasesList();
      });
    }

    const casesSearchInput = document.getElementById("cases-search");
    if (casesSearchInput) {
      casesSearchInput.addEventListener("input", () => {
        casesSearchTerm = casesSearchInput.value || "";
        casesPage = 1;
        renderCasesList();
      });
    }

    async function openCaseDetail(caseId, { scrollMobile = false } = {}) {
      if (!caseId) return;
      selectedCaseId = caseId;
      renderCasesList();
      const pane = document.getElementById("case-detail-pane");
      if (pane) pane.innerHTML = '<div class="crm-card-body"><p class="hint">Loading case comparison...</p></div>';
      try {
        const detail = await casesApiFetch(`/api/v1/crm/cases/${encodeURIComponent(caseId)}`);
        renderCaseDetail(detail);
        if (scrollMobile && window.innerWidth <= 1180) {
          const detailCol = document.getElementById("cases-detail-col") || pane;
          if (detailCol && typeof detailCol.scrollIntoView === "function") {
            detailCol.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        }
      } catch (err) {
        if (pane) {
          pane.innerHTML = `<div class="crm-card-body"><div class="po-feedback-banner is-error"><span>${escapeHtml(err.message || "Could not load case details.")}</span><button type="button" id="case-detail-retry-btn" class="ws-clear-link">Retry</button></div></div>`;
          const retryEl = document.getElementById("case-detail-retry-btn");
          if (retryEl) retryEl.addEventListener("click", () => openCaseDetail(caseId, { scrollMobile: false }));
        }
      }
    }

    const poModeSwitcher = document.getElementById("po-mode-switcher");
    if (poModeSwitcher) {
      poModeSwitcher.addEventListener("click", async (event) => {
        const btn = event.target.closest("[data-po-mode]");
        if (!btn) return;
        const targetMode = btn.dataset.poMode === "manual" ? "manual" : "automated";
        const fbEl = targetMode === "manual"
          ? document.getElementById("case-form-feedback")
          : document.getElementById("po-settings-feedback");
        showPoFeedback(document.getElementById("po-settings-feedback"), "");
        showPoFeedback(document.getElementById("case-form-feedback"), "");
        applyPoModeUi(poCheckerSettings, targetMode);
        try {
          const persisted = await savePoCheckerMode(targetMode, fbEl);
          if (persisted) {
            showPoFeedback(
              fbEl,
              targetMode === "manual"
                ? "Switched to Manual Setup — automatic WhatsApp PO creation is paused."
                : "Switched to Automated Setup — WhatsApp PO PDFs will auto-check on arrival.",
              "success"
            );
          }
        } catch (err) {
          showPoFeedback(fbEl, err.message || "Could not save setup mode.", "error");
        }
      });
    }

    const poSaveBtn = document.getElementById("po-save-settings-btn");
    if (poSaveBtn) {
      poSaveBtn.addEventListener("click", async () => {
        const fbEl = document.getElementById("po-settings-feedback");
        poSaveBtn.disabled = true;
        try {
          const saved = await savePoCheckerMode("automated", fbEl);
          if (saved) showPoFeedback(fbEl, "Automated WhatsApp PO Checker settings saved cleanly.", "success");
        } catch (err) {
          showPoFeedback(fbEl, err.message || "Failed to save automated settings.", "error");
        } finally {
          poSaveBtn.disabled = false;
        }
      });
    }

    const poSyncNowBtn = document.getElementById("po-sync-now-btn");
    if (poSyncNowBtn) {
      poSyncNowBtn.addEventListener("click", async () => {
        const fbEl = document.getElementById("po-settings-feedback");
        poSyncNowBtn.disabled = true;
        showPoFeedback(fbEl, "Syncing recent CRM & WhatsApp events...", "info");
        try {
          const res = await casesApiFetch("/api/v1/crm/events/sync", { method: "POST" });
          const n = Number(res.processed_count || res.synced_count || 0);
          showPoFeedback(fbEl, n ? `Synced ${n} missed event(s) from CRM.` : "Already up to date with CRM.", "success");
          await loadCases(false);
        } catch (err) {
          showPoFeedback(fbEl, err.message || "Could not sync events from CRM.", "error");
        } finally {
          poSyncNowBtn.disabled = false;
        }
      });
    }

    const poToggleManualBtn = document.getElementById("po-toggle-manual-drawer");
    if (poToggleManualBtn) {
      poToggleManualBtn.addEventListener("click", () => {
        poManualDrawerOpen = !poManualDrawerOpen;
        applyPoModeUi(poCheckerSettings, "automated");
      });
    }

    const poQuoteRetryBtn = document.getElementById("po-quote-retry-btn");
    if (poQuoteRetryBtn) {
      poQuoteRetryBtn.addEventListener("click", () => loadCrmQuotationsDropdown(caseQuoteSearch ? caseQuoteSearch.value.trim() : ""));
    }

    const poMobileBackBtn = document.getElementById("po-mobile-back-btn");
    if (poMobileBackBtn) {
      poMobileBackBtn.addEventListener("click", () => {
        const qCol = document.getElementById("cases-queue-col");
        if (qCol && typeof qCol.scrollIntoView === "function") {
          qCol.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
    }

    const casePdfInput = document.getElementById("case-pdf-file");
    const poDropzone = document.getElementById("po-dropzone");
    const poDropEmpty = document.getElementById("po-dropzone-empty");
    const poDropPicked = document.getElementById("po-dropzone-picked");
    const poFileNameEl = document.getElementById("po-file-name");
    const poFileSizeEl = document.getElementById("po-file-size");
    const poFileClearBtn = document.getElementById("po-file-clear-btn");
    const caseFormFeedback = document.getElementById("case-form-feedback");

    function validateSelectedPoFile(fileObj) {
      if (!fileObj) return "";
      const fname = String(fileObj.name || "file");
      const size = Number(fileObj.size || 0);
      const isPdfType = fname.toLowerCase().endsWith(".pdf") || String(fileObj.type || "").toLowerCase().includes("pdf");
      if (!isPdfType) {
        return `Only PDF files (.pdf) are supported. "${fname}" is not a PDF.`;
      }
      if (size === 0) {
        return `The selected file "${fname}" is empty (0 bytes).`;
      }
      if (size > 10 * 1024 * 1024) {
        return `PDF "${fname}" exceeds the 10 MB limit (${(size / (1024 * 1024)).toFixed(1)} MB).`;
      }
      return "";
    }

    function refreshPoDropzoneUi() {
      const fileObj = casePdfInput && casePdfInput.files ? casePdfInput.files[0] : null;
      if (poDropzone) poDropzone.classList.remove("is-error");
      if (!fileObj) {
        if (poDropEmpty) poDropEmpty.hidden = false;
        if (poDropPicked) poDropPicked.hidden = true;
        return "";
      }
      const errMsg = validateSelectedPoFile(fileObj);
      if (errMsg) {
        if (poDropzone) poDropzone.classList.add("is-error");
        showPoFeedback(caseFormFeedback, errMsg, "error");
        if (poDropEmpty) poDropEmpty.hidden = false;
        if (poDropPicked) poDropPicked.hidden = true;
        return errMsg;
      }
      showPoFeedback(caseFormFeedback, "");
      if (poDropEmpty) poDropEmpty.hidden = true;
      if (poDropPicked) poDropPicked.hidden = false;
      if (poFileNameEl) poFileNameEl.textContent = fileObj.name;
      if (poFileSizeEl) {
        const kb = fileObj.size / 1024;
        poFileSizeEl.textContent = kb >= 1024 ? `${(kb / 1024).toFixed(2)} MB` : `${Math.max(1, Math.round(kb))} KB`;
      }
      return "";
    }

    if (casePdfInput) {
      casePdfInput.addEventListener("change", () => refreshPoDropzoneUi());
    }
    if (poDropzone) {
      poDropzone.addEventListener("dragover", (event) => {
        event.preventDefault();
        poDropzone.classList.add("is-dragover");
      });
      poDropzone.addEventListener("dragleave", () => poDropzone.classList.remove("is-dragover"));
      poDropzone.addEventListener("drop", (event) => {
        event.preventDefault();
        poDropzone.classList.remove("is-dragover");
        const dropped = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
        if (dropped && casePdfInput) {
          try {
            const dt = new DataTransfer();
            dt.items.add(dropped);
            casePdfInput.files = dt.files;
          } catch (_e) {}
          refreshPoDropzoneUi();
        }
      });
    }
    if (poFileClearBtn) {
      poFileClearBtn.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (casePdfInput) casePdfInput.value = "";
        showPoFeedback(caseFormFeedback, "");
        refreshPoDropzoneUi();
      });
    }

    const caseIntakeForm = document.getElementById("case-intake-form");
    if (caseIntakeForm) {
      caseIntakeForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const statusEl = document.getElementById("case-form-status");
        const submitBtn = document.getElementById("case-submit-btn");
        const fileErr = refreshPoDropzoneUi();
        if (fileErr) return;

        const hasFile = Boolean(casePdfInput && casePdfInput.files && casePdfInput.files.length > 0);
        const textVal = String(document.getElementById("case-text")?.value || "").trim();
        if (!hasFile && !textVal) {
          showPoFeedback(caseFormFeedback, "Please upload a Customer PO PDF or enter PO message text before checking.", "error");
          return;
        }

        if (submitBtn) submitBtn.disabled = true;
        if (statusEl) statusEl.textContent = "Checking against CRM...";
        showPoFeedback(caseFormFeedback, "");
        try {
          const fd = new FormData(caseIntakeForm);
          const detail = await casesApiFetch("/api/v1/crm/cases/intake", {
            method: "POST",
            body: fd,
          });
          caseIntakeForm.reset();
          if (caseQuoteHidden) caseQuoteHidden.value = "";
          if (caseQuoteSearch) caseQuoteSearch.value = "";
          if (caseSampleBar) caseSampleBar.hidden = true;
          refreshPoDropzoneUi();
          if (statusEl) statusEl.textContent = "";
          showPoFeedback(caseFormFeedback, "PO compared cleanly against live CRM Quotation.", "success");
          if (detail.case && detail.case.case_id) {
            selectedCaseId = detail.case.case_id;
          }
          renderCaseDetail(detail);
          await loadCases(false);
          if (window.innerWidth <= 1180) {
            const detailCol = document.getElementById("cases-detail-col");
            if (detailCol && typeof detailCol.scrollIntoView === "function") {
              detailCol.scrollIntoView({ behavior: "smooth", block: "start" });
            }
          }
        } catch (err) {
          if (statusEl) statusEl.textContent = "";
          showPoFeedback(caseFormFeedback, err.message || "Could not process PO check.", "error");
          showError(err.message);
        } finally {
          if (submitBtn) submitBtn.disabled = false;
        }
      });
    }

    const casesRefreshBtn = document.getElementById("cases-refresh-btn");
    if (casesRefreshBtn) {
      casesRefreshBtn.addEventListener("click", () => loadCases());
    }

    const casesListEl = document.getElementById("cases-list");
    if (casesListEl) {
      casesListEl.addEventListener("click", (event) => {
        const btn = event.target.closest("[data-case-id]");
        if (!btn) return;
        openCaseDetail(btn.dataset.caseId, { scrollMobile: true });
      });
    }

    const caseDetailPaneEl = document.getElementById("case-detail-pane");
    if (caseDetailPaneEl) {
      caseDetailPaneEl.addEventListener("input", (event) => {
        if (event.target && event.target.id === "case-findings-search") {
          caseFindingsSearch = event.target.value || "";
          caseFindingsPage = 1;
          updateCaseFindingsTable();
        }
      });
      caseDetailPaneEl.addEventListener("click", async (event) => {
        const fndPill = event.target.closest("[data-fnd-filter]");
        if (fndPill) {
          caseFindingsFilter = fndPill.dataset.fndFilter || "all";
          caseFindingsPage = 1;
          document.querySelectorAll("#case-findings-filter-pills button").forEach((b) => b.classList.toggle("is-active", b === fndPill));
          updateCaseFindingsTable();
          return;
        }
        const recExcBtn = event.target.closest(".js-case-reconcile-exc");
        if (recExcBtn) {
          recExcBtn.disabled = true;
          try {
            const res = await casesApiFetch(`/api/v1/crm/exceptions/${encodeURIComponent(recExcBtn.dataset.excId)}/reconcile`, { method: "POST" });
            showSaved(res.reconciled ? "Reconciled cleanly with CRM without duplicate records!" : (res.reason || "Checked CRM status."));
            await openCaseDetail(recExcBtn.dataset.caseId);
            await loadCases(false);
          } catch (err) {
            showError(err.message);
          } finally {
            recExcBtn.disabled = false;
          }
          return;
        }
        const retryExcBtn = event.target.closest(".js-case-retry-exc");
        if (retryExcBtn) {
          retryExcBtn.disabled = true;
          try {
            await casesApiFetch(`/api/v1/crm/exceptions/${encodeURIComponent(retryExcBtn.dataset.excId)}/retry`, { method: "POST" });
            showSaved("Failed step retried and recovered successfully!");
            await openCaseDetail(retryExcBtn.dataset.caseId);
            await loadCases(false);
          } catch (err) {
            showError(err.message);
            await openCaseDetail(retryExcBtn.dataset.caseId);
          } finally {
            retryExcBtn.disabled = false;
          }
          return;
        }
        const candBtn = event.target.closest(".js-select-candidate");
        if (candBtn) {
          candBtn.disabled = true;
          try {
            const detail = await casesApiFetch(
              `/api/v1/crm/cases/${encodeURIComponent(candBtn.dataset.caseId)}/select-candidate`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  entity_type: candBtn.dataset.entityType,
                  entity_id: Number(candBtn.dataset.entityId),
                }),
              }
            );
            renderCaseDetail(detail);
            await loadCases();
          } catch (err) {
            showError(err.message);
          } finally {
            candBtn.disabled = false;
          }
          return;
        }

        const quickCopyBtn = event.target.closest(".js-quick-copy-quote");
        if (quickCopyBtn) {
          await withBusyBtn(quickCopyBtn, "Applying...", async () => {
            try {
              const detail = await casesApiFetch(
                `/api/v1/crm/cases/${encodeURIComponent(quickCopyBtn.dataset.caseId)}/findings/${encodeURIComponent(quickCopyBtn.dataset.findingId)}`,
                {
                  method: "PATCH",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ corrected_value: quickCopyBtn.dataset.value || "" }),
                }
              );
              renderCaseDetail(detail);
              showSaved("Copied CRM Quote value & re-checked.");
              await loadCases(false);
            } catch (err) {
              showError(err.message);
            }
          });
          return;
        }

        const draftMismatchBtn = event.target.closest("#case-draft-mismatch-btn");
        if (draftMismatchBtn) {
          const langSel = document.getElementById("case-mismatch-lang");
          const chEl = document.getElementById("case-reply-channel");
          const toEl = document.getElementById("case-reply-to");
          const bodyEl = document.getElementById("case-reply-body");
          const detEl = document.getElementById("case-reply-details");
          await withBusyBtn(draftMismatchBtn, "Drafting...", async () => {
            try {
              const res = await casesApiFetch(
                `/api/v1/crm/cases/${encodeURIComponent(draftMismatchBtn.dataset.caseId)}/draft-mismatch-reply`,
                {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    language: langSel ? langSel.value : "english",
                    channel: chEl ? chEl.value : "",
                    recipient: toEl ? toEl.value.trim() : "",
                    stage_approval: false,
                  }),
                }
              );
              if (detEl) detEl.open = true;
              if (chEl && res.channel) chEl.value = res.channel;
              if (toEl && res.recipient) toEl.value = res.recipient;
              if (bodyEl && res.draft) {
                bodyEl.value = res.draft;
                bodyEl.focus();
              }
              showSaved("Mismatch clarification drafted below. Review and click Prepare Reply for Approval.");
            } catch (err) {
              showError(err.message);
            }
          });
          return;
        }

        const caseTplApplyBtn = event.target.closest("#case-reply-tpl-apply");
        if (caseTplApplyBtn) {
          const keySel = document.getElementById("case-reply-tpl-select");
          const bodyEl = document.getElementById("case-reply-body");
          const key = keySel ? keySel.value : "";
          if (!key) {
            showError("Pick a saved template first.");
            return;
          }
          const cObj = (caseDetailPayload && caseDetailPayload.case) || {};
          const extObj = cObj.extracted_doc || {};
          const fnds = (caseDetailPayload && caseDetailPayload.findings) || [];
          const diffSummary = fnds
            .filter((f) => ["different", "missing", "uncertain"].includes(String(f.status || "").toLowerCase()))
            .slice(0, 3)
            .map((f) => `${f.label || f.field}: ${f.actual || "Missing"} vs ${f.expected || "Quoted"}`)
            .join("; ");
          await withBusyBtn(caseTplApplyBtn, "Inserting...", async () => {
            try {
              const res = await casesApiFetch(`/api/v1/crm/templates/${encodeURIComponent(key)}/apply`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  customer_name: cObj.sender_name || extObj.customer_name || "",
                  quote_number: cObj.quote_number || "",
                  po_number: extObj.po_number || "",
                  amount: (cObj.quotation_snapshot && cObj.quotation_snapshot.grand_total) ? `₹${cObj.quotation_snapshot.grand_total}` : "",
                  differences: diffSummary,
                }),
              });
              if (bodyEl && res && res.rendered_body) {
                bodyEl.value = res.rendered_body;
                bodyEl.focus();
              }
            } catch (err) {
              showError(err.message);
            }
          });
          return;
        }

        const toggleBtn = event.target.closest(".js-toggle-edit-finding");
        if (toggleBtn) {
          const row = toggleBtn.closest("tr");
          const editRow = row ? row.querySelector(".js-finding-edit-row") : null;
          if (editRow) {
            const hidden = editRow.style.display === "none";
            editRow.style.display = hidden ? "flex" : "none";
          }
          return;
        }

        const saveBtn = event.target.closest(".js-save-finding");
        if (saveBtn) {
          const row = saveBtn.closest("tr");
          const input = row ? row.querySelector(".js-finding-input") : null;
          if (!input) return;
          let cleanVal = input.value.trim();
          if (input.dataset.currency === "1") {
            cleanVal = stripCurrencyFormatting(cleanVal);
            if (!cleanVal || Number.isNaN(Number(cleanVal))) {
              showError("Please enter numeric amount only (₹ symbol is fixed).");
              return;
            }
          }
          saveBtn.disabled = true;
          try {
            const detail = await casesApiFetch(
              `/api/v1/crm/cases/${encodeURIComponent(saveBtn.dataset.caseId)}/findings/${encodeURIComponent(saveBtn.dataset.findingId)}`,
              {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ corrected_value: cleanVal }),
              }
            );
            renderCaseDetail(detail);
            showSaved("Value updated and re-checked against CRM Quotation.");
            await loadCases(false);
          } catch (err) {
            showError(err.message);
          } finally {
            saveBtn.disabled = false;
          }
          return;
        }

        const recheckBtn = event.target.closest("#case-recheck-btn");
        if (recheckBtn) {
          recheckBtn.disabled = true;
          try {
            const detail = await casesApiFetch(
              `/api/v1/crm/cases/${encodeURIComponent(recheckBtn.dataset.caseId)}/recheck`,
              { method: "POST" }
            );
            renderCaseDetail(detail);
            await loadCases(false);
          } catch (err) {
            showError(err.message);
          } finally {
            recheckBtn.disabled = false;
          }
          return;
        }

        const startBtn = event.target.closest("#case-start-workflow-btn");
        if (startBtn) {
          startBtn.disabled = true;
          try {
            await casesApiFetch(
              `/api/v1/crm/cases/${encodeURIComponent(startBtn.dataset.caseId)}/start-workflow`,
              { method: "POST" }
            );
            await openCaseDetail(startBtn.dataset.caseId);
            await loadCases(false);
          } catch (err) {
            showError(err.message);
          } finally {
            startBtn.disabled = false;
          }
          return;
        }

        const resumeBtn = event.target.closest("#case-resume-workflow-btn");
        if (resumeBtn) {
          resumeBtn.disabled = true;
          try {
            await casesApiFetch(
              `/api/v1/crm/cases/${encodeURIComponent(resumeBtn.dataset.caseId)}/resume-workflow`,
              { method: "POST" }
            );
            await openCaseDetail(resumeBtn.dataset.caseId);
            await loadCases(false);
          } catch (err) {
            showError(err.message);
          } finally {
            resumeBtn.disabled = false;
          }
          return;
        }

        const decideBtn = event.target.closest(".js-decide-approval");
        if (decideBtn) {
          decideBtn.disabled = true;
          const origTxt = decideBtn.textContent;
          decideBtn.textContent = "Processing...";
          try {
            const res = await casesApiFetch(
              `/api/v1/crm/approvals/${encodeURIComponent(decideBtn.dataset.approvalId)}/decision`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ decision: decideBtn.dataset.decision }),
              }
            );
            await openCaseDetail(decideBtn.dataset.caseId);
            await loadCases(false);
            const act = (res && res.approval && res.approval.action) || "";
            const nextAct = (res && res.next_approval && res.next_approval.action) || "";
            if (decideBtn.dataset.decision === "rejected") {
              showSaved("Request rejected safely. No CRM changes were made.");
            } else if (act === "create_proforma_invoice") {
              const piNo = (res && res.result && res.result.pi_number) || "PI";
              showSaved(`${piNo} saved in CRM! Next Step: Click "Approve & Create Sales Order" below.`);
            } else if (act === "create_sales_order") {
              const ordNo = (res && res.result && res.result.order_number) || "Sales Order";
              showSaved(`${ordNo} created in CRM! Next Step: Mark Team Handoff Done below.`);
            } else if (nextAct) {
              showSaved("Approved! Next step card is ready below.");
            } else {
              showSaved("Approved & executed cleanly in CRM.");
            }
          } catch (err) {
            showError(err.message);
            const cidRef = decideBtn.dataset.caseId;
            if (cidRef) {
              await openCaseDetail(cidRef);
              await loadCases(false);
              const detailBody = document.querySelector("#case-detail-pane .crm-card-body");
              if (detailBody) {
                const warn = document.createElement("div");
                warn.className = "case-status-banner is-blocked";
                warn.style.marginTop = "8px";
                warn.textContent = err.message || "Could not execute this approval.";
                detailBody.prepend(warn);
              }
            }
          } finally {
            decideBtn.disabled = false;
            decideBtn.textContent = origTxt;
          }
          return;
        }

        const handoffBtn = event.target.closest(".js-handoff-status");
        if (handoffBtn) {
          const allHandoffBtns = Array.from(document.querySelectorAll(".js-handoff-status"));
          allHandoffBtns.forEach((b) => { b.disabled = true; });
          try {
            await casesApiFetch(
              `/api/v1/crm/cases/${encodeURIComponent(handoffBtn.dataset.caseId)}/handoff/${encodeURIComponent(handoffBtn.dataset.taskId)}/status`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ status: handoffBtn.dataset.status }),
              }
            );
            await openCaseDetail(handoffBtn.dataset.caseId);
            await loadCases(false);
          } catch (err) {
            showError(err.message);
          } finally {
            allHandoffBtns.forEach((b) => { b.disabled = false; });
          }
          return;
        }

        const stageReplyBtn = event.target.closest("#case-stage-reply-btn");
        if (stageReplyBtn) {
          const chEl = document.getElementById("case-reply-channel");
          const toEl = document.getElementById("case-reply-to");
          const bodyEl = document.getElementById("case-reply-body");
          stageReplyBtn.disabled = true;
          try {
            await casesApiFetch(
              `/api/v1/crm/cases/${encodeURIComponent(stageReplyBtn.dataset.caseId)}/send-reply`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  channel: chEl ? chEl.value : "whatsapp",
                  recipient: toEl ? toEl.value.trim() : "",
                  body: bodyEl ? bodyEl.value.trim() : "",
                }),
              }
            );
            await openCaseDetail(stageReplyBtn.dataset.caseId);
            try { localStorage.removeItem(draftStorageKey("case", stageReplyBtn.dataset.caseId)); } catch (_e) {}
            await loadCases(false);
          } catch (err) {
            showError(err.message);
          } finally {
            stageReplyBtn.disabled = false;
          }
        }
      });
    }

    let selectedApprovalKey = "";
    let crmApprovalHistory = [];

    function approvalCategoryLabel(act) {
      if (act === "create_proforma_invoice") return "Proforma Invoice";
      if (act === "create_sales_order") return "Sales Order";
      if (act === "approve_po_mismatch_override") return "PO Mismatch";
      if (act === "send_customer_reply" || act === "send_clarification" || act === "inbox_reply") return "Customer Reply";
      return "Workflow Approval";
    }

    function unifiedApprovalRows() {
      const crmRows = (crmApprovalActionFilter === "history" ? crmApprovalHistory : crmApprovalsCache).map((a) => ({
        key: `crm:${a.approval_id}`,
        kind: "crm",
        action: a.action || "workflow",
        categoryLabel: approvalCategoryLabel(a.action),
        title: a.title || approvalCategoryLabel(a.action),
        subtitle: a.case_id ? `Case ${a.case_id}` : "CRM Action",
        summary: formatApprovalSummary(a) || a.title || "Needs human sign-off before updating CRM.",
        role: String(a.eligible_role || "Admin").replaceAll("_", " "),
        status: String(a.decision || "pending").toLowerCase(),
        raw: a
      }));

      const inboxRows = (crmApprovalActionFilter === "history"
        ? inbox.filter((m) => m.status === "replied" || m.status === "skipped")
        : inbox.filter((m) => m.status === "pending")
      ).map((m) => ({
        key: `inbox:${m.id}`,
        kind: "inbox",
        action: "send_customer_reply",
        categoryLabel: `${channelName(m.channel)} Reply`,
        title: m.sender || "Customer Reply",
        subtitle: m.handle || channelName(m.channel),
        summary: m.draft ? `Suggested reply: "${String(m.draft).slice(0, 120)}"` : (m.summary || m.body || ""),
        role: "Any Member",
        status: m.status === "replied" ? "approved" : (m.status === "skipped" ? "rejected" : "pending"),
        raw: m
      }));

      return [...crmRows, ...inboxRows];
    }

    function closeApprovalDrawer() {
      selectedApprovalKey = "";
      const drawer = document.getElementById("approval-right-panel");
      if (drawer) drawer.hidden = true;
      document.querySelectorAll("#approval-table-body tr.is-selected").forEach((tr) => tr.classList.remove("is-selected"));
    }

    function openApprovalDrawer(rowKey) {
      selectedApprovalKey = rowKey;
      const rows = unifiedApprovalRows();
      const row = rows.find((r) => r.key === rowKey);
      renderPendingCrmApprovals();
      const drawer = document.getElementById("approval-right-panel");
      if (!drawer || !row) return;
      drawer.hidden = false;
      const titleEl = document.getElementById("appr-drawer-title");
      if (titleEl) titleEl.textContent = row.title;
      const metaEl = document.getElementById("appr-drawer-meta");
      if (metaEl) metaEl.textContent = `${row.categoryLabel} · Role: ${row.role}`;

      const bodyEl = document.getElementById("approval-drawer-body");
      const footerEl = document.getElementById("approval-drawer-footer");
      if (row.kind === "crm") {
        const a = row.raw;
        bodyEl.innerHTML = `
          <div class="crm-identity-box">
            <strong>What Will Happen Upon Approval</strong>
            <p class="hint" style="margin:6px 0 0;color:#0f172a;">${escapeHtml(row.summary)}</p>
          </div>
          ${a.case_id ? `<div><a href="/admin/cases" class="secondary-btn" style="padding:6px 12px;font-size:12px;text-decoration:none;">Open Case ${escapeHtml(a.case_id)}</a></div>` : ""}
          <div><span class="hint">Status: <strong>${escapeHtml(row.status)}</strong></span></div>
        `;
        footerEl.innerHTML = row.status === "pending"
          ? `
            <button type="button" class="primary-btn js-dock-decide" data-approval-id="${escapeHtml(a.approval_id)}" data-decision="approved">Approve &amp; Execute</button>
            <button type="button" class="clear js-dock-decide" data-approval-id="${escapeHtml(a.approval_id)}" data-decision="rejected">Reject</button>
          `
          : `<span class="hint">Already decided: <strong>${escapeHtml(row.status)}</strong></span>`;
      } else {
        const m = row.raw;
        bodyEl.innerHTML = `
          <div class="crm-identity-box">
            <strong>Customer Message (${escapeHtml(channelName(m.channel))})</strong>
            <p style="margin:6px 0 0;font-size:13px;color:#0f172a;">${escapeHtml(m.body || "")}</p>
            ${m.reason ? `<p class="hint" style="margin:6px 0 0;">Safety note: ${escapeHtml(m.reason)}</p>` : ""}
          </div>
          <div class="crm-ai-box">
            <div class="label" style="margin-bottom:6px;">Reply Draft to Approve</div>
            <textarea id="appr-reply-draft" rows="4" maxlength="2000">${escapeHtml(m.draft || "")}</textarea>
          </div>
        `;
        footerEl.innerHTML = row.status === "pending"
          ? `
            <button type="button" class="primary-btn js-appr-inbox-send" data-id="${m.id}">Approve &amp; Queue Reply</button>
            <button type="button" class="clear js-appr-inbox-skip" data-id="${m.id}">Reject</button>
          `
          : `<span class="hint">Already decided: <strong>${escapeHtml(row.status)}</strong></span>`;
      }
    }

    function renderPendingCrmApprovals() {
      const tbody = document.getElementById("approval-table-body");
      const badgeEl = document.getElementById("appr-total-badge");
      const allPendingCount = crmApprovalsCache.length + inbox.filter((m) => m.status === "pending").length;
      if (badgeEl) badgeEl.textContent = `${allPendingCount} Pending`;

      const navBadge = el("nav-pending");
      if (navBadge) {
        navBadge.hidden = allPendingCount === 0;
        navBadge.textContent = allPendingCount ? String(allPendingCount) : "";
      }
      const topBell = document.getElementById("top-pending");
      if (topBell) {
        topBell.hidden = allPendingCount === 0;
        topBell.textContent = allPendingCount ? String(allPendingCount) : "";
      }

      if (!tbody) return;
      const allRows = unifiedApprovalRows();
      const catCounts = {
        all: crmApprovalsCache.length + inbox.filter((m) => m.status === "pending").length,
        create_proforma_invoice: crmApprovalsCache.filter((a) => a.action === "create_proforma_invoice").length,
        create_sales_order: crmApprovalsCache.filter((a) => a.action === "create_sales_order").length,
        approve_po_mismatch_override: crmApprovalsCache.filter((a) => a.action === "approve_po_mismatch_override").length,
        send_customer_reply: crmApprovalsCache.filter((a) => a.action === "send_customer_reply" || a.action === "send_clarification").length + inbox.filter((m) => m.status === "pending").length,
        history: crmApprovalHistory.length + inbox.filter((m) => m.status === "replied" || m.status === "skipped").length
      };
      const catLabels = {
        all: "All Pending",
        create_proforma_invoice: "Proforma Invoices",
        create_sales_order: "Sales Orders",
        approve_po_mismatch_override: "PO Mismatches",
        send_customer_reply: "Customer Replies",
        history: "Decision History"
      };
      const pillsBox = document.getElementById("approval-category-pills");
      if (pillsBox) {
        pillsBox.querySelectorAll("[data-appr-cat]").forEach((btn) => {
          const k = btn.getAttribute("data-appr-cat") || "all";
          btn.classList.toggle("on", crmApprovalActionFilter === k);
          btn.innerHTML = `${escapeHtml(catLabels[k] || k)} <span class="ws-count-chip">${catCounts[k] ?? 0}</span>`;
        });
      }

      const q = crmApprovalSearch.trim().toLowerCase();
      const filtered = allRows.filter((r) => {
        if (crmApprovalActionFilter !== "all" && crmApprovalActionFilter !== "history") {
          if (crmApprovalActionFilter === "send_customer_reply") {
            if (r.action !== "send_customer_reply" && r.action !== "send_clarification") return false;
          } else if (r.action !== crmApprovalActionFilter) {
            return false;
          }
        }
        if (q) {
          const hay = `${r.title} ${r.subtitle} ${r.summary} ${r.categoryLabel} ${r.role}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const paged = slicePage(filtered, crmApprovalPage, crmApprovalPageSize);
      crmApprovalPage = paged.page;
      const SAFE_BATCH_ACTIONS = new Set(["send_customer_reply", "send_clarification", "inbox_reply", "create_or_update_lead", "update_lead_stage"]);
      tbody.innerHTML = paged.items.length
        ? paged.items.map((r) => {
            const stPill = r.status === "pending"
              ? '<span class="crm-pill is-warning">Pending Review</span>'
              : (r.status === "approved" ? '<span class="crm-pill is-success">Approved</span>' : '<span class="crm-pill is-slate">Rejected</span>');
            const isSel = r.key === selectedApprovalKey ? "is-selected" : "";
            const canBatch = r.kind === "crm" && r.status === "pending" && SAFE_BATCH_ACTIONS.has(String(r.action || ""));
            const chkCell = canBatch
              ? `<input type="checkbox" class="js-appr-batch-chk" data-batch-aid="${escapeHtml(r.raw.approval_id || "")}" aria-label="Select reply ${escapeHtml(r.title)}" />`
              : (r.status === "pending" ? '<span class="hint" title="Requires single review">1-by-1</span>' : "");
            return `
              <tr data-appr-key="${escapeHtml(r.key)}" class="${isSel}">
                <td>${chkCell}</td>
                <td><span class="crm-pill is-info">${escapeHtml(r.categoryLabel)}</span></td>
                <td>
                  <strong style="display:block;font-size:13px;color:#0f172a;">${escapeHtml(r.title)}</strong>
                  <div class="hint" style="margin:0;font-size:11.5px;">${escapeHtml(r.subtitle)}</div>
                </td>
                <td><div style="font-size:12.5px;color:#334155;max-width:360px;">${escapeHtml(r.summary)}</div></td>
                <td><span class="crm-pill is-slate">${escapeHtml(r.role)}</span></td>
                <td>${stPill}</td>
                <td style="text-align:right;white-space:nowrap;">
                  <button type="button" class="secondary-btn js-appr-review" data-appr-key="${escapeHtml(r.key)}" style="padding:4px 10px;font-size:11.5px;">Review</button>
                </td>
              </tr>
            `;
          }).join("")
        : `<tr><td colspan="7" class="empty" style="text-align:center;padding:24px;">${crmApprovalActionFilter === "history" ? "No approval decisions recorded yet." : "All caught up — no approvals waiting right now."}</td></tr>`;
      syncBatchApprovalBar();

      renderPagerInto(document.getElementById("approval-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "approvals",
        sizeOptions: [5, 10, 20],
        onPage: (next) => { crmApprovalPage = next; renderPendingCrmApprovals(); },
        onSize: (sz) => { crmApprovalPageSize = sz; crmApprovalPage = 1; renderPendingCrmApprovals(); }
      });
    }

    async function loadPendingCrmApprovals() {
      if (!readSavedToken()) {
        crmApprovalsCache = [];
        crmApprovalHistory = [];
        renderPendingCrmApprovals();
        return;
      }
      try {
        const bgApprovals = moduleName !== "approval";
        const [pendRes, allRes] = await Promise.all([
          casesApiFetch("/api/v1/crm/approvals?decision=pending&limit=100", { background: bgApprovals }),
          casesApiFetch("/api/v1/crm/approvals?limit=60", { background: bgApprovals }).catch(() => ({ items: [] }))
        ]);
        crmApprovalsCache = Array.isArray(pendRes.items) ? pendRes.items : [];
        const histAll = Array.isArray(allRes.items) ? allRes.items : [];
        crmApprovalHistory = histAll.filter((a) => String(a.decision || "").toLowerCase() !== "pending");
      } catch (_e) {
        crmApprovalsCache = [];
        crmApprovalHistory = [];
      }
      renderPendingCrmApprovals();
    }

    const approvalPanelEl = document.getElementById("approval-panel");
    if (approvalPanelEl) {
      approvalPanelEl.addEventListener("click", async (event) => {
        const catBtn = event.target.closest("[data-appr-cat]");
        if (catBtn) {
          crmApprovalActionFilter = catBtn.dataset.apprCat || "all";
          crmApprovalPage = 1;
          renderPendingCrmApprovals();
          return;
        }
        if (event.target.closest("#approval-refresh-btn")) {
          await loadPendingCrmApprovals();
          await refresh();
          return;
        }
        if (event.target.closest("#approval-drawer-close")) {
          closeApprovalDrawer();
          return;
        }
        if (event.target.closest(".js-appr-batch-chk")) {
          return;
        }
        const rowTrigger = event.target.closest("[data-appr-key]");
        if (rowTrigger) {
          openApprovalDrawer(rowTrigger.dataset.apprKey);
          return;
        }
        const decideBtn = event.target.closest(".js-dock-decide");
        if (decideBtn) {
          decideBtn.disabled = true;
          try {
            await casesApiFetch(`/api/v1/crm/approvals/${encodeURIComponent(decideBtn.dataset.approvalId)}/decision`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ decision: decideBtn.dataset.decision }),
            });
            closeApprovalDrawer();
            await loadPendingCrmApprovals();
          } catch (err) {
            showError(err.message);
            decideBtn.disabled = false;
          }
          return;
        }
        const sendInboxBtn = event.target.closest(".js-appr-inbox-send");
        if (sendInboxBtn) {
          const draftEl = document.getElementById("appr-reply-draft");
          const itemIdNum = Number(sendInboxBtn.dataset.id);
          await sendInboxReplyWithProgress(itemIdNum, draftEl ? draftEl.value : "", () => {
            closeApprovalDrawer();
            renderPendingCrmApprovals();
          });
          return;
        }
        const skipInboxBtn = event.target.closest(".js-appr-inbox-skip");
        if (skipInboxBtn) {
          skipInboxBtn.disabled = true;
          try {
            await postJson(`/api/inbox/${skipInboxBtn.dataset.id}/skip`, {});
            closeApprovalDrawer();
            await refresh();
            renderPendingCrmApprovals();
          } catch (err) {
            showError(err.message);
            skipInboxBtn.disabled = false;
          }
        }
      });
    }
    if (document.getElementById("approval-search")) {
      document.getElementById("approval-search").addEventListener("input", (event) => {
        crmApprovalSearch = event.target.value || "";
        crmApprovalPage = 1;
        renderPendingCrmApprovals();
      });
    }

    function paintActivityItems(items, totalCount) {
      const listEl = document.getElementById("list");
      const standaloneHint = document.getElementById("list-standalone-hint");
      if (!listEl && !standaloneHint) return;

      if (!items.length) {
        const hasFilter = Boolean(alogSearchQuery || (search && search.value.trim()) || alogSource !== "all");
        const emptyMsg = hasFilter
          ? '<div class="empty">No activity entries match your current filter or search.</div>'
          : '<div class="empty">No activity recorded yet. Start a conversation on Desk to see history here.</div>';
        if (listEl) listEl.innerHTML = emptyMsg;
        if (standaloneHint && (!totalCount || totalCount === 0)) standaloneHint.innerHTML = emptyMsg;
        return;
      }

      const cardsHtml = items.map((item) => {
        const badge = getSourceBadge(item.source);
        const key = String(item.turn_id || ("log-" + item.id));
        const replyText = String(item.reply || "");
        const isLong = replyText.length > 210 || replyText.includes("\n");
        const isExpanded = alogExpandedKeys.has(key);
        const tags = Array.isArray(item.card_types) ? item.card_types.map(humanizeCardType).filter(Boolean) : [];
        return `
          <article class="alog-card" data-alog-key="${escapeHtml(key)}">
            <div class="alog-card-head">
              <div class="alog-card-meta">
                <span class="alog-seq">#${escapeHtml(String(item.id || ""))}</span>
                <span class="alog-source-pill ${badge.cls}">${escapeHtml(badge.label)}</span>
                ${tags.map((t) => `<span class="alog-tag-chip">${escapeHtml(t)}</span>`).join("")}
                ${item.confirm_status ? `<span class="alog-tag-chip">${escapeHtml(item.confirm_status === "executed" ? "Confirmed" : item.confirm_status)}</span>` : ""}
              </div>
              <div class="alog-card-actions">
                <span class="alog-time">${escapeHtml(formatLogTimestamp(item.time))}</span>
                <button type="button" class="alog-copy-btn" data-alog-copy="${escapeHtml(key)}">Copy</button>
              </div>
            </div>
            <div class="alog-query-row">${escapeHtml(item.text || "")}</div>
            <div class="alog-reply-row${isLong && !isExpanded ? " is-clamped" : ""}" data-alog-reply="${escapeHtml(key)}">${escapeHtml(replyText)}</div>
            ${isLong ? `<div><button type="button" class="alog-expand-btn" data-alog-toggle="${escapeHtml(key)}">${isExpanded ? "Show less" : "Show more"}</button></div>` : ""}
          </article>
        `;
      }).join("");

      if (listEl) {
        listEl.innerHTML = cardsHtml;
        listEl.querySelectorAll("[data-alog-toggle]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const key = btn.getAttribute("data-alog-toggle");
            if (!key) return;
            if (alogExpandedKeys.has(key)) alogExpandedKeys.delete(key);
            else alogExpandedKeys.add(key);
            const replyDiv = listEl.querySelector(`[data-alog-reply="${CSS.escape(key)}"]`);
            if (replyDiv) replyDiv.classList.toggle("is-clamped", !alogExpandedKeys.has(key));
            btn.textContent = alogExpandedKeys.has(key) ? "Show less" : "Show more";
          });
        });
        listEl.querySelectorAll("[data-alog-copy]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const key = btn.getAttribute("data-alog-copy");
            const replyDiv = key ? listEl.querySelector(`[data-alog-reply="${CSS.escape(key)}"]`) : null;
            if (!replyDiv || !navigator.clipboard) return;
            navigator.clipboard.writeText(replyDiv.textContent || "").then(() => {
              btn.textContent = "Copied";
              setTimeout(() => { btn.textContent = "Copy"; }, 1200);
            }).catch(() => {});
          });
        });
      }
      if (standaloneHint && (!activeAccount || activeAccount.auth_mode !== "crm")) {
        standaloneHint.innerHTML = cardsHtml;
      }
    }

    async function loadActivityLog() {
      if (!document.getElementById("list") && !document.getElementById("list-standalone-hint")) return;
      const qVal = (alogSearchQuery || (search && search.value.trim()) || "").trim();
      const headers = {};
      const token = readSavedToken();
      if (token) headers.Authorization = "Bearer " + token;
      const params = new URLSearchParams({
        page: String(alogPage),
        page_size: String(alogPageSize),
        source: alogSource,
        q: qVal
      });
      const res = await fetch("/api/admin/activity-log?" + params.toString(), { headers }).catch(() => null);
      if (!res || !res.ok) return;
      const data = await res.json().catch(() => null);
      if (!data) return;

      alogPage = Number(data.page || 1);
      const counts = data.counts || {};
      const cntAll = document.getElementById("alog-cnt-all");
      const cntCrm = document.getElementById("alog-cnt-crm");
      const cntLocal = document.getElementById("alog-cnt-local");
      const cntErr = document.getElementById("alog-cnt-errors");
      if (cntAll) cntAll.textContent = String(counts.all ?? data.total ?? 0);
      if (cntCrm) cntCrm.textContent = String(counts.crm ?? 0);
      if (cntLocal) cntLocal.textContent = String(counts.local ?? 0);
      if (cntErr) cntErr.textContent = String(counts.errors ?? 0);

      paintActivityItems(Array.isArray(data.items) ? data.items : [], counts.all ?? data.total ?? 0);
      renderPaginationBar(
        Number(data.total || 0),
        Number(data.page || 1),
        Number(data.page_size || alogPageSize),
        Number(data.total_pages || 1)
      );
    }

    function renderLog() {
      loadActivityLog();
    }

    document.querySelectorAll("[data-alog-source]").forEach((btn) => {
      btn.addEventListener("click", () => {
        alogSource = btn.getAttribute("data-alog-source") || "all";
        alogPage = 1;
        document.querySelectorAll("[data-alog-source]").forEach((b) => {
          b.classList.toggle("is-active", b.getAttribute("data-alog-source") === alogSource);
        });
        loadActivityLog();
      });
    });

    function showDesk(bootAccount = null, options = {}) {
      el("gate").hidden = true;
      document.querySelector(".app").hidden = false;
      if (!options.offlineBoot) {
        loadProfile(bootAccount);
        loadExceptionsQueue().catch(() => {});
      }
      if (!poll) {
        refresh();
        poll = setInterval(refresh, 3000);
      }
      if (!options.offlineBoot && window.WesalTour && typeof window.WesalTour.onWorkspaceReady === "function") {
        window.WesalTour.onWorkspaceReady(moduleName);
      }
    }

    // ---- Day 7: SLA Monitoring (`J-301`) & Exception Recovery (`J-303`) ----
    let slaCache = null;
    let slaStatusFilter = "open";
    let slaKindFilter = "all";
    let slaSearchTerm = "";
    let slaPage = 1;

    function formatSlaDuration(minutes) {
      const mins = Math.max(0, Math.round(Number(minutes || 0)));
      if (mins < 60) return `${mins}m`;
      const days = Math.floor(mins / 1440);
      const hrs = Math.floor((mins % 1440) / 60);
      const rem = mins % 60;
      if (days > 0) return hrs > 0 ? `${days}d ${hrs}h` : `${days}d`;
      return rem > 0 ? `${hrs}h ${rem}m` : `${hrs}h`;
    }

    const IN_HOLIDAY_LABELS = {
      "2026-01-26": "Republic Day", "2027-01-26": "Republic Day",
      "2026-03-04": "Holi", "2027-03-22": "Holi",
      "2026-03-21": "Eid-ul-Fitr", "2027-03-10": "Eid-ul-Fitr",
      "2026-03-31": "Mahavir Jayanti", "2027-04-19": "Mahavir Jayanti",
      "2026-04-01": "Bank Closing", "2027-04-01": "Bank Closing",
      "2026-04-03": "Good Friday", "2027-03-26": "Good Friday",
      "2026-05-01": "Labour / Buddha Purnima", "2027-05-01": "Labour Day",
      "2026-05-27": "Bakri Eid", "2027-05-17": "Bakri Eid",
      "2026-06-26": "Muharram", "2027-06-15": "Muharram",
      "2026-08-15": "Independence Day", "2027-08-15": "Independence Day",
      "2026-09-14": "Ganesh Chaturthi", "2027-09-04": "Ganesh Chaturthi",
      "2026-10-02": "Gandhi Jayanti", "2027-10-02": "Gandhi Jayanti",
      "2026-10-20": "Dussehra", "2027-10-10": "Dussehra",
      "2026-11-08": "Diwali", "2027-10-29": "Diwali",
      "2026-11-24": "Guru Nanak Jayanti", "2027-11-14": "Guru Nanak Jayanti",
      "2026-12-25": "Christmas", "2027-12-25": "Christmas",
    };

    const IN_HOLIDAY_TEMPLATES = {
      in_national_26_27: ["2026-01-26", "2026-08-15", "2026-10-02", "2027-01-26", "2027-08-15", "2027-10-02"],
      in_corp_2026: ["2026-01-26", "2026-03-04", "2026-04-03", "2026-05-01", "2026-08-15", "2026-09-14", "2026-10-02", "2026-10-20", "2026-11-08", "2026-11-24", "2026-12-25"],
      in_corp_2027: ["2027-01-26", "2027-03-22", "2027-03-26", "2027-05-01", "2027-08-15", "2027-09-04", "2027-10-02", "2027-10-10", "2027-10-29", "2027-11-14", "2027-12-25"],
      in_bank_2026: ["2026-01-26", "2026-03-04", "2026-03-21", "2026-03-31", "2026-04-01", "2026-04-03", "2026-05-01", "2026-05-27", "2026-06-26", "2026-08-15", "2026-09-14", "2026-10-02", "2026-10-20", "2026-11-08", "2026-11-24", "2026-12-25"],
      in_bank_2027: ["2027-01-26", "2027-03-10", "2027-03-22", "2027-03-26", "2027-04-01", "2027-04-19", "2027-05-01", "2027-05-17", "2027-06-15", "2027-08-15", "2027-09-04", "2027-10-02", "2027-10-10", "2027-10-29", "2027-11-14", "2027-12-25"],
    };

    function parseHolidayList(raw) {
      return Array.from(
        new Set(
          String(raw || "")
            .split(/[\s,;]+/)
            .map((s) => s.trim())
            .filter((s) => /^\d{4}-\d{2}-\d{2}$/.test(s))
        )
      ).sort();
    }

    let customHolidayLabels = {};
    let editingHolidayDate = "";

    function getHolidayLabel(dateStr) {
      return (customHolidayLabels[dateStr] || IN_HOLIDAY_LABELS[dateStr] || "").trim();
    }

    function updateSlaLivePreview() {
      const dayNames = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
      const wdays = Array.from(document.querySelectorAll("#sla-working-days input[type='checkbox']:checked"))
        .map((cb) => dayNames[Number(cb.value)])
        .filter(Boolean);
      const tz = document.getElementById("sla-tz")?.value || "Asia/Kolkata";
      const ws = document.getElementById("sla-work-start")?.value || "09:30";
      const we = document.getElementById("sla-work-end")?.value || "18:30";
      const hols = parseHolidayList(document.getElementById("sla-holidays")?.value);
      const iw = Number(document.getElementById("sla-int-warn")?.value || 120);
      const ib = Number(document.getElementById("sla-int-breach")?.value || 240);
      const cw = Number(document.getElementById("sla-cust-warn")?.value || 480);
      const cb = Number(document.getElementById("sla-cust-breach")?.value || 960);

      const cntEl = document.getElementById("sla-holiday-count");
      if (cntEl) cntEl.textContent = `${hols.length} ${hols.length === 1 ? "holiday" : "holidays"}`;

      const thHint = document.getElementById("sla-threshold-human-hint");
      if (thHint) {
        thHint.textContent = `Internal: ${formatSlaDuration(iw)} / ${formatSlaDuration(ib)} · Customer: ${formatSlaDuration(cw)} / ${formatSlaDuration(cb)}`;
      }
      const prevEl = document.getElementById("sla-live-preview-text");
      if (prevEl) {
        const daysLabel = wdays.length ? wdays.join(", ") : "No working days";
        const nextHol = hols.length ? `Next pause: ${hols[hols.length - 1]}${getHolidayLabel(hols[hols.length - 1]) ? ` (${getHolidayLabel(hols[hols.length - 1])})` : ""}` : "No holidays configured";
        prevEl.textContent = `${daysLabel} · ${ws}–${we} (${tz}) · ${hols.length} holidays paused · ${nextHol}`;
      }
    }

    function renderHolidayChips(dates) {
      const box = document.getElementById("sla-holiday-chips");
      if (!box) return;
      const list = Array.isArray(dates) ? dates : parseHolidayList(document.getElementById("sla-holidays")?.value);
      box.innerHTML = list.length
        ? list.map((d) => {
            const lblStr = getHolidayLabel(d);
            const lbl = lblStr ? ` <small>&middot; ${escapeHtml(lblStr)}</small>` : "";
            return `<span class="sla-holiday-chip">
              <span>${escapeHtml(d)}</span>${lbl}
              <button type="button" class="js-edit-holiday" data-date="${escapeHtml(d)}" title="Edit date or name" aria-label="Edit ${escapeHtml(d)}">&#9998;</button>
              <button type="button" class="js-rm-holiday" data-date="${escapeHtml(d)}" title="Remove holiday" aria-label="Remove ${escapeHtml(d)}">&times;</button>
            </span>`;
          }).join("")
        : '<span class="hint" style="font-size:11.5px;">No holidays configured yet — pick an Indian template above, preview it, or add custom dates.</span>';
      updateSlaLivePreview();
    }

    function updatePreviewSelectedCount() {
      const checks = Array.from(document.querySelectorAll("#sla-template-preview-list input.js-preview-chk"));
      const selCount = checks.filter((c) => c.checked).length;
      const hint = document.getElementById("sla-preview-selected-hint");
      if (hint) hint.textContent = `${selCount} of ${checks.length} selected`;
      const btn = document.getElementById("sla-add-selected-template-btn");
      if (btn) btn.textContent = `Add Selected (${selCount}) to Calendar`;
    }

    function renderTemplatePreview(tplKey) {
      const box = document.getElementById("sla-template-preview-box");
      const listEl = document.getElementById("sla-template-preview-list");
      const titleEl = document.getElementById("sla-template-preview-title");
      const selEl = document.getElementById("sla-holiday-template");
      if (!box || !listEl) return;
      const dates = IN_HOLIDAY_TEMPLATES[tplKey];
      if (!dates) {
        box.hidden = true;
        return;
      }
      const existingSet = new Set(parseHolidayList(document.getElementById("sla-holidays")?.value));
      if (titleEl && selEl) {
        const optTxt = selEl.options[selEl.selectedIndex]?.textContent || "Template Preview";
        titleEl.textContent = `Preview: ${optTxt}`;
      }
      listEl.innerHTML = dates.map((d) => {
        const lbl = IN_HOLIDAY_LABELS[d] || "Company Holiday";
        const already = existingSet.has(d);
        return `<label class="sla-preview-item">
          <span class="sla-preview-item-left">
            <input type="checkbox" class="js-preview-chk" value="${escapeHtml(d)}" checked />
            <strong>${escapeHtml(d)}</strong>
            <span>${escapeHtml(lbl)}</span>
          </span>
          <span class="crm-pill ${already ? "is-green" : "is-slate"}">${already ? "Already added" : "New"}</span>
        </label>`;
      }).join("");
      box.hidden = false;
      updatePreviewSelectedCount();
    }

    function setHolidayList(dates) {
      const clean = Array.from(new Set((dates || []).map((d) => String(d).trim()).filter((d) => /^\d{4}-\d{2}-\d{2}$/.test(d)))).sort();
      const inputEl = document.getElementById("sla-holidays");
      if (inputEl) inputEl.value = clean.join(", ");
      renderHolidayChips(clean);
      const previewBox = document.getElementById("sla-template-preview-box");
      const curTpl = document.getElementById("sla-holiday-template")?.value || "";
      if (previewBox && !previewBox.hidden && curTpl) renderTemplatePreview(curTpl);
      return clean;
    }

    function fillSlaPolicyForm(policy) {
      if (!policy) return;
      customHolidayLabels = policy.holiday_labels && typeof policy.holiday_labels === "object" ? { ...policy.holiday_labels } : {};
      editingHolidayDate = "";
      if (document.getElementById("sla-tz")) document.getElementById("sla-tz").value = policy.timezone || "Asia/Kolkata";
      if (document.getElementById("sla-work-start")) document.getElementById("sla-work-start").value = policy.work_start_hhmm || "09:30";
      if (document.getElementById("sla-work-end")) document.getElementById("sla-work-end").value = policy.work_end_hhmm || "18:30";
      if (document.getElementById("sla-int-warn")) document.getElementById("sla-int-warn").value = String(policy.internal_warn_minutes || 120);
      if (document.getElementById("sla-int-breach")) document.getElementById("sla-int-breach").value = String(policy.internal_breach_minutes || 240);
      if (document.getElementById("sla-cust-warn")) document.getElementById("sla-cust-warn").value = String(policy.customer_warn_minutes || 480);
      if (document.getElementById("sla-cust-breach")) document.getElementById("sla-cust-breach").value = String(policy.customer_breach_minutes || 960);
      if (document.getElementById("sla-escalation-owner")) document.getElementById("sla-escalation-owner").value = policy.escalation_owner || "Manager";
      const activeDays = new Set(Array.isArray(policy.working_days) ? policy.working_days.map(Number) : [0, 1, 2, 3, 4, 5]);
      document.querySelectorAll("#sla-working-days input[type='checkbox']").forEach((cb) => {
        cb.checked = activeDays.has(Number(cb.value));
      });
      setHolidayList(policy.holidays || []);
    }

    function renderSlaAlerts() {
      const tbody = document.getElementById("sla-alerts-tbody");
      if (!tbody || !slaCache) return;
      const allAlerts = Array.isArray(slaCache.alerts) ? slaCache.alerts : [];
      const sum = slaCache.summary || {};
      if (document.getElementById("sla-kpi-open")) document.getElementById("sla-kpi-open").textContent = String(sum.open_total || 0);
      if (document.getElementById("sla-kpi-escalated")) document.getElementById("sla-kpi-escalated").textContent = String(sum.escalated_open || 0);
      if (document.getElementById("sla-kpi-ack")) document.getElementById("sla-kpi-ack").textContent = String(sum.acknowledged_open || 0);
      if (document.getElementById("sla-kpi-resolved")) document.getElementById("sla-kpi-resolved").textContent = String(sum.resolved_total || 0);
      if (document.getElementById("sla-open-badge")) document.getElementById("sla-open-badge").textContent = String(sum.open_total || 0);

      if (document.getElementById("sla-cnt-open")) document.getElementById("sla-cnt-open").textContent = String(sum.open_total || 0);
      if (document.getElementById("sla-cnt-escalated")) document.getElementById("sla-cnt-escalated").textContent = String(sum.escalated_open || 0);
      if (document.getElementById("sla-cnt-warning")) document.getElementById("sla-cnt-warning").textContent = String(sum.warning_open || 0);
      if (document.getElementById("sla-cnt-resolved")) document.getElementById("sla-cnt-resolved").textContent = String(sum.resolved_total || 0);
      if (document.getElementById("sla-cnt-all")) document.getElementById("sla-cnt-all").textContent = String(allAlerts.length);

      const q = slaSearchTerm.trim().toLowerCase();
      const filtered = allAlerts.filter((a) => {
        if (slaStatusFilter === "open" && a.status !== "open") return false;
        if (slaStatusFilter === "escalated" && (a.status !== "open" || a.level !== "escalated")) return false;
        if (slaStatusFilter === "warning" && (a.status !== "open" || a.level !== "warning")) return false;
        if (slaStatusFilter === "resolved" && a.status !== "resolved") return false;
        if (slaKindFilter !== "all" && a.timer_kind !== slaKindFilter) return false;
        if (q) {
          const hay = `${a.case_title || ""} ${a.case_id || ""} ${a.summary || ""} ${a.owner || ""} ${a.escalated_to || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      const paged = slicePage(filtered, slaPage, 6);
      slaPage = paged.page;
      tbody.innerHTML = paged.items.length
        ? paged.items.map((a) => {
            const isResolved = a.status === "resolved";
            const isEscalated = !isResolved && a.level === "escalated";
            const rowCls = isResolved ? "is-resolved" : (isEscalated ? "is-escalated" : "is-warning");
            const pillCls = isResolved ? "is-ready" : (isEscalated ? "is-blocked" : "is-missing");
            const stLbl = isResolved ? "Auto-Resolved" : (isEscalated ? "Escalated" : "Warning");
            const kindLbl = a.timer_kind === "waiting_customer" ? "Waiting Customer" : "Internal Wait";
            const elapsed = Number(a.elapsed_business_minutes || 0);
            const warnMin = Math.max(1, Number(a.warn_minutes || 120));
            const breachMin = Math.max(warnMin, Number(a.breach_minutes || 240));
            const pct = Math.min(100, Math.max(6, Math.round((elapsed / breachMin) * 100)));
            const ackBtnHtml = a.status === "open" && !a.acknowledged_at
              ? `<button type="button" class="secondary-btn js-ack-sla" data-alert-id="${escapeHtml(a.alert_id)}" style="padding:5px 10px;font-size:11.5px;">Acknowledge</button>`
              : (a.status === "open" ? '<span class="crm-pill is-slate">Blocker Open</span>' : '<span class="crm-pill is-green">Closed</span>');
            const openCaseHref = a.case_id ? `/admin/cases?case_id=${encodeURIComponent(a.case_id)}` : "/admin/cases";
            return `<tr class="sla-row-card ${rowCls}">
              <td class="sla-cell-case">
                <strong class="sla-case-title">${escapeHtml(a.case_title || a.case_id)}</strong>
                <div class="sla-case-summary">${escapeHtml(a.summary || "")}</div>
                <div class="sla-case-badges">
                  <span class="crm-pill is-slate">${kindLbl}</span>
                  <span class="hint">${escapeHtml(a.case_id || "")}</span>
                </div>
              </td>
              <td class="sla-cell-statusact">
                <div class="sla-status-row">
                  <span class="case-status-pill ${pillCls}">${stLbl}</span>
                  ${a.acknowledged_at ? `<span class="crm-pill is-amber">Ack by ${escapeHtml(a.acknowledged_by || "Team")}</span>` : ""}
                </div>
                <div class="sla-action-row">
                  ${ackBtnHtml}
                  <a class="secondary-btn" href="${openCaseHref}" style="padding:5px 10px;font-size:11.5px;text-decoration:none;">Open Case</a>
                </div>
              </td>
              <td class="sla-cell-wait">
                <small class="fnd-field-cap">Business-Hours Wait</small>
                <div class="sla-wait-head">
                  <span class="sla-wait-value">${escapeHtml(formatSlaDuration(elapsed))} <span class="hint" style="font-weight:500;">(${escapeHtml(String(elapsed))}m)</span></span>
                  <span class="hint">Warn ${escapeHtml(formatSlaDuration(warnMin))} &middot; Breach ${escapeHtml(formatSlaDuration(breachMin))}</span>
                </div>
                <div class="sla-progress-track" aria-hidden="true">
                  <div class="sla-progress-fill ${rowCls}" style="width:${pct}%;"></div>
                </div>
              </td>
              <td class="sla-cell-owner">
                <small class="fnd-field-cap">Owner &amp; Escalation</small>
                <strong style="font-size:12.5px;color:#0f172a;">${escapeHtml(a.owner || "Assigned Team")}</strong>
                <div class="hint" style="margin-top:2px;">${a.escalated_to ? `Escalated to: ${escapeHtml(a.escalated_to)}` : "Within warning window"}</div>
              </td>
            </tr>`;
          }).join("")
        : '<tr><td colspan="4" class="empty">No SLA alerts match this filter.</td></tr>';
      renderPagerInto(document.getElementById("sla-alerts-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "alerts",
        onPage: (next) => { slaPage = next; renderSlaAlerts(); },
      });
    }

    async function loadSlaMonitoring() {
      if (!readSavedToken()) return;
      try {
        slaCache = await casesApiFetch("/api/v1/crm/monitoring/sla");
        fillSlaPolicyForm(slaCache.policy);
        renderSlaAlerts();
      } catch (err) {
        const tbody = document.getElementById("sla-alerts-tbody");
        if (tbody) tbody.innerHTML = `<tr><td colspan="4" class="empty">${escapeHtml(err.message || "Could not load wait alerts. Try refreshing.")}</td></tr>`;
      }
    }

    let excItemsCache = [];
    let excCatFilter = "all";
    let excStatusFilter = "open";
    let excSearchTerm = "";
    let excPage = 1;

    function renderExceptionsTable() {
      const tbody = document.getElementById("exc-table-tbody");
      if (!tbody) return;
      const q = excSearchTerm.trim().toLowerCase();
      const filtered = excItemsCache.filter((ex) => {
        if (excCatFilter !== "all" && ex.category !== excCatFilter) return false;
        if (excStatusFilter !== "all" && ex.status !== excStatusFilter) return false;
        if (q) {
          const hay = `${ex.exception_id || ""} ${ex.case_id || ""} ${ex.action || ""} ${ex.operation_id || ""} ${ex.readable_reason || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      const paged = slicePage(filtered, excPage, 8);
      excPage = paged.page;
      tbody.innerHTML = paged.items.length
        ? paged.items.map((ex) => {
            const conf = ex.confirmed_ids || {};
            const partParts = [];
            if (conf.pi_id) partParts.push(`PI #${escapeHtml(String(conf.pi_number || conf.pi_id))}`);
            if (conf.order_id) partParts.push(`Order #${escapeHtml(String(conf.order_id))}`);
            const partialStr = partParts.length ? partParts.join(", ") : "None committed";
            const stCls = ex.status === "open" ? "is-blocked" : "is-ready";
            const catMap = {
              unknown_outcome: "Timed Out — Check CRM",
              validation: "Missing or Invalid Info",
              permission: "Permission Needed",
              conflict: "Changed in CRM — Review",
              temporary: "Temporary Connection Issue",
            };
            const catLabel = catMap[ex.category] || ex.category || "Issue";
            return `<tr>
              <td><strong>${escapeHtml(String(ex.action || "").replaceAll("_", " "))}</strong><div class="hint">${escapeHtml(ex.case_id || "")} &middot; ${escapeHtml(ex.readable_reason || "")}</div></td>
              <td><span class="crm-pill is-warning">${escapeHtml(catLabel)}</span></td>
              <td><code>${escapeHtml(ex.operation_id || "—")}</code><div class="hint">Attempts: ${escapeHtml(String(ex.attempts || 1))}/${escapeHtml(String(ex.max_attempts || 3))}</div></td>
              <td>${partialStr}</td>
              <td><span class="case-status-pill ${stCls}">${escapeHtml(ex.status || "open")}</span></td>
              <td style="white-space:nowrap;">
                ${ex.status === "open" && ex.operation_id ? `<button type="button" class="secondary-btn js-exc-reconcile" data-exc-id="${escapeHtml(ex.exception_id)}" style="padding:4px 8px;font-size:11.5px;">Check CRM</button>` : ""}
                ${ex.status === "open" && ex.retryable ? `<button type="button" class="primary-btn js-exc-retry" data-exc-id="${escapeHtml(ex.exception_id)}" style="padding:4px 8px;font-size:11.5px;">Retry</button>` : ""}
                ${ex.status === "open" ? `<button type="button" class="secondary-btn js-exc-resolve" data-exc-id="${escapeHtml(ex.exception_id)}" style="padding:4px 8px;font-size:11.5px;">Resolve</button>` : ""}
              </td>
            </tr>`;
          }).join("")
        : '<tr><td colspan="6" class="empty">No exceptions match this filter.</td></tr>';
      renderPagerInto(document.getElementById("exc-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "exceptions",
        onPage: (next) => { excPage = next; renderExceptionsTable(); },
      });
    }

    async function loadExceptionsQueue() {
      if (!readSavedToken()) return;
      try {
        const res = await casesApiFetch("/api/v1/crm/exceptions");
        excItemsCache = Array.isArray(res.items) ? res.items : [];
        const c = res.counts || {};
        if (document.getElementById("exc-kpi-open")) document.getElementById("exc-kpi-open").textContent = String(c.open || 0);
        if (document.getElementById("exc-kpi-unknown")) document.getElementById("exc-kpi-unknown").textContent = String(c.unknown_outcome || 0);
        if (document.getElementById("exc-kpi-val")) document.getElementById("exc-kpi-val").textContent = String(c.validation || 0);
        if (document.getElementById("exc-kpi-done")) document.getElementById("exc-kpi-done").textContent = String(c.reconciled || 0);
        if (document.getElementById("exc-open-badge")) document.getElementById("exc-open-badge").textContent = String(c.open || 0);
        const navExc = document.getElementById("nav-exceptions");
        if (navExc) {
          navExc.textContent = String(c.open || 0);
          navExc.hidden = !(c.open > 0);
        }
        renderExceptionsTable();
      } catch (err) {
        const tbody = document.getElementById("exc-table-tbody");
        if (tbody) tbody.innerHTML = `<tr><td colspan="6" class="empty">${escapeHtml(err.message || "Could not load issue queue. Please refresh.")}</td></tr>`;
      }
    }

    if (document.getElementById("monitoring")) {
      document.getElementById("monitoring").addEventListener("click", async (event) => {
        if (event.target.closest("#sla-refresh-btn")) {
          await withBusyBtn(document.getElementById("sla-refresh-btn"), "Refreshing...", () => loadSlaMonitoring());
          return;
        }
        if (event.target.closest("#sla-preview-template-btn")) {
          const tplKey = document.getElementById("sla-holiday-template")?.value || "";
          if (!IN_HOLIDAY_TEMPLATES[tplKey]) {
            showError("Choose an Indian holiday template first to preview.");
            return;
          }
          renderTemplatePreview(tplKey);
          return;
        }
        if (event.target.closest("#sla-preview-close")) {
          const box = document.getElementById("sla-template-preview-box");
          if (box) box.hidden = true;
          return;
        }
        if (event.target.closest("#sla-preview-toggle-all")) {
          const checks = Array.from(document.querySelectorAll("#sla-template-preview-list input.js-preview-chk"));
          const allChecked = checks.length > 0 && checks.every((c) => c.checked);
          checks.forEach((c) => { c.checked = !allChecked; });
          updatePreviewSelectedCount();
          return;
        }
        if (event.target.closest("#sla-add-selected-template-btn")) {
          const picked = Array.from(document.querySelectorAll("#sla-template-preview-list input.js-preview-chk:checked")).map((c) => c.value);
          if (!picked.length) {
            showError("Select at least one holiday in the preview to add.");
            return;
          }
          const cur = parseHolidayList(document.getElementById("sla-holidays")?.value);
          setHolidayList([...cur, ...picked]);
          const box = document.getElementById("sla-template-preview-box");
          if (box) box.hidden = true;
          showSaved(`Added ${picked.length} selected holidays. Click Save SLA Calendar Policy to apply.`);
          return;
        }
        if (event.target.closest("#sla-apply-holiday-template")) {
          const tplKey = document.getElementById("sla-holiday-template")?.value || "";
          const preset = IN_HOLIDAY_TEMPLATES[tplKey];
          if (!preset) {
            showError("Choose an Indian holiday template first.");
            return;
          }
          const cur = parseHolidayList(document.getElementById("sla-holidays")?.value);
          setHolidayList([...cur, ...preset]);
          showSaved(`Added ${preset.length} Indian holidays. Click Save SLA Calendar Policy to apply.`);
          return;
        }
        if (event.target.closest("#sla-add-holiday-btn")) {
          const dVal = (document.getElementById("sla-holiday-picker")?.value || "").trim();
          const lblVal = (document.getElementById("sla-holiday-label")?.value || "").trim();
          if (!/^\d{4}-\d{2}-\d{2}$/.test(dVal)) {
            showError("Pick a valid date to add or update a company holiday.");
            return;
          }
          let cur = parseHolidayList(document.getElementById("sla-holidays")?.value);
          if (editingHolidayDate && editingHolidayDate !== dVal) {
            cur = cur.filter((x) => x !== editingHolidayDate);
            delete customHolidayLabels[editingHolidayDate];
          }
          if (lblVal) customHolidayLabels[dVal] = lblVal;
          else if (editingHolidayDate && dVal === editingHolidayDate) delete customHolidayLabels[dVal];
          editingHolidayDate = "";
          const addBtn = document.getElementById("sla-add-holiday-btn");
          if (addBtn) addBtn.textContent = "+ Add Date";
          setHolidayList([...cur, dVal]);
          if (document.getElementById("sla-holiday-picker")) document.getElementById("sla-holiday-picker").value = "";
          if (document.getElementById("sla-holiday-label")) document.getElementById("sla-holiday-label").value = "";
          return;
        }
        if (event.target.closest("#sla-clear-holidays")) {
          if (!window.confirm("Remove all company holidays from this calendar list?")) return;
          customHolidayLabels = {};
          editingHolidayDate = "";
          const addBtn = document.getElementById("sla-add-holiday-btn");
          if (addBtn) addBtn.textContent = "+ Add Date";
          setHolidayList([]);
          return;
        }
        const editHolBtn = event.target.closest(".js-edit-holiday");
        if (editHolBtn) {
          const d = editHolBtn.dataset.date || "";
          editingHolidayDate = d;
          if (document.getElementById("sla-holiday-picker")) document.getElementById("sla-holiday-picker").value = d;
          if (document.getElementById("sla-holiday-label")) {
            document.getElementById("sla-holiday-label").value = getHolidayLabel(d);
            document.getElementById("sla-holiday-label").focus();
          }
          const addBtn = document.getElementById("sla-add-holiday-btn");
          if (addBtn) addBtn.textContent = "Update Date";
          return;
        }
        const rmHolBtn = event.target.closest(".js-rm-holiday");
        if (rmHolBtn) {
          const rmDate = rmHolBtn.dataset.date || "";
          delete customHolidayLabels[rmDate];
          if (editingHolidayDate === rmDate) {
            editingHolidayDate = "";
            const addBtn = document.getElementById("sla-add-holiday-btn");
            if (addBtn) addBtn.textContent = "+ Add Date";
          }
          const cur = parseHolidayList(document.getElementById("sla-holidays")?.value);
          setHolidayList(cur.filter((d) => d !== rmDate));
          return;
        }
        const stPill = event.target.closest("[data-sla-status]");
        if (stPill) {
          slaStatusFilter = stPill.dataset.slaStatus || "open";
          slaPage = 1;
          document.querySelectorAll("#sla-status-pills button").forEach((b) => b.classList.toggle("is-active", b === stPill));
          renderSlaAlerts();
          return;
        }
        const ackBtn = event.target.closest(".js-ack-sla");
        if (ackBtn) {
          ackBtn.disabled = true;
          try {
            await casesApiFetch(`/api/v1/crm/monitoring/sla/alerts/${encodeURIComponent(ackBtn.dataset.alertId)}/acknowledge`, { method: "POST" });
            showSaved("Alert acknowledged. Blocker remains open until underlying issue clears.");
            await loadSlaMonitoring();
          } catch (err) {
            showError(err.message);
            ackBtn.disabled = false;
          }
        }
      });
      if (document.getElementById("sla-kind-filter")) {
        document.getElementById("sla-kind-filter").addEventListener("change", (e) => {
          slaKindFilter = e.target.value || "all";
          slaPage = 1;
          renderSlaAlerts();
        });
      }
      if (document.getElementById("sla-search")) {
        document.getElementById("sla-search").addEventListener("input", (e) => {
          slaSearchTerm = e.target.value || "";
          slaPage = 1;
          renderSlaAlerts();
        });
      }
      if (document.getElementById("sla-holidays")) {
        document.getElementById("sla-holidays").addEventListener("input", () => {
          renderHolidayChips();
        });
      }
      if (document.getElementById("sla-holiday-template")) {
        document.getElementById("sla-holiday-template").addEventListener("change", (e) => {
          const key = e.target.value || "";
          if (key) renderTemplatePreview(key);
          else {
            const box = document.getElementById("sla-template-preview-box");
            if (box) box.hidden = true;
          }
        });
      }
      if (document.getElementById("sla-template-preview-list")) {
        document.getElementById("sla-template-preview-list").addEventListener("change", () => {
          updatePreviewSelectedCount();
        });
      }
      if (document.getElementById("sla-policy-form")) {
        document.getElementById("sla-policy-form").addEventListener("change", () => updateSlaLivePreview());
        document.getElementById("sla-policy-form").addEventListener("input", () => updateSlaLivePreview());
        document.getElementById("sla-policy-form").addEventListener("submit", async (e) => {
          e.preventDefault();
          const saveBtn = document.getElementById("sla-policy-save-btn");
          const hols = parseHolidayList(document.getElementById("sla-holidays")?.value);
          const labelsToSave = {};
          hols.forEach((d) => {
            if (customHolidayLabels[d]) labelsToSave[d] = customHolidayLabels[d];
          });
          const wdays = Array.from(document.querySelectorAll("#sla-working-days input[type='checkbox']:checked")).map((cb) => Number(cb.value));
          await withBusyBtn(saveBtn, "Saving...", async () => {
            try {
              await casesApiFetch("/api/v1/crm/monitoring/sla-policy", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  timezone: document.getElementById("sla-tz")?.value || "Asia/Kolkata",
                  working_days: wdays.length ? wdays : [0, 1, 2, 3, 4],
                  work_start_hhmm: document.getElementById("sla-work-start")?.value || "09:30",
                  work_end_hhmm: document.getElementById("sla-work-end")?.value || "18:30",
                  internal_warn_minutes: Number(document.getElementById("sla-int-warn")?.value || 120),
                  internal_breach_minutes: Number(document.getElementById("sla-int-breach")?.value || 240),
                  customer_warn_minutes: Number(document.getElementById("sla-cust-warn")?.value || 480),
                  customer_breach_minutes: Number(document.getElementById("sla-cust-breach")?.value || 960),
                  holidays: hols,
                  holiday_labels: labelsToSave,
                  escalation_owner: document.getElementById("sla-escalation-owner")?.value || "Manager",
                }),
              });
              showSaved("Company working hours & holiday calendar saved.");
              await loadSlaMonitoring();
            } catch (err) {
              showError(err.message);
            }
          });
        });
      }
    }

    if (document.getElementById("exceptions")) {
      document.getElementById("exceptions").addEventListener("click", async (event) => {
        if (event.target.closest("#exc-refresh-btn")) {
          await withBusyBtn(document.getElementById("exc-refresh-btn"), "Refreshing...", () => loadExceptionsQueue());
          return;
        }
        const catPill = event.target.closest("[data-exc-cat]");
        if (catPill) {
          excCatFilter = catPill.dataset.excCat || "all";
          excPage = 1;
          document.querySelectorAll("#exc-cat-pills button").forEach((b) => b.classList.toggle("is-active", b === catPill));
          renderExceptionsTable();
          return;
        }
        const recBtn = event.target.closest(".js-exc-reconcile");
        if (recBtn) {
          recBtn.disabled = true;
          try {
            const res = await casesApiFetch(`/api/v1/crm/exceptions/${encodeURIComponent(recBtn.dataset.excId)}/reconcile`, { method: "POST" });
            showSaved(res.reconciled ? "Reconciled cleanly from CRM — no duplicate record created." : (res.reason || "Checked CRM."));
            await loadExceptionsQueue();
          } catch (err) {
            showError(err.message);
            recBtn.disabled = false;
          }
          return;
        }
        const retBtn = event.target.closest(".js-exc-retry");
        if (retBtn) {
          retBtn.disabled = true;
          try {
            await casesApiFetch(`/api/v1/crm/exceptions/${encodeURIComponent(retBtn.dataset.excId)}/retry`, { method: "POST" });
            showSaved("Step retried and resolved.");
            await loadExceptionsQueue();
          } catch (err) {
            showError(err.message);
          } finally {
            retBtn.disabled = false;
          }
          return;
        }
        const resBtn = event.target.closest(".js-exc-resolve");
        if (resBtn) {
          resBtn.disabled = true;
          try {
            await casesApiFetch(`/api/v1/crm/exceptions/${encodeURIComponent(resBtn.dataset.excId)}/resolve`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ note: "Resolved via Workbench" }),
            });
            showSaved("Exception marked resolved.");
            await loadExceptionsQueue();
          } catch (err) {
            showError(err.message);
            resBtn.disabled = false;
          }
        }
      });
      if (document.getElementById("exc-status-filter")) {
        document.getElementById("exc-status-filter").addEventListener("change", (e) => {
          excStatusFilter = e.target.value || "open";
          excPage = 1;
          renderExceptionsTable();
        });
      }
      if (document.getElementById("exc-search")) {
        document.getElementById("exc-search").addEventListener("input", (e) => {
          excSearchTerm = e.target.value || "";
          excPage = 1;
          renderExceptionsTable();
        });
      }
    }

    // ---- Day 8: Automation Rules (`J-401`/`J-402`) & Metrics (`J-403`) ----
    let currentPolicyData = null;

    function fillAutomationPolicyForm(pol, versions, quota, perms) {
      if (!pol) return;
      currentPolicyData = pol;
      const isActive = pol.status === "active";
      if (document.getElementById("pol-version-badge")) document.getElementById("pol-version-badge").textContent = `Version ${pol.policy_version || 1}`;
      const pill = document.getElementById("pol-status-pill");
      if (pill) {
        pill.textContent = isActive ? "Active" : "Paused";
        pill.className = `case-status-pill ${isActive ? "is-ready" : "is-missing"}`;
      }
      const togBtn = document.getElementById("pol-toggle-state-btn");
      if (togBtn) togBtn.textContent = isActive ? "Pause Rules" : "Turn On Rules";

      const safeSet = new Set(Array.isArray(pol.safe_auto_steps) ? pol.safe_auto_steps : []);
      document.querySelectorAll('#pol-form input[name="safe_auto_steps"]').forEach((cb) => {
        cb.checked = safeSet.has(cb.value);
      });
      if (document.getElementById("pol-daily-limit")) document.getElementById("pol-daily-limit").value = String(pol.daily_action_limit || 25);
      if (document.getElementById("pol-monthly-limit")) document.getElementById("pol-monthly-limit").value = String(pol.monthly_budget_limit || 500);
      if (document.getElementById("pol-owner")) document.getElementById("pol-owner").value = pol.routing_default_owner || "Sales Manager";
      if (document.getElementById("pol-min-conf")) document.getElementById("pol-min-conf").value = String(pol.min_match_confidence_pct || 90);
      if (document.getElementById("pol-expires")) document.getElementById("pol-expires").value = String(pol.expires_at || "").slice(0, 10);
      if (document.getElementById("pol-biz-hours")) document.getElementById("pol-biz-hours").checked = Boolean(pol.business_hours_only !== false);

      const g = pol.permission_guards || {};
      if (document.getElementById("guard-admin-activate")) document.getElementById("guard-admin-activate").checked = g.admin_only_rule_activation !== false;
      if (document.getElementById("guard-admin-order")) document.getElementById("guard-admin-order").checked = g.admin_only_order_approval !== false;
      if (document.getElementById("guard-two-person")) document.getElementById("guard-two-person").checked = Boolean(g.two_person_check);
      if (document.getElementById("guard-live-crm")) document.getElementById("guard-live-crm").checked = g.require_live_crm_check !== false;

      // Update KPI Cards
      if (document.getElementById("pol-kpi-status")) document.getElementById("pol-kpi-status").textContent = isActive ? "Active" : "Paused";
      if (document.getElementById("pol-kpi-ver-sub")) {
        document.getElementById("pol-kpi-ver-sub").textContent = isActive
          ? `Version ${pol.policy_version || 1} · Running safely`
          : `Version ${pol.policy_version || 1} · Stopped safely`;
      }
      if (document.getElementById("pol-kpi-steps")) document.getElementById("pol-kpi-steps").textContent = `${safeSet.size} / 4`;
      const q = quota || {};
      if (document.getElementById("pol-kpi-daily")) document.getElementById("pol-kpi-daily").textContent = `${q.used_today || 0} / ${pol.daily_action_limit || 25}`;
      if (document.getElementById("pol-kpi-monthly-sub")) {
        document.getElementById("pol-kpi-monthly-sub").textContent = `${q.used_month || 0} of ${q.limit_month || pol.monthly_budget_limit || 500} monthly credits`;
      }

      if (perms) {
        if (document.getElementById("pol-kpi-role")) document.getElementById("pol-kpi-role").textContent = String(perms.role_name || "Member");
        if (document.getElementById("pol-kpi-role-sub")) {
          document.getElementById("pol-kpi-role-sub").textContent = perms.can_activate
            ? "Full admin control"
            : (perms.can_edit_draft ? "Manager draft only" : "View only (protected)");
        }
        const noticeEl = document.getElementById("pol-role-notice");
        if (noticeEl) {
          if (!perms.can_edit_draft) {
            noticeEl.hidden = false;
            noticeEl.textContent = `View-Only Access (${perms.role_name}): Only Managers or Workspace Admins can change automation settings.`;
          } else if (!perms.can_activate) {
            noticeEl.hidden = false;
            noticeEl.textContent = `Manager Access (${perms.role_name}): You can preview rules and save drafts, but only a Workspace Admin can turn rules On or change credit caps.`;
          } else {
            noticeEl.hidden = true;
          }
        }
        const canEdit = Boolean(perms.can_edit_draft);
        document.querySelectorAll("#pol-form input, #pol-save-btn").forEach((elItem) => { elItem.disabled = !canEdit; });
        if (togBtn) togBtn.disabled = !perms.can_activate;
        ["guard-admin-activate", "guard-admin-order", "guard-two-person", "guard-live-crm", "pol-monthly-limit"].forEach((gid) => {
          const elG = document.getElementById(gid);
          if (elG) elG.disabled = !perms.can_change_guards;
        });
      }

      const verEl = document.getElementById("pol-versions-list");
      if (verEl) {
        verEl.innerHTML = Array.isArray(versions) && versions.length
          ? versions.slice(0, 6).map((v) => `<div style="padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;display:flex;justify-content:space-between;gap:8px;align-items:center;">
              <div>
                <strong style="font-size:12.5px;">Rule v${escapeHtml(String(v.policy_version || 1))}</strong>
                <div class="hint">Updated by ${escapeHtml(v.updated_by || v.activated_by || "Admin")}</div>
              </div>
              <span class="case-status-pill ${v.status === "active" ? "is-ready" : "is-missing"}">${v.status === "active" ? "Active" : "Paused"}</span>
            </div>`).join("")
          : '<p class="hint">Save rules once to start tracking rule history.</p>';
      }
    }

    async function loadAutomationPolicies() {
      if (!readSavedToken()) return;
      try {
        const res = await casesApiFetch("/api/v1/crm/policies");
        fillAutomationPolicyForm(res.policy, res.versions || [], res.quota || {}, res.permissions || null);
        const casesRes = await casesApiFetch("/api/v1/crm/cases").catch(() => ({ cases: [] }));
        const sel = document.getElementById("pol-preview-case");
        if (sel) {
          const curVal = sel.value;
          const opts = ['<option value="">Recent active cases (up to 5)</option>'].concat(
            (casesRes.cases || []).slice(0, 20).map((c) => `<option value="${escapeHtml(c.case_id)}">${escapeHtml(c.title || c.sender_name || c.case_id)}</option>`)
          );
          sel.innerHTML = opts.join("");
          if (curVal) sel.value = curVal;
        }
        // Automatically populate the right-hand Safe Preview on load (0 CRM writes) so right panel feels rich and balanced
        const sim = await casesApiFetch("/api/v1/crm/policies/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ case_id: "", policy_draft: res.policy }),
        }).catch(() => null);
        if (sim) renderPolicyPreview(sim);
      } catch (err) {
        if (document.getElementById("pol-kpi-role-sub")) {
          document.getElementById("pol-kpi-role-sub").textContent = "Could not load rules — refresh page";
        }
        showError(err.message || "Could not load automation rules right now.");
      }
    }

    function renderPolicyPreview(sim) {
      const sumEl = document.getElementById("pol-preview-summary-text") || document.getElementById("pol-preview-summary");
      const listEl = document.getElementById("pol-preview-results");
      if (!sumEl || !listEl || !sim) return;
      const s = sim.summary || {};
      sumEl.innerHTML = `${escapeHtml(sim.note || "Preview only")} &mdash; Auto-run: <strong>${Number(s.would_run || 0)}</strong> &middot; Ask team: <strong>${Number(s.would_ask_approval || 0)}</strong> &middot; Hold: <strong>${Number(s.would_hold || 0)}</strong>`;
      const outMap = {
        would_run: { cls: "is-ready", label: "Would Run Automatically" },
        would_ask_approval: { cls: "is-missing", label: "Would Ask Team First" },
        would_hold: { cls: "is-blocked", label: "Would Pause Safely" },
      };
      listEl.innerHTML = (sim.cases || []).map((c) => `<div style="border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;background:#ffffff;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
          <strong style="font-size:13px;color:#0f172a;">${escapeHtml(c.case_title || c.case_id)}</strong>
          <span class="crm-pill is-slate">${escapeHtml(String(c.readiness || "ready").replaceAll("_", " "))}</span>
        </div>
        <div class="stack" style="gap:6px;">
          ${(c.steps || []).map((st) => {
            const meta = outMap[st.outcome] || { cls: "is-missing", label: st.outcome };
            return `<div class="pol-step-row">
              <div style="min-width:0;">
                <strong style="font-size:12px;color:#0f172a;">${escapeHtml(st.step_title)}</strong>
                <div class="hint" style="font-size:11px;">${escapeHtml(st.reason)}</div>
              </div>
              <span class="case-status-pill ${meta.cls}">${escapeHtml(meta.label)}</span>
            </div>`;
          }).join("")}
        </div>
      </div>`).join("") || '<p class="hint">No cases found to preview.</p>';
    }

    async function loadBusinessMetrics() {
      if (!readSavedToken()) return;
      try {
        const res = await casesApiFetch("/api/v1/crm/metrics");
        const k = res.kpis || {};
        const q = k.quota || {};
        if (document.getElementById("m-kpi-linked")) document.getElementById("m-kpi-linked").textContent = `${k.cases_linked_correctly_pct || 0}%`;
        if (document.getElementById("m-kpi-linked-sub")) document.getElementById("m-kpi-linked-sub").textContent = `${k.cases_linked_correctly_count || 0} of ${k.total_cases || 0} cases linked`;
        if (document.getElementById("m-kpi-fixes")) document.getElementById("m-kpi-fixes").textContent = String(k.extraction_corrections_required || 0);
        if (document.getElementById("m-kpi-comp")) document.getElementById("m-kpi-comp").textContent = String(k.completed_cases || 0);
        if (document.getElementById("m-kpi-blocked-sub")) document.getElementById("m-kpi-blocked-sub").textContent = `${k.blocked_cases || 0} currently waiting/blocked`;
        if (document.getElementById("m-kpi-speed")) document.getElementById("m-kpi-speed").textContent = String(k.median_completion_label || "—");
        if (document.getElementById("m-kpi-wait")) document.getElementById("m-kpi-wait").textContent = String(k.avg_approval_wait_label || "—");
        if (document.getElementById("m-kpi-dups")) document.getElementById("m-kpi-dups").textContent = String(k.duplicate_incidents || 0);
        if (document.getElementById("m-kpi-dups-sub")) document.getElementById("m-kpi-dups-sub").textContent = `${k.duplicate_prevented_count || 0} duplicates stopped safely`;
        if (document.getElementById("m-kpi-touches")) document.getElementById("m-kpi-touches").textContent = String(k.human_interventions_per_run || 0);
        if (document.getElementById("m-kpi-cost")) document.getElementById("m-kpi-cost").textContent = String(k.cost_per_completed_case || 0);
        if (document.getElementById("m-kpi-quota-sub")) document.getElementById("m-kpi-quota-sub").textContent = `${q.used_month || 0} of ${q.limit_month || 500} monthly credits`;

        const out = res.outcomes || {};
        if (document.getElementById("m-outcomes-note")) document.getElementById("m-outcomes-note").textContent = out.awaiting_payment_note || "";
        const outEl = document.getElementById("m-outcomes-list");
        if (outEl) {
          const rows = out.recent_outcomes || [];
          outEl.innerHTML = rows.length
            ? rows.map((r) => `<div style="padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;background:#ffffff;display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap;">
                <div>
                  <strong style="font-size:12.5px;">${escapeHtml(r.title || r.case_id)}</strong>
                  <div class="hint">${escapeHtml(r.pi_number)} &middot; ${escapeHtml(r.order_number)}</div>
                </div>
                <span class="crm-pill ${r.order_number !== "—" ? "is-green" : "is-amber"}">${escapeHtml(r.confirmed_outcome)}</span>
              </div>`).join("")
            : '<p class="hint">No completed CRM Proforma Invoices or Sales Orders recorded yet.</p>';
        }

        const sugEl = document.getElementById("m-suggestions-list");
        if (sugEl) {
          const sugs = res.suggestions || [];
          sugEl.innerHTML = sugs.length
            ? sugs.map((sg) => `<div style="padding:10px 12px;border:1px solid #bfdbfe;border-radius:8px;background:#eff6ff;">
            <strong style="font-size:12.5px;color:#1e40af;">${escapeHtml(sg.title)}</strong>
            <div class="hint" style="margin:3px 0 6px;color:#334155;">${escapeHtml(sg.detail)}</div>
            <a class="secondary-btn" href="${escapeHtml(safeUrl(sg.href) || "/admin/rules")}" style="padding:4px 10px;font-size:11.5px;text-decoration:none;">${escapeHtml(sg.action_label || "Review")}</a>
          </div>`).join("")
            : '<p class="hint">Everything looks balanced — no rule changes suggested right now.</p>';
        }
      } catch (err) {
        const outEl = document.getElementById("m-outcomes-list");
        const sugEl = document.getElementById("m-suggestions-list");
        const msg = escapeHtml(err.message || "Could not load company reports right now.");
        if (outEl) outEl.innerHTML = `<p class="hint">${msg}</p>`;
        if (sugEl) sugEl.innerHTML = '<p class="hint">Click Refresh to try loading insights again.</p>';
      }
    }

    function setSetupChecklistCollapsed(collapsed, persist = false) {
      const stepsEl = el("myday-setup-steps");
      const toggleBtn = el("myday-setup-toggle");
      if (!stepsEl || !toggleBtn) return;
      stepsEl.hidden = Boolean(collapsed);
      toggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      toggleBtn.textContent = collapsed ? "Show Checklist" : "Hide Checklist";
      if (persist) {
        try { localStorage.setItem("wesal_setup_collapsed", collapsed ? "1" : "0"); } catch {}
      }
    }

    async function loadMyDaySummary() {
      const setupStepsEl = el("myday-setup-steps");
      const actionsGridEl = el("myday-actions-grid");
      const priorityListEl = el("myday-priority-list");
      const degradedPill = el("myday-degraded-pill");
      if (!setupStepsEl || !actionsGridEl || !priorityListEl) return;

      if (!readSavedToken()) return;
      if (activeAccount && activeAccount.auth_mode !== "crm") {
        if (el("myday-setup-pill")) el("myday-setup-pill").textContent = "Standalone Mode";
        if (el("myday-setup-subtitle")) {
          el("myday-setup-subtitle").textContent = "Launch Wesal.ai from your CRM sidebar to enable live approvals, WhatsApp, and Gmail.";
        }
        setupStepsEl.innerHTML = '<p class="hint">No CRM workspace connected yet.</p>';
        actionsGridEl.innerHTML = '<p class="hint">Sign in through CRM to see role-tailored priorities here.</p>';
        priorityListEl.innerHTML = "";
        return;
      }

      try {
        const res = await casesApiFetch("/api/v1/crm/my-day");
        const done = Number(res.setup_done_count || 0);
        const total = Number(res.setup_total_count || 3);
        const setupComplete = Boolean(res.setup_complete);

        if (el("myday-role-label")) el("myday-role-label").textContent = String(res.role_label || "My Day · Priority Hub");
        if (el("myday-role-greeting")) el("myday-role-greeting").textContent = String(res.role_greeting || "");
        if (degradedPill) degradedPill.hidden = !Boolean(res.crm_degraded);

        const pillEl = el("myday-setup-pill");
        if (pillEl) {
          pillEl.textContent = `${done} of ${total} Ready`;
          pillEl.className = `crm-pill ${setupComplete ? "is-green" : "is-blue"}`;
        }
        if (el("myday-setup-subtitle")) {
          el("myday-setup-subtitle").textContent = setupComplete
            ? "All core setup steps are ready — your workspace can handle daily tasks smoothly."
            : "Complete these 3 quick steps so Wesal.ai can help you with replies and PO checks.";
        }

        let savedCollapsed = null;
        try { savedCollapsed = localStorage.getItem("wesal_setup_collapsed"); } catch {}
        setSetupChecklistCollapsed(savedCollapsed !== null ? savedCollapsed === "1" : setupComplete, false);

        const steps = Array.isArray(res.setup_checklist) ? res.setup_checklist : [];
        setupStepsEl.innerHTML = steps.map((st) => {
          const href = safeUrl(st.href) || "/admin";
          const screen = (href.split("/").filter(Boolean)[1]) || "home";
          const isDone = Boolean(st.done);
          return `<div class="myday-step${isDone ? " is-done" : ""}">
            <div class="myday-step-top">
              <span class="myday-step-badge">${isDone ? "✓" : escapeHtml(String(st.step_number || ""))}</span>
              <div>
                <div class="myday-step-title">${escapeHtml(st.title)}</div>
                <div class="hint">${escapeHtml(st.detail)}</div>
              </div>
            </div>
            <a class="myday-step-link" href="${escapeHtml(href)}" data-myday-screen="${escapeHtml(screen)}">${escapeHtml(st.cta_label || "Open")} &rarr;</a>
          </div>`;
        }).join("") || '<p class="hint">Setup steps unavailable.</p>';

        const cards = Array.isArray(res.action_cards) ? res.action_cards : [];
        actionsGridEl.innerHTML = cards.map((card) => {
          const href = safeUrl(card.href) || "/admin";
          const screen = (href.split("/").filter(Boolean)[1]) || "home";
          const tone = ["blue", "amber", "red", "green", "neutral"].includes(card.tone) ? card.tone : "neutral";
          return `<a class="myday-action-card tone-${tone}" href="${escapeHtml(href)}" data-myday-screen="${escapeHtml(screen)}">
            <div>
              <div class="myday-action-title">${escapeHtml(card.title)}</div>
              <div class="myday-action-value">${escapeHtml(String(card.display_value ?? card.count ?? 0))}</div>
              <div class="hint">${escapeHtml(card.hint)}</div>
            </div>
            <div class="myday-action-cta">${escapeHtml(card.cta_label || "Open")} &rarr;</div>
          </a>`;
        }).join("") || '<p class="hint">No action cards right now.</p>';

        const items = Array.isArray(res.priority_items) ? res.priority_items : [];
        priorityListEl.innerHTML = items.length
          ? items.map((item) => {
              const href = safeUrl(item.href) || "/admin";
              const screen = (href.split("/").filter(Boolean)[1]) || "home";
              const pillTone = item.tone === "red" ? "is-red" : (item.tone === "amber" ? "is-amber" : "is-blue");
              return `<a class="myday-priority-row" href="${escapeHtml(href)}" data-myday-screen="${escapeHtml(screen)}">
                <div class="myday-priority-main">
                  <span class="crm-pill ${pillTone}">${escapeHtml(item.badge || "Action")}</span>
                  <div>
                    <div class="myday-priority-title">${escapeHtml(item.title)}</div>
                    <div class="myday-priority-sub">${escapeHtml(item.subtitle)}</div>
                  </div>
                </div>
                <span class="myday-action-cta">${escapeHtml(item.cta_label || "Open")} &rarr;</span>
              </a>`;
            }).join("")
          : '<p class="hint">All caught up — no urgent approvals, delayed cases, or send issues right now.</p>';
      } catch (err) {
        if (degradedPill) degradedPill.hidden = true;
        actionsGridEl.innerHTML = `<p class="hint">${escapeHtml(err.message || "Could not load today's summary. Click Refresh to try again.")}</p>`;
        priorityListEl.innerHTML = "";
      }
    }

    async function loadDashboardLiveOverview(forceRefresh = false) {
      const tok = readSavedToken();
      if (!tok || !el("dash-kpi-grid")) return;

      const formatInr = (val) => {
        const n = Number(val || 0);
        if (!Number.isFinite(n) || n <= 0) return "₹0";
        return "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 0 });
      };
      const setTxt = (id, v) => {
        const node = document.getElementById(id);
        if (node) node.textContent = v;
      };
      const setHtml = (id, html) => {
        const node = document.getElementById(id);
        if (node) node.innerHTML = html;
      };
      const renderPills = (id, pills) => {
        const html = (pills || [])
          .map((p) => `<span class="crm-pill ${escapeHtml(p.tone || "is-slate")}">${escapeHtml(p.text)}</span>`)
          .join("");
        setHtml(id, html || '<span class="crm-pill is-slate">No data</span>');
      };
      const renderMiniRows = (id, rows, emptyMsg) => {
        const html = rows && rows.length
          ? rows
              .map(
                (r) => `<a class="dash-mini-row" href="/admin/${escapeHtml(r.screen || "home")}" data-myday-screen="${escapeHtml(r.screen || "home")}">
                  <div style="min-width:0;">
                    <div class="myday-priority-title">${escapeHtml(r.title)}</div>
                    <div class="myday-priority-sub">${escapeHtml(r.sub)}</div>
                  </div>
                  <span class="crm-pill ${escapeHtml(r.tone || "is-blue")}">${escapeHtml(r.badge)}</span>
                </a>`
              )
              .join("")
          : `<p class="hint">${escapeHtml(emptyMsg || "No records found.")}</p>`;
        setHtml(id, html);
      };

      if (activeAccount && activeAccount.auth_mode !== "crm") {
        setTxt("dash-kpi-leads", "—");
        setTxt("dash-kpi-leads-sub", "Launch from CRM to sync leads");
        setTxt("dash-kpi-quotes", "—");
        setTxt("dash-kpi-quotes-sub", "Quotations require CRM link");
        setTxt("dash-kpi-pi", "—");
        setTxt("dash-kpi-pi-sub", "PIs require CRM link");
        setTxt("dash-kpi-orders", "—");
        setTxt("dash-kpi-orders-sub", "PO & orders require CRM link");
        setTxt("dash-kpi-approvals", String((state && state.pending && state.pending.length) || 0));
        setTxt("dash-kpi-approvals-sub", "Local approval queue");
        setTxt("dash-kpi-quota", "Local");
        setTxt("dash-kpi-quota-sub", "Standalone mode active");
        setTxt("dash-funnel-leads", "—");
        setTxt("dash-funnel-quotes", "—");
        setTxt("dash-funnel-pi", "—");
        setTxt("dash-funnel-orders", "—");
        setTxt("dash-funnel-rate-pill", "CRM Offline");
        renderPills("dash-sum-leads-pills", [{ text: "Connect CRM to view live Leads", tone: "is-slate" }]);
        renderMiniRows("dash-sum-leads-list", [], "Launch Wesal.ai inside your CRM workspace.");
        renderPills("dash-sum-quotes-pills", [{ text: "Connect CRM to view Quotations", tone: "is-slate" }]);
        renderMiniRows("dash-sum-quotes-list", [], "No CRM quotations synced in standalone mode.");
        renderPills("dash-sum-pi-pills", [{ text: "Connect CRM to view PIs", tone: "is-slate" }]);
        renderMiniRows("dash-sum-pi-list", [], "No CRM Proforma Invoices synced yet.");
        renderPills("dash-sum-po-pills", [{ text: "Connect CRM to view POs & Orders", tone: "is-slate" }]);
        renderMiniRows("dash-sum-po-list", [], "No Customer POs or orders synced yet.");
        setHtml("dash-pipeline-bars", '<p class="hint">Open Wesal.ai from your CRM workspace to see live pipeline stage bars.</p>');
        setHtml("dash-recent-crm-list", "");
        setTxt("dash-digest-preview", "Sign in via Wesal CRM to view live CRM lead & SLA briefings.");
        return;
      }

      const getJson = async (url) => {
        try {
          return await casesApiFetch(url, forceRefresh ? { forceRefresh: true } : {});
        } catch (_err) {
          return null;
        }
      };

      const [leadsRes, quotesRes, ordersRes, searchPiRes, casesRes, metricsRes, digestRes, connRes, notifRes] = await Promise.allSettled([
        getJson("/api/v1/crm/leads?limit=250"),
        getJson("/api/v1/crm/quotations?limit=200"),
        getJson("/api/v1/crm/orders?limit=200"),
        getJson("/api/v1/crm/search?q=&types=proformainvoice&limit=150"),
        getJson("/api/v1/crm/cases"),
        getJson("/api/v1/crm/metrics"),
        getJson("/api/v1/crm/digest"),
        getJson("/api/v1/connection/status"),
        getJson("/api/v1/crm/notifications"),
      ]);

      // 1. Leads Stats & Summary (prefer full DB SQL totals when available)
      const leadsPayload = leadsRes.status === "fulfilled" && leadsRes.value ? (leadsRes.value.data || leadsRes.value) : null;
      const leads = leadsPayload && Array.isArray(leadsPayload.items) ? leadsPayload.items : [];
      const leadsSummary = leadsPayload && typeof leadsPayload.summary === "object" && leadsPayload.summary ? leadsPayload.summary : null;
      const totalLeads = Number((leadsPayload && (leadsPayload.total ?? (leadsSummary && leadsSummary.total) ?? leadsPayload.count)) ?? leads.length);
      const confirmedLeads = Number(
        (leadsSummary && leadsSummary.won_count !== undefined)
          ? leadsSummary.won_count
          : leads.filter((l) => /confirm|won|closed/i.test(String(l.status || ""))).length
      );
      const hotLeads = Number(
        (leadsSummary && leadsSummary.active_count !== undefined)
          ? leadsSummary.active_count
          : leads.filter((l) => /hot|new|open|qualified|interested/i.test(String(l.status || l.ai_tier || ""))).length
      );
      const followLeads = leads.filter((l) => /follow|warm|meeting|contact/i.test(String(l.status || ""))).length;
      const totalLeadVal = Number(
        (leadsSummary && leadsSummary.total_value !== undefined)
          ? leadsSummary.total_value
          : leads.reduce((acc, l) => acc + Number(l.lead_value || 0), 0)
      );
      const winRate = totalLeads > 0 ? Math.round((confirmedLeads / totalLeads) * 100) : 0;

      if (leadsPayload) {
        setTxt("dash-kpi-leads", String(totalLeads));
        setTxt("dash-kpi-leads-sub", `${confirmedLeads} won · ${hotLeads} hot/new`);
        setTxt("dash-funnel-leads", String(totalLeads));
        setTxt("dash-funnel-rate-pill", `Win Rate: ${winRate}%`);
        renderPills("dash-sum-leads-pills", [
          { text: `Total: ${totalLeads}`, tone: "is-blue" },
          { text: `Hot/New: ${hotLeads}`, tone: "is-amber" },
          { text: `Won: ${confirmedLeads}`, tone: "is-green" },
          ...(followLeads > 0 ? [{ text: `Follow-up: ${followLeads}`, tone: "is-slate" }] : []),
          ...(totalLeadVal > 0 ? [{ text: `Pipeline: ${formatInr(totalLeadVal)}`, tone: "is-blue" }] : []),
        ]);
        renderMiniRows(
          "dash-sum-leads-list",
          leads.slice(0, 3).map((l) => ({
            title: `${l.company || l.name || "Lead"}${l.lead_code ? ` (${l.lead_code})` : ""}`,
            sub: [l.name && l.company ? l.name : "", l.assigned_to_name ? `Owner: ${l.assigned_to_name}` : "", Number(l.lead_value) > 0 ? formatInr(l.lead_value) : ""].filter(Boolean).join(" · ") || l.email || l.mobile || "CRM Lead",
            badge: String(l.status || "New"),
            tone: /confirm|won/i.test(String(l.status || "")) ? "is-green" : "is-blue",
            screen: "leads",
          })),
          "No leads found in this CRM organization."
        );
      } else {
        setTxt("dash-kpi-leads", "—");
        setTxt("dash-kpi-leads-sub", "Leads unavailable / restricted");
        setTxt("dash-funnel-leads", "0");
        renderPills("dash-sum-leads-pills", [{ text: "Leads module restricted or offline", tone: "is-slate" }]);
        renderMiniRows("dash-sum-leads-list", [], "Unable to read leads right now.");
      }

      // Pipeline Bars
      const barsEl = document.getElementById("dash-pipeline-bars");
      if (barsEl) {
        if (!leads.length) {
          barsEl.innerHTML = '<p class="hint">No CRM leads found for pipeline stages yet.</p>';
        } else {
          const counts = {};
          leads.forEach((l) => {
            const st = String(l.status || l.stage || "New").trim() || "New";
            counts[st] = (counts[st] || 0) + 1;
          });
          const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 5);
          const maxCnt = Math.max(1, ...entries.map((e) => e[1]));
          barsEl.innerHTML = entries
            .map(([stage, cnt]) => {
              const pct = Math.max(8, Math.round((cnt / maxCnt) * 100));
              return `<div class="bar-row"><span>${escapeHtml(stage)}</span><div class="bar"><i style="width:${pct}%"></i></div><b>${cnt}</b></div>`;
            })
            .join("");
        }
      }

      // 2. Quotations Stats & Summary
      const quotesPayload = quotesRes.status === "fulfilled" && quotesRes.value ? (quotesRes.value.data || quotesRes.value) : null;
      const quotes = quotesPayload && Array.isArray(quotesPayload.items) ? quotesPayload.items : [];
      const totalQuotes = Number((quotesPayload && (quotesPayload.total ?? quotesPayload.count)) ?? quotes.length);
      const quoteGrandVal = quotes.reduce((acc, q) => acc + Number((q.totals && q.totals.grand_total) ?? q.grand_total ?? q.total_amount ?? 0), 0);
      const quoteItemCount = quotes.reduce((acc, q) => acc + Number((q.totals && q.totals.item_count) ?? 0), 0);
      const quotesPending = quotes.filter((q) => /pending|draft|sent|open/i.test(String(q.status || "Pending"))).length;
      const quotesApproved = quotes.filter((q) => /approv|accept|confirm|converted|won/i.test(String(q.status || ""))).length;

      if (quotesPayload) {
        setTxt("dash-kpi-quotes", String(totalQuotes));
        setTxt("dash-kpi-quotes-sub", quoteGrandVal > 0 ? `${formatInr(quoteGrandVal)} total` : `${quotes.length} active quotes`);
        setTxt("dash-funnel-quotes", String(totalQuotes));
        renderPills("dash-sum-quotes-pills", [
          { text: `Total: ${totalQuotes}`, tone: "is-blue" },
          ...(quoteGrandVal > 0 ? [{ text: `Value: ${formatInr(quoteGrandVal)}`, tone: "is-green" }] : []),
          { text: `Pending/Sent: ${quotesPending}`, tone: "is-amber" },
          ...(quotesApproved > 0 ? [{ text: `Approved: ${quotesApproved}`, tone: "is-green" }] : []),
          ...(quoteItemCount > 0 ? [{ text: `${quoteItemCount} Line Items`, tone: "is-slate" }] : []),
        ]);
        renderMiniRows(
          "dash-sum-quotes-list",
          quotes.slice(0, 3).map((q) => {
            const val = Number((q.totals && q.totals.grand_total) ?? q.grand_total ?? q.total_amount ?? 0);
            const itemsN = Number((q.totals && q.totals.item_count) ?? 0);
            return {
              title: q.quote_number || q.quotation_number || q.customer_company || q.customer_name || `Quote #${q.id || ""}`,
              sub: [q.customer_company || q.customer_name || "", itemsN > 0 ? `${itemsN} items` : "", val > 0 ? formatInr(val) : ""].filter(Boolean).join(" · ") || "CRM Quotation",
              badge: String(q.status || "Pending"),
              tone: /approv|confirm|accept|won/i.test(String(q.status || "")) ? "is-green" : "is-amber",
              screen: "desk",
            };
          }),
          "No quotations created in CRM yet."
        );
      } else {
        setTxt("dash-kpi-quotes", "—");
        setTxt("dash-kpi-quotes-sub", "Quotations unavailable");
        setTxt("dash-funnel-quotes", "0");
        renderPills("dash-sum-quotes-pills", [{ text: "Quotations restricted or offline", tone: "is-slate" }]);
        renderMiniRows("dash-sum-quotes-list", [], "Unable to load CRM quotations.");
      }

      // 3. Proforma Invoices (PI) Stats & Summary
      const piSearchPayload = searchPiRes.status === "fulfilled" && searchPiRes.value ? (searchPiRes.value.data || searchPiRes.value) : null;
      const piList = piSearchPayload && piSearchPayload.results && Array.isArray(piSearchPayload.results.proformainvoice)
        ? piSearchPayload.results.proformainvoice
        : [];
      const totalPiCount = Number((piSearchPayload && piSearchPayload.totals && piSearchPayload.totals.proformainvoice) ?? piList.length);
      const piPaid = piList.filter((p) => /paid|complet|confirm/i.test(String(p.status || ""))).length;
      const piPending = Math.max(0, piList.length - piPaid);

      if (piSearchPayload) {
        setTxt("dash-kpi-pi", String(totalPiCount));
        setTxt("dash-kpi-pi-sub", `${piPaid} paid · ${piPending} open/pending`);
        setTxt("dash-funnel-pi", String(totalPiCount));
        renderPills("dash-sum-pi-pills", [
          { text: `Issued: ${totalPiCount}`, tone: "is-blue" },
          { text: `Paid/Done: ${piPaid}`, tone: "is-green" },
          { text: `Pending: ${piPending}`, tone: "is-amber" },
        ]);
        renderMiniRows(
          "dash-sum-pi-list",
          piList.slice(0, 3).map((p) => ({
            title: p.pi_number || `PI #${p.id || ""}`,
            sub: [p.customer_company || p.customer_name || "", p.quotation_number ? `Quote: ${p.quotation_number}` : ""].filter(Boolean).join(" · ") || "Proforma Invoice",
            badge: String(p.status || "Issued"),
            tone: /paid|confirm/i.test(String(p.status || "")) ? "is-green" : "is-blue",
            screen: "cases",
          })),
          "No Proforma Invoices issued in CRM yet."
        );
      } else {
        setTxt("dash-kpi-pi", "—");
        setTxt("dash-kpi-pi-sub", "PIs unavailable");
        setTxt("dash-funnel-pi", "0");
        renderPills("dash-sum-pi-pills", [{ text: "PI module restricted or offline", tone: "is-slate" }]);
        renderMiniRows("dash-sum-pi-list", [], "Unable to load Proforma Invoices.");
      }

      // 4. Purchase Orders (PO) & Sales Orders Stats + Wesal PO Cases
      const ordersPayload = ordersRes.status === "fulfilled" && ordersRes.value ? (ordersRes.value.data || ordersRes.value) : null;
      const orders = ordersPayload && Array.isArray(ordersPayload.items) ? ordersPayload.items : [];
      const totalOrders = Number((ordersPayload && (ordersPayload.total ?? ordersPayload.count)) ?? orders.length);
      const withPoRef = orders.filter((o) => String(o.pono || "").trim() !== "").length;
      const deliveredCnt = orders.filter((o) => /deliver|complet|done/i.test(String(o.delivery_status || ""))).length;
      const totalAdvance = orders.reduce((acc, o) => acc + Number(o.advance || 0), 0);

      const casesPayload = casesRes.status === "fulfilled" && casesRes.value ? casesRes.value : null;
      const poCases = casesPayload && Array.isArray(casesPayload.cases) ? casesPayload.cases : [];
      const mismatchCases = poCases.filter((c) => /mismatch|review|blocked/i.test(String((c.readiness && c.readiness.readiness) || c.status || c.workflow_stage || ""))).length;

      if (ordersPayload || poCases.length) {
        setTxt("dash-kpi-orders", String(totalOrders));
        setTxt("dash-kpi-orders-sub", `${withPoRef} PO refs · ${poCases.length} PO checks`);
        setTxt("dash-funnel-orders", String(totalOrders));
        renderPills("dash-sum-po-pills", [
          { text: `Orders: ${totalOrders}`, tone: "is-green" },
          { text: `Customer POs: ${withPoRef}`, tone: "is-blue" },
          { text: `Delivered: ${deliveredCnt}`, tone: "is-green" },
          ...(totalAdvance > 0 ? [{ text: `Advance: ${formatInr(totalAdvance)}`, tone: "is-blue" }] : []),
          { text: `Wesal PO Cases: ${poCases.length}${mismatchCases > 0 ? ` (${mismatchCases} flag)` : ""}`, tone: mismatchCases > 0 ? "is-amber" : "is-slate" },
        ]);
        const poRows = orders.slice(0, 2).map((o) => ({
          title: `${o.order_number || `Order #${o.id}`}${o.pono ? ` · PO: ${o.pono}` : ""}`,
          sub: [o.customer_company || o.customer_name || "", o.pi_number ? `PI: ${o.pi_number}` : "", Number(o.advance) > 0 ? `Adv: ${formatInr(o.advance)}` : ""].filter(Boolean).join(" · ") || "CRM Sales Order",
          badge: String(o.delivery_status || o.payment_status || "Order"),
          tone: /deliver|complet|paid/i.test(String(o.delivery_status || "")) ? "is-green" : "is-amber",
          screen: "cases",
        }));
        poCases.slice(0, Math.max(1, 3 - poRows.length)).forEach((c) => {
          poRows.push({
            title: c.title || c.po_number || c.case_id || "PO Case",
            sub: [c.customer_name || "", c.quote_number ? `Quote: ${c.quote_number}` : "", "PO Verification Case"].filter(Boolean).join(" · "),
            badge: String(c.workflow_stage || c.status || "Checked").replace(/_/g, " "),
            tone: /complet/i.test(String(c.workflow_stage || "")) ? "is-green" : "is-amber",
            screen: "cases",
          });
        });
        renderMiniRows("dash-sum-po-list", poRows.slice(0, 3), "No Orders or PO cases recorded yet.");
      } else {
        setTxt("dash-kpi-orders", "—");
        setTxt("dash-kpi-orders-sub", "Orders unavailable");
        setTxt("dash-funnel-orders", "0");
        renderPills("dash-sum-po-pills", [{ text: "Orders module restricted or offline", tone: "is-slate" }]);
        renderMiniRows("dash-sum-po-list", [], "Unable to load CRM Orders & POs.");
      }

      // Cross-Module Recent Feed in Pipeline Card
      const crossFeed = [];
      if (leads[0]) {
        crossFeed.push({
          title: leads[0].company || leads[0].name || "Latest Lead",
          sub: `Lead · ${leads[0].status || "New"}`,
          badge: "Lead",
          tone: "is-blue",
          screen: "leads",
        });
      }
      if (quotes[0]) {
        const qVal = Number((quotes[0].totals && quotes[0].totals.grand_total) ?? 0);
        crossFeed.push({
          title: quotes[0].quote_number || quotes[0].customer_name || "Latest Quotation",
          sub: `Quotation${qVal > 0 ? ` · ${formatInr(qVal)}` : ""}`,
          badge: "Quote",
          tone: "is-amber",
          screen: "desk",
        });
      }
      if (piList[0]) {
        crossFeed.push({
          title: piList[0].pi_number || "Latest PI",
          sub: `PI · ${piList[0].customer_company || piList[0].customer_name || piList[0].status || "Issued"}`,
          badge: "PI",
          tone: "is-blue",
          screen: "cases",
        });
      }
      if (orders[0]) {
        crossFeed.push({
          title: orders[0].order_number || "Latest Order",
          sub: `Order${orders[0].pono ? ` · PO ${orders[0].pono}` : ""} · ${orders[0].delivery_status || "Pending"}`,
          badge: "PO/Order",
          tone: "is-green",
          screen: "cases",
        });
      }
      renderMiniRows("dash-recent-crm-list", crossFeed, "Recent cross-module CRM records will appear here.");

      // 5. Pending Approvals KPI
      const notifVal = notifRes.status === "fulfilled" ? notifRes.value : null;
      if (notifVal) {
        const pend = Number(notifVal.total_count ?? 0);
        setTxt("dash-kpi-approvals", String(pend));
        setTxt("dash-kpi-approvals-sub", pend > 0 ? `${pend} awaiting review` : "All caught up");
      }

      // 6. Wesal Automation Metrics & Quota
      const mVal = metricsRes.status === "fulfilled" && metricsRes.value ? metricsRes.value.kpis || {} : {};
      const cVal = connRes.status === "fulfilled" ? connRes.value : null;
      const qObj = (cVal && cVal.quota) || mVal.quota || {};
      const usedM = Number(qObj.used_month || 0);
      const limM = Number(qObj.limit_month || (cVal && cVal.monthly_run_limit) || 500);
      setTxt("dash-kpi-quota", `${usedM}/${limM}`);
      setTxt("dash-kpi-quota-sub", `${mVal.cases_linked_correctly_pct || 0}% SLA · ${mVal.completed_cases || 0} completed`);
      setTxt("dash-stat-linked", `${mVal.cases_linked_correctly_pct || 0}%`);
      setTxt("dash-stat-completed", String(mVal.completed_cases || 0));
      setTxt("dash-stat-speed", String(mVal.median_completion_label || "—"));
      setTxt("dash-stat-credits", `${usedM} / ${limM}`);

      // Morning Digest Preview
      const dVal = digestRes.status === "fulfilled" && digestRes.value ? digestRes.value.digest || {} : null;
      setTxt("dash-digest-preview", dVal && dVal.summary_text ? String(dVal.summary_text) : "Morning digest will appear here once CRM activity is recorded.");
    }

    if (el("myday-setup-toggle")) {
      el("myday-setup-toggle").addEventListener("click", () => {
        const stepsEl = el("myday-setup-steps");
        setSetupChecklistCollapsed(!Boolean(stepsEl && stepsEl.hidden), true);
      });
    }
    if (el("myday-refresh-btn")) {
      el("myday-refresh-btn").addEventListener("click", () => {
        withBusyBtn(el("myday-refresh-btn"), "Refreshing...", async () => {
          await Promise.allSettled([loadMyDaySummary(), loadDashboardLiveOverview(true)]);
        });
      });
    }
    if (el("dash-hero-voice-btn")) {
      el("dash-hero-voice-btn").addEventListener("click", () => {
        if (window.WesalVoiceAssistant) window.WesalVoiceAssistant.open();
      });
    }
    if (el("dash-tile-voice")) {
      el("dash-tile-voice").addEventListener("click", () => {
        if (window.WesalVoiceAssistant) window.WesalVoiceAssistant.open();
      });
    }
    if (el("core")) {
      el("core").addEventListener("click", (event) => {
        const target = event.target.closest("[data-myday-screen]");
        if (!target || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        const scr = target.getAttribute("data-myday-screen");
        if (!scr) return;
        event.preventDefault();
        openScreen(scr);
      });
    }

    // ---- Day 13: Bell Notifications Dropdown + Batch Approval + Morning Digest ----
    async function loadTopNotifications() {
      const itemsEl = document.getElementById("top-bell-items");
      const badgeEl = document.getElementById("top-pending");
      if (!readSavedToken()) return;
      if (activeAccount && activeAccount.auth_mode !== "crm") return;
      try {
        const res = await casesApiFetch("/api/v1/crm/notifications", { background: true });
        const tot = Number(res.total_count || 0);
        if (badgeEl) {
          badgeEl.hidden = tot === 0;
          badgeEl.textContent = tot ? String(tot) : "";
        }
        if (itemsEl) {
          const rows = Array.isArray(res.items) ? res.items : [];
          itemsEl.innerHTML = rows.length
            ? rows.map((it) => {
                const href = safeUrl(it.href) || "/admin";
                const scr = (href.split("/").filter(Boolean)[1]) || "home";
                const tone = it.tone === "red" ? "is-red" : (it.tone === "amber" ? "is-amber" : "is-blue");
                return `<a class="top-bell-item" href="${escapeHtml(href)}" data-bell-screen="${escapeHtml(scr)}">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:2px;">
                    <strong style="font-size:12.5px;color:#0f172a;">${escapeHtml(it.title)}</strong>
                    <span class="crm-pill ${tone}">${escapeHtml(it.badge || "Notice")}</span>
                  </div>
                  <div class="hint" style="margin:0;">${escapeHtml(it.detail || "")}</div>
                </a>`;
              }).join("")
            : '<p class="hint" style="margin:6px;">All caught up — no pending approvals or delays.</p>';
        }
      } catch (_e) {
        if (itemsEl) itemsEl.innerHTML = '<p class="hint" style="margin:6px;">Notifications unavailable right now.</p>';
      }
    }

    const topBellBtn = document.getElementById("top-bell-btn");
    const topBellPop = document.getElementById("top-bell-popover");
    if (topBellBtn && topBellPop) {
      topBellBtn.addEventListener("click", (event) => {
        event.stopPropagation();
        const opening = topBellPop.hidden;
        topBellPop.hidden = !opening;
        topBellBtn.setAttribute("aria-expanded", opening ? "true" : "false");
        if (opening) loadTopNotifications();
      });
      topBellPop.addEventListener("click", (event) => {
        const link = event.target.closest("[data-bell-screen]");
        if (link && !event.metaKey && !event.ctrlKey) {
          event.preventDefault();
          topBellPop.hidden = true;
          topBellBtn.setAttribute("aria-expanded", "false");
          openScreen(link.getAttribute("data-bell-screen"));
        }
      });
      document.addEventListener("click", (event) => {
        if (!topBellPop.hidden && !event.target.closest("#top-bell-wrap")) {
          topBellPop.hidden = true;
          topBellBtn.setAttribute("aria-expanded", "false");
        }
      });
    }
    if (document.getElementById("top-bell-refresh")) {
      document.getElementById("top-bell-refresh").addEventListener("click", () => {
        withBusyBtn(document.getElementById("top-bell-refresh"), "Checking...", loadTopNotifications);
      });
    }

    function syncBatchApprovalBar() {
      const chks = Array.from(document.querySelectorAll(".js-appr-batch-chk"));
      const checked = chks.filter((c) => c.checked);
      const cntEl = document.getElementById("appr-batch-count");
      const batchBtn = document.getElementById("appr-batch-approve-btn");
      const checkAllEl = document.getElementById("appr-check-all");
      if (cntEl) cntEl.textContent = `${checked.length} safe ${checked.length === 1 ? "reply" : "replies"} selected`;
      if (batchBtn) batchBtn.disabled = checked.length === 0;
      if (checkAllEl) {
        checkAllEl.disabled = chks.length === 0;
        checkAllEl.checked = chks.length > 0 && checked.length === chks.length;
      }
    }

    if (document.getElementById("approval-table-body")) {
      document.getElementById("approval-table-body").addEventListener("change", (event) => {
        if (event.target && event.target.classList.contains("js-appr-batch-chk")) {
          syncBatchApprovalBar();
        }
      });
    }
    if (document.getElementById("appr-check-all")) {
      document.getElementById("appr-check-all").addEventListener("change", (event) => {
        const on = Boolean(event.target.checked);
        document.querySelectorAll(".js-appr-batch-chk").forEach((c) => { c.checked = on; });
        syncBatchApprovalBar();
      });
    }
    if (document.getElementById("appr-select-safe-btn")) {
      document.getElementById("appr-select-safe-btn").addEventListener("click", () => {
        const chks = Array.from(document.querySelectorAll(".js-appr-batch-chk"));
        const allChecked = chks.length > 0 && chks.every((c) => c.checked);
        chks.forEach((c) => { c.checked = !allChecked; });
        syncBatchApprovalBar();
      });
    }
    if (document.getElementById("appr-batch-approve-btn")) {
      document.getElementById("appr-batch-approve-btn").addEventListener("click", async () => {
        const ids = Array.from(document.querySelectorAll(".js-appr-batch-chk:checked"))
          .map((c) => c.dataset.batchAid)
          .filter(Boolean);
        if (!ids.length) return;
        const btn = document.getElementById("appr-batch-approve-btn");
        await withBusyBtn(btn, "Approving...", async () => {
          try {
            const res = await casesApiFetch("/api/v1/crm/approvals/batch-decision", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ approval_ids: ids }),
            });
            showSaved(`Approved ${res.approved_count || ids.length} safe replies cleanly.`);
            await loadPendingCrmApprovals();
            loadTopNotifications().catch(() => {});
          } catch (err) {
            showError(err.message);
          }
        });
      });
    }

    async function loadDailyDigest() {
      const preEl = document.getElementById("digest-summary-text");
      const calEl = document.getElementById("digest-cal-pill");
      if (!preEl || !readSavedToken()) return;
      if (activeAccount && activeAccount.auth_mode !== "crm") {
        preEl.textContent = "Connect from CRM to generate the morning summary.";
        return;
      }
      try {
        const res = await casesApiFetch("/api/v1/crm/digest");
        const d = (res && res.digest) || {};
        preEl.textContent = String(d.summary_text || "Summary unavailable.");
        if (calEl) {
          calEl.textContent = d.within_business_hours ? "Working Hours" : "Off Hours / Holiday";
          calEl.className = `crm-pill ${d.within_business_hours ? "is-green" : "is-amber"}`;
        }
      } catch (err) {
        preEl.textContent = err.message || "Could not load morning summary.";
      }
    }
    if (document.getElementById("digest-copy-btn")) {
      document.getElementById("digest-copy-btn").addEventListener("click", async () => {
        const preEl = document.getElementById("digest-summary-text");
        if (!preEl || !preEl.textContent) return;
        try {
          await navigator.clipboard.writeText(preEl.textContent);
          showSaved("Morning summary copied to clipboard.");
        } catch (_e) {
          showError("Could not copy automatically — select the text above.");
        }
      });
    }
    if (document.getElementById("digest-save-btn")) {
      document.getElementById("digest-save-btn").addEventListener("click", async () => {
        const btn = document.getElementById("digest-save-btn");
        await withBusyBtn(btn, "Saving...", async () => {
          try {
            await casesApiFetch("/api/v1/crm/digest", { method: "POST" });
            showSaved("Morning digest saved for today.");
          } catch (err) {
            showError(err.message);
          }
        });
      });
    }

    // ---- Day 14: Formula-Safe CSV Report Export, / Action Menu & Self-Fix Troubleshooter ----
    if (document.getElementById("rep-export-csv-btn")) {
      document.getElementById("rep-export-csv-btn").addEventListener("click", async () => {
        const btn = document.getElementById("rep-export-csv-btn");
        const tok = readSavedToken();
        if (!tok) return;
        await withBusyBtn(btn, "Exporting...", async () => {
          try {
            const res = await fetch("/api/v1/crm/metrics/export", { headers: { Authorization: "Bearer " + tok } });
            if (!res.ok) throw new Error("Could not download report CSV.");
            const blob = await res.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = "wesal-crm-report.csv";
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
            showSaved("Excel CSV report downloaded safely.");
          } catch (err) {
            showError(err.message);
          }
        });
      });
    }
    if (document.getElementById("rep-print-btn")) {
      document.getElementById("rep-print-btn").addEventListener("click", () => window.print());
    }

    async function loadSelfFixDiagnostics() {
      const card = document.getElementById("myday-selffix-card");
      const grid = document.getElementById("myday-selffix-grid");
      const sum = document.getElementById("myday-selffix-summary");
      if (!card || !grid || !readSavedToken()) return;
      if (activeAccount && activeAccount.auth_mode !== "crm") { card.hidden = true; return; }
      try {
        const res = await casesApiFetch("/api/v1/crm/self-fix");
        const cards = Array.isArray(res.cards) ? res.cards : [];
        card.hidden = false;
        if (sum) sum.textContent = String(res.summary || "");
        grid.innerHTML = buildSelfFixCardsHtml(
          cards,
          "All Systems Healthy",
          "CRM connection, channels, and daily limits look good."
        );
      } catch (_e) {
        card.hidden = true;
      }
    }

    const SLASH_COMMANDS = [
      { cmd: "/po", title: "Check Customer PO & Pending Cases", text: "aaj ke blocked POs dikhao" },
      { cmd: "/leads", title: "Show Uncontacted Hot Leads", text: "Show stale leads uncontacted for more than 7 days" },
      { cmd: "/quotes", title: "Show Pending Quotations", text: "Show all pending quotations" },
      { cmd: "/approvals", title: "Show Pending Approvals", text: "pending approval dikhao" },
      { cmd: "/pi", title: "Prepare Proforma Invoice", text: "PI banao" },
    ];
    const composerInput = el("text");
    const slashMenuEl = document.getElementById("desk-slash-menu");
    if (composerInput && slashMenuEl) {
      function renderSlashMenu(filterVal) {
        const val = String(filterVal || "").trim().toLowerCase();
        if (!val.startsWith("/")) { slashMenuEl.hidden = true; return; }
        const matches = SLASH_COMMANDS.filter((c) => !val || val === "/" || c.cmd.includes(val) || c.title.toLowerCase().includes(val.slice(1)));
        if (!matches.length) { slashMenuEl.hidden = true; return; }
        slashMenuEl.hidden = false;
        slashMenuEl.innerHTML = matches.map((m) => `
          <button type="button" class="desk-slash-item" data-slash-text="${escapeHtml(m.text)}">
            <span><strong style="color:#0284C7;">${escapeHtml(m.cmd)}</strong> &mdash; ${escapeHtml(m.title)}</span>
            <span class="hint" style="margin:0;">Run &rarr;</span>
          </button>`).join("");
      }
      composerInput.addEventListener("input", () => renderSlashMenu(composerInput.value));
      composerInput.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !slashMenuEl.hidden) slashMenuEl.hidden = true;
      });
      slashMenuEl.addEventListener("click", (event) => {
        const item = event.target.closest("[data-slash-text]");
        if (!item) return;
        composerInput.value = item.getAttribute("data-slash-text") || "";
        slashMenuEl.hidden = true;
        el("form").requestSubmit();
      });
      document.addEventListener("click", (event) => {
        if (!slashMenuEl.hidden && !event.target.closest(".talk-composer-wrap")) {
          slashMenuEl.hidden = true;
        }
      });
    }

    // ---- Day 15: Ctrl+K Quick-Jump Palette + Tenant-Safe Draft Auto-Save ----
    const quickJumpModal = document.getElementById("quick-jump-modal");
    const quickJumpInput = document.getElementById("quick-jump-input");
    const quickJumpResults = document.getElementById("quick-jump-results");
    const QUICK_JUMP_ITEMS = [
      { screen: "home", label: "My Day & Setup Home", group: "Daily" },
      { screen: "desk", label: "Command Desk (AI Chat & Voice)", group: "Daily" },
      { screen: "inbox", label: "AI Inbox (WhatsApp & Gmail)", group: "Daily" },
      { screen: "followups", label: "WhatsApp Follow-Ups Sheet", group: "Daily" },
      { screen: "appointments", label: "Appointments & 1-2-1s Tracker", group: "Daily" },
      { screen: "pitch", label: "30-Sec Weekly Presentation Studio", group: "Daily" },
      { screen: "videos", label: "Daily Bhagavad Gita & Consulting Video Studio", group: "Daily" },
      { screen: "cases", label: "Cases & Visual PO Checker", group: "Daily" },
      { screen: "approval", label: "Approvals Center", group: "Daily" },
      { screen: "guide", label: "User Guide", group: "Daily" },
      { screen: "monitoring", label: "Delays & Office Hours (SLA)", group: "More Tools" },
      { screen: "exceptions", label: "Step Recovery & Exceptions", group: "More Tools" },
      { screen: "leads", label: "Leads Board", group: "More Tools" },
      { screen: "reports", label: "Activity Reports, Digest & CSV", group: "More Tools" },
      { screen: "channels", label: "Gmail & WhatsApp Channels", group: "More Tools" },
      { screen: "rules", label: "Automation Safety Rules", group: "More Tools" },
      { screen: "security", label: "Emergency Stop & Security", group: "More Tools" },
    ];
    function renderQuickJumpList(qStr) {
      if (!quickJumpResults) return;
      const q = String(qStr || "").trim().toLowerCase();
      const rows = QUICK_JUMP_ITEMS.filter((x) => !q || x.label.toLowerCase().includes(q) || x.screen.includes(q));
      quickJumpResults.innerHTML = rows.map((r) => `
        <button type="button" class="quick-jump-row" data-qj-screen="${escapeHtml(r.screen)}">
          <strong style="font-size:13px;color:#0f172a;">${escapeHtml(r.label)}</strong>
          <span class="crm-pill is-slate">${escapeHtml(r.group)}</span>
        </button>`).join("") || '<p class="hint">No matching page found.</p>';
    }
    function openQuickJumpModal() {
      if (!quickJumpModal) return;
      quickJumpModal.hidden = false;
      if (quickJumpInput) { quickJumpInput.value = ""; quickJumpInput.focus(); }
      renderQuickJumpList("");
    }
    function closeQuickJumpModal() {
      if (quickJumpModal) quickJumpModal.hidden = true;
    }
    if (document.getElementById("quick-jump-btn")) {
      document.getElementById("quick-jump-btn").addEventListener("click", openQuickJumpModal);
    }
    if (quickJumpModal) {
      quickJumpModal.addEventListener("click", (event) => {
        if (event.target === quickJumpModal) closeQuickJumpModal();
      });
    }
    if (document.getElementById("quick-jump-close")) {
      document.getElementById("quick-jump-close").addEventListener("click", closeQuickJumpModal);
    }
    if (quickJumpInput) {
      quickJumpInput.addEventListener("input", () => renderQuickJumpList(quickJumpInput.value));
      quickJumpInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && quickJumpResults) {
          const first = quickJumpResults.querySelector("[data-qj-screen]");
          if (first) {
            event.preventDefault();
            closeQuickJumpModal();
            openScreen(first.getAttribute("data-qj-screen"));
          }
        }
      });
    }
    if (quickJumpResults) {
      quickJumpResults.addEventListener("click", (event) => {
        const btn = event.target.closest("[data-qj-screen]");
        if (!btn) return;
        closeQuickJumpModal();
        openScreen(btn.getAttribute("data-qj-screen"));
      });
    }
    document.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && String(event.key).toLowerCase() === "k") {
        event.preventDefault();
        if (quickJumpModal && !quickJumpModal.hidden) closeQuickJumpModal();
        else openQuickJumpModal();
      } else if (event.key === "Escape" && quickJumpModal && !quickJumpModal.hidden) {
        closeQuickJumpModal();
      }
    });

    function draftStorageKey(kind, recordId) {
      const cid = (activeAccount && activeAccount.company_id) || "standalone";
      return `wesal_autosave_${cid}_${kind}_${recordId}`;
    }
    document.addEventListener("input", (event) => {
      const target = event.target;
      if (!target) return;
      if (target.id === "draft-edit" && selectedId) {
        try {
          if (target.value.trim()) localStorage.setItem(draftStorageKey("inbox", selectedId), target.value);
          else localStorage.removeItem(draftStorageKey("inbox", selectedId));
        } catch (_e) {}
      } else if (target.id === "case-reply-body" && selectedCaseId) {
        try {
          if (target.value.trim()) localStorage.setItem(draftStorageKey("case", selectedCaseId), target.value);
          else localStorage.removeItem(draftStorageKey("case", selectedCaseId));
        } catch (_e) {}
      }
    });

    if (document.getElementById("rules")) {
      const readPolicyDraftFromForm = () => {
        const safeSteps = Array.from(document.querySelectorAll('#pol-form input[name="safe_auto_steps"]:checked')).map((c) => c.value);
        const draft = {
          safe_auto_steps: safeSteps,
          daily_action_limit: Number(document.getElementById("pol-daily-limit")?.value || 25),
          routing_default_owner: document.getElementById("pol-owner")?.value || "Sales Manager",
          min_match_confidence_pct: Number(document.getElementById("pol-min-conf")?.value || 90),
          expires_at: document.getElementById("pol-expires")?.value || "",
          business_hours_only: Boolean(document.getElementById("pol-biz-hours")?.checked),
        };
        const limEl = document.getElementById("pol-monthly-limit");
        if (limEl && !limEl.disabled) draft.monthly_budget_limit = Number(limEl.value || 500);
        const gAct = document.getElementById("guard-admin-activate");
        if (gAct && !gAct.disabled) {
          draft.permission_guards = {
            admin_only_rule_activation: Boolean(gAct.checked),
            admin_only_order_approval: Boolean(document.getElementById("guard-admin-order")?.checked),
            two_person_check: Boolean(document.getElementById("guard-two-person")?.checked),
            require_live_crm_check: Boolean(document.getElementById("guard-live-crm")?.checked),
          };
        }
        return draft;
      };
      if (document.getElementById("pol-form")) {
        document.getElementById("pol-form").addEventListener("submit", async (e) => {
          e.preventDefault();
          const saveBtn = document.getElementById("pol-save-btn");
          await withBusyBtn(saveBtn, "Saving...", async () => {
            try {
              const res = await casesApiFetch("/api/v1/crm/policies", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(readPolicyDraftFromForm()),
              });
              fillAutomationPolicyForm(res.policy, res.versions || [], res.quota || {}, res.permissions || null);
              showSaved("Automation rules saved cleanly.");
            } catch (err) {
              showError(err.message);
            }
          });
        });
      }
      if (document.getElementById("pol-toggle-state-btn")) {
        document.getElementById("pol-toggle-state-btn").addEventListener("click", async () => {
          const togBtn = document.getElementById("pol-toggle-state-btn");
          const nextState = currentPolicyData && currentPolicyData.status === "active" ? "paused" : "active";
          await withBusyBtn(togBtn, "Updating...", async () => {
            try {
              const res = await casesApiFetch("/api/v1/crm/policies/state", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ status: nextState }),
              });
              fillAutomationPolicyForm(res.policy, res.versions || [], res.quota || {}, res.permissions || null);
              showSaved(nextState === "active" ? "Safe automation rules turned ON." : "Automation rules Paused.");
            } catch (err) {
              showError(err.message);
            }
          });
        });
      }
      if (document.getElementById("pol-tabs")) {
        document.getElementById("pol-tabs").addEventListener("click", (e) => {
          const tabBtn = e.target.closest("[data-pol-tab]");
          if (!tabBtn) return;
          const target = tabBtn.dataset.polTab;
          document.querySelectorAll("#pol-tabs [data-pol-tab]").forEach((b) => {
            const on = b === tabBtn;
            b.classList.toggle("is-active", on);
            b.setAttribute("aria-selected", on ? "true" : "false");
          });
          document.querySelectorAll("#pol-form .pol-tab-pane").forEach((pane) => {
            const show = pane.dataset.polPane === target;
            pane.classList.toggle("is-active", show);
            pane.hidden = !show;
          });
        });
      }
      if (document.getElementById("pol-preview-btn")) {
        document.getElementById("pol-preview-btn").addEventListener("click", async () => {
          const prevBtn = document.getElementById("pol-preview-btn");
          const caseId = document.getElementById("pol-preview-case")?.value || "";
          await withBusyBtn(prevBtn, "Testing...", async () => {
            try {
              const sim = await casesApiFetch("/api/v1/crm/policies/preview", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ case_id: caseId, policy_draft: readPolicyDraftFromForm() }),
              });
              renderPolicyPreview(sim);
            } catch (err) {
              showError(err.message);
            }
          });
        });
      }
    }

    if (document.getElementById("rep-refresh-metrics-btn")) {
      document.getElementById("rep-refresh-metrics-btn").addEventListener("click", () => {
        withBusyBtn(document.getElementById("rep-refresh-metrics-btn"), "Refreshing...", () => loadBusinessMetrics());
      });
    }
    if (document.getElementById("conn-emergency-toggle")) {
      document.getElementById("conn-emergency-toggle").addEventListener("click", async () => {
        try {
          await postJson("/api/control", { reply_mode: el("reply-mode")?.value || "approval", emergency_stop: !emergencyOn });
          await refresh();
          await loadProfile();
          showSaved(!emergencyOn ? "Emergency Stop turned OFF." : "Emergency Stop turned ON — all automation paused.");
        } catch (err) {
          showError(err.message);
        }
      });
    }
    function showGate() {
      el("gate").hidden = false;
      document.querySelector(".app").hidden = true;
      if (poll) {
        clearInterval(poll);
        poll = null;
      }
    }
    function keepToken(token, remember) {
      localStorage.removeItem(tokenKey);
      sessionStorage.removeItem(tokenKey);
      localStorage.removeItem(legacyTokenKey);
      sessionStorage.removeItem(legacyTokenKey);
      (remember ? localStorage : sessionStorage).setItem(tokenKey, token);
    }
    const appShellEl = el("app-shell");
    if (localStorage.getItem("wesal_sidebar_collapsed") === "1" && window.innerWidth > 980) {
      appShellEl.classList.add("is-sidebar-collapsed");
    }
    el("sidebar-toggle").addEventListener("click", () => {
      if (window.innerWidth <= 980) {
        appShellEl.classList.toggle("is-mobile-nav-open");
      } else {
        const collapsed = appShellEl.classList.toggle("is-sidebar-collapsed");
        localStorage.setItem("wesal_sidebar_collapsed", collapsed ? "1" : "0");
      }
    });
    el("sidebar-backdrop").addEventListener("click", () => {
      appShellEl.classList.remove("is-mobile-nav-open");
    });
    el("sidebar-mobile-close")?.addEventListener("click", () => {
      appShellEl.classList.remove("is-mobile-nav-open");
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") appShellEl.classList.remove("is-mobile-nav-open");
    });
    document.addEventListener("click", (event) => {
      if (window.innerWidth <= 980 && appShellEl.classList.contains("is-mobile-nav-open")) {
        if (!event.target.closest("#sidebar") && !event.target.closest("#sidebar-toggle")) {
          appShellEl.classList.remove("is-mobile-nav-open");
        }
      }
    });
    el("gate-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const submitBtn = el("gate-submit");
      const email = el("gate-email").value.trim();
      const password = el("gate-password").value;
      const remember = el("gate-remember").checked;
      const error = el("gate-error");
      error.textContent = "";
      await withBusyBtn(submitBtn, "Signing in with Wesal CRM...", async () => {
        try {
          const response = await fetch("/api/account/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password })
          });
          const data = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(data.detail || "CRM sign in failed. Please check your Wesal CRM credentials.");
          keepToken(data.token, remember);
          paintAccount(data);
          showDesk();
        } catch (err) {
          error.textContent = err.message;
        }
      });
    });
    /* =====================================================================
     * Phases 2-4: Organization CRM Workspaces (Leads, Work, Reports, Channels,
     * People, Brain Templates, Security Role Matrix, System Health)
     * ===================================================================== */
    function setNodeText(id, val) {
      const node = document.getElementById(id);
      if (node) node.textContent = String(val ?? "");
    }

    function fmtOrgShortDate(raw) {
      if (!raw) return "—";
      const d = new Date(raw);
      if (Number.isNaN(d.getTime())) return escapeHtml(String(raw).slice(0, 16));
      return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
    }

    async function crmSafeGet(url, options = {}) {
      if (!readSavedToken()) return null;
      try {
        return await casesApiFetch(url, options);
      } catch (_err) {
        return null;
      }
    }

    function statusTonePill(rawStatus, labelOverride = "") {
      const st = String(rawStatus || "pending").toLowerCase();
      const text = labelOverride || String(rawStatus || "Pending");
      let tone = "is-slate";
      if (["sent", "ready", "matched", "connected", "approved", "converted", "won", "active", "ok"].includes(st)) {
        tone = "is-green";
      } else if (["pending", "needs_review", "warning", "proposal", "negotiation"].includes(st)) {
        tone = "is-amber";
      } else if (["blocked", "failed", "missing_information", "lost", "rejected", "error", "disconnected"].includes(st)) {
        tone = "is-red";
      } else if (["new", "contacted", "qualified", "whatsapp", "email", "gmail"].includes(st)) {
        tone = "is-blue";
      }
      return `<span class="crm-pill ${tone}">${escapeHtml(text)}</span>`;
    }

    const CRM_LEAD_STAGES = [
      ["New Lead", "New Lead"],
      ["Contacted", "Contacted"],
      ["Follow-up", "Follow-up"],
      ["Meeting", "Meeting"],
      ["Quotation Sent", "Quotation Sent"],
      ["Negotiation", "Negotiation"],
      ["Won", "Won"],
      ["Lost", "Lost"],
      ["Disqualified", "Disqualified"],
    ];

    function normalizeCrmStage(raw) {
      const low = String(raw || "").trim().toLowerCase();
      if (!low || low === "new" || low === "new lead" || low === "pending") return "New Lead";
      if (low === "contacted" || low === "interested") return "Contacted";
      if (low === "follow-up" || low === "followup" || low === "qualified") return "Follow-up";
      if (low === "meeting") return "Meeting";
      if (low === "quotation sent" || low === "proposal" || low === "proposal sent") return "Quotation Sent";
      if (low === "negotiation") return "Negotiation";
      if (low === "won" || low === "converted") return "Won";
      if (low === "lost") return "Lost";
      if (low === "disqualified") return "Disqualified";
      return String(raw || "New Lead");
    }

    const LEADS_FILTER_TO_CRM = {
      new: "New Lead",
      interested: "Contacted",
      followup: "Follow-up",
      proposal: "Quotation Sent",
      negotiation: "Negotiation",
      converted: "Won",
      lost: "Lost",
    };

    let crmLeadMetaCache = null;

    function populateLeadMetaForm(meta) {
      const m = meta || {};
      const typeSel = document.getElementById("crm-lead-type");
      if (typeSel && Array.isArray(m.lead_types) && m.lead_types.length) {
        typeSel.innerHTML = m.lead_types.map((lt) => {
          const nm = String(lt.name || "");
          const isWarm = nm.toLowerCase().includes("warm");
          return `<option value="${escapeHtml(String(lt.id))}"${isWarm ? " selected" : ""}>${escapeHtml(nm)}</option>`;
        }).join("");
      }
      const srcSel = document.getElementById("crm-lead-source");
      if (srcSel && Array.isArray(m.sources) && m.sources.length) {
        srcSel.innerHTML = '<option value="Wesal.ai">Wesal.ai</option>' +
          m.sources.map((s) => `<option value="${escapeHtml(String(s.id))}">${escapeHtml(s.name || "")}</option>`).join("");
      }
      const ownerSel = document.getElementById("crm-lead-owner");
      if (ownerSel && Array.isArray(m.staff) && m.staff.length) {
        const defId = m.default_assigned_to ? String(m.default_assigned_to) : "";
        ownerSel.innerHTML = m.staff.map((st) => {
          const idStr = String(st.id || "");
          const sel = idStr && idStr === defId ? " selected" : "";
          const roleNote = st.role ? ` (${st.role})` : "";
          return `<option value="${escapeHtml(idStr)}"${sel}>${escapeHtml((st.name || "") + roleNote)}</option>`;
        }).join("");
        ownerSel.disabled = Boolean(m.restricted_rep);
      }
      const stSel = document.getElementById("crm-lead-stage");
      if (stSel && Array.isArray(m.statuses) && m.statuses.length) {
        stSel.innerHTML = m.statuses.map((st) =>
          `<option value="${escapeHtml(st)}"${st === "New Lead" ? " selected" : ""}>${escapeHtml(st)}</option>`
        ).join("");
      }
    }

    function renderCrmLeadsBoard() {
      const board = el("leads-board");
      const count = el("lead-count");
      if (!board || !count) return;
      const items = Array.isArray(crmLeadsBoardItems) ? crmLeadsBoardItems : [];
      const q = leadsSearchTerm.trim().toLowerCase();
      let filtered = items.slice();
      if (leadsChannelFilter === "gmail") {
        filtered = filtered.filter((it) => Boolean(String(it.email || "").trim()));
      } else if (leadsChannelFilter === "whatsapp") {
        filtered = filtered.filter((it) => Boolean(String(it.mobile || "").trim()));
      }
      if (q) {
        filtered = filtered.filter((it) =>
          `${it.name || ""} ${it.company || ""} ${it.lead_code || ""} ${it.email || ""} ${it.mobile || ""} ${it.assigned_to_name || ""} ${it.status || ""}`.toLowerCase().includes(q)
        );
      }

      const unfiltered = !q && leadsChannelFilter === "all";
      const totalCrmLeads = (unfiltered && crmLeadsSummary && Number(crmLeadsSummary.total) > 0)
        ? Number(crmLeadsSummary.total)
        : filtered.length;
      const totalValue = (unfiltered && crmLeadsSummary && crmLeadsSummary.total_value !== undefined)
        ? Number(crmLeadsSummary.total_value || 0)
        : filtered.reduce((sum, it) => sum + Number(it.lead_value || it.expected_value || 0), 0);
      const followupCount = (unfiltered && crmLeadsSummary && crmLeadsSummary.active_count !== undefined)
        ? Number(crmLeadsSummary.active_count)
        : filtered.filter((it) => ["New Lead", "Contacted", "Follow-up", "Meeting"].includes(normalizeCrmStage(it.status))).length;
      const wonCount = (unfiltered && crmLeadsSummary && crmLeadsSummary.won_count !== undefined)
        ? Number(crmLeadsSummary.won_count)
        : filtered.filter((it) => normalizeCrmStage(it.status) === "Won").length;

      count.textContent = String(totalCrmLeads);
      setNodeText("leads-kpi-total", totalCrmLeads);
      const syncHint = (unfiltered && totalCrmLeads > items.length)
        ? `Showing top ${items.length} of ${totalCrmLeads} in CRM`
        : (activeAccount && activeAccount.company_name ? `${activeAccount.company_name} CRM` : "Active in CRM");
      setNodeText("leads-kpi-total-sub", syncHint);
      setNodeText("leads-kpi-value", totalValue > 0 ? formatInrShort(totalValue) : "₹0");
      setNodeText("leads-kpi-followup", followupCount);
      setNodeText("leads-kpi-won", wonCount);

      const stageTarget = leadsStageFilter === "all" ? null : (LEADS_FILTER_TO_CRM[leadsStageFilter] || leadsStageFilter);
      renderLeadsStagePills(
        CRM_LEAD_STAGES.map(([k, label]) => ({
          key: k,
          label,
          count: filtered.filter((r) => normalizeCrmStage(r.status) === k).length,
        })),
        filtered.length,
        stageTarget || "all"
      );

      const stageFiltered = stageTarget
        ? filtered.filter((r) => normalizeCrmStage(r.status).toLowerCase() === stageTarget.toLowerCase())
        : filtered;

      const buildNoteDrawerHtml = (lid) =>
        `<div class="crm-inline-form js-lead-note-drawer" id="lead-note-drawer-${lid}" hidden style="margin-top:8px;margin-bottom:0;padding:8px;">
          <div class="row" style="gap:6px;">
            <input type="text" class="js-lead-note-input" placeholder="Quick call or follow-up note..." maxlength="400" style="font-size:12px;padding:6px 8px;" />
            <button type="button" class="save js-crm-lead-note-save" data-lead-id="${lid}" style="padding:5px 10px;font-size:12px;flex:0 0 auto;">Save</button>
          </div>
        </div>`;

      const buildStageOptsHtml = (curStage) =>
        CRM_LEAD_STAGES.map(([optKey, optLabel]) =>
          `<option value="${escapeHtml(optKey)}"${optKey === curStage ? " selected" : ""}>${escapeHtml(optLabel)}</option>`
        ).join("");

      if (leadsViewMode === "list") {
        board.className = "ws-table-wrap";
        const paged = slicePage(stageFiltered, leadsPage, leadsPageSize);
        leadsPage = paged.page;
        board.innerHTML = paged.items.length
          ? `<table class="ws-table">
              <thead>
                <tr>
                  <th>Lead &amp; Company</th>
                  <th>Contact</th>
                  <th>Value</th>
                  <th>Pipeline Stage</th>
                  <th>Owner</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${paged.items.map((lead) => {
                  const lid = escapeHtml(String(lead.id || ""));
                  const ver = escapeHtml(String(lead.record_version ?? 1));
                  const name = escapeHtml(lead.name || lead.company || lead.lead_code || "Customer");
                  const stageKey = normalizeCrmStage(lead.status);
                  const subBits = [lead.lead_code, lead.company, lead.city].filter(Boolean).map(escapeHtml).join(" · ");
                  const rawLeadAmt = Number(lead.lead_value || lead.expected_value || 0);
                  const valLabel = rawLeadAmt > 0 ? formatInrShort(rawLeadAmt) : "—";
                  return `<tr>
                    <td>
                      <strong>${name}</strong>
                      ${subBits ? `<div class="hint">${subBits}</div>` : ""}
                      ${buildNoteDrawerHtml(lid)}
                    </td>
                    <td>
                      ${lead.mobile ? `<div>${escapeHtml(lead.mobile)}</div>` : ""}
                      ${lead.email ? `<div class="hint">${escapeHtml(lead.email)}</div>` : (!lead.mobile ? '<span class="hint">—</span>' : "")}
                    </td>
                    <td><strong>${escapeHtml(valLabel)}</strong></td>
                    <td>
                      <select class="lead-stage-select js-crm-lead-stage" data-lead-id="${lid}" data-version="${ver}" aria-label="Change stage for ${name}">${buildStageOptsHtml(stageKey)}</select>
                    </td>
                    <td>${escapeHtml(lead.assigned_to_name || "Unassigned")}</td>
                    <td>
                      <div style="display:flex;gap:6px;white-space:nowrap;">
                        <button type="button" class="secondary-btn js-crm-lead-note-toggle" data-lead-id="${lid}" style="padding:4px 8px;font-size:11.5px;">+ Note</button>
                        <button type="button" class="secondary-btn js-crm-lead-task" data-lead-id="${lid}" data-lead-name="${name}" style="padding:4px 8px;font-size:11.5px;">+ Task</button>
                      </div>
                    </td>
                  </tr>`;
                }).join("")}
              </tbody>
            </table>`
          : '<div class="empty" style="padding:18px;">No CRM leads match your current filter or search.</div>';

        renderPagerInto(document.getElementById("leads-pagination"), {
          total: paged.total,
          page: paged.page,
          pageSize: paged.pageSize,
          totalPages: paged.totalPages,
          unitLabel: "leads",
          sizeOptions: [15, 30, 50, 100],
          onPage: (next) => { leadsPage = next; renderCrmLeadsBoard(); },
          onSize: (sz) => { leadsPageSize = sz; leadsPage = 1; renderCrmLeadsBoard(); }
        });
        return;
      }

      board.className = "lead-board";
      const visibleStages = stageTarget
        ? CRM_LEAD_STAGES.filter(([k]) => k.toLowerCase() === stageTarget.toLowerCase())
        : CRM_LEAD_STAGES;

      const colSize = Math.min(leadsPageSize, 20);
      const maxCol = visibleStages.reduce((mx, [k]) => Math.max(mx, filtered.filter((r) => normalizeCrmStage(r.status) === k).length), 0);
      const totalPages = Math.max(1, Math.ceil(maxCol / colSize));
      leadsPage = Math.min(Math.max(1, leadsPage), totalPages);
      const startIdx = (leadsPage - 1) * colSize;

      board.innerHTML = visibleStages.map(([stageKey, stageLabel]) => {
        const allCards = filtered.filter((r) => normalizeCrmStage(r.status) === stageKey);
        const cards = allCards.slice(startIdx, startIdx + colSize);
        const body = cards.length
          ? cards.map((lead) => {
              const lid = escapeHtml(String(lead.id || ""));
              const ver = escapeHtml(String(lead.record_version ?? 1));
              const name = escapeHtml(lead.name || lead.company || lead.lead_code || "Customer");
              const subBits = [lead.company, lead.lead_code, lead.city].filter(Boolean).map(escapeHtml).join(" · ");
              const contactBits = [lead.mobile, lead.email].filter(Boolean).map(escapeHtml).join(" · ");
              const rawAmt = Number(lead.lead_value || lead.expected_value || 0);
              const valLabel = rawAmt > 0 ? formatInrShort(rawAmt) : "";
              return `<article class="lead-card" data-lead-card="${lid}">
                <div class="lead-card-top">
                  <strong>${name}</strong>
                  ${valLabel ? `<span class="lead-value-badge">${escapeHtml(valLabel)}</span>` : ""}
                </div>
                ${subBits ? `<div class="meta">${subBits}</div>` : ""}
                ${contactBits ? `<p class="hint" style="margin:4px 0 0;">${contactBits}</p>` : ""}
                ${lead.assigned_to_name ? `<p class="hint" style="margin:2px 0 0;">Owner: ${escapeHtml(lead.assigned_to_name)}</p>` : ""}
                <div class="lead-action-bar">
                  <select class="lead-stage-select js-crm-lead-stage" data-lead-id="${lid}" data-version="${ver}" aria-label="Change stage for ${name}">${buildStageOptsHtml(stageKey)}</select>
                  <button type="button" class="secondary-btn js-crm-lead-note-toggle" data-lead-id="${lid}" style="padding:4px 8px;font-size:11.5px;">+ Note</button>
                  <button type="button" class="secondary-btn js-crm-lead-task" data-lead-id="${lid}" data-lead-name="${name}" style="padding:4px 8px;font-size:11.5px;">+ Task</button>
                </div>
                ${buildNoteDrawerHtml(lid)}
              </article>`;
            }).join("")
          : `<div class="empty">${allCards.length ? "None on this page" : "Empty stage"}</div>`;
        return `<div class="lead-col"><div class="lead-col-head"><span class="label">${escapeHtml(stageLabel)}</span><span class="kpi-pill">${allCards.length}</span></div>${body}</div>`;
      }).join("");

      renderPagerInto(document.getElementById("leads-pagination"), {
        total: maxCol,
        page: leadsPage,
        pageSize: colSize,
        totalPages,
        unitLabel: "per stage column",
        sizeOptions: [5, 10, 20],
        onPage: (next) => { leadsPage = next; renderCrmLeadsBoard(); },
        onSize: (sz) => { leadsPageSize = sz; leadsPage = 1; renderCrmLeadsBoard(); }
      });
    }

    async function loadCrmLeadMeta() {
      if (!readSavedToken() || !activeAccount || activeAccount.auth_mode !== "crm") return;
      const metaRes = await crmSafeGet("/api/v1/crm/leads/meta");
      const metaData = metaRes && (metaRes.data || metaRes);
      if (metaData && (Array.isArray(metaData.lead_types) || Array.isArray(metaData.sources))) {
        crmLeadMetaCache = metaData;
        populateLeadMetaForm(metaData);
      }
    }

    async function loadCrmLeadsBoard(forceRefresh = false) {
      if (!readSavedToken()) return;
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        crmLeadsBoardItems = null;
        crmLeadsSummary = null;
        renderLeads();
        return;
      }
      if (!crmLeadMetaCache) {
        loadCrmLeadMeta().catch(() => {});
      } else {
        populateLeadMetaForm(crmLeadMetaCache);
      }
      const res = await crmSafeGet(
        `/api/v1/crm/leads?limit=500${forceRefresh ? "&refresh=1" : ""}`,
        forceRefresh ? { forceRefresh: true } : {}
      );
      const data = res && (res.data || res);
      if (data && Array.isArray(data.items)) {
        crmLeadsBoardItems = data.items;
        crmLeadsSummary = (data.summary && typeof data.summary === "object")
          ? data.summary
          : (data.total !== undefined ? { total: Number(data.total) } : null);
        renderCrmLeadsBoard();
      } else {
        renderLeads();
      }
    }

    if (document.getElementById("leads-sync-btn")) {
      document.getElementById("leads-sync-btn").addEventListener("click", () => {
        withBusyBtn(document.getElementById("leads-sync-btn"), "Syncing...", () => loadCrmLeadsBoard(true));
      });
    }
    if (document.getElementById("leads-stage-pills")) {
      document.getElementById("leads-stage-pills").addEventListener("click", (event) => {
        const pill = event.target.closest("[data-leads-pill]");
        if (!pill) return;
        leadsStageFilter = pill.getAttribute("data-leads-pill") || "all";
        leadsPage = 1;
        const dd = document.getElementById("leads-stage-filter");
        if (dd) dd.value = leadsStageFilter;
        renderLeads();
      });
    }
    const setLeadsViewMode = (mode) => {
      leadsViewMode = mode === "board" ? "board" : "list";
      leadsPage = 1;
      const listBtn = document.getElementById("leads-view-list");
      const boardBtn = document.getElementById("leads-view-board");
      if (listBtn) listBtn.classList.toggle("is-active", leadsViewMode === "list");
      if (boardBtn) boardBtn.classList.toggle("is-active", leadsViewMode === "board");
      renderLeads();
    };
    if (document.getElementById("leads-view-list")) {
      document.getElementById("leads-view-list").addEventListener("click", () => setLeadsViewMode("list"));
    }
    if (document.getElementById("leads-view-board")) {
      document.getElementById("leads-view-board").addEventListener("click", () => setLeadsViewMode("board"));
    }
    if (document.getElementById("leads-new-toggle")) {
      document.getElementById("leads-new-toggle").addEventListener("click", () => {
        const panel = document.getElementById("crm-new-lead-panel");
        if (panel) panel.hidden = !panel.hidden;
      });
    }
    if (document.getElementById("crm-lead-cancel")) {
      document.getElementById("crm-lead-cancel").addEventListener("click", () => {
        const panel = document.getElementById("crm-new-lead-panel");
        if (panel) panel.hidden = true;
      });
    }
    if (document.getElementById("crm-new-lead-form")) {
      document.getElementById("crm-new-lead-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const btn = document.getElementById("crm-lead-submit");
        const gstVal = (document.getElementById("crm-lead-gst")?.value || "").trim().toUpperCase();
        if (gstVal && !/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$/.test(gstVal)) {
          showError("Please enter a valid 15-character GSTIN (e.g., 27AAAPA1234A1Z5) or leave GSTIN blank.");
          return;
        }
        await withBusyBtn(btn, "Creating...", async () => {
          const leadTypeRaw = (document.getElementById("crm-lead-type")?.value || "").trim();
          const ownerRaw = (document.getElementById("crm-lead-owner")?.value || "").trim();
          const payload = {
            company: (document.getElementById("crm-lead-company")?.value || "").trim(),
            name: (document.getElementById("crm-lead-name")?.value || "").trim(),
            mobile: (document.getElementById("crm-lead-mobile")?.value || "").trim(),
            email: (document.getElementById("crm-lead-email")?.value || "").trim(),
            lead_type: leadTypeRaw ? Number(leadTypeRaw) : null,
            source: (document.getElementById("crm-lead-source")?.value || "Wesal.ai").trim() || "Wesal.ai",
            lead_value: (document.getElementById("crm-lead-value")?.value || "").trim(),
            status: document.getElementById("crm-lead-stage")?.value || "New Lead",
            assigned_to: ownerRaw ? Number(ownerRaw) : null,
            city: (document.getElementById("crm-lead-city")?.value || "").trim(),
            state: (document.getElementById("crm-lead-state")?.value || "").trim(),
            pin_code: (document.getElementById("crm-lead-pincode")?.value || "").trim(),
            gst: gstVal,
            address: (document.getElementById("crm-lead-address")?.value || "").trim(),
            description: (document.getElementById("crm-lead-description")?.value || "").trim(),
            note: (document.getElementById("crm-lead-notes")?.value || "").trim(),
          };
          try {
            await casesApiFetch("/api/v1/crm/leads", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            });
            document.getElementById("crm-new-lead-form").reset();
            if (crmLeadMetaCache) populateLeadMetaForm(crmLeadMetaCache);
            const panel = document.getElementById("crm-new-lead-panel");
            if (panel) panel.hidden = true;
            showSaved("Lead created in CRM.");
            await loadCrmLeadsBoard();
          } catch (err) {
            showError(err.message);
          }
        });
      });
    }
    if (document.getElementById("leads-board")) {
      const leadsBoardEl = document.getElementById("leads-board");
      leadsBoardEl.addEventListener("change", async (event) => {
        const sel = event.target.closest(".js-crm-lead-stage");
        if (!sel) return;
        const leadId = sel.getAttribute("data-lead-id");
        const newStage = sel.value;
        const ver = Number(sel.getAttribute("data-version") || 1);
        sel.disabled = true;
        try {
          await casesApiFetch(`/api/v1/crm/leads/${encodeURIComponent(leadId)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: newStage, expected_version: ver }),
          });
          showSaved(`Lead moved to ${newStage}.`);
          await loadCrmLeadsBoard();
        } catch (err) {
          showError(err.message);
          sel.disabled = false;
        }
      });
      leadsBoardEl.addEventListener("click", async (event) => {
        const toggleBtn = event.target.closest(".js-crm-lead-note-toggle");
        if (toggleBtn) {
          const lid = toggleBtn.getAttribute("data-lead-id");
          const drawer = document.getElementById(`lead-note-drawer-${lid}`);
          if (drawer) {
            drawer.hidden = !drawer.hidden;
            const inp = drawer.querySelector(".js-lead-note-input");
            if (!drawer.hidden && inp) inp.focus();
          }
          return;
        }
        const saveNoteBtn = event.target.closest(".js-crm-lead-note-save");
        if (saveNoteBtn) {
          const lid = saveNoteBtn.getAttribute("data-lead-id");
          const drawer = document.getElementById(`lead-note-drawer-${lid}`);
          const inp = drawer ? drawer.querySelector(".js-lead-note-input") : null;
          const desc = (inp ? inp.value : "").trim();
          if (!desc) return;
          await withBusyBtn(saveNoteBtn, "Saving...", async () => {
            try {
              await casesApiFetch("/api/v1/crm/activities", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  lead_id: Number(lid),
                  title: "Wesal.ai Follow-up Note",
                  activity_type: "note",
                  description: desc,
                }),
              });
              if (inp) inp.value = "";
              if (drawer) drawer.hidden = true;
              showSaved("Follow-up note logged to CRM lead.");
            } catch (err) {
              showError(err.message);
            }
          });
          return;
        }
        const taskBtn = event.target.closest(".js-crm-lead-task");
        if (taskBtn) {
          const lid = Number(taskBtn.getAttribute("data-lead-id"));
          const lname = taskBtn.getAttribute("data-lead-name") || "Customer";
          await withBusyBtn(taskBtn, "Adding...", async () => {
            try {
              await createCrmTaskAndSync({
                title: `Follow up with ${lname}`,
                entity_type: "lead",
                entity_id: lid,
                priority: "high",
              });
              showSaved(`Follow-up task added for ${lname}.`);
            } catch (err) {
              showError(err.message || "Could not add CRM task.");
            }
          });
        }
      });
    }

    let crmWorkDocsCache = [];
    let workDocsPage = 1;
    let workDocsPageSize = 10;
    let workDocsSearch = "";
    let workDocsTypeFilter = "all";
    let workDocsStatusFilter = "all";

    function workDocStatusBucket(rawStatus) {
      const st = String(rawStatus || "").toLowerCase();
      if (["ready", "accepted", "won", "approved", "converted", "sent"].includes(st)) {
        return st === "sent" ? "draft" : "ready";
      }
      if (["blocked", "missing_information", "rejected", "lost", "pending"].includes(st)) return "blocked";
      if (["draft", "created"].includes(st)) return "draft";
      return "review";
    }

    function renderCrmWorkDocs() {
      const tbody = document.getElementById("crm-work-docs-body");
      if (!tbody) return;
      const isCrm = Boolean(activeAccount && activeAccount.auth_mode === "crm");
      const sourceRows = isCrm
        ? crmWorkDocsCache
        : documents.map((d) => ({
            doc: d.title || "Document",
            kindKey: "po_case",
            kindLabel: d.kind || "Local Parse",
            title: d.note || d.summary || "Parsed document",
            scope: (d.amounts || []).join(", ") || "—",
            status: "ready",
            updated: d.created_at,
          }));

      const q = workDocsSearch.trim().toLowerCase();
      let filtered = sourceRows.slice();
      if (workDocsTypeFilter !== "all") {
        filtered = filtered.filter((r) => r.kindKey === workDocsTypeFilter);
      }
      if (workDocsStatusFilter !== "all") {
        filtered = filtered.filter((r) => workDocStatusBucket(r.status) === workDocsStatusFilter);
      }
      if (q) {
        filtered = filtered.filter((r) =>
          `${r.doc || ""} ${r.kindLabel || ""} ${r.title || ""} ${r.scope || ""} ${r.status || ""}`.toLowerCase().includes(q)
        );
      }

      setNodeText("work-docs-count", filtered.length);
      const paged = slicePage(filtered, workDocsPage, workDocsPageSize);
      workDocsPage = paged.page;

      tbody.innerHTML = paged.items.length
        ? paged.items.map((r) => `<tr>
            <td><strong>${escapeHtml(r.doc)}</strong></td>
            <td>${statusTonePill(r.kindKey === "po_case" ? "amber" : "blue", r.kindLabel)}</td>
            <td>${escapeHtml(r.title)}</td>
            <td>${escapeHtml(r.scope)}</td>
            <td>${statusTonePill(r.status, String(r.status || "").replaceAll("_", " "))}</td>
            <td>${fmtOrgShortDate(r.updated)}</td>
          </tr>`).join("")
        : `<tr><td colspan="6" class="hint">${sourceRows.length ? "No documents match your search or filter." : (isCrm ? "No CRM quotations or PO cases found yet." : "Launch via CRM to inspect live quotations and PO cases, or use + Parse Document below.")}</td></tr>`;

      renderPagerInto(document.getElementById("work-docs-pagination"), {
        total: paged.total,
        page: paged.page,
        pageSize: paged.pageSize,
        totalPages: paged.totalPages,
        unitLabel: "documents",
        sizeOptions: [10, 25, 50],
        onPage: (next) => { workDocsPage = next; renderCrmWorkDocs(); },
        onSize: (sz) => { workDocsPageSize = sz; workDocsPage = 1; renderCrmWorkDocs(); },
      });
    }

    if (document.getElementById("work-modal-close")) {
      document.getElementById("work-modal-close").addEventListener("click", closeWorkSectionModal);
    }
    if (document.getElementById("work-all-modal")) {
      document.getElementById("work-all-modal").addEventListener("click", (event) => {
        if (event.target.id === "work-all-modal") closeWorkSectionModal();
      });
    }
    if (document.getElementById("work-modal-search")) {
      document.getElementById("work-modal-search").addEventListener("input", () => renderWorkModalContent());
    }
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && activeWorkModalKey) closeWorkSectionModal();
    });

    async function loadCrmWorkHub() {
      const tbody = document.getElementById("crm-work-docs-body");
      if (!tbody) return;
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        crmWorkDocsCache = [];
        crmTasksCache = [];
        setNodeText("work-kpi-quotes", "0");
        setNodeText("work-kpi-pos", String(documents.length));
        updateWorkTasksDisplay();
        renderCrmWorkDocs();
        return;
      }
      const [qRes, cRes, tRes] = await Promise.all([
        crmSafeGet("/api/v1/crm/quotations?limit=50"),
        crmSafeGet("/api/v1/crm/cases?limit=50"),
        crmSafeGet("/api/v1/crm/tasks?limit=50"),
      ]);
      const qData = qRes && (qRes.data || qRes);
      const quotes = Array.isArray(qData && qData.items) ? qData.items : [];
      const cases = Array.isArray(cRes && cRes.cases) ? cRes.cases : [];
      const tData = tRes && (tRes.data || tRes);
      if (tData && Array.isArray(tData.items)) {
        crmTasksCache = tData.items;
      }
      updateWorkTasksDisplay();
      setNodeText("work-kpi-quotes", quotes.length);
      setNodeText("work-kpi-pos", cases.length);
      crmWorkDocsCache = [
        ...cases.map((c) => ({
          doc: c.po_number || c.case_id || "PO Case",
          kindKey: "po_case",
          kindLabel: "PO Case",
          title: c.customer_name || c.quotation_number || "PO Check",
          scope: `${Array.isArray(c.findings) ? c.findings.length : 0} checks`,
          status: (c.readiness && c.readiness.readiness) || c.status || "needs_review",
          updated: c.updated_at || c.created_at,
        })),
        ...quotes.map((q) => ({
          doc: q.quote_number || `QT-${q.id || ""}`,
          kindKey: "quotation",
          kindLabel: "Quotation",
          title: q.customer_name || q.subject || "Quotation",
          scope: Number(q.grand_total || q.total_amount || 0) > 0 ? formatInrShort(q.grand_total || q.total_amount) : "Quote",
          status: q.status || "draft",
          updated: q.updated_at || q.quote_date || q.created_at,
        })),
      ];
      workDocsPage = 1;
      renderCrmWorkDocs();
    }

    if (document.getElementById("work-docs-type-filter")) {
      document.getElementById("work-docs-type-filter").addEventListener("change", (event) => {
        workDocsTypeFilter = event.target.value || "all";
        workDocsPage = 1;
        renderCrmWorkDocs();
      });
    }
    if (document.getElementById("work-docs-status-filter")) {
      document.getElementById("work-docs-status-filter").addEventListener("change", (event) => {
        workDocsStatusFilter = event.target.value || "all";
        workDocsPage = 1;
        renderCrmWorkDocs();
      });
    }
    if (document.getElementById("work-docs-search")) {
      document.getElementById("work-docs-search").addEventListener("input", (event) => {
        workDocsSearch = event.target.value || "";
        workDocsPage = 1;
        renderCrmWorkDocs();
      });
    }

    if (document.getElementById("crm-work-sync-btn")) {
      document.getElementById("crm-work-sync-btn").addEventListener("click", () =>
        withBusyBtn(document.getElementById("crm-work-sync-btn"), "Syncing...", () => loadCrmWorkHub())
      );
    }
    if (document.getElementById("crm-task-create-form")) {
      document.getElementById("crm-task-create-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const btn = document.getElementById("crm-task-submit");
        const title = (document.getElementById("crm-task-title").value || "").trim();
        const entityType = document.getElementById("crm-task-entity-type").value || "general";
        const priority = document.getElementById("crm-task-priority").value || "normal";
        const due = (document.getElementById("crm-task-due").value || "").trim();
        const desc = (document.getElementById("crm-task-desc").value || "").trim();
        if (title.length < 2) {
          showError("Please enter a clear task title (at least 2 characters).");
          document.getElementById("crm-task-title")?.focus();
          return;
        }
        await withBusyBtn(btn, "Saving...", async () => {
          try {
            if (activeAccount && activeAccount.auth_mode === "crm") {
              await createCrmTaskAndSync({
                title,
                entity_type: entityType,
                priority: priority === "normal" ? "medium" : priority,
                due_at: due,
                description: desc,
              });
              showSaved("Task created and synced with CRM.");
              loadCrmWorkHub().catch(() => {});
            } else {
              await postJson("/api/tasks", { title, client: entityType, due: due || "" });
              await refresh();
              showSaved("Task saved to workspace checklist.");
            }
            document.getElementById("crm-task-create-form").reset();
            const taskDrawer = document.getElementById("drawer-crm-task");
            if (taskDrawer) taskDrawer.hidden = true;
          } catch (err) {
            showError((err && err.message) || "Could not create CRM task. Please check CRM connection and try again.");
          }
        });
      });
    }

    const repFeedState = { rows: [], page: 1, pageSize: 10 };

    function renderReportsCrmFeedTable() {
      const tbody = document.getElementById("reports-crm-feed-body");
      const pagEl = document.getElementById("rep-feed-pagination");
      if (!tbody) return;
      const rows = repFeedState.rows || [];
      const size = Math.max(5, Number(repFeedState.pageSize || 10));
      const totalPages = Math.max(1, Math.ceil(rows.length / size));
      repFeedState.page = Math.max(1, Math.min(totalPages, Number(repFeedState.page || 1)));
      const start = (repFeedState.page - 1) * size;
      const paged = rows.slice(start, start + size);

      tbody.innerHTML = paged.length
        ? paged.map((r) => `<tr>
            <td>${statusTonePill(r.source, String(r.source).toUpperCase())}</td>
            <td><strong>${escapeHtml(r.who)}</strong></td>
            <td>${escapeHtml(String(r.preview).slice(0, 100))}</td>
            <td>${statusTonePill(r.status)}</td>
            <td>${fmtOrgShortDate(r.time)}</td>
          </tr>`).join("")
        : '<tr><td colspan="5" class="hint" style="padding:20px;text-align:center;">No CRM messages or approvals recorded yet.</td></tr>';

      renderPagerInto(pagEl, {
        total: rows.length,
        page: repFeedState.page,
        pageSize: size,
        totalPages,
        unitLabel: "CRM events",
        sizeOptions: [10, 25, 50],
        onPage: (next) => { repFeedState.page = next; renderReportsCrmFeedTable(); },
        onSize: (sz) => { repFeedState.pageSize = sz; repFeedState.page = 1; renderReportsCrmFeedTable(); },
      });
    }

    async function loadReportsCrmFeed() {
      const tbody = document.getElementById("reports-crm-feed-body");
      const pill = document.getElementById("reports-crm-count-pill");
      if (!tbody) return;
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        repFeedState.rows = inbox.slice(0, 50).map((m) => ({
          source: m.channel || "gmail",
          who: m.sender || m.handle || "Contact",
          preview: m.summary || m.body || "",
          status: m.status || "pending",
          time: m.time,
        }));
        if (pill) pill.textContent = `${repFeedState.rows.length} Local Items`;
        renderReportsCrmFeedTable();
        return;
      }
      const [msgRes, apprRes] = await Promise.all([
        crmSafeGet("/api/v1/crm/messages?limit=30"),
        crmSafeGet("/api/v1/crm/approvals?limit=25"),
      ]);
      const mData = msgRes && (msgRes.data || msgRes);
      const msgs = Array.isArray(mData && mData.items) ? mData.items : (Array.isArray(mData && mData.crm_messages) ? mData.crm_messages : []);
      const apprs = Array.isArray(apprRes && apprRes.items) ? apprRes.items : [];
      repFeedState.rows = [
        ...apprs.map((a) => ({
          source: "Approval",
          who: a.target_summary || a.tool_name || "CRM Action",
          preview: a.reason || a.action_label || a.tool_name || "Pending decision",
          status: a.decision || "pending",
          time: a.created_at,
        })),
        ...msgs.map((m) => ({
          source: m.channel || m.type || "email",
          who: m.recipient_name || m.to_email || m.to_phone || "Customer",
          preview: m.subject || m.body_preview || m.body || "Outbound CRM message",
          status: m.status || "sent",
          time: m.sent_at || m.created_at,
        })),
      ];
      if (pill) pill.textContent = `${repFeedState.rows.length} Live Events`;
      renderReportsCrmFeedTable();
    }

    async function loadCrmChannelsScreen() {
      const tbody = document.getElementById("channels-dispatch-body");
      const paintChannelState = (stateId, metaId, connected, labelConnected, labelDisconnected, detail) => {
        const pillEl = document.getElementById(stateId);
        if (pillEl) {
          pillEl.textContent = connected ? labelConnected : labelDisconnected;
          pillEl.className = connected ? "pill sent" : "pill hold";
        }
        setNodeText(metaId, detail);
      };
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        setNodeText("ch-kpi-connected", "0 / 2");
        setNodeText("ch-kpi-sync", "Standalone");
        setNodeText("ch-kpi-messages", String(inbox.filter((i) => i.status === "replied").length));
        paintChannelState("gmail-state", "gmail-meta-account", false, "Connected", "Not connected", "Launch via CRM to manage Gmail/SMTP");
        paintChannelState("whatsapp-state", "whatsapp-meta-number", false, "Connected", "Not connected", "Launch via CRM to manage WhatsApp");
        if (tbody) tbody.innerHTML = '<tr><td colspan="5" class="hint">Launch via CRM to view live Email &amp; WhatsApp dispatch logs.</td></tr>';
        return;
      }
      const [chRes, msgRes] = await Promise.all([
        crmSafeGet("/api/v1/crm/channels/status"),
        crmSafeGet("/api/v1/crm/messages?limit=15"),
      ]);
      const chData = (chRes && chRes.data && typeof chRes.data === "object" && (chRes.data.email || chRes.data.whatsapp))
        ? chRes.data
        : (chRes || {});
      const email = chData.email || {};
      const wa = chData.whatsapp || {};
      crmChannelConnectUrls.email = email.connect_url || "";
      crmChannelConnectUrls.whatsapp = wa.connect_url || "";
      const connCount = (email.connected ? 1 : 0) + (wa.connected ? 1 : 0);
      setNodeText("ch-kpi-connected", `${connCount} / 2`);
      setNodeText("ch-kpi-sync", connCount > 0 ? "CRM Synced" : "Needs Setup");
      paintChannelState(
        "gmail-state",
        "gmail-meta-account",
        Boolean(email.connected),
        "Connected",
        "Not connected",
        email.connected
          ? (email.label || email.from_email || email.account_email || "Configured in CRM")
          : "Not configured in CRM yet"
      );
      paintChannelState(
        "whatsapp-state",
        "whatsapp-meta-number",
        Boolean(wa.connected),
        "Connected",
        "Not connected",
        wa.connected
          ? (wa.label || wa.display_phone || wa.phone_number || wa.display_name || "Configured in CRM")
          : "Not configured in CRM yet"
      );
      const mData = (msgRes && (msgRes.data || msgRes)) || {};
      const msgs = Array.isArray(mData.items) ? mData.items : (Array.isArray(mData.crm_messages) ? mData.crm_messages : []);
      setNodeText("ch-kpi-messages", String(msgs.length));
      if (tbody) {
        tbody.innerHTML = msgs.length
          ? msgs.map((m) => `<tr>
              <td>${statusTonePill(m.channel || m.type || "email", String(m.channel || m.type || "Email").toUpperCase())}</td>
              <td><strong>${escapeHtml(m.recipient_name || m.to_email || m.to_phone || "Customer")}</strong></td>
              <td>${escapeHtml(String(m.subject || m.body_preview || m.body || "Dispatched message").slice(0, 85))}</td>
              <td>${statusTonePill(m.status || "sent")}</td>
              <td>${fmtOrgShortDate(m.sent_at || m.created_at)}</td>
            </tr>`).join("")
          : '<tr><td colspan="5" class="hint">No CRM outbound messages logged yet.</td></tr>';
      }
    }

    if (document.getElementById("channels-refresh-btn")) {
      document.getElementById("channels-refresh-btn").addEventListener("click", () =>
        withBusyBtn(document.getElementById("channels-refresh-btn"), "Checking...", () => loadCrmChannelsScreen())
      );
    }

    function buildSelfFixCardsHtml(cards, emptyTitle = "All Systems Healthy", emptySubtitle = "Everything looks good.") {
      const rows = Array.isArray(cards) ? cards : [];
      if (!rows.length) {
        return `<div class="selffix-card"><div><div class="myday-step-title">${escapeHtml(emptyTitle)}</div><div class="hint">${escapeHtml(emptySubtitle)}</div></div></div>`;
      }
      return rows.map((sf) => {
        const href = safeUrl(sf.fix_href) || "/admin";
        const scr = (href.split("/").filter(Boolean)[1]) || "home";
        const sev = ["red", "amber", "blue"].includes(sf.severity) ? `sev-${sf.severity}` : "";
        return `<div class="selffix-card ${sev}"><div><div class="myday-step-title">${escapeHtml(sf.title)}</div><div class="hint">${escapeHtml(sf.explanation)}</div></div><a class="myday-step-link" href="${escapeHtml(href)}" data-myday-screen="${escapeHtml(scr)}">${escapeHtml(sf.fix_label || "Open Fix")} &rarr;</a></div>`;
      }).join("");
    }

    function renderBrainTemplates() {
      const listEl = document.getElementById("brain-tpl-list");
      const saveBtn = document.getElementById("brain-tpl-save");
      const rolePill = document.getElementById("brain-tpl-role-pill");
      if (!listEl) return;
      const list = Array.isArray(companyTemplatesCache) ? companyTemplatesCache : [];
      setNodeText("brain-kpi-templates", list.length);
      if (rolePill) rolePill.textContent = companyTemplatesCanEdit ? "Editable (Admin / Manager)" : "Read-Only Preview";
      if (!list.length) {
        listEl.innerHTML = '<div class="empty">No company templates loaded yet. Connect CRM to customize reply scripts.</div>';
        if (saveBtn) saveBtn.disabled = true;
        return;
      }
      const getTplKey = (t) => String(t.template_key || t.key || t.id || "");
      if (!selectedBrainTemplateKey || !list.some((t) => getTplKey(t) === selectedBrainTemplateKey)) {
        selectedBrainTemplateKey = getTplKey(list[0]);
      }
      listEl.innerHTML = list.map((t) => {
        const key = getTplKey(t);
        const active = key === selectedBrainTemplateKey;
        return `<button type="button" class="template-row-btn${active ? " is-active" : ""}" data-tpl-key="${escapeHtml(key)}">${escapeHtml(t.title || t.name || key)}</button>`;
      }).join("");
      const activeTpl = list.find((t) => getTplKey(t) === selectedBrainTemplateKey) || list[0];
      if (activeTpl) {
        const ro = !companyTemplatesCanEdit;
        const nameEl = document.getElementById("brain-tpl-name");
        const chEl = document.getElementById("brain-tpl-channel");
        const catEl = document.getElementById("brain-tpl-category");
        const bodyEl = document.getElementById("brain-tpl-body");
        if (nameEl) { nameEl.value = activeTpl.title || activeTpl.name || ""; nameEl.readOnly = ro; }
        if (chEl) { chEl.value = activeTpl.channel || "whatsapp"; chEl.readOnly = ro; }
        if (catEl) { catEl.value = activeTpl.category || "follow_up"; catEl.readOnly = ro; }
        if (bodyEl) { bodyEl.value = activeTpl.body || activeTpl.template || ""; bodyEl.readOnly = ro; }
        if (saveBtn) saveBtn.disabled = ro;
      }
    }

    async function loadBrainScreen() {
      const totalLogs = (auditAllItems && auditAllItems.length) || messages.length || 0;
      const draftsCount = inbox.filter((i) => i.draft || i.status === "pending").length + (Array.isArray(auditAllItems) ? auditAllItems.length : 0);
      setNodeText("brain-kpi-turns", totalLogs);
      setNodeText("brain-kpi-drafts", draftsCount);
      await loadCompanyTemplates();
      renderBrainTemplates();
    }

    if (document.getElementById("brain-tpl-list")) {
      document.getElementById("brain-tpl-list").addEventListener("click", (event) => {
        const btn = event.target.closest("[data-tpl-key]");
        if (!btn) return;
        selectedBrainTemplateKey = btn.getAttribute("data-tpl-key") || "";
        renderBrainTemplates();
      });
    }
    if (document.getElementById("brain-tpl-save")) {
      document.getElementById("brain-tpl-save").addEventListener("click", async () => {
        const btn = document.getElementById("brain-tpl-save");
        if (!selectedBrainTemplateKey || !companyTemplatesCanEdit) return;
        await withBusyBtn(btn, "Saving...", async () => {
          try {
            const title = (document.getElementById("brain-tpl-name").value || "").trim() || null;
            const channel = (document.getElementById("brain-tpl-channel").value || "").trim() || null;
            const category = (document.getElementById("brain-tpl-category").value || "").trim() || null;
            const body = (document.getElementById("brain-tpl-body").value || "").trim();
            if (!body) {
              showError("Template message body cannot be empty.");
              return;
            }
            await casesApiFetch(`/api/v1/crm/templates/${encodeURIComponent(selectedBrainTemplateKey)}`, {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ title, category, channel, body }),
            });
            showSaved("Company template updated.");
            await loadCompanyTemplates();
            renderBrainTemplates();
          } catch (err) {
            showError(err.message);
          }
        });
      });
    }

    async function loadSecurityScreen() {
      const conn = (await crmSafeGet("/api/v1/connection/status")) || {};
      const company = (activeAccount && activeAccount.company_name) || conn.workspace_id || "Standalone Workspace";
      const planSlug = String(conn.plan_slug || "standard").toUpperCase();
      const roleRaw = String((activeAccount && activeAccount.role_tier) || (activeAccount && activeAccount.role_name) || "admin").toLowerCase();
      const matchedTier = (roleRaw.includes("member") || roleRaw.includes("view") || roleRaw.includes("rep") || roleRaw.includes("exec"))
        ? "member"
        : roleRaw.includes("manager") || roleRaw.includes("sales")
          ? "manager"
          : "admin";
      setNodeText("sec-org-name", company);
      setNodeText("sec-plan-slug", `Plan: ${planSlug} · ${(activeAccount && activeAccount.auth_mode === "crm") ? "CRM Isolated" : "Local Mode"}`);
      setNodeText("sec-role-tier", (activeAccount && activeAccount.role_name) || "Owner");
      setNodeText("sec-ai-engine", `${String(conn.selected_ai || "wesal_ai").replace("_", " ").toUpperCase()} Engine`);
      const stopped = Boolean(conn.emergency_stop || emergencyOn);
      setNodeText("sec-stop-badge", stopped ? "PAUSED (Stop ON)" : "Active & Guarded");
      const q = conn.quota || {};
      setNodeText("sec-quota-usage", `${q.used_month || 0} / ${q.limit_month || conn.monthly_run_limit || 500} monthly credits`);
      setNodeText("sec-current-role-pill", `Active Role: ${(activeAccount && activeAccount.role_name) || matchedTier.toUpperCase()}`);
      document.querySelectorAll("#sec-role-matrix .role-matrix-item").forEach((elItem) => {
        elItem.classList.toggle("is-current", elItem.getAttribute("data-tier") === matchedTier);
      });
    }

    async function loadHealthScreen() {
      const listEl = document.getElementById("health-selffix-list");
      const [conn, chRes, sfRes] = await Promise.all([
        crmSafeGet("/api/v1/connection/status"),
        crmSafeGet("/api/v1/crm/channels/status"),
        crmSafeGet("/api/v1/crm/self-fix"),
      ]);
      const crmPill = document.getElementById("health-crm-pill");
      if (crmPill) {
        const ok = Boolean(conn && conn.connected);
        crmPill.textContent = ok ? "Connected" : "Standalone";
        crmPill.className = `crm-pill ${ok ? "is-green" : "is-amber"}`;
        setNodeText("health-crm-detail", ok ? `Synced with workspace ${conn.workspace_id || "CRM"} (${conn.plan_slug || "plan"}).` : "Running in local standalone workspace mode.");
      }
      const chPill = document.getElementById("health-channels-pill");
      if (chPill) {
        const ch = (chRes && (chRes.data || chRes)) || {};
        const count = (ch.email && ch.email.connected ? 1 : 0) + (ch.whatsapp && ch.whatsapp.connected ? 1 : 0);
        chPill.textContent = chRes ? `${count} / 2 Active` : "Offline";
        chPill.className = `crm-pill ${count > 0 ? "is-green" : "is-amber"}`;
        setNodeText("health-channels-detail", chRes ? `Email: ${ch.email && ch.email.connected ? "Connected" : "Off"} · WhatsApp: ${ch.whatsapp && ch.whatsapp.connected ? "Connected" : "Off"}` : "Connect CRM to monitor email & WhatsApp bridges.");
      }
      const qPill = document.getElementById("health-quota-pill");
      if (qPill && conn) {
        const q = conn.quota || {};
        const used = Number(q.used_month || 0);
        const lim = Number(q.limit_month || conn.monthly_run_limit || 500);
        qPill.textContent = `${used} / ${lim}`;
        qPill.className = `crm-pill ${used < lim ? "is-blue" : "is-red"}`;
        setNodeText("health-quota-detail", `${q.used_today || 0} of ${q.limit_today || 25} daily credits used today.`);
      }
      if (listEl) {
        const cards = sfRes && Array.isArray(sfRes.cards) ? sfRes.cards : [];
        if (sfRes && sfRes.summary) setNodeText("health-selffix-summary", sfRes.summary);
        setNodeText("health-selffix-badge", cards.length ? `${cards.length} Attention` : "All Healthy");
        listEl.innerHTML = buildSelfFixCardsHtml(
          cards,
          "All Systems Healthy",
          "Backend service, storage, CRM sync, and safety limits look good."
        );
      }
    }

    if (document.getElementById("health-refresh-btn")) {
      document.getElementById("health-refresh-btn").addEventListener("click", () =>
        withBusyBtn(document.getElementById("health-refresh-btn"), "Checking...", async () => {
          await refresh();
          await loadHealthScreen();
        })
      );
    }

    /* =====================================================================
     * Feature #1: Check Email, 24x7 Polling & AI Lead Auto-Creation Controller
     * ===================================================================== */
    let emailAutoEnabled = true;
    let emailAutoCreateLeads = true;
    let emailSyncInFlight = false;
    let emailAutoPollTimer = null;
    let emailInitialSyncedSession = false;

    function paintEmailAutoToggle() {
      const btn = document.getElementById("inbox-auto-email-toggle");
      if (btn) {
        btn.setAttribute("aria-pressed", emailAutoEnabled ? "true" : "false");
        btn.textContent = emailAutoEnabled ? "Auto-Check (24x7): ON" : "Auto-Check (24x7): OFF";
      }
      const leadBtn = document.getElementById("inbox-auto-lead-toggle");
      if (leadBtn) {
        leadBtn.setAttribute("aria-pressed", emailAutoCreateLeads ? "true" : "false");
        leadBtn.textContent = emailAutoCreateLeads ? "Auto-Create Leads: ON" : "Auto-Create Leads: OFF";
      }
    }

    async function createCrmLeadFromInboxItem(itemId, overrides = {}, btn = null) {
      return withBusyBtn(btn, "Creating...", async () => {
        try {
          const res = await casesApiFetch(`/api/inbox/${encodeURIComponent(itemId)}/create-lead`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(overrides || {}),
          });
          const updatedItem = res && res.item;
          if (updatedItem) {
            inbox = inbox.map((it) => (Number(it.id) === Number(itemId) ? updatedItem : it));
          }
          await refresh();
          if (selectedId && Number(selectedId) === Number(itemId)) {
            await openInboxDrawer(itemId);
          }
          const code = updatedItem && updatedItem.crm_identity && updatedItem.crm_identity.lead_code;
          showSaved(res && res.already_linked ? `Already linked to ${code || "CRM Lead"}.` : `CRM Lead ${code || ""} created cleanly.`);
        } catch (err) {
          showError((err && err.message) || "Could not create CRM Lead right now.");
        }
      });
    }

    el("live").addEventListener("submit", async (event) => {
      const form = event.target.closest(".js-drawer-create-lead-form");
      if (form) {
        event.preventDefault();
        const itemId = Number(form.getAttribute("data-lead-item-id"));
        const btn = form.querySelector('button[type="submit"]');
        await createCrmLeadFromInboxItem(
          itemId,
          {
            name: (form.elements.name?.value || "").trim(),
            company: (form.elements.company?.value || "").trim(),
            mobile: (form.elements.mobile?.value || "").trim(),
            email: (form.elements.email?.value || "").trim(),
          },
          btn
        );
        return;
      }

      const refForm = event.target.closest(".js-ref-create-lead-form");
      if (refForm) {
        event.preventDefault();
        const itemId = Number(refForm.getAttribute("data-ref-item-id"));
        const pIdx = Number(refForm.getAttribute("data-prospect-index") || 0);
        const btn = refForm.querySelector('button[type="submit"]');
        await withBusyBtn(btn, "Saving...", async () => {
          try {
            const res = await casesApiFetch(`/api/inbox/${encodeURIComponent(itemId)}/create-referral-lead`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                prospect_index: pIdx,
                name: (refForm.elements.name?.value || "").trim(),
                company: (refForm.elements.company?.value || "").trim(),
                mobile: (refForm.elements.mobile?.value || "").trim(),
                email: (refForm.elements.email?.value || "").trim(),
              }),
            });
            const updatedItem = res && res.item;
            if (updatedItem) {
              inbox = inbox.map((it) => (Number(it.id) === Number(itemId) ? updatedItem : it));
            }
            await refresh();
            if (selectedId && Number(selectedId) === Number(itemId)) {
              await openInboxDrawer(itemId);
            }
            showSaved("Referred client saved as CRM Lead.");
          } catch (err) {
            showError((err && err.message) || "Could not create referral CRM Lead right now.");
          }
        });
      }
    });

    let expandedDraftState = null;

    function openExpandDraftModal(cfg) {
      const modal = document.getElementById("draft-expand-modal");
      const textarea = document.getElementById("draft-expand-textarea");
      const metaEl = document.getElementById("draft-expand-meta");
      const titleEl = document.getElementById("draft-expand-title");
      const subEl = document.getElementById("draft-expand-sub");
      const pillEl = document.getElementById("draft-expand-channel-pill");
      const subjWrap = document.getElementById("draft-expand-subject-wrap");
      const subjInput = document.getElementById("draft-expand-subject");
      const sendSlot = document.getElementById("draft-expand-send-slot");
      if (!modal || !textarea) return;

      expandedDraftState = cfg;
      textarea.value = cfg.text || "";
      if (metaEl) metaEl.textContent = draftStatsText(textarea.value);
      if (titleEl) titleEl.textContent = cfg.title || "Read & Edit AI Draft";
      if (subEl) subEl.textContent = cfg.sub || "Review full message carefully before sending via CRM.";
      if (pillEl) {
        pillEl.textContent = cfg.pillText || "Draft";
        pillEl.className = `crm-pill ${cfg.isWhatsApp ? "is-success" : "is-info"}`;
      }
      if (subjWrap && subjInput) {
        if (cfg.showSubject) {
          subjWrap.hidden = false;
          subjInput.value = cfg.subject || "";
        } else {
          subjWrap.hidden = true;
          subjInput.value = "";
        }
      }
      if (sendSlot) {
        sendSlot.innerHTML = Array.isArray(cfg.sendButtons)
          ? cfg.sendButtons
              .map(
                (b) =>
                  `<button type="button" class="${b.primary ? "primary-btn" : "secondary-btn"} js-expand-send-action" data-send-channel="${escapeHtml(b.channel || "")}">${escapeHtml(b.label)}</button>`
              )
              .join("")
          : "";
      }
      modal.hidden = false;
      setTimeout(() => textarea.focus(), 40);
    }

    function syncExpandedDraftBack() {
      if (!expandedDraftState) return;
      const textarea = document.getElementById("draft-expand-textarea");
      const subjInput = document.getElementById("draft-expand-subject");
      const newVal = textarea ? textarea.value : "";
      const newSubj = subjInput ? subjInput.value.trim() : "";
      if (expandedDraftState.targetEl) {
        expandedDraftState.targetEl.value = newVal;
        if (expandedDraftState.showSubject && newSubj) {
          expandedDraftState.targetEl.dataset.subject = newSubj;
        }
        const comp = expandedDraftState.targetEl.closest(".crm-draft-composer");
        const cntEl = comp ? comp.querySelector(".js-draft-count") : null;
        if (cntEl) cntEl.textContent = draftStatsText(newVal);
        if (expandedDraftState.kind === "inbox" && expandedDraftState.itemId) {
          try {
            localStorage.setItem(draftStorageKey("inbox", expandedDraftState.itemId), newVal);
          } catch (_e) {}
        }
      }
      if (typeof expandedDraftState.onApply === "function") {
        expandedDraftState.onApply(newVal, newSubj);
      }
    }

    function closeExpandDraftModal(applyChanges = true) {
      if (applyChanges) syncExpandedDraftBack();
      const modal = document.getElementById("draft-expand-modal");
      if (modal) modal.hidden = true;
      expandedDraftState = null;
    }

    if (document.getElementById("draft-expand-textarea")) {
      document.getElementById("draft-expand-textarea").addEventListener("input", (ev) => {
        const metaEl = document.getElementById("draft-expand-meta");
        if (metaEl) metaEl.textContent = draftStatsText(ev.target.value);
      });
    }
    if (document.getElementById("draft-expand-close")) {
      document.getElementById("draft-expand-close").addEventListener("click", () => closeExpandDraftModal(true));
    }
    if (document.getElementById("draft-expand-cancel-btn")) {
      document.getElementById("draft-expand-cancel-btn").addEventListener("click", () => closeExpandDraftModal(false));
    }
    if (document.getElementById("draft-expand-apply-btn")) {
      document.getElementById("draft-expand-apply-btn").addEventListener("click", () => {
        closeExpandDraftModal(true);
        showSaved("Draft changes updated in composer.");
      });
    }
    if (document.getElementById("draft-expand-copy-btn")) {
      document.getElementById("draft-expand-copy-btn").addEventListener("click", async () => {
        const txt = document.getElementById("draft-expand-textarea")?.value || "";
        try {
          await navigator.clipboard.writeText(txt);
          showSaved("Draft copied to clipboard.");
        } catch (_e) {
          showError("Could not copy automatically — select text manually.");
        }
      });
    }
    if (document.getElementById("draft-expand-send-slot")) {
      document.getElementById("draft-expand-send-slot").addEventListener("click", async (ev) => {
        const btn = ev.target.closest(".js-expand-send-action");
        if (!btn || !expandedDraftState) return;
        const st = expandedDraftState;
        const bodyTxt = (document.getElementById("draft-expand-textarea")?.value || "").trim();
        const subjTxt = (document.getElementById("draft-expand-subject")?.value || "").trim();
        const chosenCh = btn.getAttribute("data-send-channel") || st.defaultChannel || "email";
        closeExpandDraftModal(true);
        if (st.kind === "referral") {
          await sendReferralOutreachWithProgress({
            itemId: st.itemId,
            prospectIndex: st.prospectIndex,
            channel: chosenCh,
            bodyText: bodyTxt,
            subject: subjTxt,
            recipientName: st.recipientName,
            recipientHandle: chosenCh === "whatsapp" ? st.outMobile : st.outEmail,
            onDelivered: async (updatedItem) => {
              if (updatedItem) {
                inbox = inbox.map((it) => (Number(it.id) === Number(st.itemId) ? updatedItem : it));
              }
              if (selectedId && Number(selectedId) === Number(st.itemId)) {
                await openInboxDrawer(st.itemId);
              }
            },
          });
        } else if (st.kind === "inbox") {
          await sendInboxReplyWithProgress(st.itemId, bodyTxt, (latest) => {
            if (latest && Number(selectedId) === Number(st.itemId)) renderInboxDrawer(latest);
          });
        } else if (st.kind === "followup" && st.row) {
          await sendFollowupWithProgress(st.row, bodyTxt);
        }
      });
    }

    el("live").addEventListener("input", (event) => {
      const box = event.target.closest(".crm-draft-textarea");
      if (!box) return;
      const comp = box.closest(".crm-draft-composer");
      const cntEl = comp ? comp.querySelector(".js-draft-count") : null;
      if (cntEl) cntEl.textContent = draftStatsText(box.value);
    });

    el("live").addEventListener("click", async (event) => {
      const copyBtn = event.target.closest(".js-draft-copy");
      if (copyBtn) {
        event.preventDefault();
        event.stopPropagation();
        const comp = copyBtn.closest(".crm-draft-composer");
        const box = comp ? comp.querySelector(".crm-draft-textarea") : null;
        if (box) {
          try {
            await navigator.clipboard.writeText(box.value || "");
            showSaved("Draft copied to clipboard.");
          } catch (_e) {
            showError("Could not copy text automatically.");
          }
        }
        return;
      }

      const expandBtn = event.target.closest(".js-draft-expand");
      if (expandBtn) {
        event.preventDefault();
        event.stopPropagation();
        const comp = expandBtn.closest(".crm-draft-composer");
        const box = comp ? comp.querySelector(".crm-draft-textarea") : null;
        if (!box) return;
        const kind = expandBtn.getAttribute("data-expand-kind") || "inbox";
        if (kind === "referral") {
          const itemId = Number(expandBtn.getAttribute("data-ref-item-id"));
          const pIdx = Number(expandBtn.getAttribute("data-prospect-index") || 0);
          const item = inbox.find((r) => Number(r.id) === Number(itemId)) || {};
          const meta = item.referral_meta || {};
          const pr = (meta.referred_prospects || [])[pIdx] || {};
          const out = (meta.outreach_drafts || [])[pIdx] || {};
          const outEmail = String(pr.email || out.email || "").trim();
          const outMobile = String(pr.mobile || out.mobile || "").trim();
          const prefCh = out.preferred_channel || (outMobile && !outEmail ? "whatsapp" : "email");
          const sendButtons = [];
          if (prefCh === "whatsapp" && outMobile) {
            sendButtons.push({ channel: "whatsapp", label: "Send WhatsApp via CRM", primary: true });
          }
          if (outEmail) {
            sendButtons.push({ channel: "email", label: "Send Email via CRM", primary: prefCh !== "whatsapp" });
          }
          if (prefCh !== "whatsapp" && outMobile) {
            sendButtons.push({ channel: "whatsapp", label: "Send WhatsApp via CRM", primary: false });
          }
          openExpandDraftModal({
            kind: "referral",
            itemId,
            prospectIndex: pIdx,
            targetEl: box,
            text: box.value || "",
            subject: box.dataset.subject || out.subject || "",
            showSubject: Boolean(outEmail),
            isWhatsApp: prefCh === "whatsapp",
            pillText: prefCh === "whatsapp" ? "WhatsApp Intro Draft" : "Email Intro Draft",
            title: `Client Intro to ${pr.name || "Referred Client"}`,
            sub: `${outEmail || ""}${outEmail && outMobile ? " \u00B7 " : ""}${outMobile || ""}`,
            recipientName: pr.name || "Referred Client",
            outEmail,
            outMobile,
            defaultChannel: prefCh,
            sendButtons,
          });
        } else {
          const itemId = Number(expandBtn.getAttribute("data-id") || selectedId);
          const item = inbox.find((r) => Number(r.id) === Number(itemId)) || {};
          const isWa = String(item.channel || "").toLowerCase() === "whatsapp";
          const canSend = item.decision === "reply" && item.status !== "skipped";
          openExpandDraftModal({
            kind: "inbox",
            itemId,
            targetEl: box,
            text: box.value || "",
            showSubject: false,
            isWhatsApp: isWa,
            pillText: `${channelName(item.channel || "gmail")} Reply Draft`,
            title: `AI Reply to ${item.sender || "Customer"}`,
            sub: item.handle ? `Recipient: ${item.handle}` : "Review full reply before sending via CRM",
            defaultChannel: isWa ? "whatsapp" : "email",
            sendButtons: canSend
              ? [{ channel: isWa ? "whatsapp" : "email", label: item.status === "replied" ? "Send Follow-Up via CRM" : "Approve & Send via CRM", primary: true }]
              : [],
          });
        }
        return;
      }

      const sendOutBtn = event.target.closest(".js-ref-send-outreach");
      if (!sendOutBtn) return;
      event.preventDefault();
      event.stopPropagation();
      const itemId = Number(sendOutBtn.getAttribute("data-ref-item-id"));
      const pIdx = Number(sendOutBtn.getAttribute("data-prospect-index") || 0);
      const ch = sendOutBtn.getAttribute("data-channel") || "email";
      const card = sendOutBtn.closest(".ref-prospect-card");
      const msgBox = card ? card.querySelector(`.js-ref-outreach-text[data-prospect-index="${pIdx}"]`) : null;
      const bodyText = msgBox ? msgBox.value.trim() : "";
      const subjText = msgBox ? String(msgBox.dataset.subject || "").trim() : "";
      const item = inbox.find((r) => Number(r.id) === Number(itemId)) || {};
      const meta = item.referral_meta || {};
      const pr = (meta.referred_prospects || [])[pIdx] || {};
      const out = (meta.outreach_drafts || [])[pIdx] || {};
      const recipientName = String(pr.name || out.name || "Referred Client");
      const recipientHandle = ch === "whatsapp" ? String(pr.mobile || out.mobile || "") : String(pr.email || out.email || "");

      await sendReferralOutreachWithProgress({
        itemId,
        prospectIndex: pIdx,
        channel: ch,
        bodyText,
        subject: subjText || out.subject || "",
        recipientName,
        recipientHandle,
        onDelivered: async (updatedItem) => {
          if (updatedItem) {
            inbox = inbox.map((it) => (Number(it.id) === Number(itemId) ? updatedItem : it));
          }
          if (selectedId && Number(selectedId) === Number(itemId)) {
            await openInboxDrawer(itemId);
          }
        },
      });
    });

    let emailLivePollTimer = null;

    function formatSyncClock(isoStr) {
      if (!isoStr) return "";
      const dt = new Date(isoStr);
      if (Number.isNaN(dt.getTime())) return "";
      const diffSec = Math.max(0, Math.round((Date.now() - dt.getTime()) / 1000));
      if (diffSec < 12) return "Just now";
      if (diffSec < 60) return `${diffSec}s ago`;
      return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }

    function renderEmailSyncProgressCard(st) {
      const box = document.getElementById("inbox-email-sync-banner");
      if (!box) return;
      if (!st || (st.stage === "idle" && !st.active && !st.last_synced_at && !st.detail)) {
        box.hidden = true;
        box.innerHTML = "";
        return;
      }

      const stage = String(st.stage || "idle");
      const active = Boolean(st.active);
      const isWarn = stage === "warning" || Boolean(st.reconnect_required) || st.connected === false;
      const pct = Math.max(0, Math.min(100, Number(st.percent != null ? st.percent : (stage === "complete" ? 100 : 0))));
      const toneClass = isWarn ? "is-warning" : active && stage !== "complete" ? "is-syncing" : "is-complete";
      const trig = String(st.trigger || "auto");
      const modeText = trig === "manual" ? "Manual Sync" : trig === "background" ? "24x7 Worker" : "Auto-Check";
      const titleLabel = String(
        st.label || (active ? "Checking Gmail..." : isWarn ? "Gmail Action Needed" : "Gmail Up to Date")
      );
      const acct = String(st.account_email || "").trim();
      const fetched = Number(st.fetched_count || 0);
      const skipped = Number(st.skipped_count || 0);
      const leads = Number(st.leads_created_count || 0);
      const drafted = Number(st.drafted_count || 0);
      const synced = Number(st.synced_count || 0);
      const spamRescued = Number(st.spam_rescued_count || 0);
      const timeLabel = formatSyncClock(st.last_synced_at || st.updated_at);

      const stageIdxMap = {
        idle: -1,
        connecting: 0,
        fetching: 1,
        filtering: 2,
        qualifying: 3,
        drafting: 4,
        complete: 5,
        warning: st.fetched_count ? 3 : 0,
      };
      const curIdx = stageIdxMap[stage] != null ? stageIdxMap[stage] : 0;
      const defs = [
        { key: "connecting", name: "1. Connect" },
        { key: "fetching", name: fetched > 0 ? `2. Fetch (${fetched})` : "2. Fetch" },
        { key: "filtering", name: skipped > 0 ? `3. Filter (${skipped} skip)` : "3. Filter" },
        { key: "qualifying", name: leads > 0 ? `4. AI Leads (+${leads})` : "4. AI Leads" },
        { key: "drafting", name: drafted > 0 ? `5. Drafts (${drafted})` : "5. Drafts" },
      ];
      const stepsHtml = defs
        .map((step, i) => {
          let cls = "email-sync-step";
          let icon = "";
          if (isWarn && i === curIdx) {
            cls += " is-warn";
            icon = "!";
          } else if (stage === "complete" || i < curIdx) {
            cls += " is-done";
            icon = "&#10003;";
          } else if (active && i === curIdx) {
            cls += " is-active";
            icon = "&#9679;";
          }
          return `<span class="${cls}">${icon ? `<span>${icon}</span>` : ""}${escapeHtml(step.name)}</span>`;
        })
        .join("");

      const actionUrl = safeUrl(st.connect_url || "");
      const actionLink =
        isWarn && actionUrl
          ? ` <a href="${escapeHtml(actionUrl)}" target="_blank" rel="noopener noreferrer" style="font-weight:700;text-decoration:underline;color:#92400E;margin-left:6px;">${
              st.reconnect_required ? "Reconnect Gmail in CRM &rarr;" : "Open Email Setup &rarr;"
            }</a>`
          : "";

      const summaryCounters = [
        fetched ? `${fetched} unread` : null,
        synced ? `${synced} added` : null,
        spamRescued ? `${spamRescued} from spam` : null,
        leads ? `${leads} lead(s)` : null,
        drafted ? `${drafted} drafted` : null,
      ]
        .filter(Boolean)
        .join(" · ");

      box.hidden = false;
      box.className = `email-sync-progress-card ${toneClass}`;
      box.innerHTML = `
        <div class="email-sync-head">
          <div class="email-sync-title-wrap">
            <span class="email-sync-dot"></span>
            <span>${escapeHtml(titleLabel)}</span>
            ${acct ? `<span class="email-sync-account">${escapeHtml(acct)}</span>` : ""}
            <span class="email-sync-mode-badge">${escapeHtml(modeText)}</span>
          </div>
          <div class="email-sync-metrics">
            ${summaryCounters ? `<span>${escapeHtml(summaryCounters)}</span>` : ""}
            ${timeLabel ? `<span>Checked ${escapeHtml(timeLabel)}</span>` : ""}
            <span class="email-sync-pct">${pct}%</span>
          </div>
        </div>
        <div class="email-sync-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}">
          <div class="email-sync-fill" style="width:${pct}%"></div>
        </div>
        <div class="email-sync-foot">
          <div class="email-sync-detail">${escapeHtml(String(st.detail || ""))}${actionLink}</div>
          <div class="email-sync-steps">${stepsHtml}</div>
        </div>
      `;
    }

    function stopLiveProgressObserver() {
      if (emailLivePollTimer) {
        clearInterval(emailLivePollTimer);
        emailLivePollTimer = null;
      }
    }

    function observeBackgroundEmailSync() {
      if (emailLivePollTimer) return;
      emailLivePollTimer = setInterval(async () => {
        if (emailSyncInFlight || document.visibilityState !== "visible") return;
        const pref = await crmSafeGet("/api/inbox/email-automation", { background: true });
        if (!pref || !pref.sync_live) return;
        renderEmailSyncProgressCard(pref.sync_live);
        const curSyncAt = String(pref.sync_live.last_synced_at || "");
        if (!pref.sync_live.active) {
          stopLiveProgressObserver();
          const syncChanged = Boolean(curSyncAt && curSyncAt !== lastObservedSyncAt);
          if (curSyncAt) lastObservedSyncAt = curSyncAt;
          if (syncChanged || Number(pref.sync_live.synced_count || 0) > 0) {
            await refresh();
          }
        }
      }, 1500);
    }

    function mergeSyncedInboxItemsNow(newItems) {
      if (!Array.isArray(newItems) || !newItems.length) return;
      const incomingIds = new Set();
      newItems.forEach((it) => {
        if (it && it.id != null) {
          const nid = Number(it.id);
          incomingIds.add(nid);
          recentlySyncedInboxIds.add(nid);
        }
      });
      const existingFiltered = inbox.filter((row) => !incomingIds.has(Number(row.id)));
      inbox = [...newItems, ...existingFiltered];
      inboxPage = 1;
      renderInbox();
    }

    function handleEmailSyncResult(res, manual = false) {
      if (res && res.live_status) {
        if (res.live_status.last_synced_at) {
          lastObservedSyncAt = String(res.live_status.last_synced_at);
        }
        renderEmailSyncProgressCard(res.live_status);
        if (res.live_status.active) {
          observeBackgroundEmailSync();
        }
      }
      if (res && res.reconnect_required) {
        if (!res.live_status) {
          renderEmailSyncProgressCard({
            stage: "warning",
            percent: 100,
            active: false,
            label: "Gmail Read Permission Needed",
            detail: res.error || "Please reconnect Gmail in CRM Integrations to allow checking unread customer emails.",
            reconnect_required: true,
            connect_url: res.connect_url || "",
            account_email: res.account_email || "",
            trigger: manual ? "manual" : "auto",
          });
        }
        if (manual) showError(res.error || "Gmail read permission needed.");
        return;
      }
      if (res && !res.connected) {
        if (!res.live_status) {
          renderEmailSyncProgressCard({
            stage: "warning",
            percent: 100,
            active: false,
            label: "Email Not Connected",
            detail: res.error || "Connect your company Gmail or SMTP inside CRM Integrations.",
            connected: false,
            connect_url: res.connect_url || "",
            trigger: manual ? "manual" : "auto",
          });
        }
        if (manual) showError(res.error || "Email channel not connected in CRM.");
        return;
      }
      if (res && res.error && !res.synced_count) {
        if (manual) showError(res.error);
        return;
      }
      const added = Number((res && res.synced_count) || 0);
      const drafted = Number((res && res.drafted_count) || 0);
      const leadsMade = Number((res && res.leads_created_count) || 0);
      if (added > 0) {
        mergeSyncedInboxItemsNow(res.items || []);
        showSaved(`Synced ${added} email(s) — ${drafted} reply ready${leadsMade ? `, ${leadsMade} CRM lead(s) created` : ""}!`);
        return refresh();
      }
      if (manual) showSaved("Gmail checked — no new unread customer emails.");
    }

    async function syncGmailInbox(manual = false) {
      if (emailSyncInFlight || !readSavedToken()) return;
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        if (manual) showSaved("Launch Wesal.ai inside your CRM workspace to sync company Gmail/Email.");
        return;
      }
      emailSyncInFlight = true;
      stopLiveProgressObserver();
      const syncBtn = document.getElementById("inbox-sync-gmail-btn");
      if (syncBtn && manual) syncBtn.disabled = true;
      if (syncBtn && manual) syncBtn.textContent = "Checking Gmail...";
      renderEmailSyncProgressCard({
        stage: "connecting",
        percent: 8,
        active: true,
        label: manual ? "Checking Gmail Now" : "Auto-Checking Gmail",
        detail: "Connecting to CRM email service and scanning unread mailbox...",
        trigger: manual ? "manual" : "auto",
        connected: true,
      });

      try {
        const tok = readSavedToken();
        const streamRes = await fetch("/api/inbox/sync-email/stream", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(tok ? { Authorization: "Bearer " + tok } : {}),
          },
          body: JSON.stringify({ limit: 15, trigger: manual ? "manual" : "auto" }),
        });

        const ctype = String(streamRes.headers.get("content-type") || "").toLowerCase();
        if (streamRes.ok && ctype.includes("text/event-stream") && streamRes.body) {
          const reader = streamRes.body.getReader();
          const decoder = new TextDecoder();
          let buf = "";
          let finalResult = null;
          while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            const frames = buf.replace(/\r\n/g, "\n").split("\n\n");
            buf = frames.pop() || "";
            for (const frame of frames) {
              for (const line of frame.split("\n")) {
                if (!line.startsWith("data:")) continue;
                const rawJson = line.slice(5).trim();
                if (!rawJson) continue;
                try {
                  const ev = JSON.parse(rawJson);
                  if (ev.type === "progress" && ev.status) {
                    renderEmailSyncProgressCard(ev.status);
                  } else if (ev.type === "done" && ev.result) {
                    finalResult = ev.result;
                  } else if (ev.type === "error") {
                    throw new Error(ev.error || "Gmail sync failed.");
                  }
                } catch (parseErr) {
                  if (parseErr && parseErr.message && parseErr.message !== "Unexpected end of JSON input") {
                    if (!String(parseErr.message).includes("JSON")) throw parseErr;
                  }
                }
              }
            }
          }
          if (finalResult) {
            await handleEmailSyncResult(finalResult, manual);
            return;
          }
        }

        const res = await casesApiFetch("/api/inbox/sync-email", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ limit: 15, trigger: manual ? "manual" : "auto" }),
          background: !manual,
        });
        await handleEmailSyncResult(res, manual);
      } catch (err) {
        renderEmailSyncProgressCard({
          stage: "warning",
          percent: 100,
          active: false,
          label: "Gmail Check Failed",
          detail: (err && err.message) || "Could not reach Gmail sync right now.",
          trigger: manual ? "manual" : "auto",
          connected: true,
        });
        if (manual) showError((err && err.message) || "Could not check Gmail right now.");
      } finally {
        emailSyncInFlight = false;
        if (syncBtn && manual) {
          syncBtn.disabled = false;
          syncBtn.textContent = "Check Gmail Now";
        }
      }
    }

    let emailLiveHeartbeatTimer = null;

    async function loadEmailAutomationState() {
      if (!readSavedToken()) return;
      crmSafeGet("/api/inbox/referral-settings", { background: true }).then((r) => {
        if (r && r.settings) paintReferralSettingsBtn(r.settings);
      });
      const pref = await crmSafeGet("/api/inbox/email-automation", { background: true });
      if (pref) {
        if (typeof pref.enabled === "boolean") emailAutoEnabled = pref.enabled;
        if (typeof pref.auto_create_leads === "boolean") emailAutoCreateLeads = pref.auto_create_leads;
        paintEmailAutoToggle();
        if (pref.sync_live) {
          const liveTs = String(pref.sync_live.last_synced_at || "");
          const hadPrevTs = Boolean(lastObservedSyncAt);
          if (liveTs) lastObservedSyncAt = liveTs;
          renderEmailSyncProgressCard(pref.sync_live);
          if (pref.sync_live.active) {
            observeBackgroundEmailSync();
          } else if (hadPrevTs && liveTs && Number(pref.sync_live.synced_count || 0) > 0) {
            await refresh();
          }
        }
      }
      if (!emailLiveHeartbeatTimer) {
        emailLiveHeartbeatTimer = setInterval(async () => {
          if (
            emailSyncInFlight ||
            document.visibilityState !== "visible" ||
            !activeAccount ||
            activeAccount.auth_mode !== "crm" ||
            (moduleName !== "inbox" && moduleName !== "gmail")
          ) {
            return;
          }
          const latest = await crmSafeGet("/api/inbox/email-automation", { background: true });
          if (!latest || !latest.sync_live) return;
          const nextTs = String(latest.sync_live.last_synced_at || "");
          renderEmailSyncProgressCard(latest.sync_live);
          if (latest.sync_live.active) {
            observeBackgroundEmailSync();
          } else if (nextTs && nextTs !== lastObservedSyncAt) {
            lastObservedSyncAt = nextTs;
            if (Number(latest.sync_live.synced_count || 0) > 0) {
              await refresh();
            }
          }
        }, 20000);
      }
      if (!emailAutoPollTimer) {
        emailAutoPollTimer = setInterval(() => {
          if (
            emailAutoEnabled &&
            document.visibilityState === "visible" &&
            activeAccount &&
            activeAccount.auth_mode === "crm" &&
            (moduleName === "inbox" || moduleName === "gmail")
          ) {
            syncGmailInbox(false);
          }
        }, 60000);
      }
      return pref;
    }

    async function persistEmailAutomationPrefs(toastMsg) {
      paintEmailAutoToggle();
      try {
        await casesApiFetch("/api/inbox/email-automation", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            enabled: emailAutoEnabled,
            auto_create_leads: emailAutoCreateLeads,
            interval_seconds: 120,
          }),
        });
        showSaved(toastMsg);
      } catch (err) {
        showError((err && err.message) || "Could not save email automation settings.");
      }
    }

    function triggerAutoEmailSyncOnOpen() {
      loadEmailAutomationState().then((pref) => {
        if (emailAutoEnabled && !emailInitialSyncedSession) {
          emailInitialSyncedSession = true;
          if (!(pref && pref.sync_live && pref.sync_live.active)) {
            syncGmailInbox(false);
          }
        }
      });
    }

    if (document.getElementById("inbox-sync-gmail-btn")) {
      document.getElementById("inbox-sync-gmail-btn").addEventListener("click", () => syncGmailInbox(true));
    }
    if (document.getElementById("inbox-auto-email-toggle")) {
      document.getElementById("inbox-auto-email-toggle").addEventListener("click", async () => {
        emailAutoEnabled = !emailAutoEnabled;
        await persistEmailAutomationPrefs(
          emailAutoEnabled ? "24x7 Gmail Auto-Check enabled." : "24x7 Gmail Auto-Check paused."
        );
      });
    }
    if (document.getElementById("inbox-auto-lead-toggle")) {
      document.getElementById("inbox-auto-lead-toggle").addEventListener("click", async () => {
        emailAutoCreateLeads = !emailAutoCreateLeads;
        await persistEmailAutomationPrefs(
          emailAutoCreateLeads ? "AI Auto-Create CRM Leads enabled." : "AI Auto-Create CRM Leads paused (manual + Lead button kept active)."
        );
      });
    }

    /* =====================================================================
     * Partner & Networking Group Referral Settings Modal Controller
     * ===================================================================== */
    let refPresetsCache = {};
    let refModalDraft = null;

    function paintReferralSettingsBtn(cfg) {
      const btn = document.getElementById("inbox-referral-settings-btn");
      if (!btn || !cfg) return;
      const pCount = Array.isArray(cfg.partner_emails) ? cfg.partner_emails.length : 0;
      btn.textContent = cfg.enabled
        ? (pCount ? `Referral Settings (${pCount})` : "Referral Settings: ON")
        : "Referral Settings: OFF";
    }

    function renderReferralDealChips() {
      const wrap = document.getElementById("ref-deal-chips");
      if (!wrap || !refModalDraft) return;
      const key = refModalDraft.industry_key || "software_it";
      const preset = refPresetsCache[key] || { deal_types: [] };
      const selected = Array.isArray(refModalDraft.target_deal_types) ? refModalDraft.target_deal_types : [];
      const selectedLow = new Set(selected.map((s) => s.toLowerCase()));
      const allChoices = Array.from(new Set([...(preset.deal_types || []), ...selected]));
      wrap.innerHTML = allChoices.length
        ? allChoices
            .map((deal) => {
              const isOn = selectedLow.has(deal.toLowerCase());
              return `<button type="button" class="ref-deal-chip ${isOn ? "is-on" : ""}" data-ref-deal="${escapeHtml(deal)}">${isOn ? "&#10003; " : ""}${escapeHtml(deal)}</button>`;
            })
            .join("")
        : '<span class="hint">Add custom deal types using the box below.</span>';
    }

    function renderReferralPartnersList() {
      const box = document.getElementById("ref-partner-list");
      if (!box || !refModalDraft) return;
      const list = Array.isArray(refModalDraft.partner_emails) ? refModalDraft.partner_emails : [];
      box.innerHTML = list.length
        ? list
            .map(
              (p, idx) => `<div class="ref-partner-row">
                <div>
                  <strong>${escapeHtml(p.email || "")}</strong>
                  ${p.name ? ` · <span>${escapeHtml(p.name)}</span>` : ""}
                  <span class="crm-pill inbox-referral-pill" style="margin-left:6px;font-size:10.5px;">${escapeHtml(p.group_tag || "Partner Referral")}</span>
                  <div class="hint" style="margin:2px 0 0 0;font-size:11px;">Referrals received: ${Number(p.referrals_count || 0)} · CRM Leads created: ${Number(p.leads_created_count || 0)}</div>
                </div>
                <button type="button" class="secondary-btn js-ref-remove-partner" data-partner-idx="${idx}" style="padding:3px 9px;font-size:11.5px;">Remove</button>
              </div>`
            )
            .join("")
        : '<div class="hint" style="margin:0;">No saved partner emails yet. Add partner or networking group emails above — AI still scans unlisted senders automatically when "Scan ALL" is checked.</div>';
    }

    function renderReferralSettingsModal() {
      if (!refModalDraft) return;
      const bannerEl = document.getElementById("ref-auto-status-banner");
      if (bannerEl) {
        const isManual = Boolean(refModalDraft.manual_override);
        const isAuto = Boolean(refModalDraft.auto_configured);
        const src = escapeHtml(refModalDraft.inferred_source || (isAuto ? "crm_org_leads" : "auto"));
        const summary = escapeHtml(
          refModalDraft.inferred_summary ||
            (isAuto
              ? `Auto-configured for ${refModalDraft.industry_label || "your organization"} from CRM data.`
              : "AI analyzes your CRM organization name, live leads & quotations automatically.")
        );
        const pillText = isManual ? "Custom Saved" : isAuto ? "AI Auto-Configured" : "Zero-Config Active";
        const pillCls = isManual ? "is-info" : "is-success";
        bannerEl.innerHTML = `<span class="crm-pill ${pillCls}" style="font-size:11px;">${pillText}</span> <span>${summary}</span> <span class="hint" style="margin:0;font-size:11px;">(${src})</span>`;
      }
      const sel = document.getElementById("ref-industry-select");
      if (sel) {
        sel.innerHTML = Object.entries(refPresetsCache)
          .map(([k, v]) => `<option value="${escapeHtml(k)}">${escapeHtml(v.label || k)}</option>`)
          .join("");
        sel.value = refPresetsCache[refModalDraft.industry_key] ? refModalDraft.industry_key : "custom";
      }
      const customWrap = document.getElementById("ref-custom-industry-wrap");
      const customInput = document.getElementById("ref-industry-custom");
      if (customWrap) customWrap.hidden = refModalDraft.industry_key !== "custom";
      if (customInput) customInput.value = refModalDraft.industry_key === "custom" ? refModalDraft.industry_label || "" : "";

      const descEl = document.getElementById("ref-work-desc");
      if (descEl) descEl.value = refModalDraft.work_description || "";
      if (document.getElementById("ref-enabled")) document.getElementById("ref-enabled").checked = Boolean(refModalDraft.enabled);
      if (document.getElementById("ref-scan-all")) document.getElementById("ref-scan-all").checked = Boolean(refModalDraft.scan_all_emails);
      if (document.getElementById("ref-auto-leads")) document.getElementById("ref-auto-leads").checked = Boolean(refModalDraft.auto_create_referral_leads);
      if (document.getElementById("ref-auto-thank")) document.getElementById("ref-auto-thank").checked = Boolean(refModalDraft.auto_send_thank_you);
      if (document.getElementById("ref-auto-outreach")) document.getElementById("ref-auto-outreach").checked = Boolean(refModalDraft.auto_draft_client_outreach);

      renderReferralDealChips();
      renderReferralPartnersList();
    }

    async function openReferralSettingsModal() {
      const modal = document.getElementById("referral-settings-modal");
      if (!modal) return;
      try {
        const res = await casesApiFetch("/api/inbox/referral-settings");
        refPresetsCache = (res && res.presets) || {};
        refModalDraft = JSON.parse(JSON.stringify((res && res.settings) || {}));
        paintReferralSettingsBtn(refModalDraft);
        renderReferralSettingsModal();
        modal.hidden = false;
      } catch (err) {
        showError((err && err.message) || "Could not load Referral Settings.");
      }
    }

    function closeReferralSettingsModal() {
      const modal = document.getElementById("referral-settings-modal");
      if (modal) modal.hidden = true;
    }

    if (document.getElementById("inbox-referral-settings-btn")) {
      document.getElementById("inbox-referral-settings-btn").addEventListener("click", openReferralSettingsModal);
    }
    if (document.getElementById("ref-modal-close")) {
      document.getElementById("ref-modal-close").addEventListener("click", closeReferralSettingsModal);
    }
    if (document.getElementById("ref-autodetect-btn")) {
      document.getElementById("ref-autodetect-btn").addEventListener("click", async () => {
        const btn = document.getElementById("ref-autodetect-btn");
        await withBusyBtn(btn, "Detecting...", async () => {
          try {
            const res = await casesApiFetch("/api/inbox/referral-settings/auto-detect", {
              method: "POST",
            });
            if (res && res.presets) refPresetsCache = res.presets;
            refModalDraft = JSON.parse(JSON.stringify((res && res.settings) || {}));
            paintReferralSettingsBtn(refModalDraft);
            renderReferralSettingsModal();
            showSaved(`AI detected industry: ${refModalDraft.industry_label || "Updated"}.`);
          } catch (err) {
            showError((err && err.message) || "Could not auto-detect industry from CRM.");
          }
        });
      });
    }
    if (document.getElementById("ref-cancel-btn")) {
      document.getElementById("ref-cancel-btn").addEventListener("click", closeReferralSettingsModal);
    }
    if (document.getElementById("ref-industry-select")) {
      document.getElementById("ref-industry-select").addEventListener("change", (ev) => {
        if (!refModalDraft) return;
        const prevKey = refModalDraft.industry_key;
        const nextKey = ev.target.value || "custom";
        refModalDraft.industry_key = nextKey;
        const nextPreset = refPresetsCache[nextKey] || { label: "Custom Industry", deal_types: [], default_description: "" };
        if (nextKey !== "custom") {
          refModalDraft.industry_label = nextPreset.label || nextKey;
          refModalDraft.target_deal_types = Array.from(new Set(nextPreset.deal_types || [])).slice(0, 5);
          const curDesc = (document.getElementById("ref-work-desc")?.value || "").trim();
          const prevDefault = (refPresetsCache[prevKey] && refPresetsCache[prevKey].default_description) || "";
          if (!curDesc || curDesc === prevDefault.trim()) {
            refModalDraft.work_description = nextPreset.default_description || "";
          } else {
            refModalDraft.work_description = curDesc;
          }
        }
        renderReferralSettingsModal();
      });
    }
    if (document.getElementById("ref-deal-chips")) {
      document.getElementById("ref-deal-chips").addEventListener("click", (ev) => {
        const chip = ev.target.closest("[data-ref-deal]");
        if (!chip || !refModalDraft) return;
        const val = chip.getAttribute("data-ref-deal") || "";
        const list = Array.isArray(refModalDraft.target_deal_types) ? refModalDraft.target_deal_types : [];
        const idx = list.findIndex((x) => x.toLowerCase() === val.toLowerCase());
        if (idx >= 0) list.splice(idx, 1);
        else list.push(val);
        refModalDraft.target_deal_types = list;
        renderReferralDealChips();
      });
    }
    if (document.getElementById("ref-add-deal-btn")) {
      document.getElementById("ref-add-deal-btn").addEventListener("click", () => {
        if (!refModalDraft) return;
        const inp = document.getElementById("ref-custom-deal-input");
        const val = (inp && inp.value || "").trim();
        if (!val) return;
        const list = Array.isArray(refModalDraft.target_deal_types) ? refModalDraft.target_deal_types : [];
        if (!list.some((x) => x.toLowerCase() === val.toLowerCase())) list.push(val);
        refModalDraft.target_deal_types = list;
        if (inp) inp.value = "";
        renderReferralDealChips();
      });
    }
    if (document.getElementById("ref-add-partner-btn")) {
      document.getElementById("ref-add-partner-btn").addEventListener("click", () => {
        if (!refModalDraft) return;
        const rawEmails = (document.getElementById("ref-partner-emails-input")?.value || "").trim();
        const pName = (document.getElementById("ref-partner-name-input")?.value || "").trim();
        const pGroup = (document.getElementById("ref-partner-group-input")?.value || "").trim() || "Partner Referral";
        const tokens = rawEmails.split(/[,;\n]+/).map((s) => s.trim().toLowerCase()).filter(Boolean);
        if (!tokens.length) {
          showError("Enter at least one partner email or mobile number first.");
          return;
        }
        const list = Array.isArray(refModalDraft.partner_emails) ? refModalDraft.partner_emails : [];
        let addedCount = 0;
        tokens.forEach((em) => {
          if (!em.includes("@") && em.replace(/\D+/g, "").length < 8) return;
          if (!list.some((p) => (p.email || "").toLowerCase() === em)) {
            list.push({ email: em, name: tokens.length === 1 ? pName : "", group_tag: pGroup, referrals_count: 0, leads_created_count: 0 });
            addedCount += 1;
          }
        });
        refModalDraft.partner_emails = list;
        if (document.getElementById("ref-partner-emails-input")) document.getElementById("ref-partner-emails-input").value = "";
        if (document.getElementById("ref-partner-name-input")) document.getElementById("ref-partner-name-input").value = "";
        renderReferralPartnersList();
        if (addedCount > 0) showSaved(`Added ${addedCount} partner contact(s). Click Save Referral Settings to apply.`);
      });
    }
    if (document.getElementById("ref-partner-list")) {
      document.getElementById("ref-partner-list").addEventListener("click", (ev) => {
        const rm = ev.target.closest(".js-ref-remove-partner");
        if (!rm || !refModalDraft) return;
        const idx = Number(rm.getAttribute("data-partner-idx"));
        if (!Number.isNaN(idx) && Array.isArray(refModalDraft.partner_emails)) {
          refModalDraft.partner_emails.splice(idx, 1);
          renderReferralPartnersList();
        }
      });
    }
    if (document.getElementById("ref-save-btn")) {
      document.getElementById("ref-save-btn").addEventListener("click", async () => {
        if (!refModalDraft) return;
        const btn = document.getElementById("ref-save-btn");
        const indKey = document.getElementById("ref-industry-select")?.value || refModalDraft.industry_key || "software_it";
        const indLabel = indKey === "custom"
          ? ((document.getElementById("ref-industry-custom")?.value || "").trim() || "Custom Industry")
          : ((refPresetsCache[indKey] && refPresetsCache[indKey].label) || refModalDraft.industry_label || "");
        const payload = {
          enabled: Boolean(document.getElementById("ref-enabled")?.checked),
          scan_all_emails: Boolean(document.getElementById("ref-scan-all")?.checked),
          auto_create_referral_leads: Boolean(document.getElementById("ref-auto-leads")?.checked),
          auto_send_thank_you: Boolean(document.getElementById("ref-auto-thank")?.checked),
          auto_draft_client_outreach: Boolean(document.getElementById("ref-auto-outreach")?.checked),
          industry_key: indKey,
          industry_label: indLabel,
          target_deal_types: refModalDraft.target_deal_types || [],
          work_description: (document.getElementById("ref-work-desc")?.value || "").trim(),
          partner_emails: refModalDraft.partner_emails || [],
        };
        await withBusyBtn(btn, "Saving...", async () => {
          try {
            const res = await casesApiFetch("/api/inbox/referral-settings", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            });
            paintReferralSettingsBtn(res && res.settings ? res.settings : payload);
            closeReferralSettingsModal();
            showSaved("Referral Partner & Industry settings saved.");
          } catch (err) {
            showError((err && err.message) || "Could not save Referral Settings.");
          }
        });
      });
    }

    /* =====================================================================
     * Feature #2: WhatsApp Business Follow-Ups — 3-View Controller
     *   1. Sheet View (Default True Spreadsheet Grid)
     *   2. Focus Reader (Split Queue + Full WhatsApp Preview Studio)
     *   3. Status Board (4-Column Visual Pipeline)
     * ===================================================================== */
    let fuSheetState = {
      rows: [],
      counts: {},
      templates: [],
      whatsapp_status: {},
      settings: {},
      today_iso: "",
    };
    let fuViewMode = "sheet";
    try {
      const savedView = localStorage.getItem("wesal_fu_view_mode");
      if (savedView === "sheet" || savedView === "focus" || savedView === "board") {
        fuViewMode = savedView;
      }
    } catch (_e) {}
    let fuFilter = "due";
    let fuUrgency = "all";
    let fuSearch = "";
    let fuPage = 1;
    let fuPageSize = 15;
    let fuActiveFocusKey = "";
    let fuPreviewState = { rows: [] };
    const fuSelectedKeys = new Set();

    function fuSetSaveIndicator(text) {
      const chip = document.getElementById("fu-save-indicator");
      if (chip) chip.textContent = text;
    }

    function fuRenderTemplatePreview(tplBody, params) {
      let txt = String(tplBody || "").trim();
      (params || []).forEach((v, i) => {
        txt = txt.split(`{{${i + 1}}}`).join(String(v || "").trim() || "-");
      });
      return txt.replace(/\{\{\d+\}\}/g, "-");
    }

    function fuFriendlyTemplateName(tpl) {
      if (!tpl) return "Ready Draft";
      const raw = String(tpl.label || tpl.name || "Template")
        .replace(/\(Meta Approved[^)]*\)/gi, "")
        .trim();
      return tpl.meta_approved ? `${raw} (Verified)` : raw;
    }

    function fuStatusPillHtml(row) {
      const st = String(row.status || "due").toLowerCase();
      if (st === "replied") return '<span class="crm-pill is-success">Replied</span>';
      if (st === "sent") return '<span class="crm-pill is-info">Sent &#10003;</span>';
      if (st === "snoozed") return '<span class="crm-pill is-slate">Later</span>';
      if (st === "done") return '<span class="crm-pill is-slate">Done</span>';
      if (row.urgency === "urgent") return '<span class="crm-pill is-danger">Urgent</span>';
      if (row.urgency === "high") return '<span class="crm-pill is-warning">Due Today</span>';
      return '<span class="crm-pill is-info">Due Today</span>';
    }

    function fuDeliveryModeDotHtml(row) {
      if (!row.phone_valid) {
        return '<div class="fu-mode-dot is-missing" title="Add mobile number in CRM Lead first">Add Phone</div>';
      }
      if (row.window_status === "open_24h") {
        return '<div class="fu-mode-dot is-open" title="Customer messaged recently — any message can be sent">Chat Active</div>';
      }
      return '<div class="fu-mode-dot" title="Sends approved WhatsApp template">Template Ready</div>';
    }

    function fuSyncBatchBar() {
      const bar = document.getElementById("fu-batch-bar");
      const cnt = document.getElementById("fu-selected-count");
      if (cnt) cnt.textContent = String(fuSelectedKeys.size);
      if (bar) bar.hidden = fuSelectedKeys.size === 0;
    }

    function fuFilteredRows(opts = {}) {
      const q = fuSearch.trim().toLowerCase();
      const ignoreTab = Boolean(opts.ignoreStatusTab);
      return (fuSheetState.rows || []).filter((r) => {
        const st = String(r.status || "due").toLowerCase();
        if (!ignoreTab) {
          if (fuFilter === "due" && st !== "due") return false;
          if (fuFilter === "sent" && st !== "sent") return false;
          if (fuFilter === "replied" && st !== "replied") return false;
          if (fuFilter === "snoozed" && st !== "snoozed" && st !== "done") return false;
        }
        if (fuUrgency === "urgent" && r.urgency !== "urgent") return false;
        if (fuUrgency === "high" && r.urgency === "normal") return false;
        if (q) {
          const hay = `${r.lead_code || ""} ${r.name || ""} ${r.company || ""} ${r.mobile || ""} ${r.quote_number || ""} ${r.reason_today || ""} ${r.draft_body || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
    }

    function fuApplyViewVisibility() {
      const vSheet = document.getElementById("fu-view-sheet");
      const vFocus = document.getElementById("fu-view-focus");
      const vBoard = document.getElementById("fu-view-board");
      if (vSheet) vSheet.hidden = fuViewMode !== "sheet";
      if (vFocus) vFocus.hidden = fuViewMode !== "focus";
      if (vBoard) vBoard.hidden = fuViewMode !== "board";
      document.querySelectorAll("#fu-view-switcher [data-fu-view]").forEach((btn) => {
        const on = btn.getAttribute("data-fu-view") === fuViewMode;
        btn.classList.toggle("is-active", on);
        btn.setAttribute("aria-selected", on ? "true" : "false");
      });
    }

    function renderFollowupFocusView(filtered) {
      const listEl = document.getElementById("fu-focus-list");
      const detailEl = document.getElementById("fu-focus-detail");
      const qCntEl = document.getElementById("fu-focus-queue-count");
      if (!listEl || !detailEl) return;
      if (qCntEl) qCntEl.textContent = `${filtered.length} customer${filtered.length === 1 ? "" : "s"}`;

      if (!filtered.length) {
        listEl.innerHTML = `<div class="hint" style="padding:18px;text-align:center;">No customers in this filter. Switch to <strong>All Leads</strong> above.</div>`;
        detailEl.innerHTML = `<div class="hint" style="padding:32px;text-align:center;">No follow-up selected right now.</div>`;
        return;
      }

      if (!fuActiveFocusKey || !filtered.some((r) => r.followup_key === fuActiveFocusKey)) {
        fuActiveFocusKey = filtered[0].followup_key;
      }
      const activeRow = filtered.find((r) => r.followup_key === fuActiveFocusKey) || filtered[0];

      listEl.innerHTML = filtered
        .map((r) => {
          const isCur = r.followup_key === activeRow.followup_key;
          return `<button type="button" class="fu-focus-item js-fu-focus-pick${isCur ? " is-active" : ""}" data-fu-key="${escapeHtml(r.followup_key)}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
              <strong style="font-size:13px;color:#0F172A;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(r.name)}</strong>
              ${fuStatusPillHtml(r)}
            </div>
            <div class="fu-cell-sub" style="margin-top:3px;">${escapeHtml(r.company || r.lead_code)} &middot; ${escapeHtml(r.mobile || "No Phone")}</div>
            <div style="font-size:11.5px;color:#334155;margin-top:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(r.reason_today)}</div>
          </button>`;
        })
        .join("");

      const tplOptions = (fuSheetState.templates || [])
        .map(
          (t) =>
            `<option value="${escapeHtml(t.name)}"${t.name === activeRow.selected_template ? " selected" : ""}>${escapeHtml(fuFriendlyTemplateName(t))}</option>`
        )
        .join("");
      const sendDisabled = !activeRow.phone_valid ? "disabled title='Add mobile number in CRM Lead first'" : "";
      const replyBanner = activeRow.last_reply_preview
        ? `<div style="padding:9px 12px;border-radius:8px;background:#ECFDF5;border:1px solid #A7F3D0;font-size:12.5px;color:#065F46;">
             <strong>Customer Replied on WhatsApp:</strong> "${escapeHtml(activeRow.last_reply_preview)}"
           </div>`
        : "";

      detailEl.innerHTML = `
        <div class="fu-focus-pane-head">
          <div>
            <strong style="font-size:14px;color:#0F172A;">${escapeHtml(activeRow.name)}</strong>
            <span class="hint" style="margin-left:6px;">${escapeHtml(activeRow.lead_code)}${activeRow.company ? ` &middot; ${escapeHtml(activeRow.company)}` : ""}</span>
          </div>
          <div style="display:flex;align-items:center;gap:8px;">
            ${fuDeliveryModeDotHtml(activeRow)}
            ${fuStatusPillHtml(activeRow)}
          </div>
        </div>
        <div class="fu-focus-studio-body">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:9px 12px;border-radius:8px;background:#F8FAFC;border:1px solid #E2E8F0;">
            <div>
              <div style="font-size:11px;font-weight:700;color:#64748B;text-transform:uppercase;">Why Follow-Up Today</div>
              <div style="font-size:13px;font-weight:600;color:#0F172A;margin-top:2px;">${escapeHtml(activeRow.reason_today)}</div>
            </div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-size:12px;font-weight:600;color:#334155;"><i class="fab fa-whatsapp" style="color:#16A34A;"></i> ${escapeHtml(activeRow.mobile || "Missing Phone")}</span>
              <input type="date" class="fu-rows-select js-fu-date" data-fu-key="${escapeHtml(activeRow.followup_key)}" value="${escapeHtml(activeRow.next_followup_date || "")}" style="height:30px;padding:3px 8px;" title="Next follow-up date" />
            </div>
          </div>

          ${replyBanner}

          <div class="fu-wa-studio-card">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
              <span class="fu-ai-head-pill" style="font-size:11.5px;padding:3px 10px;">&#10024; AI Ready WhatsApp Message</span>
              <select class="ws-select-sm js-fu-tpl" data-fu-key="${escapeHtml(activeRow.followup_key)}" style="max-width:250px;height:32px;font-size:12px;">
                ${tplOptions}
              </select>
            </div>

            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
              <span class="hint" style="margin:0;font-size:11.5px;">Rewrite Style:</span>
              <button type="button" class="crm-tone-btn js-fu-tone-rewrite" data-fu-key="${escapeHtml(activeRow.followup_key)}" data-tone="polite_english">Simple English</button>
              <button type="button" class="crm-tone-btn js-fu-tone-rewrite" data-fu-key="${escapeHtml(activeRow.followup_key)}" data-tone="friendly_hinglish">Friendly Hinglish</button>
              <button type="button" class="crm-tone-btn js-fu-tone-rewrite" data-fu-key="${escapeHtml(activeRow.followup_key)}" data-tone="short_nudge">Short Reminder</button>
              <button type="button" class="crm-tone-btn js-fu-tone-rewrite" data-fu-key="${escapeHtml(activeRow.followup_key)}" data-tone="quote_closing">Quote Follow-Up</button>
            </div>

            <textarea id="fu-focus-textarea" class="fu-wa-studio-textarea" data-fu-key="${escapeHtml(activeRow.followup_key)}" rows="7" maxlength="2000" placeholder="Write or edit your WhatsApp message...">${escapeHtml(activeRow.draft_body || "")}</textarea>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:6px;">
              <span id="fu-focus-char-count" class="hint" style="margin:0;">${escapeHtml(draftStatsText(activeRow.draft_body || ""))}</span>
              <button type="button" class="crm-draft-tool-btn js-fu-focus-save-draft" data-fu-key="${escapeHtml(activeRow.followup_key)}">Save Text Edit</button>
            </div>
          </div>

          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" class="secondary-btn js-fu-snooze" data-fu-key="${escapeHtml(activeRow.followup_key)}"><i class="far fa-clock"></i> Remind Tomorrow</button>
              <button type="button" class="secondary-btn js-fu-done" data-fu-key="${escapeHtml(activeRow.followup_key)}"><i class="fas fa-check"></i> Mark Done</button>
            </div>
            <button type="button" class="fu-wa-send-btn is-lg js-fu-focus-send" data-fu-key="${escapeHtml(activeRow.followup_key)}" ${sendDisabled}>
              <i class="fab fa-whatsapp"></i> Send WhatsApp via CRM
            </button>
          </div>
        </div>`;
    }

    function renderFollowupBoardView() {
      const wrap = document.getElementById("fu-board-columns");
      if (!wrap) return;
      const baseRows = fuFilteredRows({ ignoreStatusTab: true });
      const cols = [
        {
          cls: "is-urgent",
          title: "Urgent Today",
          pillCls: "is-danger",
          items: baseRows.filter((r) => r.status === "due" && r.urgency === "urgent"),
        },
        {
          cls: "is-due",
          title: "Due Today",
          pillCls: "is-warning",
          items: baseRows.filter((r) => r.status === "due" && r.urgency !== "urgent"),
        },
        {
          cls: "is-sent",
          title: "Sent Today",
          pillCls: "is-info",
          items: baseRows.filter((r) => r.status === "sent"),
        },
        {
          cls: "is-replied",
          title: "Customer Replied",
          pillCls: "is-success",
          items: baseRows.filter((r) => r.status === "replied"),
        },
      ];

      wrap.innerHTML = cols
        .map((c) => {
          const cardsHtml = c.items.length
            ? c.items
                .map((r) => {
                  const sendDisabled = !r.phone_valid ? "disabled title='Add mobile number in CRM Lead'" : "";
                  return `<article class="fu-board-card" data-fu-key="${escapeHtml(r.followup_key)}">
                    <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:6px;">
                      <div style="min-width:0;">
                        <div class="fu-cell-main">${escapeHtml(r.name)}</div>
                        <div class="fu-cell-sub">${escapeHtml(r.company || r.lead_code)} &middot; ${escapeHtml(r.mobile || "No Phone")}</div>
                      </div>
                      ${fuDeliveryModeDotHtml(r)}
                    </div>
                    <div style="font-size:11.5px;font-weight:600;color:#334155;">${escapeHtml(r.reason_today)}</div>
                    ${r.last_reply_preview ? `<div style="font-size:11px;color:#047857;font-weight:600;background:#ECFDF5;padding:4px 7px;border-radius:5px;">Reply: "${escapeHtml(r.last_reply_preview.slice(0, 80))}"</div>` : ""}
                    <div class="fu-board-ai-box js-fu-expand" data-fu-key="${escapeHtml(r.followup_key)}" title="Click to read or edit full AI WhatsApp message">
                      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:3px;">
                        <span style="font-size:10px;font-weight:800;color:#15803D;">&#10024; AI MESSAGE</span>
                        <span style="font-size:10.5px;font-weight:700;color:#166534;">Read / Edit &#x2922;</span>
                      </div>
                      <div class="fu-board-ai-preview">${escapeHtml(r.draft_body || "")}</div>
                    </div>
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:2px;">
                      <button type="button" class="secondary-btn js-fu-snooze" data-fu-key="${escapeHtml(r.followup_key)}" style="padding:4px 8px;font-size:11px;">Tomorrow</button>
                      <button type="button" class="fu-wa-send-btn js-fu-send" data-fu-key="${escapeHtml(r.followup_key)}" ${sendDisabled}><i class="fab fa-whatsapp"></i> Send</button>
                    </div>
                  </article>`;
                })
                .join("")
            : `<div class="hint" style="padding:16px 8px;text-align:center;font-size:12px;">No customers in ${escapeHtml(c.title)}</div>`;
          return `<div class="fu-board-col ${c.cls}">
            <div class="fu-board-col-head">
              <span>${escapeHtml(c.title)}</span>
              <span class="crm-pill ${c.pillCls}" style="font-size:11px;">${c.items.length}</span>
            </div>
            <div class="fu-board-cards">${cardsHtml}</div>
          </div>`;
        })
        .join("");
    }

    function renderFollowupSheet() {
      fuApplyViewVisibility();
      const counts = fuSheetState.counts || {};
      const dueN = Number(counts.due_today || 0);
      const sentN = Number(counts.sent_today || 0);
      const repN = Number(counts.replied || 0);
      const urgN = Number(counts.urgent || 0);
      const totalN = Number(counts.total || 0);

      if (document.getElementById("fu-due-badge")) document.getElementById("fu-due-badge").textContent = `${dueN} Due Today`;
      if (document.getElementById("fu-today-date")) document.getElementById("fu-today-date").textContent = fuSheetState.today_iso || "Today";
      if (document.getElementById("fu-kpi-due")) document.getElementById("fu-kpi-due").textContent = String(dueN);
      if (document.getElementById("fu-kpi-urgent-sub")) {
        document.getElementById("fu-kpi-urgent-sub").textContent = `${urgN} urgent task or quote due`;
      }
      if (document.getElementById("fu-kpi-templates")) {
        const tplCount = Number((fuSheetState.templates || []).length || counts.meta_templates || 0);
        document.getElementById("fu-kpi-templates").textContent = String(tplCount);
      }
      if (document.getElementById("fu-kpi-sent")) document.getElementById("fu-kpi-sent").textContent = String(sentN);
      if (document.getElementById("fu-kpi-replied")) document.getElementById("fu-kpi-replied").textContent = String(repN);

      const navBadge = document.getElementById("nav-followups");
      if (navBadge) {
        navBadge.textContent = String(dueN);
        navBadge.hidden = dueN <= 0;
      }

      document.querySelectorAll("[data-fu-count]").forEach((elCnt) => {
        const k = elCnt.getAttribute("data-fu-count");
        if (k === "due") elCnt.textContent = String(dueN);
        else if (k === "all") elCnt.textContent = String(totalN);
        else if (k === "sent") elCnt.textContent = String(sentN);
        else if (k === "replied") elCnt.textContent = String(repN);
        else if (k === "snoozed") elCnt.textContent = String(Number(counts.snoozed || 0));
      });

      document.querySelectorAll("#fu-status-filters [data-fu-filter]").forEach((tabBtn) => {
        const isMatch = (tabBtn.getAttribute("data-fu-filter") || "due") === fuFilter;
        tabBtn.classList.toggle("on", isMatch);
      });

      const wa = fuSheetState.whatsapp_status || {};
      const chAlert = document.getElementById("fu-channel-alert");
      const chLink = document.getElementById("fu-connect-crm-link");
      if (chAlert) {
        const hasCrm = Boolean(activeAccount && activeAccount.auth_mode === "crm");
        chAlert.hidden = !hasCrm || Boolean(wa.connected);
        if (chLink && wa.connect_url) {
          const safeHref = safeUrl(wa.connect_url);
          if (safeHref) chLink.href = safeHref;
        }
      }

      const filtered = fuFilteredRows();
      if (fuViewMode === "focus") {
        renderFollowupFocusView(filtered);
        fuSyncBatchBar();
        return;
      }
      if (fuViewMode === "board") {
        renderFollowupBoardView();
        fuSyncBatchBar();
        return;
      }

      const bodyEl = document.getElementById("fu-sheet-body");
      const pagEl = document.getElementById("fu-pagination");
      const sumEl = document.getElementById("fu-sheet-summary");
      if (!bodyEl) return;

      const totalPages = Math.max(1, Math.ceil(filtered.length / fuPageSize));
      if (fuPage > totalPages) fuPage = totalPages;
      const startIdx = (fuPage - 1) * fuPageSize;
      const slice = filtered.slice(startIdx, startIdx + fuPageSize);

      if (sumEl) {
        sumEl.textContent = filtered.length
          ? `Rows ${startIdx + 1}\u2013${Math.min(filtered.length, startIdx + fuPageSize)} of ${filtered.length} \u00B7 Due Today: ${dueN} \u00B7 Sent: ${sentN} \u00B7 Replied: ${repN}`
          : `0 rows in current filter \u00B7 Total Active: ${totalN}`;
      }

      if (!slice.length) {
        const notCrm = !activeAccount || activeAccount.auth_mode !== "crm";
        bodyEl.innerHTML = notCrm
          ? `<tr><td colspan="9" class="hint" style="padding:28px;text-align:center;">Open Wesal.ai from your <strong>CRM Workspace</strong> to load live CRM leads, quotations, and 1-click WhatsApp follow-ups.</td></tr>`
          : `<tr><td colspan="9" class="hint" style="padding:26px;text-align:center;">No follow-ups in this filter right now. Click <strong>All Leads</strong> or <strong>Refresh Sheet</strong> above.</td></tr>`;
        if (pagEl) pagEl.hidden = true;
        fuSyncBatchBar();
        return;
      }

      const tplOptions = (fuSheetState.templates || [])
        .map((t) => `<option value="${escapeHtml(t.name)}">${escapeHtml(fuFriendlyTemplateName(t))}</option>`)
        .join("");

      bodyEl.innerHTML = slice
        .map((r, i) => {
          const rowNum = startIdx + i + 1;
          const isChecked = fuSelectedKeys.has(r.followup_key);
          const sendDisabled = !r.phone_valid ? "disabled title='Add mobile number in CRM Lead first'" : "";
          const subReason = r.last_reply_preview
            ? `<div class="fu-cell-sub" style="color:#047857;font-weight:600;" title="${escapeHtml(r.last_reply_preview)}">Reply: "${escapeHtml(r.last_reply_preview)}"</div>`
            : `<div class="fu-cell-sub" title="${escapeHtml(r.stage || "")}">${escapeHtml(r.stage || "Active Lead")}${r.quote_number ? ` \u00B7 ${escapeHtml(r.quote_number)}` : ""}</div>`;
          return `<tr data-fu-key="${escapeHtml(r.followup_key)}" class="${isChecked ? "is-selected" : ""}">
            <td class="fu-idx-cell">
              <div class="fu-idx-wrap">
                <input type="checkbox" class="js-fu-check" value="${escapeHtml(r.followup_key)}" ${isChecked ? "checked" : ""} ${r.phone_valid ? "" : "disabled"} aria-label="Select row ${rowNum}" />
                <span>${rowNum}</span>
              </div>
            </td>
            <td title="${escapeHtml(r.name)} (${escapeHtml(r.company || r.lead_code)})">
              <div class="fu-cell-main">${escapeHtml(r.name)}</div>
              <div class="fu-cell-sub">${escapeHtml(r.company ? `${r.company} \u00B7 ${r.lead_code}` : r.lead_code)}</div>
            </td>
            <td title="${escapeHtml(r.mobile || "Missing phone")}">
              <div class="fu-phone-line">${escapeHtml(r.mobile || "Missing")}</div>
              ${fuDeliveryModeDotHtml(r)}
            </td>
            <td title="${escapeHtml(r.reason_today)}">
              <div class="fu-cell-main" style="font-weight:500;">${escapeHtml(r.reason_today)}</div>
              ${subReason}
            </td>
            <td>
              <input type="date" class="fu-cell-input fu-date-input js-fu-date" data-fu-key="${escapeHtml(r.followup_key)}" value="${escapeHtml(r.next_followup_date || "")}" title="Click to change follow-up date" />
            </td>
            <td>
              <select class="fu-cell-select js-fu-tpl" data-fu-key="${escapeHtml(r.followup_key)}" title="Click to switch WhatsApp format">
                ${tplOptions}
              </select>
            </td>
            <td class="fu-ai-cell js-fu-expand" data-fu-key="${escapeHtml(r.followup_key)}" title="Click to read or edit full AI WhatsApp message">
              <div class="fu-ai-cell-inner">
                <div class="fu-ai-text-wrap">
                  <span class="fu-ai-badge">&#10024; AI</span>
                  <span class="fu-ai-1line js-fu-preview" data-fu-key="${escapeHtml(r.followup_key)}">${escapeHtml(r.draft_body || "")}</span>
                </div>
                <div class="fu-ai-cell-tools">
                  <button type="button" class="fu-ai-mini-btn js-fu-ai-rewrite" data-fu-key="${escapeHtml(r.followup_key)}" title="Rewrite message with AI">&#10024;</button>
                  <button type="button" class="fu-ai-mini-btn js-fu-expand" data-fu-key="${escapeHtml(r.followup_key)}" title="Open full readable message">Edit &#x2922;</button>
                </div>
              </div>
            </td>
            <td>
              ${fuStatusPillHtml(r)}
            </td>
            <td class="fu-action-cell">
              <div class="fu-action-row">
                <button type="button" class="fu-wa-send-btn js-fu-send" data-fu-key="${escapeHtml(r.followup_key)}" ${sendDisabled} title="Preview & Send WhatsApp"><i class="fab fa-whatsapp"></i> Send</button>
                <button type="button" class="fu-icon-btn js-fu-snooze" data-fu-key="${escapeHtml(r.followup_key)}" title="Remind Tomorrow (+1 day)"><i class="far fa-clock"></i></button>
                <button type="button" class="fu-icon-btn js-fu-done" data-fu-key="${escapeHtml(r.followup_key)}" title="Mark Done for Today"><i class="fas fa-check"></i></button>
              </div>
            </td>
          </tr>`;
        })
        .join("");

      slice.forEach((r) => {
        const sel = bodyEl.querySelector(`.js-fu-tpl[data-fu-key="${CSS.escape(r.followup_key)}"]`);
        if (sel && r.selected_template) sel.value = r.selected_template;
      });

      if (pagEl) {
        if (totalPages > 1) {
          pagEl.hidden = false;
          pagEl.innerHTML = `
            <span>Page ${fuPage} of ${totalPages}</span>
            <button type="button" class="secondary-btn js-fu-page" data-page="${fuPage - 1}" ${fuPage <= 1 ? "disabled" : ""} style="padding:3px 9px;font-size:11.5px;">Prev</button>
            <button type="button" class="secondary-btn js-fu-page" data-page="${fuPage + 1}" ${fuPage >= totalPages ? "disabled" : ""} style="padding:3px 9px;font-size:11.5px;">Next</button>`;
        } else {
          pagEl.hidden = true;
        }
      }
      fuSyncBatchBar();
    }

    async function loadFollowupSheet() {
      if (!readSavedToken()) return;
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        renderFollowupSheet();
        return;
      }
      try {
        fuSetSaveIndicator("Syncing CRM...");
        const res = await casesApiFetch("/api/v1/crm/followups/sheet");
        if (res && typeof res === "object") {
          fuSheetState = res;
          fuSetSaveIndicator("\u2713 Synced with CRM");
          renderFollowupSheet();
        }
      } catch (err) {
        fuSetSaveIndicator("Sync paused");
        showError((err && err.message) || "Could not load today's WhatsApp follow-up sheet.");
      }
    }

    async function sendFollowupWithProgress(row, overrideBody = null) {
      const msgText = (overrideBody != null ? overrideBody : row.draft_body || "").trim();
      const tplObj = (fuSheetState.templates || []).find((t) => t.name === row.selected_template) || {};
      const useMetaTemplate = Boolean(row.template_meta_approved || tplObj.meta_approved);
      return runCrmDeliveryStream({
        mode: "followup",
        itemId: row.lead_id || 0,
        url: `/api/v1/crm/followups/${encodeURIComponent(row.followup_key)}/send-stream`,
        payload: {
          recipient: row.mobile || "",
          recipient_name: row.name || "Customer",
          lead_id: row.lead_id || null,
          quote_id: row.quote_id || null,
          body: msgText,
          template_name: useMetaTemplate ? (row.selected_template || "") : "",
          template_language: row.template_language || tplObj.language || "en_US",
          template_params: useMetaTemplate ? (row.template_params || []) : [],
        },
        modalTitle: useMetaTemplate ? `Sending Verified WhatsApp (${row.selected_template})` : "Sending WhatsApp Follow-Up",
        modalSub: `To ${row.name || "Customer"}${row.mobile ? ` (${row.mobile})` : ""}`,
        initialStepLabel: "Checking safety rules, WhatsApp number & message...",
        recipientFallback: row.mobile || "",
        onDelivered: async () => {
          fuSelectedKeys.delete(row.followup_key);
          await loadFollowupSheet();
        },
      });
    }

    function fuOpenSendPreview(rows) {
      const modal = document.getElementById("fu-send-preview-modal");
      const validRows = (rows || []).filter((r) => r && r.phone_valid);
      if (!validRows.length) {
        showError("Please add a valid WhatsApp phone number in the CRM Lead first.");
        return;
      }
      if (!modal) {
        sendFollowupWithProgress(validRows[0]);
        return;
      }
      fuPreviewState = { rows: validRows };

      const titleEl = document.getElementById("fu-prev-title");
      const subEl = document.getElementById("fu-prev-sub");
      const barEl = document.getElementById("fu-prev-recipient-bar");
      const singleWrap = document.getElementById("fu-prev-single-wrap");
      const batchWrap = document.getElementById("fu-prev-batch-wrap");
      const bubbleEl = document.getElementById("fu-prev-bubble-text");
      const editBox = document.getElementById("fu-prev-edit-textarea");
      const charMetaEl = document.getElementById("fu-prev-char-meta");
      const saveOnlyBtn = document.getElementById("fu-prev-save-only");
      const confirmBtn = document.getElementById("fu-prev-confirm-send");

      if (validRows.length === 1) {
        const row = validRows[0];
        const tplObj = (fuSheetState.templates || []).find((t) => t.name === row.selected_template) || {};
        const useMetaTemplate = Boolean(row.template_meta_approved || tplObj.meta_approved);
        const modeLabel = row.window_status === "open_24h"
          ? "Chat Active (24h Window)"
          : useMetaTemplate
          ? `Verified Template: ${fuFriendlyTemplateName(tplObj)}`
          : "Template Ready";

        if (titleEl) titleEl.textContent = "Preview & Confirm WhatsApp Message";
        if (subEl) {
          subEl.textContent = `${row.name || "Customer"}${row.company ? ` \u00B7 ${row.company}` : ""} \u00B7 ${row.lead_code || ""}`;
        }
        if (barEl) {
          barEl.innerHTML = `
            <div class="fu-prev-meta-card">
              <span class="fu-prev-meta-label">Recipient</span>
              <strong>${escapeHtml(row.name || "Customer")}</strong>
              <span>${escapeHtml(row.company || "Direct Lead")}</span>
            </div>
            <div class="fu-prev-meta-card">
              <span class="fu-prev-meta-label">WhatsApp Number</span>
              <strong style="color:#15803D;"><i class="fab fa-whatsapp"></i> ${escapeHtml(row.mobile || "")}</strong>
              <span>${escapeHtml(row.lead_code || "")}</span>
            </div>
            <div class="fu-prev-meta-card">
              <span class="fu-prev-meta-label">Delivery Mode</span>
              <strong>${escapeHtml(modeLabel)}</strong>
              <span>${escapeHtml(row.reason_today || "Daily Follow-up")}</span>
            </div>`;
        }
        if (singleWrap) singleWrap.hidden = false;
        if (batchWrap) {
          batchWrap.hidden = true;
          batchWrap.innerHTML = "";
        }
        if (saveOnlyBtn) saveOnlyBtn.hidden = false;
        const msgVal = String(row.draft_body || "");
        if (editBox) editBox.value = msgVal;
        if (bubbleEl) bubbleEl.textContent = msgVal || "(Write your WhatsApp message below...)";
        if (charMetaEl) charMetaEl.textContent = draftStatsText(msgVal);
        if (confirmBtn) confirmBtn.innerHTML = '<i class="fab fa-whatsapp"></i> Confirm &amp; Send WhatsApp';
      } else {
        if (titleEl) titleEl.textContent = `Preview Batch WhatsApp (${validRows.length} Customers)`;
        if (subEl) subEl.textContent = "Review every recipient number and exact WhatsApp message before sending via CRM.";
        const openCount = validRows.filter((r) => r.window_status === "open_24h").length;
        const tplCount = validRows.length - openCount;
        if (barEl) {
          barEl.innerHTML = `
            <div class="fu-prev-meta-card">
              <span class="fu-prev-meta-label">Total Selected</span>
              <strong>${validRows.length} Customers</strong>
              <span>Verified WhatsApp Numbers</span>
            </div>
            <div class="fu-prev-meta-card">
              <span class="fu-prev-meta-label">Delivery Split</span>
              <strong>${openCount} Chat Active \u00B7 ${tplCount} Template</strong>
              <span>CRM Safety Guardrails Active</span>
            </div>`;
        }
        if (singleWrap) singleWrap.hidden = true;
        if (batchWrap) {
          batchWrap.hidden = false;
          batchWrap.innerHTML = validRows
            .map(
              (r, idx) => `<div class="fu-prev-meta-card" style="width:100%;margin-bottom:8px;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                  <strong>${idx + 1}. ${escapeHtml(r.name)} (${escapeHtml(r.company || r.lead_code || "")})</strong>
                  <span class="fu-wa-mini-badge"><i class="fab fa-whatsapp"></i> ${escapeHtml(r.mobile)}</span>
                </div>
                <div style="font-size:12.5px;line-height:1.5;color:#0F172A;white-space:pre-wrap;background:#ECFDF5;border:1px solid #BBF7D0;border-radius:8px;padding:8px 10px;">${escapeHtml(r.draft_body || "")}</div>
              </div>`
            )
            .join("");
        }
        if (saveOnlyBtn) saveOnlyBtn.hidden = true;
        if (confirmBtn) confirmBtn.innerHTML = `<i class="fab fa-whatsapp"></i> Confirm &amp; Send (${validRows.length})`;
      }

      modal.hidden = false;
    }

    const fuSection = document.getElementById("followups");
    if (fuSection) {
      const fuViewSwitcher = document.getElementById("fu-view-switcher");
      if (fuViewSwitcher) {
        fuViewSwitcher.addEventListener("click", (ev) => {
          const tab = ev.target.closest("[data-fu-view]");
          if (!tab) return;
          const nextMode = tab.getAttribute("data-fu-view") || "sheet";
          fuViewMode = nextMode;
          try {
            localStorage.setItem("wesal_fu_view_mode", nextMode);
          } catch (_e) {}
          renderFollowupSheet();
        });
      }

      const fuPageSizeEl = document.getElementById("fu-page-size");
      if (fuPageSizeEl) {
        fuPageSizeEl.addEventListener("change", () => {
          fuPageSize = Math.max(5, Number(fuPageSizeEl.value || 15));
          fuPage = 1;
          renderFollowupSheet();
        });
      }

      const fuSyncBtn = document.getElementById("fu-sync-btn");
      if (fuSyncBtn) {
        fuSyncBtn.addEventListener("click", () => withBusyBtn(fuSyncBtn, "Refreshing...", loadFollowupSheet));
      }

      const fuExportBtn = document.getElementById("fu-export-btn");
      if (fuExportBtn) {
        fuExportBtn.addEventListener("click", async () => {
          await withBusyBtn(fuExportBtn, "Building Excel...", async () => {
            try {
              const headers = {};
              const tok = readSavedToken();
              if (tok) headers.Authorization = "Bearer " + tok;
              const resp = await fetch("/api/v1/crm/followups/export", { headers });
              if (!resp.ok) throw new Error("Download failed.");
              const blob = await resp.blob();
              const url = URL.createObjectURL(blob);
              const a = document.createElement("a");
              a.href = url;
              a.download = `wesal-whatsapp-followups-${fuSheetState.today_iso || "today"}.xlsx`;
              document.body.appendChild(a);
              a.click();
              a.remove();
              URL.revokeObjectURL(url);
              showSaved("Styled Excel workbook (.xlsx) downloaded.");
            } catch (err) {
              showError((err && err.message) || "Could not download Excel workbook.");
            }
          });
        });
      }

      const fuFilters = document.getElementById("fu-status-filters");
      if (fuFilters) {
        fuFilters.addEventListener("click", (ev) => {
          const btn = ev.target.closest("[data-fu-filter]");
          if (!btn) return;
          fuFilter = btn.getAttribute("data-fu-filter") || "due";
          fuPage = 1;
          renderFollowupSheet();
        });
      }

      const fuUrgEl = document.getElementById("fu-urgency-filter");
      if (fuUrgEl) {
        fuUrgEl.addEventListener("change", () => {
          fuUrgency = fuUrgEl.value || "all";
          fuPage = 1;
          renderFollowupSheet();
        });
      }

      const fuSearchEl = document.getElementById("fu-search");
      if (fuSearchEl) {
        fuSearchEl.addEventListener("input", () => {
          fuSearch = fuSearchEl.value || "";
          fuPage = 1;
          renderFollowupSheet();
        });
      }

      const fuSelAll = document.getElementById("fu-select-all");
      if (fuSelAll) {
        fuSelAll.addEventListener("change", () => {
          const rows = fuFilteredRows().slice((fuPage - 1) * fuPageSize, fuPage * fuPageSize);
          rows.forEach((r) => {
            if (!r.phone_valid) return;
            if (fuSelAll.checked) fuSelectedKeys.add(r.followup_key);
            else fuSelectedKeys.delete(r.followup_key);
          });
          renderFollowupSheet();
        });
      }

      if (document.getElementById("fu-batch-clear-btn")) {
        document.getElementById("fu-batch-clear-btn").addEventListener("click", () => {
          fuSelectedKeys.clear();
          renderFollowupSheet();
        });
      }

      if (document.getElementById("fu-batch-send-btn")) {
        document.getElementById("fu-batch-send-btn").addEventListener("click", () => {
          const keys = Array.from(fuSelectedKeys);
          if (!keys.length) return;
          const rows = (fuSheetState.rows || []).filter((r) => keys.includes(r.followup_key) && r.phone_valid);
          fuOpenSendPreview(rows);
        });
      }

      const fuPrevModal = document.getElementById("fu-send-preview-modal");
      const fuPrevClose = () => {
        if (fuPrevModal) fuPrevModal.hidden = true;
      };
      if (document.getElementById("fu-prev-close")) document.getElementById("fu-prev-close").addEventListener("click", fuPrevClose);
      if (document.getElementById("fu-prev-cancel")) document.getElementById("fu-prev-cancel").addEventListener("click", fuPrevClose);

      const fuPrevEditBox = document.getElementById("fu-prev-edit-textarea");
      if (fuPrevEditBox) {
        fuPrevEditBox.addEventListener("input", () => {
          const val = fuPrevEditBox.value || "";
          const bubbleEl = document.getElementById("fu-prev-bubble-text");
          const charEl = document.getElementById("fu-prev-char-meta");
          if (bubbleEl) bubbleEl.textContent = val || "(Write your WhatsApp message below...)";
          if (charEl) charEl.textContent = draftStatsText(val);
        });
      }

      if (document.getElementById("fu-prev-save-only")) {
        document.getElementById("fu-prev-save-only").addEventListener("click", async () => {
          const rows = fuPreviewState.rows || [];
          if (rows.length !== 1) return;
          const row = rows[0];
          const updatedTxt = (fuPrevEditBox ? fuPrevEditBox.value : row.draft_body || "").trim();
          row.draft_body = updatedTxt;
          fuSetSaveIndicator("Saving...");
          await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(row.followup_key)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ draft_body: updatedTxt }),
          }).catch(() => {});
          fuSetSaveIndicator("\u2713 Saved to Sheet");
          fuPrevClose();
          renderFollowupSheet();
          showSaved("WhatsApp message edit saved. Nothing was sent.");
        });
      }

      if (document.getElementById("fu-prev-confirm-send")) {
        document.getElementById("fu-prev-confirm-send").addEventListener("click", async () => {
          const rows = fuPreviewState.rows || [];
          if (!rows.length) return;
          fuPrevClose();
          if (rows.length === 1) {
            const row = rows[0];
            const editedTxt = (fuPrevEditBox ? fuPrevEditBox.value : row.draft_body || "").trim();
            if (!editedTxt) {
              showError("Please enter a WhatsApp message before sending.");
              return;
            }
            if (editedTxt !== (row.draft_body || "").trim()) {
              row.draft_body = editedTxt;
              await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(row.followup_key)}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ draft_body: editedTxt }),
              }).catch(() => {});
            }
            await sendFollowupWithProgress(row, editedTxt);
          } else {
            for (const row of rows) {
              await sendFollowupWithProgress(row);
            }
            showSaved(`Processed ${rows.length} selected WhatsApp follow-up(s).`);
          }
        });
      }

      fuSection.addEventListener("input", (ev) => {
        if (ev.target && ev.target.id === "fu-focus-textarea") {
          const key = ev.target.getAttribute("data-fu-key");
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          if (row) row.draft_body = ev.target.value;
          const cntEl = document.getElementById("fu-focus-char-count");
          if (cntEl) cntEl.textContent = draftStatsText(ev.target.value);
        }
      });

      fuSection.addEventListener("change", async (ev) => {
        const cb = ev.target.closest(".js-fu-check");
        if (cb) {
          if (cb.checked) fuSelectedKeys.add(cb.value);
          else fuSelectedKeys.delete(cb.value);
          const tr = cb.closest("tr");
          if (tr) tr.classList.toggle("is-selected", cb.checked);
          fuSyncBatchBar();
          return;
        }
        const tplSel = ev.target.closest(".js-fu-tpl");
        if (tplSel) {
          const key = tplSel.getAttribute("data-fu-key");
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          const tplObj = (fuSheetState.templates || []).find((t) => t.name === tplSel.value);
          if (row && tplObj) {
            fuSetSaveIndicator("Saving...");
            row.selected_template = tplObj.name;
            row.template_language = tplObj.language || "en_US";
            row.template_meta_approved = Boolean(tplObj.meta_approved);
            const newMsg = fuRenderTemplatePreview(tplObj.body_text, row.template_params || [row.name.split(" ")[0], row.reason_today, "Our Team"]);
            row.draft_body = newMsg;
            await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ selected_template: tplObj.name, draft_body: newMsg }),
            }).catch(() => {});
            fuSetSaveIndicator("\u2713 Saved to Sheet");
            renderFollowupSheet();
          }
          return;
        }
        const dateInp = ev.target.closest(".js-fu-date");
        if (dateInp) {
          const key = dateInp.getAttribute("data-fu-key");
          const dt = dateInp.value || "";
          fuSetSaveIndicator("Saving...");
          await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ next_followup_date: dt, snooze_until: dt > (fuSheetState.today_iso || "") ? dt : "" }),
          })
            .then(() => {
              fuSetSaveIndicator("\u2713 Saved to Sheet");
              showSaved("Follow-up date updated.");
              return loadFollowupSheet();
            })
            .catch((e) => showError((e && e.message) || "Could not update date."));
        }
      });

      fuSection.addEventListener("click", async (ev) => {
        const focusPick = ev.target.closest(".js-fu-focus-pick");
        if (focusPick) {
          fuActiveFocusKey = focusPick.getAttribute("data-fu-key") || "";
          renderFollowupSheet();
          return;
        }
        const focusSave = ev.target.closest(".js-fu-focus-save-draft");
        if (focusSave) {
          const key = focusSave.getAttribute("data-fu-key");
          const box = document.getElementById("fu-focus-textarea");
          const val = box ? box.value.trim() : "";
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          if (row) {
            row.draft_body = val;
            await withBusyBtn(focusSave, "Saving...", async () => {
              await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ draft_body: val }),
              });
              showSaved("Message saved to sheet.");
            }).catch((e) => showError((e && e.message) || "Could not save message."));
          }
          return;
        }
        const focusSend = ev.target.closest(".js-fu-focus-send");
        if (focusSend) {
          const key = focusSend.getAttribute("data-fu-key");
          const box = document.getElementById("fu-focus-textarea");
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          if (row) {
            if (box) row.draft_body = box.value.trim();
            fuOpenSendPreview([row]);
          }
          return;
        }
        const toneBtn = ev.target.closest(".js-fu-tone-rewrite");
        if (toneBtn) {
          const key = toneBtn.getAttribute("data-fu-key");
          const chosenTone = toneBtn.getAttribute("data-tone") || "polite_english";
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          if (!row) return;
          await withBusyBtn(toneBtn, "Writing...", async () => {
            try {
              const res = await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}/draft`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  tone: chosenTone,
                  lead_name: row.name || "",
                  company: row.company || "",
                  reason_today: row.reason_today || "",
                  quote_number: row.quote_number || "",
                  stage: row.stage || "",
                }),
              });
              if (res && res.draft) {
                row.draft_body = res.draft;
                renderFollowupSheet();
                showSaved("AI WhatsApp message updated.");
              }
            } catch (err) {
              showError((err && err.message) || "Could not rewrite message.");
            }
          });
          return;
        }
        const pageBtn = ev.target.closest(".js-fu-page");
        if (pageBtn) {
          fuPage = Math.max(1, Number(pageBtn.getAttribute("data-page") || 1));
          renderFollowupSheet();
          return;
        }
        const aiBtn = ev.target.closest(".js-fu-ai-rewrite");
        if (aiBtn) {
          ev.stopPropagation();
          const key = aiBtn.getAttribute("data-fu-key");
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          if (!row) return;
          await withBusyBtn(aiBtn, "...", async () => {
            try {
              const res = await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}/draft`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  tone: (fuSheetState.settings || {}).preferred_language === "hinglish" ? "friendly_hinglish" : "polite_english",
                  lead_name: row.name || "",
                  company: row.company || "",
                  reason_today: row.reason_today || "",
                  quote_number: row.quote_number || "",
                  stage: row.stage || "",
                }),
              });
              if (res && res.draft) {
                row.draft_body = res.draft;
                fuSetSaveIndicator("\u2713 AI Updated");
                renderFollowupSheet();
                showSaved("AI WhatsApp message refreshed.");
              }
            } catch (err) {
              showError((err && err.message) || "Could not rewrite draft.");
            }
          });
          return;
        }
        const expBtn = ev.target.closest(".js-fu-expand");
        if (expBtn) {
          const key = expBtn.getAttribute("data-fu-key");
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          if (!row) return;
          openExpandDraftModal({
            kind: "followup",
            row,
            text: row.draft_body || "",
            showSubject: false,
            isWhatsApp: true,
            pillText: row.template_meta_approved ? `Verified Template \u00B7 ${row.selected_template}` : "AI WhatsApp Message",
            title: `WhatsApp Follow-Up to ${row.name}`,
            sub: `${row.mobile || "Missing Phone"} \u00B7 ${row.reason_today}`,
            defaultChannel: "whatsapp",
            sendButtons: row.phone_valid ? [{ channel: "whatsapp", label: "Send WhatsApp via CRM", primary: true }] : [],
            onApply: async (updatedTxt) => {
              row.draft_body = updatedTxt;
              fuSetSaveIndicator("Saving...");
              await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ draft_body: updatedTxt }),
              }).catch(() => {});
              fuSetSaveIndicator("\u2713 Saved to Sheet");
              renderFollowupSheet();
            },
          });
          return;
        }
        const sendBtn = ev.target.closest(".js-fu-send");
        if (sendBtn) {
          const key = sendBtn.getAttribute("data-fu-key");
          const row = (fuSheetState.rows || []).find((r) => r.followup_key === key);
          if (row) fuOpenSendPreview([row]);
          return;
        }
        const snoozeBtn = ev.target.closest(".js-fu-snooze");
        if (snoozeBtn) {
          const key = snoozeBtn.getAttribute("data-fu-key");
          const tmr = new Date();
          tmr.setDate(tmr.getDate() + 1);
          const nextIso = tmr.toISOString().slice(0, 10);
          await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ snooze_until: nextIso, next_followup_date: nextIso }),
          })
            .then(() => {
              showSaved(`Moved follow-up to tomorrow (${nextIso}).`);
              return loadFollowupSheet();
            })
            .catch((e) => showError((e && e.message) || "Could not snooze."));
          return;
        }
        const doneBtn = ev.target.closest(".js-fu-done");
        if (doneBtn) {
          const key = doneBtn.getAttribute("data-fu-key");
          await casesApiFetch(`/api/v1/crm/followups/${encodeURIComponent(key)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: "done" }),
          })
            .then(() => {
              showSaved("Follow-up marked done for today.");
              return loadFollowupSheet();
            })
            .catch((e) => showError((e && e.message) || "Could not update status."));
        }
      });

      const fuSetModal = document.getElementById("fu-settings-modal");
      const closeFuSettings = () => {
        if (fuSetModal) fuSetModal.hidden = true;
      };
      if (document.getElementById("fu-settings-btn")) {
        document.getElementById("fu-settings-btn").addEventListener("click", () => {
          const cfg = fuSheetState.settings || {};
          const tplSel = document.getElementById("fu-set-template");
          if (tplSel) {
            tplSel.innerHTML = `<option value="">Auto Pick Best Format</option>` + (fuSheetState.templates || [])
              .map((t) => `<option value="${escapeHtml(t.name)}">${escapeHtml(fuFriendlyTemplateName(t))}</option>`)
              .join("");
            tplSel.value = cfg.default_template_name || "";
          }
          if (document.getElementById("fu-set-stale-days")) document.getElementById("fu-set-stale-days").value = String(cfg.stale_quote_days ?? 2);
          if (document.getElementById("fu-set-daily-limit")) document.getElementById("fu-set-daily-limit").value = String(cfg.daily_limit ?? 50);
          if (document.getElementById("fu-set-language")) document.getElementById("fu-set-language").value = cfg.preferred_language || "auto";
          if (document.getElementById("fu-set-include-new")) document.getElementById("fu-set-include-new").checked = Boolean(cfg.include_new_leads ?? true);
          if (document.getElementById("fu-set-auto-morning")) document.getElementById("fu-set-auto-morning").checked = Boolean(cfg.auto_prepare_morning ?? true);
          if (fuSetModal) fuSetModal.hidden = false;
        });
      }
      if (document.getElementById("fu-settings-close")) document.getElementById("fu-settings-close").addEventListener("click", closeFuSettings);
      if (document.getElementById("fu-settings-cancel")) document.getElementById("fu-settings-cancel").addEventListener("click", closeFuSettings);
      if (document.getElementById("fu-settings-save")) {
        document.getElementById("fu-settings-save").addEventListener("click", async () => {
          const btn = document.getElementById("fu-settings-save");
          await withBusyBtn(btn, "Saving...", async () => {
            try {
              await casesApiFetch("/api/v1/crm/followups/settings", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  stale_quote_days: Number(document.getElementById("fu-set-stale-days")?.value || 2),
                  daily_limit: Number(document.getElementById("fu-set-daily-limit")?.value || 50),
                  default_template_name: document.getElementById("fu-set-template")?.value || "",
                  preferred_language: document.getElementById("fu-set-language")?.value || "auto",
                  include_new_leads: Boolean(document.getElementById("fu-set-include-new")?.checked),
                  auto_prepare_morning: Boolean(document.getElementById("fu-set-auto-morning")?.checked),
                }),
              });
              closeFuSettings();
              await loadFollowupSheet();
              showSaved("Follow-Up Sheet settings saved.");
            } catch (err) {
              showError((err && err.message) || "Could not save settings.");
            }
          });
        });
      }
    }

    /* =====================================================================
     * Feature #3: Appointments & 1-2-1s — Tracker, Booking Links & Preview
     * ===================================================================== */
    let apState = {
      rows: [],
      counts: {},
      settings: {},
      reminder_settings: {},
      whatsapp_status: {},
      email_status: {},
      today_iso: "",
      host_timezone: "Asia/Kolkata",
    };
    let apViewMode = "sheet";
    let apFilter = "upcoming";
    let apTypeFilter = "all";
    let apSearch = "";
    let apShareMeta = { appointment_id: "booking", lead_id: null, mode: "invite", row: null, subject: "", manual_edit: false };
    let apCachedLeads = [];
    const apExpandedReminders = new Set();

    function apFormatChannelsLabel(chs) {
      const list = Array.isArray(chs) ? chs : [];
      if (!list.length) return "Auto";
      return list.map((c) => (String(c).toLowerCase() === "whatsapp" ? "WA" : "Email")).join(" + ");
    }

    function apRenderRemindersCell(r) {
      const hist = Array.isArray(r.reminder_history) ? r.reminder_history : [];
      if (!hist.length) {
        const nextTxt = r.next_reminder_label ? `Auto: ${escapeHtml(r.next_reminder_label)}` : "No reminder yet";
        return `<div class="ap-rem-cell">
          <span class="crm-pill is-slate" style="font-size:10.5px;width:fit-content;">0 Sent</span>
          <div class="fu-cell-sub">${nextTxt}</div>
        </div>`;
      }
      const latest = hist[0];
      const isExpanded = apExpandedReminders.has(String(r.appointment_id));
      const chLbl = apFormatChannelsLabel(latest.channels);
      const countLbl = `${hist.length} Sent`;
      const expandBtn = hist.length > 1
        ? `<button type="button" class="ap-rem-expand-btn js-ap-rem-expand" data-ap-id="${escapeHtml(r.appointment_id)}">${isExpanded ? "Hide" : `+${hist.length - 1} more`}</button>`
        : `<button type="button" class="ap-rem-expand-btn js-ap-rem-expand" data-ap-id="${escapeHtml(r.appointment_id)}">${isExpanded ? "Hide" : "Details"}</button>`;
      const listHtml = isExpanded
        ? `<div class="ap-rem-history-list">${hist.map((h) => `<div class="ap-rem-history-item">
            <strong>${escapeHtml(h.offset_label || "Reminder")}</strong> &middot; ${escapeHtml(h.sent_display_time || "")}<br/>
            <span class="hint" style="margin:0;font-size:10.5px;">Via ${escapeHtml(apFormatChannelsLabel(h.channels))}</span>
          </div>`).join("")}</div>`
        : "";
      return `<div class="ap-rem-cell">
        <div class="ap-rem-summary-row">
          <span class="crm-pill is-success" style="font-size:10.5px;">${escapeHtml(countLbl)}</span>
          ${expandBtn}
        </div>
        <div class="fu-cell-sub" title="${escapeHtml(latest.preview || "")}">${escapeHtml(latest.offset_label || "Reminder")} &middot; ${escapeHtml(latest.sent_display_time || "")} (${escapeHtml(chLbl)})</div>
        ${listHtml}
      </div>`;
    }

    function apToLocalDatetimeValue(isoStr) {
      const dt = isoStr ? new Date(isoStr) : new Date(Date.now() + 3600000);
      const valid = Number.isNaN(dt.getTime()) ? new Date(Date.now() + 3600000) : dt;
      return new Date(valid.getTime() - valid.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    }

    function apToggleSettingsBoxes() {
      const prov = document.getElementById("ap-set-provider")?.value || "wesal";
      const calBox = document.getElementById("ap-set-box-calendly");
      const gcalBox = document.getElementById("ap-set-box-gcal");
      if (calBox) calBox.hidden = prov !== "calendly";
      if (gcalBox) gcalBox.hidden = prov !== "google_calendar";
    }

    let apLeadPickerState = {
      q: "",
      filter_by: "all",
      page: 1,
      page_size: 6,
      total_pages: 1,
      items: [],
      loading: false,
      timer: null,
    };

    function apUpdateLeadPickerList() {
      const listEl = document.getElementById("ap-share-lead-list");
      const statsEl = document.getElementById("ap-share-lead-stats");
      const impPill = document.getElementById("ap-share-imp-pill");
      const pagerEl = document.getElementById("ap-share-lead-pager");
      const infoEl = document.getElementById("ap-lead-page-info");
      const prevBtn = document.getElementById("ap-lead-prev");
      const nextBtn = document.getElementById("ap-lead-next");
      if (!listEl) return;

      if (apLeadPickerState.loading) {
        listEl.innerHTML = '<div class="hint" style="padding:10px;text-align:center;">Finding &amp; ranking best CRM leads for 1-2-1s...</div>';
        return;
      }

      const items = Array.isArray(apLeadPickerState.items) ? apLeadPickerState.items : [];
      if (statsEl) {
        statsEl.textContent = `${Number(apLeadPickerState.total || 0)} matching · sorted with Important first`;
      }
      if (impPill) {
        const impN = Number(apLeadPickerState.important_count || 0);
        impPill.textContent = `${impN} Important`;
        impPill.hidden = impN <= 0;
      }

      document.querySelectorAll("#ap-share-lead-filters [data-ap-lead-filter]").forEach((btn) => {
        const k = btn.getAttribute("data-ap-lead-filter") || "all";
        btn.classList.toggle("is-active", k === apLeadPickerState.filter_by);
      });

      if (!items.length) {
        listEl.innerHTML = `<div class="hint" style="padding:12px;text-align:center;">No matching CRM leads found. You can also type Customer Name &amp; Email/WhatsApp directly below.</div>`;
        if (pagerEl) pagerEl.hidden = true;
        return;
      }

      const selId = Number(apShareMeta.lead_id || 0);
      listEl.innerHTML = items.map((ld) => {
        const id = Number(ld.id || 0);
        const isSel = selId > 0 && id === selId;
        const tier = String(ld.recommendation_tier || "standard");
        const badgeCls = tier === "important" ? "is-danger" : tier === "ready" ? "is-warning" : tier === "booked" ? "is-success" : "is-slate";
        const badgeTxt = tier === "important" ? "&#9733; Important" : (ld.recommendation_label || "Standard");
        const contactParts = [];
        if (ld.email) contactParts.push(ld.email);
        if (ld.mobile) contactParts.push(ld.mobile);
        return `<button type="button" class="ap-lead-item ${isSel ? "is-selected" : ""}" data-ap-pick-lead="${id}">
          <div class="ap-lead-item-main">
            <div class="ap-lead-item-top">
              <span class="ap-lead-item-name">${escapeHtml(ld.name || "Lead")}</span>
              ${ld.company ? `<span class="ap-lead-item-code">&middot; ${escapeHtml(ld.company)}</span>` : ""}
              <span class="ap-lead-item-code">(${escapeHtml(ld.lead_code || `LD-${id}`)})</span>
              <span class="crm-pill ${badgeCls}" style="font-size:10.5px;padding:1px 7px;">${badgeTxt}</span>
            </div>
            <div class="ap-lead-item-meta">${escapeHtml(contactParts.join(" · ") || "No contact")} &middot; Stage: ${escapeHtml(ld.status || "New Lead")}</div>
            ${ld.ai_reason ? `<div class="ap-lead-item-reason">${escapeHtml(ld.ai_reason)}</div>` : ""}
          </div>
          <span class="ap-lead-item-action">${isSel ? "Selected ✓" : "Select"}</span>
        </button>`;
      }).join("");

      const tp = Math.max(1, Number(apLeadPickerState.total_pages || 1));
      const cp = Math.max(1, Number(apLeadPickerState.page || 1));
      if (pagerEl) pagerEl.hidden = tp <= 1;
      if (infoEl) infoEl.textContent = `Page ${cp} of ${tp} (${apLeadPickerState.total || items.length} leads)`;
      if (prevBtn) prevBtn.disabled = cp <= 1;
      if (nextBtn) nextBtn.disabled = cp >= tp;
    }

    async function apEnsureShareLeadOptions(pageOverride = null) {
      if (!document.getElementById("ap-share-lead-list")) return;
      if (pageOverride !== null) apLeadPickerState.page = Math.max(1, Number(pageOverride || 1));
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        apLeadPickerState.items = [];
        apLeadPickerState.total = 0;
        apUpdateLeadPickerList();
        return;
      }
      apLeadPickerState.loading = true;
      apUpdateLeadPickerList();
      try {
        const qs = new URLSearchParams({
          q: apLeadPickerState.q || "",
          filter_by: apLeadPickerState.filter_by || "all",
          page: String(apLeadPickerState.page || 1),
          page_size: String(apLeadPickerState.page_size || 6),
        });
        const res = await casesApiFetch(`/api/v1/crm/appointments/recommended-leads?${qs.toString()}`);
        const items = Array.isArray(res?.items) ? res.items : [];
        apLeadPickerState = {
          ...apLeadPickerState,
          loading: false,
          items,
          total: Number(res?.total || items.length),
          important_count: Number(res?.important_count || 0),
          page: Number(res?.page || 1),
          total_pages: Number(res?.total_pages || 1),
        };
        items.forEach((ld) => {
          const idx = apCachedLeads.findIndex((x) => Number(x.id) === Number(ld.id));
          if (idx >= 0) apCachedLeads[idx] = ld;
          else apCachedLeads.push(ld);
        });
      } catch (_err) {
        apLeadPickerState.loading = false;
        apLeadPickerState.items = [];
      }
      apUpdateLeadPickerList();
    }

    function apProviderLabel(p) {
      if (p === "calendly") return "Calendly Link";
      if (p === "google_calendar") return "Google Calendar";
      return "Built-in Wesal Link";
    }

    function apStatusPillHtml(st) {
      const s = String(st || "confirmed").toLowerCase();
      if (s === "completed") return '<span class="crm-pill is-success">Completed</span>';
      if (s === "rescheduled") return '<span class="crm-pill is-info">Rescheduled</span>';
      if (s === "no_show") return '<span class="crm-pill is-danger">No-Show</span>';
      if (s === "cancelled") return '<span class="crm-pill is-slate">Cancelled</span>';
      return '<span class="crm-pill is-warning">Confirmed</span>';
    }

    function apSourcePillHtml(src) {
      const s = String(src || "manual").toLowerCase();
      if (s === "calendly") return '<span class="crm-pill is-info">Calendly</span>';
      if (s === "google_calendar") return '<span class="crm-pill is-success">Google Cal</span>';
      if (s === "wesal_link") return '<span class="crm-pill is-info">Booking Link</span>';
      return '<span class="crm-pill is-slate">Manual</span>';
    }

    function apFilteredRows() {
      const q = apSearch.trim().toLowerCase();
      const todayIso = apState.today_iso || new Date().toISOString().slice(0, 10);
      return (apState.rows || []).filter((r) => {
        const st = String(r.status || "confirmed").toLowerCase();
        const dt = String(r.host_date_iso || "");
        if (apFilter === "upcoming" && !((st === "confirmed" || st === "rescheduled") && (!dt || dt >= todayIso))) return false;
        if (apFilter === "today" && (dt !== todayIso || st === "cancelled" || st === "no_show")) return false;
        if (apFilter === "one_on_one" && (r.meeting_type !== "1-2-1" || st === "cancelled" || st === "no_show")) return false;
        if (apFilter === "completed" && st !== "completed") return false;
        if (apFilter === "cancelled" && st !== "cancelled" && st !== "no_show") return false;
        if (apTypeFilter !== "all" && r.meeting_type !== apTypeFilter) return false;
        if (q) {
          const hay = `${r.booking_ref || ""} ${r.title || ""} ${r.attendee_name || ""} ${r.attendee_company || ""} ${r.attendee_phone || ""} ${r.attendee_email || ""} ${r.lead_code || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
    }

    function apSyncBookingInviteText() {
      const cfg = apState.settings || {};
      const link = apShareMeta.personalized_url || cfg.active_booking_url || cfg.wesal_booking_url || "/book/team";
      const nm = (document.getElementById("ap-share-name")?.value || "").trim();
      const first = nm ? nm.split(" ")[0] : "there";
      const dur = cfg.default_duration_mins || 30;
      const msg = `Hi ${first}, please choose a convenient slot for our ${dur}-minute 1-2-1 discussion here (times auto-convert to your local timezone):\n${link}\nLooking forward to speaking with you!`;
      const box = document.getElementById("ap-share-body");
      const bub = document.getElementById("ap-share-bubble");
      if (box) box.value = msg;
      if (bub) bub.textContent = msg;
    }

    async function apRefreshPersonalizedLink({ leadId = null, name = "", phone = "", email = "", company = "", meetingType = "1-2-1", onReady = null } = {}) {
      if (!activeAccount || activeAccount.auth_mode !== "crm") return;
      if (!name && !phone && !email && !leadId) return;
      try {
        const res = await casesApiFetch("/api/v1/crm/appointments/invite-token", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            lead_id: leadId || null,
            attendee_name: name || "",
            attendee_phone: phone || "",
            attendee_email: email || "",
            attendee_company: company || "",
            meeting_type: meetingType || "1-2-1",
          }),
        });
        if (res && res.booking_url) {
          apShareMeta.personalized_url = res.booking_url;
          if (typeof onReady === "function") onReady(res.booking_url);
          else apSyncBookingInviteText();
        }
      } catch (_e) {}
    }

    function apApplyShareChannelTheme() {
      const ch = document.getElementById("ap-share-channel")?.value === "email" ? "email" : "whatsapp";
      const isEmail = ch === "email";
      const isRem = apShareMeta.mode === "reminder";
      const lbl = document.getElementById("ap-share-rec-lbl");
      const recInput = document.getElementById("ap-share-recipient");
      const canvas = document.getElementById("ap-share-preview-canvas");
      const prevLbl = document.getElementById("ap-share-preview-label");
      const subjRow = document.getElementById("ap-share-email-subject-row");
      const sendBtn = document.getElementById("ap-share-confirm-btn");

      if (lbl) {
        lbl.innerHTML = isEmail ? 'Customer Email <span class="crm-field-req">*</span>' : 'WhatsApp Number <span class="crm-field-req">*</span>';
      }
      if (recInput) {
        recInput.placeholder = isEmail ? "client@company.com" : "+91 98250 11223";
      }
      document.querySelectorAll("#ap-share-ch-pills [data-ap-ch]").forEach((btn) => {
        btn.classList.toggle("is-active", btn.getAttribute("data-ap-ch") === ch);
      });
      if (canvas) {
        canvas.classList.toggle("is-theme-email", isEmail);
        canvas.classList.toggle("is-theme-whatsapp", !isEmail);
      }
      if (prevLbl) {
        prevLbl.innerHTML = isEmail
          ? `<i class="far fa-envelope"></i> Exact Gmail / Email ${isRem ? "Reminder" : "Preview"}`
          : `<i class="fab fa-whatsapp"></i> Exact WhatsApp ${isRem ? "Reminder" : "Message"} Preview`;
      }
      if (subjRow) {
        subjRow.hidden = !isEmail;
        if (isEmail) {
          const orgName = activeAccount?.company_name || "Our Team";
          const subjTxt = apShareMeta.subject || (isRem ? `Reminder: Upcoming 1-2-1 Discussion — ${orgName}` : `1-2-1 Booking Link — ${orgName}`);
          subjRow.innerHTML = `<span><strong>Subject:</strong> ${escapeHtml(subjTxt)}</span>`;
        }
      }
      if (sendBtn) {
        sendBtn.classList.toggle("is-theme-email", isEmail);
        sendBtn.classList.toggle("is-theme-whatsapp", !isEmail);
        if (isRem) {
          sendBtn.innerHTML = isEmail
            ? '<i class="far fa-envelope"></i> Confirm &amp; Send Reminder via Gmail / Email'
            : '<i class="fab fa-whatsapp"></i> Confirm &amp; Send Reminder on WhatsApp';
        } else {
          sendBtn.innerHTML = isEmail
            ? '<i class="far fa-envelope"></i> Confirm &amp; Send via Gmail / Email'
            : '<i class="fab fa-whatsapp"></i> Confirm &amp; Send on WhatsApp';
        }
      }
    }

    async function apFetchAiReminder(row, channel) {
      if (!row || !row.appointment_id) return;
      const boxEl = document.getElementById("ap-share-body");
      const bubEl = document.getElementById("ap-share-bubble");
      const aiBadge = document.getElementById("ap-share-ai-badge");
      const chSel = document.getElementById("ap-share-channel");
      const recEl = document.getElementById("ap-share-recipient");
      const effCh = channel === "email" ? "email" : (channel === "whatsapp" ? "whatsapp" : "auto");

      if (aiBadge) {
        aiBadge.hidden = false;
        aiBadge.textContent = "Crafting AI Reminder...";
      }
      if (boxEl) boxEl.disabled = true;
      try {
        const res = await casesApiFetch(`/api/v1/crm/appointments/${encodeURIComponent(row.appointment_id)}/ai-reminder`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ channel: effCh }),
        });
        const actualCh = res?.channel === "email" ? "email" : "whatsapp";
        if (chSel) chSel.value = actualCh;
        if (recEl && res?.recipient) recEl.value = res.recipient;
        if (res?.subject) apShareMeta.subject = res.subject;
        const msgTxt = String(res?.body || "").trim();
        if (boxEl) boxEl.value = msgTxt;
        if (bubEl) bubEl.textContent = msgTxt;
        if (aiBadge) aiBadge.textContent = res?.source === "ai" ? "AI Personalized" : "Smart Reminder";
        apApplyShareChannelTheme();
      } catch (_err) {
        const meetLine = row.meeting_url ? `\nJoin Link: ${row.meeting_url}` : "";
        const timePart = row.dual_display_time || `${row.host_display_time || row.start_utc} (${apState.host_timezone || "Asia/Kolkata"})`;
        const fallbackMsg = `Hi ${(row.attendee_name || "there").split(" ")[0]}, quick reminder about our scheduled session "${row.title}" (${row.booking_ref || ""}) on ${timePart}.${meetLine}\nLooking forward to speaking with you!`;
        if (boxEl && !boxEl.value.trim()) boxEl.value = fallbackMsg;
        if (bubEl && !bubEl.textContent.trim()) bubEl.textContent = fallbackMsg;
        if (aiBadge) aiBadge.textContent = "Smart Reminder";
      } finally {
        if (boxEl) boxEl.disabled = false;
      }
    }

    function apOpenReminderPreview(row) {
      if (!row) return;
      const modal = document.getElementById("ap-share-preview-modal");
      if (!modal) return;
      const hasPhone = String(row.attendee_phone || "").replace(/\D+/g, "").length >= 7;
      const hasEmail = Boolean(row.attendee_email && String(row.attendee_email).includes("@"));
      const waConn = Boolean(apState.whatsapp_status?.connected);
      const emConn = Boolean(apState.email_status?.connected);
      let initialCh = "whatsapp";
      if (!hasPhone && hasEmail) initialCh = "email";
      else if (hasPhone && hasEmail && !waConn && emConn) initialCh = "email";

      const recVal = initialCh === "email" ? (row.attendee_email || "") : (row.attendee_phone || row.attendee_email || "");
      const defaultSubj = `Reminder: ${row.title || "1-2-1 Discussion"} on ${row.host_display_time || row.start_utc} (${row.booking_ref || ""})`;

      apShareMeta = {
        appointment_id: row.appointment_id,
        lead_id: row.lead_id || null,
        personalized_url: "",
        mode: "reminder",
        row,
        subject: defaultSubj,
        manual_edit: false,
      };

      const titleText = document.getElementById("ap-share-title-text");
      const subText = document.getElementById("ap-share-subtitle");
      const chSel = document.getElementById("ap-share-channel");
      const nameEl = document.getElementById("ap-share-name");
      const recEl = document.getElementById("ap-share-recipient");
      const boxEl = document.getElementById("ap-share-body");
      const bubEl = document.getElementById("ap-share-bubble");
      const leadWrap = document.getElementById("ap-share-lead-wrap");
      const regenBtn = document.getElementById("ap-share-regen-btn");
      const aiBadge = document.getElementById("ap-share-ai-badge");

      if (titleText) titleText.textContent = "Send AI Meeting Reminder";
      if (subText) subText.textContent = "AI crafts a personalized reminder with confirmed slot time, timezone & Google Meet link — switch WhatsApp or Email anytime.";
      if (leadWrap) leadWrap.hidden = true;
      if (regenBtn) regenBtn.hidden = false;
      if (aiBadge) aiBadge.hidden = false;
      if (chSel) chSel.value = initialCh;
      if (nameEl) nameEl.value = row.attendee_name || "";
      if (recEl) recEl.value = recVal;
      const meetLine = row.meeting_url ? `\nJoin Link: ${row.meeting_url}` : "";
      const timePart = row.dual_display_time || `${row.host_display_time || row.start_utc} (${apState.host_timezone || "Asia/Kolkata"})`;
      const seedTxt = `Hi ${(row.attendee_name || "there").split(" ")[0]}, quick reminder for our upcoming session "${row.title || "1-2-1 Discussion"}" (${row.booking_ref || ""}) scheduled at ${timePart}.${meetLine}`;
      if (boxEl) boxEl.value = seedTxt;
      if (bubEl) bubEl.textContent = seedTxt;

      apApplyShareChannelTheme();
      modal.hidden = false;
      apFetchAiReminder(row, initialCh);
    }

    function apOpenSharePreview(row = null) {
      const modal = document.getElementById("ap-share-preview-modal");
      if (!modal) return;
      apShareMeta = {
        appointment_id: row ? row.appointment_id : "booking_link",
        lead_id: row && row.lead_id ? row.lead_id : null,
        personalized_url: "",
        mode: "invite",
        row: row || null,
        subject: "",
        manual_edit: false,
      };
      const titleText = document.getElementById("ap-share-title-text");
      const subText = document.getElementById("ap-share-subtitle");
      const regenBtn = document.getElementById("ap-share-regen-btn");
      const aiBadge = document.getElementById("ap-share-ai-badge");
      if (titleText) titleText.textContent = "Preview Booking Invite Before Sending";
      if (subText) subText.textContent = "AI brings your most important leads to the top — pick a customer, choose WhatsApp or Gmail, and send.";
      if (regenBtn) regenBtn.hidden = true;
      if (aiBadge) aiBadge.hidden = true;

      const chSel = document.getElementById("ap-share-channel");
      const nameEl = document.getElementById("ap-share-name");
      const recEl = document.getElementById("ap-share-recipient");
      const boxEl = document.getElementById("ap-share-body");
      const bubEl = document.getElementById("ap-share-bubble");
      const leadWrap = document.getElementById("ap-share-lead-wrap");
      const cfg = apState.settings || {};
      const baseLink = cfg.active_booking_url || cfg.wesal_booking_url || "/book/team";

      if (row) {
        if (leadWrap) leadWrap.hidden = true;
        const useEmail = !row.attendee_phone && Boolean(row.attendee_email);
        if (chSel) chSel.value = useEmail ? "email" : "whatsapp";
        if (nameEl) nameEl.value = row.attendee_name || "";
        if (recEl) recEl.value = useEmail ? (row.attendee_email || "") : (row.attendee_phone || row.attendee_email || "");
        const meetLine = row.meeting_url ? `\nJoin Link: ${row.meeting_url}` : "";
        const buildRowTxt = (u) => `Hi ${(row.attendee_name || "there").split(" ")[0]}, we would love to reconnect for a 1-2-1 "${row.title || "discussion"}".${meetLine}\n\nPick a fresh slot here: ${u}`;
        const txt = buildRowTxt(baseLink);
        if (boxEl) boxEl.value = txt;
        if (bubEl) bubEl.textContent = txt;
        apRefreshPersonalizedLink({
          leadId: row.lead_id || null,
          name: row.attendee_name || "",
          phone: row.attendee_phone || "",
          email: row.attendee_email || "",
          company: row.attendee_company || "",
          meetingType: row.meeting_type || "1-2-1",
          onReady: (url) => {
            const updatedTxt = buildRowTxt(url);
            if (boxEl) boxEl.value = updatedTxt;
            if (bubEl) bubEl.textContent = updatedTxt;
          },
        });
      } else {
        if (leadWrap) leadWrap.hidden = false;
        if (chSel) chSel.value = "whatsapp";
        if (nameEl) nameEl.value = "";
        if (recEl) recEl.value = "";
        apSyncBookingInviteText();
        apEnsureShareLeadOptions();
      }
      apApplyShareChannelTheme();
      modal.hidden = false;
    }

    function renderAppointmentsTracker() {
      const cfg = apState.settings || {};
      const counts = apState.counts || {};
      const todayN = Number(counts.today || 0);
      const weekN = Number(counts.upcoming_7d || 0);
      const oneN = Number(counts.one_on_one || 0);
      const doneN = Number(counts.completed || 0);
      const totalN = Number(counts.total || 0);
      const canN = Number(counts.cancelled_noshow || 0);

      if (document.getElementById("ap-today-badge")) document.getElementById("ap-today-badge").textContent = `${todayN} Today`;
      if (document.getElementById("ap-tz-badge")) document.getElementById("ap-tz-badge").textContent = apState.host_timezone || "Asia/Kolkata";
      const remCfg = apState.reminder_settings || {};
      const remPill = document.getElementById("ap-rem-status-pill");
      if (remPill) {
        const remOn = remCfg.reminders_enabled !== false;
        remPill.textContent = remOn ? "24x7 ON" : "Paused";
        remPill.className = `crm-pill ${remOn ? "is-success" : "is-slate"}`;
      }
      if (document.getElementById("ap-kpi-today")) document.getElementById("ap-kpi-today").textContent = String(todayN);
      if (document.getElementById("ap-kpi-week")) document.getElementById("ap-kpi-week").textContent = String(weekN);
      if (document.getElementById("ap-kpi-1on1")) document.getElementById("ap-kpi-1on1").textContent = String(oneN);
      if (document.getElementById("ap-kpi-done")) document.getElementById("ap-kpi-done").textContent = String(doneN);

      const navAp = document.getElementById("nav-appointments");
      if (navAp) {
        navAp.textContent = String(todayN);
        navAp.hidden = todayN <= 0;
      }

      const activeUrl = cfg.active_booking_url || cfg.wesal_booking_url || "/book/team";
      if (document.getElementById("ap-active-link-input")) document.getElementById("ap-active-link-input").value = activeUrl;
      const openA = document.getElementById("ap-open-link-btn");
      if (openA) {
        const sUrl = safeUrl(activeUrl) || activeUrl;
        openA.href = sUrl;
      }
      const gcal = apState.google_calendar_status || {};
      const badgeEl = document.getElementById("ap-provider-badge");
      if (badgeEl) {
        if (cfg.default_provider === "google_calendar" && cfg.google_schedule_url) {
          badgeEl.textContent = "Google Calendar Schedule Link";
          badgeEl.className = "crm-pill is-success";
        } else if (gcal.connected) {
          badgeEl.textContent = "Smart Link · Synced with Google Calendar";
          badgeEl.className = "crm-pill is-info";
        } else {
          badgeEl.textContent = apProviderLabel(cfg.default_provider);
          badgeEl.className = "crm-pill is-info";
        }
      }
      const modeHint = document.getElementById("ap-link-mode-hint");
      if (modeHint) {
        if (cfg.default_provider === "google_calendar" && cfg.google_schedule_url) {
          modeHint.textContent = "Customers book directly on your Google Calendar schedule — every booking syncs here automatically.";
        } else if (gcal.connected) {
          modeHint.textContent = "Synced to your Google Calendar: live busy slots are hidden, Google Meet links are created automatically, or paste a calendar.app.google link in Booking Setup.";
        } else {
          modeHint.textContent = "Built-in booking page using your Office Hours & Holidays — or connect Google Calendar in 1 click for auto Meet & live busy-slot check.";
        }
      }
      const gcalBtn = document.getElementById("ap-gcal-status-btn");
      if (gcalBtn) {
        const gUrl = safeUrl(gcal.connect_url || "") || "#";
        gcalBtn.href = gUrl;
        gcalBtn.className = `crm-pill ${gcal.connected ? "is-success" : "is-warning"}`;
        gcalBtn.innerHTML = gcal.connected
          ? `<i class="far fa-calendar-check"></i> Google Calendar Connected (${escapeHtml(gcal.email || "Auto Meet ON")})`
          : `<i class="far fa-calendar-alt"></i> Connect Google Calendar in CRM`;
      }
      const guideEl = document.getElementById("ap-link-guide");
      if (guideEl) {
        guideEl.className = "ap-link-situational-guide";
        const crmBaseStr = String((window.WESAL_ENV && window.WESAL_ENV.crmBaseUrl) || "/").replace(/\/+$/, "");
        const gConnectUrl = safeUrl(gcal.connect_url || "") || `${crmBaseStr}/integrations/calendar`;
        if (cfg.default_provider === "google_calendar" && cfg.google_schedule_url) {
          guideEl.hidden = false;
          guideEl.classList.add("is-active-ext");
          guideEl.innerHTML = `
            <div><strong><i class="fas fa-check-circle"></i> Google's Own Slot Page Active:</strong> Customers choose slots directly on Google Calendar. Clear this link in <em>Booking Setup</em> anytime to switch back to Wesal's AI Best-Time link.</div>
            <div class="ap-link-guide-actions">
              <button type="button" class="secondary-btn ap-btn-sm js-ap-open-settings"><i class="fas fa-cog"></i> Booking Setup</button>
            </div>`;
        } else if (gcal.connected) {
          guideEl.hidden = false;
          guideEl.classList.add("is-gcal");
          guideEl.innerHTML = `
            <div><strong><i class="far fa-lightbulb"></i> Want Channel-Level Time Slot Selection on Google Calendar Instead?</strong> Your Smart Link already hides busy slots &amp; creates Google Meet links automatically. To let customers pick slots directly on Google's page: open <strong>Google Calendar &rarr; Create &rarr; Appointment schedule</strong>, copy its link, and paste it in <strong>Booking Setup</strong>.</div>
            <div class="ap-link-guide-actions">
              <a class="secondary-btn ap-btn-sm" href="https://calendar.google.com/calendar/u/0/r/appointmentschedules" target="_blank" rel="noopener"><i class="far fa-calendar-plus"></i> Copy Google Schedule Link</a>
              <button type="button" class="primary-btn ap-btn-sm js-ap-open-settings"><i class="fas fa-paste"></i> Paste in Booking Setup</button>
            </div>`;
        } else if (cfg.default_provider === "calendly") {
          guideEl.hidden = false;
          guideEl.classList.add("is-active-ext");
          guideEl.innerHTML = `
            <div><strong><i class="fas fa-link"></i> Calendly Booking Link Active:</strong> Ensure your Calendly Personal Access Token or Webhook URL is saved in <em>Booking Setup</em> so every booking syncs here automatically.</div>
            <div class="ap-link-guide-actions">
              <button type="button" class="secondary-btn ap-btn-sm js-ap-open-settings"><i class="fas fa-cog"></i> Calendly Settings</button>
            </div>`;
        } else {
          guideEl.hidden = false;
          guideEl.innerHTML = `
            <div><strong><i class="far fa-compass"></i> Built-in Wesal Link Ready Now:</strong> Customers book using your Office Hours &amp; Holidays. Want automatic Google Meet links, live busy-slot hiding, or Google/Calendly slot selection?</div>
            <div class="ap-link-guide-actions">
              <a class="secondary-btn ap-btn-sm" href="${escapeHtml(gConnectUrl)}" target="_blank" rel="noopener"><i class="fas fa-plug"></i> Connect Google Calendar</a>
              <button type="button" class="secondary-btn ap-btn-sm js-ap-open-settings"><i class="fas fa-cog"></i> Booking Setup</button>
            </div>`;
        }
      }
      const gcalModalA = document.getElementById("ap-set-gcal-connect-a");
      if (gcalModalA) {
        gcalModalA.href = safeUrl(gcal.connect_url || "") || "#";
        gcalModalA.innerHTML = gcal.connected
          ? `<i class="fas fa-check-circle"></i> Connected (${escapeHtml(gcal.email || "Google")})`
          : `<i class="fas fa-plug"></i> Connect Google Calendar in CRM`;
      }
      if (document.getElementById("ap-sync-status")) {
        document.getElementById("ap-sync-status").innerHTML = `<i class="fas fa-check-circle"></i> ${escapeHtml(cfg.last_sync_note || "Ready for bookings")}`;
      }

      document.querySelectorAll("[data-ap-count]").forEach((elCnt) => {
        const k = elCnt.getAttribute("data-ap-count");
        if (k === "upcoming") elCnt.textContent = String(Math.max(todayN, weekN));
        else if (k === "today") elCnt.textContent = String(todayN);
        else if (k === "1on1") elCnt.textContent = String(oneN);
        else if (k === "completed") elCnt.textContent = String(doneN);
        else if (k === "cancelled") elCnt.textContent = String(canN);
        else if (k === "all") elCnt.textContent = String(totalN);
      });

      document.querySelectorAll("#ap-status-filters [data-ap-filter]").forEach((btn) => {
        btn.classList.toggle("on", (btn.getAttribute("data-ap-filter") || "upcoming") === apFilter);
      });

      const vSheet = document.getElementById("ap-view-sheet");
      const vAgenda = document.getElementById("ap-view-agenda");
      if (vSheet) vSheet.hidden = apViewMode !== "sheet";
      if (vAgenda) vAgenda.hidden = apViewMode !== "agenda";
      document.querySelectorAll("#ap-view-switcher [data-ap-view]").forEach((b) => {
        const on = b.getAttribute("data-ap-view") === apViewMode;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-selected", on ? "true" : "false");
      });

      const rows = apFilteredRows();
      if (apViewMode === "agenda") {
        const ag = document.getElementById("ap-agenda-list");
        if (!ag) return;
        if (!rows.length) {
          ag.innerHTML = `<div class="hint" style="padding:24px;text-align:center;grid-column:1/-1;">No appointments match this filter. Click <strong>+ Add Booking</strong> or share your booking link above.</div>`;
          return;
        }
        ag.innerHTML = rows
          .map((r) => {
            const cls = r.status === "completed" ? " is-completed" : (r.status === "cancelled" || r.status === "no_show") ? " is-cancelled" : "";
            const safeMeet = r.meeting_url ? safeUrl(r.meeting_url) : "";
            return `<article class="ap-agenda-card${cls}">
              <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;">
                <div>
                  <strong style="font-size:13.5px;color:#0F172A;">${escapeHtml(r.title)}</strong>
                  <div class="fu-cell-sub">${escapeHtml(r.attendee_name)}${r.attendee_company ? ` &middot; ${escapeHtml(r.attendee_company)}` : ""}</div>
                </div>
                ${apStatusPillHtml(r.status)}
              </div>
              <div style="font-size:12px;font-weight:600;color:#1E40AF;"><i class="far fa-clock"></i> ${escapeHtml(r.host_display_time || r.start_utc)} (${escapeHtml(r.duration_minutes || 30)}m)</div>
              ${r.is_international && r.attendee_display_time
                ? `<div class="ap-tz-intl-line"><i class="fas fa-globe"></i> Client time: ${escapeHtml(r.attendee_display_time)} (${escapeHtml(r.attendee_timezone)})</div>`
                : ""}
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                ${apSourcePillHtml(r.source)}
                ${r.lead_code ? `<span class="crm-pill is-slate">${escapeHtml(r.lead_code)}</span>` : ""}
                ${Number(r.reminder_count || 0) > 0
                  ? `<span class="crm-pill is-success" style="font-size:10.5px;"><i class="far fa-bell"></i> ${Number(r.reminder_count)} Sent</span>`
                  : (r.next_reminder_label ? `<span class="crm-pill is-info" style="font-size:10.5px;">Auto: ${escapeHtml(r.next_reminder_label)}</span>` : "")}
              </div>
              <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;padding-top:6px;border-top:1px solid #F1F5F9;">
                ${(r.status === "cancelled" || r.status === "no_show")
                  ? `<button type="button" class="fu-wa-send-btn js-ap-share" data-ap-id="${escapeHtml(r.appointment_id)}" title="Send booking link to reschedule"><i class="fab fa-whatsapp"></i> Re-invite</button>`
                  : (r.status === "completed"
                      ? `<button type="button" class="fu-wa-send-btn js-ap-share" data-ap-id="${escapeHtml(r.appointment_id)}" title="Send booking link for follow-up 1-2-1"><i class="fab fa-whatsapp"></i> Follow-up</button>`
                      : `<span class="hint" style="margin:0;font-size:11px;"><i class="far fa-bell"></i> 24x7 Auto-Remind ON</span>`)}
                <div style="display:flex;gap:5px;flex-wrap:wrap;">
                  <button type="button" class="fu-ai-mini-btn js-ap-mom" data-ap-id="${escapeHtml(r.appointment_id)}" title="Open Minutes of Meeting (MoM)">${r.mom_id ? (r.mom_status === "sent" ? "MoM Sent" : "View MoM") : "+ MoM"}</button>
                  ${safeMeet ? `<a href="${escapeHtml(safeMeet)}" target="_blank" rel="noopener" class="secondary-btn" style="padding:4px 8px;font-size:11px;text-decoration:none;">Join</a>` : ""}
                  <button type="button" class="fu-icon-btn js-ap-complete" data-ap-id="${escapeHtml(r.appointment_id)}" title="Mark Completed"><i class="fas fa-check"></i></button>
                </div>
              </div>
            </article>`;
          })
          .join("");
        return;
      }

      const bodyEl = document.getElementById("ap-sheet-body");
      const sumEl = document.getElementById("ap-sheet-summary");
      if (!bodyEl) return;
      if (sumEl) {
        sumEl.textContent = `${rows.length} showing \u00B7 Total ${totalN} \u00B7 Today: ${todayN} \u00B7 Completed: ${doneN}`;
      }
      if (!rows.length) {
        bodyEl.innerHTML = `<tr><td colspan="11" class="hint" style="padding:26px;text-align:center;">No bookings in this view yet. Share your booking link above or click <strong>+ Add Booking</strong>.</td></tr>`;
        return;
      }

      bodyEl.innerHTML = rows
        .map((r) => {
          const safeMeet = r.meeting_url ? safeUrl(r.meeting_url) : "";
          const resolvedLeadCode = r.lead_code || (r.lead_id ? ("LD-" + String(r.lead_id).padStart(4, "0")) : "");
          const leadCell = resolvedLeadCode
            ? `<span class="crm-pill is-success">${escapeHtml(resolvedLeadCode)}</span>`
            : `<button type="button" class="fu-ai-mini-btn js-ap-create-lead" data-ap-id="${escapeHtml(r.appointment_id)}" title="Save this guest as a CRM Lead">+ Create Lead</button>`;
          const momCell = r.mom_id
            ? `<button type="button" class="crm-pill ${r.mom_status === "sent" ? "is-success" : "is-info"} js-ap-mom" data-ap-id="${escapeHtml(r.appointment_id)}" style="cursor:pointer;border:none;" title="View / Edit / Send Minutes of Meeting">${r.mom_status === "sent" ? "&#10003; MoM Sent" : "MoM Ready"}</button>`
            : `<button type="button" class="fu-ai-mini-btn js-ap-mom" data-ap-id="${escapeHtml(r.appointment_id)}" title="Upload notes/transcript or record voice summary to generate MoM">+ MoM</button>`;
          return `<tr data-ap-id="${escapeHtml(r.appointment_id)}">
            <td><strong style="font-size:12px;color:#1E293B;">${escapeHtml(r.booking_ref || "")}</strong></td>
            <td title="${escapeHtml(r.title)}">
              <div class="fu-cell-main">${escapeHtml(r.attendee_name)}</div>
              <div class="fu-cell-sub">${escapeHtml(r.attendee_company || r.title)}</div>
            </td>
            <td>${momCell}</td>
            <td title="${escapeHtml(r.dual_display_time || r.start_utc)}">
              <div class="fu-cell-main">${escapeHtml(r.host_display_time || r.start_utc)} <span style="font-weight:500;color:#64748B;font-size:11px;">(${escapeHtml(r.host_timezone || apState.host_timezone || "Asia/Kolkata")})</span></div>
              ${r.is_international && r.attendee_display_time
                ? `<div class="ap-tz-intl-line"><i class="fas fa-globe"></i> Client: ${escapeHtml(r.attendee_display_time)} &middot; ${escapeHtml(r.attendee_timezone)}</div>`
                : `<div class="fu-cell-sub">${escapeHtml(r.duration_minutes || 30)} min &middot; ${escapeHtml(r.attendee_timezone || apState.host_timezone)}</div>`}
            </td>
            <td>${leadCell}</td>
            <td>${apRenderRemindersCell(r)}</td>
            <td>${apStatusPillHtml(r.status)}</td>
            <td><span class="crm-pill is-slate">${escapeHtml(String(r.meeting_type || "1-2-1").replace(/_/g, " ").toUpperCase())}</span></td>
            <td>${apSourcePillHtml(r.source)}</td>
            <td title="${escapeHtml(r.attendee_phone || "")} ${escapeHtml(r.attendee_email || "")}">
              <div class="fu-phone-line">${escapeHtml(r.attendee_phone || "No Phone")}</div>
              <div class="fu-cell-sub">${escapeHtml(r.attendee_email || "No Email")}</div>
            </td>
            <td class="ap-action-cell">
              <div class="fu-action-row">
                ${(r.status === "cancelled" || r.status === "no_show")
                  ? `<button type="button" class="fu-wa-send-btn js-ap-share" data-ap-id="${escapeHtml(r.appointment_id)}" title="Send booking link to pick a new slot"><i class="fab fa-whatsapp"></i> Re-invite</button>`
                  : (r.status === "completed"
                      ? `<button type="button" class="fu-wa-send-btn js-ap-share" data-ap-id="${escapeHtml(r.appointment_id)}" title="Invite for a follow-up 1-2-1"><i class="fab fa-whatsapp"></i> Follow-up</button>`
                      : "")}
                ${safeMeet ? `<a href="${escapeHtml(safeMeet)}" target="_blank" rel="noopener" class="fu-icon-btn" title="Open Video Meeting Link"><i class="fas fa-video"></i></a>` : ""}
                <button type="button" class="fu-icon-btn js-ap-edit" data-ap-id="${escapeHtml(r.appointment_id)}" title="Edit / Reschedule"><i class="far fa-edit"></i></button>
                ${(r.status !== "completed" && r.status !== "cancelled")
                  ? `<button type="button" class="fu-icon-btn js-ap-complete" data-ap-id="${escapeHtml(r.appointment_id)}" title="Mark Completed"><i class="fas fa-check"></i></button>`
                  : ""}
              </div>
            </td>
          </tr>`;
        })
        .join("");
    }

    let apMomDeepLinkDone = false;
    let apCurrentMom = null;
    let apMomManualMsgEdit = { wa: false, em: false };
    let apMomRecState = { recorder: null, chunks: [], timer: null, startedAt: 0 };

    function apFormatActionItemsLines(items) {
      return (Array.isArray(items) ? items : [])
        .map((it) => `${it.task || ""} | ${it.owner || "Our Team"}${it.due_date ? ` | ${it.due_date}` : ""}`)
        .join("\n");
    }

    function apParseActionItemsLines(raw) {
      return String(raw || "")
        .split(/\r?\n/)
        .map((ln) => ln.trim())
        .filter(Boolean)
        .map((ln) => {
          const parts = ln.split("|").map((p) => p.trim());
          return {
            task: parts[0] || ln,
            owner: parts[1] || "Our Team",
            due_date: parts[2] || "",
          };
        });
    }

    function apPopulateMomResult(mom) {
      apCurrentMom = mom || null;
      apMomManualMsgEdit = { wa: false, em: false };
      const resWrap = document.getElementById("ap-mom-result-wrap");
      if (!mom) {
        if (resWrap) resWrap.hidden = true;
        return;
      }
      if (resWrap) resWrap.hidden = false;
      document.getElementById("ap-mom-id").value = mom.mom_id || "";
      if (mom.lead_id) document.getElementById("ap-mom-lead-id").value = String(mom.lead_id);
      if (document.getElementById("ap-mom-discussion")) document.getElementById("ap-mom-discussion").value = mom.discussion || "";
      if (document.getElementById("ap-mom-give")) document.getElementById("ap-mom-give").value = mom.give || "";
      if (document.getElementById("ap-mom-ask")) document.getElementById("ap-mom-ask").value = mom.ask || "";
      if (document.getElementById("ap-mom-actions-txt")) document.getElementById("ap-mom-actions-txt").value = apFormatActionItemsLines(mom.action_items);
      if (document.getElementById("ap-mom-next-date")) document.getElementById("ap-mom-next-date").value = mom.next_date || "";
      if (document.getElementById("ap-mom-next-label")) document.getElementById("ap-mom-next-label").value = mom.next_date_label || "";
      if (document.getElementById("ap-mom-send-phone")) document.getElementById("ap-mom-send-phone").value = mom.attendee_phone || "";
      if (document.getElementById("ap-mom-send-email")) document.getElementById("ap-mom-send-email").value = mom.attendee_email || "";
      if (document.getElementById("ap-mom-wa-preview")) document.getElementById("ap-mom-wa-preview").value = mom.whatsapp_message || "";
      if (document.getElementById("ap-mom-em-subj")) document.getElementById("ap-mom-em-subj").value = mom.email_subject || "";
      if (document.getElementById("ap-mom-em-preview")) document.getElementById("ap-mom-em-preview").value = mom.email_body || "";

      const syncRow = document.getElementById("ap-mom-sync-pill-row");
      if (syncRow) {
        const modeLbl = mom.generation_mode === "ai" ? "AI Structured MoM" : "Formatted MoM";
        const leadPart = mom.lead_code
          ? (mom.auto_created_lead
              ? `Auto-Created CRM Lead ${escapeHtml(mom.lead_code)} &amp; Synced Timeline`
              : `Synced to CRM Lead ${escapeHtml(mom.lead_code)} Timeline`)
          : "Customer not yet converted to CRM Lead (add phone/email or enable Auto-Create Lead)";
        syncRow.className = `ap-mom-sync-banner${mom.lead_code ? "" : " is-warn"}`;
        syncRow.innerHTML = `<i class="fas ${mom.lead_code ? "fa-check-circle" : "fa-info-circle"}"></i> <span>${modeLbl} (${escapeHtml(mom.mom_ref || "")}) &middot; ${leadPart}</span>`;
      }
    }

    function apUpdateMomProgress({ visible = true, state = "syncing", pct = 18, title = "Generating AI Minutes of Meeting...", detail = "Preparing transcript...", step = "extract" } = {}) {
      const card = document.getElementById("ap-mom-live-progress");
      if (!card) return;
      card.hidden = !visible;
      if (!visible) return;
      card.className = `email-sync-progress-card ${state === "done" ? "is-complete" : (state === "error" ? "is-warning" : "is-syncing")}`;
      const tEl = document.getElementById("ap-mom-prog-title");
      const pEl = document.getElementById("ap-mom-prog-pct");
      const fEl = document.getElementById("ap-mom-prog-fill");
      const dEl = document.getElementById("ap-mom-prog-detail");
      if (tEl) tEl.textContent = title;
      if (pEl) pEl.textContent = `${Math.max(0, Math.min(100, Number(pct || 0)))}%`;
      if (fEl) fEl.style.width = `${Math.max(0, Math.min(100, Number(pct || 0)))}%`;
      if (dEl) dEl.textContent = detail;
      const order = ["extract", "format", "lead_crm", "done"];
      const curIdx = order.indexOf(step);
      document.querySelectorAll("#ap-mom-prog-steps [data-mom-step]").forEach((pill) => {
        const sName = pill.getAttribute("data-mom-step");
        const idx = order.indexOf(sName);
        pill.classList.remove("is-active", "is-done", "is-warn");
        if (state === "error" && idx === curIdx) pill.classList.add("is-warn");
        else if (state === "done" || (curIdx >= 0 && idx < curIdx)) pill.classList.add("is-done");
        else if (idx === curIdx) pill.classList.add("is-active");
      });
    }

    function apSetMomSendChannel(ch) {
      const cleanCh = ch === "email" ? "email" : (ch === "whatsapp" ? "whatsapp" : "both");
      const chIn = document.getElementById("ap-mom-send-ch");
      if (chIn) chIn.value = cleanCh;
      document.querySelectorAll("#ap-mom-send-ch-pills [data-mom-ch]").forEach((b) => {
        b.classList.toggle("is-active", b.getAttribute("data-mom-ch") === cleanCh);
      });
      const waCard = document.getElementById("ap-mom-card-wa");
      const emCard = document.getElementById("ap-mom-card-em");
      if (waCard) waCard.classList.toggle("is-dimmed", cleanCh === "email");
      if (emCard) emCard.classList.toggle("is-dimmed", cleanCh === "whatsapp");
      const sendBtn = document.getElementById("ap-mom-send-btn");
      if (sendBtn) {
        sendBtn.classList.toggle("is-theme-email", cleanCh === "email");
        sendBtn.classList.toggle("is-theme-whatsapp", cleanCh !== "email");
        sendBtn.innerHTML = cleanCh === "both"
          ? '<i class="fas fa-paper-plane"></i> Confirm &amp; Send via WhatsApp + Email'
          : (cleanCh === "email"
              ? '<i class="far fa-envelope"></i> Confirm &amp; Send MoM via Gmail / Email'
              : '<i class="fab fa-whatsapp"></i> Confirm &amp; Send MoM on WhatsApp');
      }
    }

    function apSwitchMomInputTab(mode) {
      const cleanMode = mode === "voice" ? "voice" : (mode === "paste" ? "paste" : "upload");
      document.querySelectorAll("#ap-mom-input-tabs [data-mom-tab]").forEach((b) => {
        b.classList.toggle("is-active", b.getAttribute("data-mom-tab") === cleanMode);
      });
      const pUp = document.getElementById("ap-mom-pane-upload");
      const pVo = document.getElementById("ap-mom-pane-voice");
      if (pUp) pUp.hidden = cleanMode !== "upload";
      if (pVo) pVo.hidden = cleanMode !== "voice";
      if (cleanMode === "paste") document.getElementById("ap-mom-raw")?.focus();
    }

    async function apOpenMomModal({ row = null, leadId = null, title = "", name = "", company = "", phone = "", email = "" } = {}) {
      const modal = document.getElementById("ap-mom-modal");
      if (!modal) return;
      apCurrentMom = null;
      document.getElementById("ap-mom-id").value = "";
      document.getElementById("ap-mom-appt-id").value = row ? (row.appointment_id || "") : "";
      document.getElementById("ap-mom-lead-id").value = row?.lead_id ? String(row.lead_id) : (leadId ? String(leadId) : "");
      if (document.getElementById("ap-mom-file")) document.getElementById("ap-mom-file").value = "";
      const fLbl = document.getElementById("ap-mom-file-lbl");
      const fClr = document.getElementById("ap-mom-clear-file");
      if (fLbl) { fLbl.hidden = true; fLbl.textContent = "No file chosen"; }
      if (fClr) fClr.hidden = true;
      if (document.getElementById("ap-mom-raw")) document.getElementById("ap-mom-raw").value = "";
      apSwitchMomInputTab("upload");

      const effName = row ? (row.attendee_name || "") : name;
      const effTitle = row ? (row.title || "") : title;
      const effPhone = row ? (row.attendee_phone || "") : phone;
      const effEmail = row ? (row.attendee_email || "") : email;
      const effCompany = row ? (row.attendee_company || "") : company;

      document.getElementById("ap-mom-title-in").value = effTitle || "1-2-1 Business Discussion";
      document.getElementById("ap-mom-name-in").value = effName || "";
      document.getElementById("ap-mom-phone-in").value = effPhone || "";
      document.getElementById("ap-mom-email-in").value = effEmail || "";
      if (document.getElementById("ap-mom-send-phone")) document.getElementById("ap-mom-send-phone").value = effPhone || "";
      if (document.getElementById("ap-mom-send-email")) document.getElementById("ap-mom-send-email").value = effEmail || "";

      const standaloneBox = document.getElementById("ap-mom-standalone-fields");
      const savedWrap = document.getElementById("ap-mom-saved-wrap");
      const savedSel = document.getElementById("ap-mom-saved-select");
      const ctxBanner = document.getElementById("ap-mom-ctx-banner");
      if (row) {
        if (standaloneBox) standaloneBox.hidden = true;
        if (savedWrap) savedWrap.hidden = true;
        if (ctxBanner) {
          ctxBanner.hidden = false;
          ctxBanner.className = "ap-mom-sync-banner";
          const ldTxt = row.lead_code ? ` · CRM Lead ${escapeHtml(row.lead_code)}` : " · Non-Lead Guest (auto-converts on commercial intent)";
          ctxBanner.innerHTML = `<i class="far fa-calendar-check"></i> <span>Linked Booking: <strong>${escapeHtml(row.booking_ref || "")}</strong> — ${escapeHtml(row.attendee_name)}${effCompany ? ` (${escapeHtml(effCompany)})` : ""}${ldTxt}</span>`;
        }
      } else {
        if (standaloneBox) standaloneBox.hidden = false;
        const savedMoms = Array.isArray(apState.moms) ? apState.moms : [];
        if (savedWrap && savedSel) {
          if (savedMoms.length) {
            savedWrap.hidden = false;
            savedSel.innerHTML = `<option value="">-- New MoM --</option>` + savedMoms.map((m) => `<option value="${escapeHtml(m.mom_id)}">${escapeHtml(m.mom_ref || "")} · ${escapeHtml(m.attendee_name || m.title || "Client")}</option>`).join("");
            savedSel.value = "";
          } else {
            savedWrap.hidden = true;
          }
        }
        if (ctxBanner) {
          if (leadId) {
            ctxBanner.hidden = false;
            ctxBanner.className = "ap-mom-sync-banner";
            ctxBanner.innerHTML = `<i class="fas fa-link"></i> <span>CRM Lead #${escapeHtml(String(leadId))} linked — generated MoM will auto-log to CRM Lead Timeline &amp; Tasks.</span>`;
          } else {
            ctxBanner.hidden = true;
          }
        }
      }

      apUpdateMomProgress({ visible: false });
      apSetMomSendChannel("both");
      apPopulateMomResult(null);
      modal.hidden = false;

      if (row && row.appointment_id && row.mom_id) {
        try {
          const res = await casesApiFetch(`/api/v1/crm/appointments/${encodeURIComponent(row.appointment_id)}/mom`);
          if (res?.mom) {
            if (document.getElementById("ap-mom-raw")) document.getElementById("ap-mom-raw").value = res.mom.raw_notes || "";
            apPopulateMomResult(res.mom);
          }
        } catch (_e) {}
      }
    }

    async function loadAppointmentsTracker() {
      if (!readSavedToken()) return;
      if (!activeAccount || activeAccount.auth_mode !== "crm") {
        renderAppointmentsTracker();
        return;
      }
      try {
        const res = await casesApiFetch("/api/v1/crm/appointments/tracker");
        if (res && typeof res === "object") {
          apState = res;
          renderAppointmentsTracker();
          if (!apMomDeepLinkDone) {
            const p = new URLSearchParams(window.location.search);
            const mLid = p.get("mom_lead_id");
            if (mLid) {
              apMomDeepLinkDone = true;
              apOpenMomModal({
                leadId: Number(mLid) || mLid,
                title: p.get("mom_title") || "Client Discussion MoM",
                name: p.get("mom_name") || "",
                phone: p.get("mom_phone") || "",
                email: p.get("mom_email") || "",
                company: p.get("mom_company") || "",
              });
            }
          }
        }
      } catch (err) {
        showError((err && err.message) || "Could not load Appointments & 1-2-1 tracker.");
      }
    }

    const apSection = document.getElementById("appointments");
    if (apSection) {
      const apViewSwitcher = document.getElementById("ap-view-switcher");
      if (apViewSwitcher) {
        apViewSwitcher.addEventListener("click", (ev) => {
          const tab = ev.target.closest("[data-ap-view]");
          if (!tab) return;
          apViewMode = tab.getAttribute("data-ap-view") || "sheet";
          renderAppointmentsTracker();
        });
      }

      const apFilters = document.getElementById("ap-status-filters");
      if (apFilters) {
        apFilters.addEventListener("click", (ev) => {
          const btn = ev.target.closest("[data-ap-filter]");
          if (!btn) return;
          apFilter = btn.getAttribute("data-ap-filter") || "upcoming";
          renderAppointmentsTracker();
        });
      }

      if (document.getElementById("ap-type-filter")) {
        document.getElementById("ap-type-filter").addEventListener("change", (ev) => {
          apTypeFilter = ev.target.value || "all";
          renderAppointmentsTracker();
        });
      }

      if (document.getElementById("ap-search")) {
        document.getElementById("ap-search").addEventListener("input", (ev) => {
          apSearch = ev.target.value || "";
          renderAppointmentsTracker();
        });
      }

      if (document.getElementById("ap-copy-link-btn")) {
        document.getElementById("ap-copy-link-btn").addEventListener("click", async () => {
          const link = document.getElementById("ap-active-link-input")?.value || "";
          try {
            await navigator.clipboard.writeText(link);
            showSaved("Booking link copied to clipboard.");
          } catch (_e) {
            showSaved("Copy the booking link from the box above.");
          }
        });
      }

      if (document.getElementById("ap-share-wa-btn")) {
        document.getElementById("ap-share-wa-btn").addEventListener("click", () => apOpenSharePreview(null));
      }

      if (document.getElementById("ap-sync-btn")) {
        const syncBtn = document.getElementById("ap-sync-btn");
        syncBtn.addEventListener("click", () =>
          withBusyBtn(syncBtn, "Syncing...", async () => {
            try {
              const res = await casesApiFetch("/api/v1/crm/appointments/sync", { method: "POST" });
              await loadAppointmentsTracker();
              showSaved(res?.note || "Calendars synced.");
            } catch (err) {
              showError((err && err.message) || "Calendar sync failed.");
            }
          })
        );
      }

      if (document.getElementById("ap-export-btn")) {
        const expBtn = document.getElementById("ap-export-btn");
        expBtn.addEventListener("click", () =>
          withBusyBtn(expBtn, "Building Excel...", async () => {
            try {
              const headers = {};
              const tok = readSavedToken();
              if (tok) headers.Authorization = "Bearer " + tok;
              const resp = await fetch("/api/v1/crm/appointments/export", { headers });
              if (!resp.ok) throw new Error("Export failed.");
              const blob = await resp.blob();
              const url = URL.createObjectURL(blob);
              const a = document.createElement("a");
              a.href = url;
              a.download = `wesal-appointments-${apState.today_iso || "today"}.xlsx`;
              document.body.appendChild(a);
              a.click();
              a.remove();
              URL.revokeObjectURL(url);
              showSaved("Appointments Excel workbook (.xlsx) downloaded.");
            } catch (err) {
              showError((err && err.message) || "Could not export Excel.");
            }
          })
        );
      }

      const bkModal = document.getElementById("ap-booking-modal");
      const updateBkTzPreview = () => {
        const prevEl = document.getElementById("ap-f-tz-preview");
        const whenEl = document.getElementById("ap-f-when");
        const tzEl = document.getElementById("ap-f-tz");
        if (!prevEl || !whenEl || !tzEl) return;
        const hostTz = apState.host_timezone || "Asia/Kolkata";
        const clientTz = (tzEl.value || "").trim() || hostTz;
        const rawWhen = (whenEl.value || "").trim();
        if (!rawWhen || clientTz === hostTz) {
          prevEl.hidden = true;
          prevEl.innerHTML = "";
          return;
        }
        try {
          const dt = new Date(rawWhen);
          if (Number.isNaN(dt.getTime())) {
            prevEl.hidden = true;
            return;
          }
          const fmt = (tz) => new Intl.DateTimeFormat("en-GB", {
            timeZone: tz,
            day: "2-digit",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            hour12: true,
          }).format(dt);
          prevEl.innerHTML = `<i class="fas fa-globe"></i> <strong>International Dual-Time Preview:</strong> Your time: <strong>${escapeHtml(fmt(clientTz))} (${escapeHtml(clientTz)})</strong> / Our time: <strong>${escapeHtml(fmt(hostTz))} (${escapeHtml(hostTz)})</strong>`;
          prevEl.hidden = false;
        } catch (_e) {
          prevEl.hidden = true;
        }
      };

      const openBkModal = (row = null) => {
        if (!bkModal) return;
        const isEdit = Boolean(row);
        document.getElementById("ap-edit-id").value = row ? row.appointment_id : "";
        document.getElementById("ap-modal-title").textContent = row ? `Edit Booking (${row.booking_ref})` : "Schedule 1-2-1 Appointment";
        const modalSub = document.getElementById("ap-modal-sub");
        if (modalSub) {
          modalSub.textContent = isEdit
            ? "Updates booking in tracker, syncs linked Google Calendar event, resets reminders if time changed, and notifies customer."
            : "Adds booking straight to your tracker and links matching CRM Leads.";
        }
        document.getElementById("ap-f-title").value = row ? (row.title || "") : (apState.settings?.meeting_title_default || "1-2-1 Business Discussion");
        document.getElementById("ap-f-name").value = row ? (row.attendee_name || "") : "";
        document.getElementById("ap-f-company").value = row ? (row.attendee_company || "") : "";
        document.getElementById("ap-f-phone").value = row ? (row.attendee_phone || "") : "";
        document.getElementById("ap-f-email").value = row ? (row.attendee_email || "") : "";
        document.getElementById("ap-f-type").value = row ? (row.meeting_type || "1-2-1") : "1-2-1";
        const tzSel = document.getElementById("ap-f-tz");
        if (tzSel) {
          const hostTz = apState.host_timezone || "Asia/Kolkata";
          const rowTz = row && row.attendee_timezone && row.attendee_timezone !== hostTz ? String(row.attendee_timezone) : "";
          if (rowTz && ![...tzSel.options].some((o) => o.value === rowTz)) {
            const opt = document.createElement("option");
            opt.value = rowTz;
            opt.textContent = `${rowTz} (Customer)`;
            tzSel.appendChild(opt);
          }
          tzSel.value = rowTz;
        }
        document.getElementById("ap-f-url").value = row ? (row.meeting_url || "") : "";
        if (document.getElementById("ap-f-url-create")) {
          document.getElementById("ap-f-url-create").value = row ? (row.meeting_url || "") : "";
        }
        if (document.getElementById("ap-f-status")) {
          document.getElementById("ap-f-status").value = row ? (row.status || "confirmed") : "confirmed";
        }
        const stRow = document.getElementById("ap-f-status-row");
        const urlStand = document.getElementById("ap-f-url-standalone");
        const notifyRow = document.getElementById("ap-f-notify-row");
        const notifySel = document.getElementById("ap-f-notify");
        if (stRow) stRow.hidden = !isEdit;
        if (urlStand) urlStand.hidden = isEdit;
        if (notifyRow) notifyRow.hidden = !isEdit;
        if (notifySel) notifySel.value = "auto";
        document.getElementById("ap-f-note").value = row ? (row.note || "") : "";
        const localWhen = apToLocalDatetimeValue(row ? row.start_utc : "");
        const whenInp = document.getElementById("ap-f-when");
        whenInp.value = localWhen;
        whenInp.dataset.origWhen = isEdit ? localWhen : "";
        updateBkTzPreview();
        bkModal.hidden = false;
      };
      const closeBkModal = () => { if (bkModal) bkModal.hidden = true; };

      if (document.getElementById("ap-f-when")) {
        document.getElementById("ap-f-when").addEventListener("change", (ev) => {
          const editId = document.getElementById("ap-edit-id")?.value.trim();
          const stSel = document.getElementById("ap-f-status");
          if (editId && stSel && ev.target.dataset.origWhen && ev.target.value !== ev.target.dataset.origWhen) {
            if (stSel.value === "confirmed") stSel.value = "rescheduled";
          }
          updateBkTzPreview();
        });
      }
      if (document.getElementById("ap-f-tz")) {
        document.getElementById("ap-f-tz").addEventListener("change", updateBkTzPreview);
      }

      if (document.getElementById("ap-new-btn")) document.getElementById("ap-new-btn").addEventListener("click", () => openBkModal(null));
      if (document.getElementById("ap-modal-close")) document.getElementById("ap-modal-close").addEventListener("click", closeBkModal);
      if (document.getElementById("ap-modal-cancel")) document.getElementById("ap-modal-cancel").addEventListener("click", closeBkModal);

      if (document.getElementById("ap-booking-form")) {
        document.getElementById("ap-booking-form").addEventListener("submit", async (ev) => {
          ev.preventDefault();
          const editId = document.getElementById("ap-edit-id").value.trim();
          const whenVal = document.getElementById("ap-f-when").value;
          const startIso = new Date(whenVal).toISOString();
          const btn = document.getElementById("ap-modal-save");
          const meetUrl = editId
            ? (document.getElementById("ap-f-url")?.value || "").trim()
            : (document.getElementById("ap-f-url-create")?.value || "").trim();
          await withBusyBtn(btn, "Saving...", async () => {
            try {
              const chosenTz = (document.getElementById("ap-f-tz")?.value || "").trim() || (apState.host_timezone || "Asia/Kolkata");
              const payload = {
                title: document.getElementById("ap-f-title").value.trim(),
                attendee_name: document.getElementById("ap-f-name").value.trim(),
                attendee_company: document.getElementById("ap-f-company").value.trim(),
                attendee_phone: document.getElementById("ap-f-phone").value.trim(),
                attendee_email: document.getElementById("ap-f-email").value.trim(),
                attendee_timezone: chosenTz,
                meeting_type: document.getElementById("ap-f-type").value,
                meeting_url: meetUrl,
                note: document.getElementById("ap-f-note").value.trim(),
                start_utc: startIso,
              };
              if (editId) {
                payload.status = document.getElementById("ap-f-status")?.value || "confirmed";
                payload.notify_channel = document.getElementById("ap-f-notify")?.value || "auto";
                const res = await casesApiFetch(`/api/v1/crm/appointments/${encodeURIComponent(editId)}`, {
                  method: "PATCH",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify(payload),
                });
                closeBkModal();
                await loadAppointmentsTracker();
                const parts = ["Booking updated"];
                if (res?.gcal_synced) parts.push("Google Calendar synced");
                if (Array.isArray(res?.notification_sent_via) && res.notification_sent_via.length) {
                  parts.push(`Notified via ${res.notification_sent_via.join(" + ")}`);
                }
                showSaved(parts.join(" · ") + ".");
              } else {
                await casesApiFetch("/api/v1/crm/appointments", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify(payload),
                });
                closeBkModal();
                await loadAppointmentsTracker();
                showSaved("Appointment saved to tracker.");
              }
            } catch (err) {
              showError((err && err.message) || "Could not save appointment.");
            }
          });
        });
      }

      // Share Preview Modal Handlers
      const shModal = document.getElementById("ap-share-preview-modal");
      const closeShModal = () => { if (shModal) shModal.hidden = true; };
      if (document.getElementById("ap-share-close")) document.getElementById("ap-share-close").addEventListener("click", closeShModal);
      if (document.getElementById("ap-share-cancel")) document.getElementById("ap-share-cancel").addEventListener("click", closeShModal);
      if (document.getElementById("ap-share-lead-search")) {
        document.getElementById("ap-share-lead-search").addEventListener("input", (ev) => {
          apLeadPickerState.q = ev.target.value || "";
          if (apLeadPickerState.timer) clearTimeout(apLeadPickerState.timer);
          apLeadPickerState.timer = setTimeout(() => apEnsureShareLeadOptions(1), 220);
        });
      }
      if (document.getElementById("ap-share-lead-filters")) {
        document.getElementById("ap-share-lead-filters").addEventListener("click", (ev) => {
          const pill = ev.target.closest("[data-ap-lead-filter]");
          if (!pill) return;
          apLeadPickerState.filter_by = pill.getAttribute("data-ap-lead-filter") || "all";
          apEnsureShareLeadOptions(1);
        });
      }
      if (document.getElementById("ap-lead-prev")) {
        document.getElementById("ap-lead-prev").addEventListener("click", () => {
          if (apLeadPickerState.page > 1) apEnsureShareLeadOptions(apLeadPickerState.page - 1);
        });
      }
      if (document.getElementById("ap-lead-next")) {
        document.getElementById("ap-lead-next").addEventListener("click", () => {
          if (apLeadPickerState.page < (apLeadPickerState.total_pages || 1)) apEnsureShareLeadOptions(apLeadPickerState.page + 1);
        });
      }
      if (document.getElementById("ap-share-lead-list")) {
        document.getElementById("ap-share-lead-list").addEventListener("click", (ev) => {
          const rowBtn = ev.target.closest("[data-ap-pick-lead]");
          if (!rowBtn) return;
          const lid = Number(rowBtn.getAttribute("data-ap-pick-lead") || 0);
          const lead = (apLeadPickerState.items || []).find((l) => Number(l.id) === lid)
            || apCachedLeads.find((l) => Number(l.id) === lid);
          if (!lead) return;
          apShareMeta.lead_id = lid;
          const chSel = document.getElementById("ap-share-channel");
          let ch = chSel?.value || "whatsapp";
          const hasPh = Boolean(String(lead.mobile || lead.phone || "").trim());
          const hasEm = Boolean(String(lead.email || "").trim());
          if (ch === "whatsapp" && !hasPh && hasEm && chSel) {
            chSel.value = "email";
            ch = "email";
          } else if (ch === "email" && !hasEm && hasPh && chSel) {
            chSel.value = "whatsapp";
            ch = "whatsapp";
          }
          if (document.getElementById("ap-share-name")) document.getElementById("ap-share-name").value = lead.name || "";
          if (document.getElementById("ap-share-recipient")) {
            document.getElementById("ap-share-recipient").value = ch === "email" ? (lead.email || lead.mobile || "") : (lead.mobile || lead.phone || lead.email || "");
          }
          const lbl = document.getElementById("ap-share-rec-lbl");
          if (lbl) lbl.innerHTML = ch === "email" ? 'Customer Email <span class="crm-field-req">*</span>' : 'WhatsApp Number <span class="crm-field-req">*</span>';
          apShareMeta.personalized_url = "";
          apSyncBookingInviteText();
          apUpdateLeadPickerList();
          apApplyShareChannelTheme();
          apRefreshPersonalizedLink({
            leadId: lid,
            name: lead.name || "",
            phone: lead.mobile || lead.phone || "",
            email: lead.email || "",
            company: lead.company || "",
          });
        });
      }
      if (document.getElementById("ap-share-ch-pills")) {
        document.getElementById("ap-share-ch-pills").addEventListener("click", (ev) => {
          const pill = ev.target.closest("[data-ap-ch]");
          const chSel = document.getElementById("ap-share-channel");
          if (!pill || !chSel) return;
          chSel.value = pill.getAttribute("data-ap-ch") || "whatsapp";
          chSel.dispatchEvent(new Event("change"));
        });
      }
      if (document.getElementById("ap-share-channel")) {
        document.getElementById("ap-share-channel").addEventListener("change", (ev) => {
          const ch = ev.target.value;
          if (apShareMeta.mode === "reminder" && apShareMeta.row) {
            const recEl = document.getElementById("ap-share-recipient");
            if (recEl) {
              recEl.value = ch === "email"
                ? (apShareMeta.row.attendee_email || "")
                : (apShareMeta.row.attendee_phone || apShareMeta.row.attendee_email || "");
            }
            apApplyShareChannelTheme();
            if (!apShareMeta.manual_edit) {
              apFetchAiReminder(apShareMeta.row, ch);
            }
            return;
          }
          if (apShareMeta.lead_id) {
            const lead = apCachedLeads.find((l) => Number(l.id) === Number(apShareMeta.lead_id));
            if (lead && document.getElementById("ap-share-recipient")) {
              document.getElementById("ap-share-recipient").value = ch === "email" ? (lead.email || "") : (lead.mobile || lead.phone || "");
            }
          }
          apApplyShareChannelTheme();
        });
      }
      if (document.getElementById("ap-share-regen-btn")) {
        document.getElementById("ap-share-regen-btn").addEventListener("click", () => {
          if (apShareMeta.row) {
            apShareMeta.manual_edit = false;
            const ch = document.getElementById("ap-share-channel")?.value || "whatsapp";
            apFetchAiReminder(apShareMeta.row, ch);
          }
        });
      }
      if (document.getElementById("ap-share-body")) {
        document.getElementById("ap-share-body").addEventListener("input", (ev) => {
          const bub = document.getElementById("ap-share-bubble");
          if (bub) bub.textContent = ev.target.value || "";
          if (apShareMeta.mode === "reminder") apShareMeta.manual_edit = true;
        });
      }
      if (document.getElementById("ap-share-name")) {
        document.getElementById("ap-share-name").addEventListener("input", () => {
          if (apShareMeta.appointment_id === "booking_link") apSyncBookingInviteText();
        });
      }
      if (document.getElementById("ap-share-confirm-btn")) {
        document.getElementById("ap-share-confirm-btn").addEventListener("click", async () => {
          const channel = document.getElementById("ap-share-channel")?.value || "whatsapp";
          const recName = document.getElementById("ap-share-name")?.value.trim() || "Customer";
          const recipient = document.getElementById("ap-share-recipient")?.value.trim() || "";
          const bodyTxt = document.getElementById("ap-share-body")?.value.trim() || "";
          const isRem = apShareMeta.mode === "reminder";
          if (!recipient) {
            showError("Enter customer WhatsApp number or email before sending.");
            return;
          }
          closeShModal();
          await runCrmDeliveryStream({
            mode: "appointment",
            itemId: apShareMeta.lead_id || 0,
            url: "/api/v1/crm/appointments/share-link-stream",
            payload: {
              channel,
              recipient,
              recipient_name: recName,
              subject: isRem
                ? (apShareMeta.subject || `Reminder: Upcoming 1-2-1 Discussion — ${activeAccount?.company_name || "Our Team"}`)
                : `1-2-1 Booking Link — ${activeAccount?.company_name || "Our Team"}`,
              body: bodyTxt,
              lead_id: apShareMeta.lead_id || null,
              appointment_id: apShareMeta.appointment_id || "booking",
              mode: isRem ? "reminder" : "invite",
            },
            modalTitle: isRem
              ? (channel === "email" ? "Sending AI Reminder via Email" : "Sending AI Reminder via WhatsApp")
              : (channel === "email" ? "Sending Booking Link via Email" : "Sending Booking Link via WhatsApp"),
            modalSub: `To ${recName} (${recipient})`,
            initialStepLabel: isRem
              ? "Checking safety rules, channel connection & sending AI reminder..."
              : "Checking safety rules, channel connection & booking invite...",
            recipientFallback: recipient,
            onDelivered: () => {
              if (isRem) loadAppointmentsTracker();
            },
          });
        });
      }

      // Booking Settings Modal Handlers
      const apSetModal = document.getElementById("ap-settings-modal");
      const closeApSet = () => { if (apSetModal) apSetModal.hidden = true; };
      const openApSettingsModal = () => {
        const cfg = apState.settings || {};
        const gcal = apState.google_calendar_status || {};
        let autoProvider = cfg.default_provider || "wesal";
        if (autoProvider === "wesal") {
          if (gcal.connected || cfg.gcal_connected || cfg.google_schedule_url) autoProvider = "google_calendar";
          else if (cfg.calendly_url || cfg.calendly_pat_configured) autoProvider = "calendly";
        }
        document.getElementById("ap-set-provider").value = autoProvider;
        document.getElementById("ap-set-slug").value = cfg.booking_slug || "";
        document.getElementById("ap-set-duration").value = String(cfg.default_duration_mins || 30);
        document.getElementById("ap-set-buffer").value = String(cfg.buffer_mins ?? 10);
        document.getElementById("ap-set-cal-url").value = cfg.calendly_url || "";
        document.getElementById("ap-set-cal-pat").value = cfg.calendly_pat_masked || "";
        document.getElementById("ap-set-gcal-url").value = cfg.google_schedule_url || "";
        document.getElementById("ap-set-gcal-ics").value = cfg.google_ics_masked || "";
        document.getElementById("ap-set-wh-url").textContent = cfg.calendly_webhook_url || "Save to generate URL";
        document.getElementById("ap-set-auto-log").checked = Boolean(cfg.auto_log_crm_meeting ?? true);
        document.getElementById("ap-set-auto-lead").checked = Boolean(cfg.auto_create_lead);
        document.getElementById("ap-set-auto-stage").checked = Boolean(cfg.auto_move_stage_meeting);

        const gPill = document.getElementById("ap-set-gcal-status-pill");
        const gConnA = document.getElementById("ap-set-gcal-connect-a");
        if (gPill) {
          gPill.className = `crm-pill ${gcal.connected ? "is-success" : "is-warning"}`;
          gPill.textContent = gcal.connected
            ? `Connected${gcal.email ? ` (${gcal.email})` : ""}`
            : "Not Connected Yet";
        }
        if (gConnA) {
          const fallbackCrm = (window.WESAL_ENV && window.WESAL_ENV.crmBaseUrl ? window.WESAL_ENV.crmBaseUrl.replace(/\/+$/, "") : "") + "/integrations/calendar";
          gConnA.href = safeUrl(gcal.connect_url || "") || fallbackCrm;
          gConnA.innerHTML = gcal.connected
            ? '<i class="fas fa-external-link-alt"></i> Manage in CRM'
            : '<i class="fas fa-plug"></i> Connect in CRM';
        }
        apToggleSettingsBoxes();
        if (apSetModal) apSetModal.hidden = false;
      };
      if (document.getElementById("ap-settings-btn")) {
        document.getElementById("ap-settings-btn").addEventListener("click", openApSettingsModal);
      }
      if (document.getElementById("ap-set-provider")) {
        document.getElementById("ap-set-provider").addEventListener("change", apToggleSettingsBoxes);
      }
      if (document.getElementById("ap-set-close")) document.getElementById("ap-set-close").addEventListener("click", closeApSet);
      if (document.getElementById("ap-set-cancel")) document.getElementById("ap-set-cancel").addEventListener("click", closeApSet);
      if (document.getElementById("ap-set-save")) {
        document.getElementById("ap-set-save").addEventListener("click", async () => {
          const btn = document.getElementById("ap-set-save");
          await withBusyBtn(btn, "Saving...", async () => {
            try {
              await casesApiFetch("/api/v1/crm/appointments/settings", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  default_provider: document.getElementById("ap-set-provider").value,
                  booking_slug: document.getElementById("ap-set-slug").value.trim(),
                  default_duration_mins: Number(document.getElementById("ap-set-duration").value || 30),
                  buffer_mins: Number(document.getElementById("ap-set-buffer").value || 10),
                  calendly_url: document.getElementById("ap-set-cal-url").value.trim(),
                  calendly_pat: document.getElementById("ap-set-cal-pat").value.trim(),
                  google_schedule_url: document.getElementById("ap-set-gcal-url").value.trim(),
                  google_ics_url: document.getElementById("ap-set-gcal-ics").value.trim(),
                  auto_log_crm_meeting: Boolean(document.getElementById("ap-set-auto-log").checked),
                  auto_create_lead: Boolean(document.getElementById("ap-set-auto-lead").checked),
                  auto_move_stage_meeting: Boolean(document.getElementById("ap-set-auto-stage").checked),
                }),
              });
              closeApSet();
              await loadAppointmentsTracker();
              showSaved("Booking link & calendar settings saved.");
            } catch (err) {
              showError((err && err.message) || "Could not save booking settings.");
            }
          });
        });
      }

      // 24x7 Automated Reminders Modal Handlers
      const apRemModal = document.getElementById("ap-reminders-modal");
      const closeApRem = () => { if (apRemModal) apRemModal.hidden = true; };
      if (document.getElementById("ap-reminders-btn")) {
        document.getElementById("ap-reminders-btn").addEventListener("click", () => {
          const rcfg = apState.reminder_settings || {};
          const offsets = Array.isArray(rcfg.reminder_offsets_mins) ? rcfg.reminder_offsets_mins.map(Number) : [1440, 60];
          const chs = Array.isArray(rcfg.reminder_channels) ? rcfg.reminder_channels : ["whatsapp", "email"];
          const presetSet = new Set([1440, 360, 60, 15]);
          const customVals = offsets.filter((x) => !presetSet.has(x));

          if (document.getElementById("ap-rem-enabled")) document.getElementById("ap-rem-enabled").checked = rcfg.reminders_enabled !== false;
          document.querySelectorAll(".js-ap-rem-offset").forEach((cb) => {
            cb.checked = offsets.includes(Number(cb.value));
          });
          if (document.getElementById("ap-rem-custom-mins")) {
            document.getElementById("ap-rem-custom-mins").value = customVals.length ? String(customVals[0]) : "";
          }
          if (document.getElementById("ap-rem-ch-whatsapp")) document.getElementById("ap-rem-ch-whatsapp").checked = chs.includes("whatsapp");
          if (document.getElementById("ap-rem-ch-email")) document.getElementById("ap-rem-ch-email").checked = chs.includes("email");
          if (document.getElementById("ap-rem-ai-enabled")) document.getElementById("ap-rem-ai-enabled").checked = rcfg.reminder_ai_enabled !== false;
          if (document.getElementById("ap-rem-dual-tz")) document.getElementById("ap-rem-dual-tz").checked = rcfg.reminder_dual_timezone !== false;
          if (document.getElementById("ap-rem-meet-link")) document.getElementById("ap-rem-meet-link").checked = rcfg.reminder_include_meet_link !== false;
          if (document.getElementById("ap-rem-tone")) document.getElementById("ap-rem-tone").value = rcfg.reminder_tone || "warm_professional";

          const infoEl = document.getElementById("ap-rem-sweep-info");
          if (infoEl) {
            const noteStr = rcfg.last_reminder_sweep_note ? ` · ${rcfg.last_reminder_sweep_note}` : "";
            infoEl.textContent = `${rcfg.reminders_enabled !== false ? "Active 24x7 (auto-checks every ~45s)" : "Paused"}${noteStr}`;
          }
          if (apRemModal) apRemModal.hidden = false;
        });
      }
      if (document.getElementById("ap-rem-close")) document.getElementById("ap-rem-close").addEventListener("click", closeApRem);
      if (document.getElementById("ap-rem-cancel")) document.getElementById("ap-rem-cancel").addEventListener("click", closeApRem);
      if (apRemModal) {
        apRemModal.addEventListener("click", (ev) => {
          if (ev.target === apRemModal) closeApRem();
        });
      }
      if (document.getElementById("ap-rem-save")) {
        document.getElementById("ap-rem-save").addEventListener("click", async () => {
          const btn = document.getElementById("ap-rem-save");
          const chosenOffsets = [];
          document.querySelectorAll(".js-ap-rem-offset").forEach((cb) => {
            if (cb.checked) chosenOffsets.push(Number(cb.value));
          });
          const customRaw = Number(document.getElementById("ap-rem-custom-mins")?.value || 0);
          if (customRaw >= 5 && customRaw <= 10080) chosenOffsets.push(customRaw);
          const chosenChs = [];
          if (document.getElementById("ap-rem-ch-whatsapp")?.checked) chosenChs.push("whatsapp");
          if (document.getElementById("ap-rem-ch-email")?.checked) chosenChs.push("email");

          await withBusyBtn(btn, "Saving...", async () => {
            try {
              await casesApiFetch("/api/v1/crm/appointments/reminders/settings", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  reminders_enabled: Boolean(document.getElementById("ap-rem-enabled")?.checked),
                  reminder_offsets_mins: chosenOffsets,
                  reminder_channels: chosenChs,
                  reminder_ai_enabled: Boolean(document.getElementById("ap-rem-ai-enabled")?.checked),
                  reminder_dual_timezone: Boolean(document.getElementById("ap-rem-dual-tz")?.checked),
                  reminder_include_meet_link: Boolean(document.getElementById("ap-rem-meet-link")?.checked),
                  reminder_tone: document.getElementById("ap-rem-tone")?.value || "warm_professional",
                }),
              });
              closeApRem();
              await loadAppointmentsTracker();
              showSaved("24x7 Automated Meet Reminders updated.");
            } catch (err) {
              showError((err && err.message) || "Could not save reminder settings.");
            }
          });
        });
      }
      if (document.getElementById("ap-rem-run-now")) {
        document.getElementById("ap-rem-run-now").addEventListener("click", async () => {
          const btn = document.getElementById("ap-rem-run-now");
          await withBusyBtn(btn, "Checking...", async () => {
            try {
              const res = await casesApiFetch("/api/v1/crm/appointments/reminders/run-now", { method: "POST" });
              await loadAppointmentsTracker();
              const infoEl = document.getElementById("ap-rem-sweep-info");
              if (infoEl && res?.note) infoEl.textContent = `Active 24x7 · ${res.note}`;
              showSaved(res?.note || "Reminder check completed.");
            } catch (err) {
              showError((err && err.message) || "Could not run reminder sweep right now.");
            }
          });
        });
      }

      apSection.addEventListener("click", async (ev) => {
        const openSetBtn = ev.target.closest(".js-ap-open-settings");
        if (openSetBtn) {
          openApSettingsModal();
          return;
        }
        const expRemBtn = ev.target.closest(".js-ap-rem-expand");
        if (expRemBtn) {
          const id = String(expRemBtn.getAttribute("data-ap-id") || "");
          if (id) {
            if (apExpandedReminders.has(id)) apExpandedReminders.delete(id);
            else apExpandedReminders.add(id);
            renderAppointmentsTracker();
          }
          return;
        }
        const remBtn = ev.target.closest(".js-ap-remind");
        if (remBtn) {
          const id = remBtn.getAttribute("data-ap-id");
          const row = (apState.rows || []).find((r) => r.appointment_id === id);
          if (row) apOpenReminderPreview(row);
          return;
        }
        const shBtn = ev.target.closest(".js-ap-share");
        if (shBtn) {
          const id = shBtn.getAttribute("data-ap-id");
          const row = (apState.rows || []).find((r) => r.appointment_id === id);
          if (row) apOpenSharePreview(row);
          return;
        }
        const edBtn = ev.target.closest(".js-ap-edit");
        if (edBtn) {
          const id = edBtn.getAttribute("data-ap-id");
          const row = (apState.rows || []).find((r) => r.appointment_id === id);
          if (row) openBkModal(row);
          return;
        }
        const cmpBtn = ev.target.closest(".js-ap-complete");
        if (cmpBtn) {
          const id = cmpBtn.getAttribute("data-ap-id");
          await casesApiFetch(`/api/v1/crm/appointments/${encodeURIComponent(id)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: "completed", notify_channel: "none" }),
          })
            .then(() => {
              showSaved("Appointment marked completed.");
              return loadAppointmentsTracker();
            })
            .catch((e) => showError((e && e.message) || "Could not update status."));
          return;
        }
        const ldBtn = ev.target.closest(".js-ap-create-lead");
        if (ldBtn) {
          const id = ldBtn.getAttribute("data-ap-id");
          await withBusyBtn(ldBtn, "Saving...", async () => {
            try {
              const res = await casesApiFetch(`/api/v1/crm/appointments/${encodeURIComponent(id)}/create-lead`, {
                method: "POST",
              });
              showSaved(`CRM Lead linked (${res?.lead_code || "Saved"}).`);
              await loadAppointmentsTracker();
            } catch (e) {
              showError((e && e.message) || "Could not create CRM Lead.");
            }
          });
          return;
        }
        const momBtn = ev.target.closest(".js-ap-mom");
        if (momBtn) {
          const id = momBtn.getAttribute("data-ap-id");
          const row = (apState.rows || []).find((x) => x.appointment_id === id);
          if (row) apOpenMomModal({ row });
        }
      });

      // Zero-Cost Minutes of Meeting (MoM) Modal Wiring
      const momModal = document.getElementById("ap-mom-modal");
      const closeMomModal = () => {
        if (apMomRecState.recorder && apMomRecState.recorder.state === "recording") {
          try { apMomRecState.recorder.stop(); } catch (_e) {}
        }
        if (apMomRecState.timer) clearInterval(apMomRecState.timer);
        if (momModal) momModal.hidden = true;
      };
      if (document.getElementById("ap-mom-new-btn")) {
        document.getElementById("ap-mom-new-btn").addEventListener("click", () => apOpenMomModal({}));
      }
      if (document.getElementById("ap-mom-close")) {
        document.getElementById("ap-mom-close").addEventListener("click", closeMomModal);
      }

      // MoM input mode tabs (Upload | Paste | Record Voice)
      const momTabs = document.getElementById("ap-mom-input-tabs");
      if (momTabs) {
        momTabs.addEventListener("click", (ev) => {
          const tb = ev.target.closest("[data-mom-tab]");
          if (!tb) return;
          apSwitchMomInputTab(tb.getAttribute("data-mom-tab"));
        });
      }

      if (document.getElementById("ap-mom-saved-select")) {
        document.getElementById("ap-mom-saved-select").addEventListener("change", (ev) => {
          const mid = ev.target.value;
          const m = (apState.moms || []).find((x) => x.mom_id === mid);
          if (!m) {
            apOpenMomModal({});
            return;
          }
          document.getElementById("ap-mom-id").value = m.mom_id || "";
          document.getElementById("ap-mom-appt-id").value = m.appointment_id || "";
          document.getElementById("ap-mom-lead-id").value = m.lead_id ? String(m.lead_id) : "";
          document.getElementById("ap-mom-title-in").value = m.title || "";
          document.getElementById("ap-mom-name-in").value = m.attendee_name || "";
          document.getElementById("ap-mom-phone-in").value = m.attendee_phone || "";
          document.getElementById("ap-mom-email-in").value = m.attendee_email || "";
          if (document.getElementById("ap-mom-raw")) document.getElementById("ap-mom-raw").value = m.raw_notes || "";
          apPopulateMomResult(m);
        });
      }

      // File Upload + Drag & Drop
      const momFileEl = document.getElementById("ap-mom-file");
      const momDropEl = document.getElementById("ap-mom-dropzone");
      const momFileLbl = document.getElementById("ap-mom-file-lbl");
      const momClearFileBtn = document.getElementById("ap-mom-clear-file");
      const updateMomFileBadge = (fileObj) => {
        if (!momFileLbl) return;
        if (fileObj) {
          momFileLbl.textContent = `${fileObj.name} (${Math.max(1, Math.round(fileObj.size / 1024))} KB)`;
          momFileLbl.hidden = false;
          if (momClearFileBtn) momClearFileBtn.hidden = false;
        } else {
          momFileLbl.hidden = true;
          if (momClearFileBtn) momClearFileBtn.hidden = true;
        }
      };
      if (momClearFileBtn && momFileEl) {
        momClearFileBtn.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          momFileEl.value = "";
          updateMomFileBadge(null);
        });
      }
      if (momFileEl) {
        momFileEl.addEventListener("change", () => updateMomFileBadge(momFileEl.files && momFileEl.files[0]));
      }
      if (momDropEl && momFileEl) {
        ["dragenter", "dragover"].forEach((evtName) => {
          momDropEl.addEventListener(evtName, (e) => { e.preventDefault(); momDropEl.classList.add("is-dragover"); });
        });
        ["dragleave", "drop"].forEach((evtName) => {
          momDropEl.addEventListener(evtName, (e) => { e.preventDefault(); momDropEl.classList.remove("is-dragover"); });
        });
        momDropEl.addEventListener("drop", (e) => {
          const files = e.dataTransfer?.files;
          if (files && files.length) {
            momFileEl.files = files;
            updateMomFileBadge(files[0]);
          }
        });
      }

      // Built-in Voice Summary Recorder -> Whisper Transcription
      const momRecBtn = document.getElementById("ap-mom-rec-btn");
      const momRecSt = document.getElementById("ap-mom-rec-status");
      if (momRecBtn) {
        momRecBtn.addEventListener("click", async () => {
          if (apMomRecState.recorder && apMomRecState.recorder.state === "recording") {
            apMomRecState.recorder.stop();
            return;
          }
          if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            showError("Browser mic recording is not supported here. Upload an audio file or paste notes instead.");
            return;
          }
          try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            const recorder = new MediaRecorder(stream);
            apMomRecState = { recorder, chunks: [], timer: null, startedAt: Date.now() };
            recorder.ondataavailable = (ev) => {
              if (ev.data && ev.data.size > 0) apMomRecState.chunks.push(ev.data);
            };
            recorder.onstop = async () => {
              stream.getTracks().forEach((t) => t.stop());
              if (apMomRecState.timer) clearInterval(apMomRecState.timer);
              momRecBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Transcribing...';
              momRecBtn.disabled = true;
              try {
                const blob = new Blob(apMomRecState.chunks, { type: recorder.mimeType || "audio/webm" });
                const fd = new FormData();
                fd.append("file", blob, "meeting-summary.webm");
                const tok = readSavedToken();
                const res = await fetch("/api/v1/crm/voice/transcribe", {
                  method: "POST",
                  headers: tok ? { Authorization: "Bearer " + tok } : {},
                  body: fd,
                });
                const data = await res.json();
                if (!res.ok) throw new Error(data.detail || "Transcription failed.");
                const rawEl = document.getElementById("ap-mom-raw");
                if (rawEl) {
                  rawEl.value = rawEl.value.trim() ? `${rawEl.value.trim()}\n${data.text || ""}` : (data.text || "");
                }
                if (momRecSt) momRecSt.textContent = "Voice note transcribed cleanly! Click 'Generate AI MoM & Sync CRM' below.";
              } catch (err) {
                showError((err && err.message) || "Voice transcription failed.");
                if (momRecSt) momRecSt.textContent = "Could not transcribe audio. Try pasting notes or uploading an audio file.";
              } finally {
                momRecBtn.disabled = false;
                momRecBtn.innerHTML = '<i class="fas fa-microphone"></i> Start Recording Voice Note';
              }
            };
            recorder.start();
            momRecBtn.innerHTML = '<i class="fas fa-stop-circle"></i> Stop &amp; Transcribe (00:00)';
            apMomRecState.timer = setInterval(() => {
              const sec = Math.floor((Date.now() - apMomRecState.startedAt) / 1000);
              const mm = String(Math.floor(sec / 60)).padStart(2, "0");
              const ss = String(sec % 60).padStart(2, "0");
              momRecBtn.innerHTML = `<i class="fas fa-stop-circle"></i> Stop &amp; Transcribe (${mm}:${ss})`;
            }, 1000);
            if (momRecSt) momRecSt.textContent = "Recording live... Speak your key discussion points, commitments, asks & next date.";
          } catch (_err) {
            showError("Microphone permission denied. Allow mic access or paste/upload notes instead.");
          }
        });
      }

      // Generate AI MoM + Auto-Sync CRM Lead & Activity (Live SSE Progress Stream)
      if (document.getElementById("ap-mom-gen-btn")) {
        const genBtn = document.getElementById("ap-mom-gen-btn");
        genBtn.addEventListener("click", () =>
          withBusyBtn(genBtn, "Generating...", async () => {
            apUpdateMomProgress({
              visible: true,
              state: "syncing",
              pct: 12,
              title: "Starting AI Minutes of Meeting Engine...",
              detail: "Uploading notes / transcript and preparing AI prompt...",
              step: "extract",
            });
            try {
              const fd = new FormData();
              const fObj = momFileEl?.files && momFileEl.files[0];
              if (fObj) fd.append("file", fObj);
              fd.append("raw_notes", (document.getElementById("ap-mom-raw")?.value || "").trim());
              fd.append("appointment_id", document.getElementById("ap-mom-appt-id")?.value || "");
              fd.append("lead_id", document.getElementById("ap-mom-lead-id")?.value || "");
              fd.append("title", (document.getElementById("ap-mom-title-in")?.value || "").trim());
              fd.append("attendee_name", (document.getElementById("ap-mom-name-in")?.value || "").trim());
              fd.append("attendee_phone", (document.getElementById("ap-mom-phone-in")?.value || "").trim());
              fd.append("attendee_email", (document.getElementById("ap-mom-email-in")?.value || "").trim());
              fd.append("auto_convert_lead", document.getElementById("ap-mom-auto-lead")?.checked ? "true" : "false");
              fd.append("push_tasks", document.getElementById("ap-mom-auto-tasks")?.checked ? "true" : "false");
              fd.append("mark_completed", "true");

              const tok = readSavedToken();
              let resp = await fetch("/api/v1/crm/appointments/mom/generate-stream", {
                method: "POST",
                headers: tok ? { Authorization: "Bearer " + tok } : {},
                body: fd,
              });
              let generatedMom = null;
              let streamErr = "";
              if (resp.status === 404 || resp.status === 405) {
                apUpdateMomProgress({
                  visible: true,
                  state: "syncing",
                  pct: 55,
                  title: "Generating AI Minutes of Meeting...",
                  detail: "AI formatting Discussion, Give, Ask, Action Items & Next Date...",
                  step: "format",
                });
                const fb = await fetch("/api/v1/crm/appointments/mom/generate", {
                  method: "POST",
                  headers: tok ? { Authorization: "Bearer " + tok } : {},
                  body: fd,
                });
                const fbData = await fb.json().catch(() => ({}));
                if (!fb.ok) throw new Error(fbData.detail || "Could not format Minutes of Meeting.");
                generatedMom = fbData.mom || null;
              } else {
                if (!resp.ok || !resp.body) {
                  const errD = await resp.json().catch(() => ({}));
                  throw new Error(errD.detail || "Could not format Minutes of Meeting.");
                }

                const reader = resp.body.getReader();
                const dec = new TextDecoder();
                let buf = "";

                while (true) {
                  const { value, done } = await reader.read();
                  if (done) break;
                  buf += dec.decode(value, { stream: true });
                  const frames = buf.split("\n\n");
                  buf = frames.pop() || "";
                  for (const frame of frames) {
                    const dataLine = frame.split("\n").find((l) => l.startsWith("data: "));
                    if (!dataLine) continue;
                    try {
                      const ev = JSON.parse(dataLine.slice(6));
                      if (ev.type === "progress") {
                        apUpdateMomProgress({
                          visible: true,
                          state: "syncing",
                          pct: ev.progress || 40,
                          title: "Generating AI Minutes of Meeting...",
                          detail: ev.label || "Processing...",
                          step: ev.step || "format",
                        });
                      } else if (ev.type === "error") {
                        streamErr = ev.message || "Could not generate MoM.";
                      } else if (ev.type === "done") {
                        generatedMom = ev.mom || null;
                      }
                    } catch (_e) {}
                  }
                }
              }

              if (streamErr) throw new Error(streamErr);
              if (!generatedMom) throw new Error("No structured MoM returned by server.");

              apUpdateMomProgress({
                visible: true,
                state: "done",
                pct: 100,
                title: "Minutes of Meeting Ready & Synced!",
                detail: generatedMom.lead_code
                  ? `Synced to CRM Lead ${generatedMom.lead_code} · Review & send below`
                  : "Structured 5-part MoM generated · Review & send below",
                step: "done",
              });
              apPopulateMomResult(generatedMom);
              await loadAppointmentsTracker();
              showSaved("Minutes of Meeting generated & synced to CRM!");
              const resEl = document.getElementById("ap-mom-result-wrap");
              if (resEl && resEl.scrollIntoView) {
                resEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
              }
            } catch (err) {
              apUpdateMomProgress({
                visible: true,
                state: "error",
                pct: 100,
                title: "MoM Generation Needs Attention",
                detail: (err && err.message) || "Failed to generate Minutes of Meeting.",
                step: "extract",
              });
              showError((err && err.message) || "Failed to generate Minutes of Meeting.");
            }
          })
        );
      }

      // Send Channel Selector Pills (Both | WhatsApp | Email)
      const momSendPills = document.getElementById("ap-mom-send-ch-pills");
      if (momSendPills) {
        momSendPills.addEventListener("click", (ev) => {
          const btn = ev.target.closest("[data-mom-ch]");
          if (!btn) return;
          apSetMomSendChannel(btn.getAttribute("data-mom-ch") || "both");
        });
      }

      if (document.getElementById("ap-mom-wa-preview")) {
        document.getElementById("ap-mom-wa-preview").addEventListener("input", () => { apMomManualMsgEdit.wa = true; });
      }
      if (document.getElementById("ap-mom-em-preview")) {
        document.getElementById("ap-mom-em-preview").addEventListener("input", () => { apMomManualMsgEdit.em = true; });
      }

      async function apPersistMomEdits({ forceRegenMessages = false } = {}) {
        const momId = document.getElementById("ap-mom-id")?.value;
        if (!momId) return null;
        const payload = {
          discussion: document.getElementById("ap-mom-discussion")?.value || "",
          give: document.getElementById("ap-mom-give")?.value || "",
          ask: document.getElementById("ap-mom-ask")?.value || "",
          action_items: apParseActionItemsLines(document.getElementById("ap-mom-actions-txt")?.value || ""),
          next_date: document.getElementById("ap-mom-next-date")?.value || "",
          next_date_label: document.getElementById("ap-mom-next-label")?.value || "",
          regenerate_messages: forceRegenMessages || (!apMomManualMsgEdit.wa && !apMomManualMsgEdit.em),
        };
        if (apMomManualMsgEdit.wa && !forceRegenMessages) {
          payload.whatsapp_message = document.getElementById("ap-mom-wa-preview")?.value || "";
        }
        if (apMomManualMsgEdit.em && !forceRegenMessages) {
          payload.email_subject = document.getElementById("ap-mom-em-subj")?.value || "";
          payload.email_body = document.getElementById("ap-mom-em-preview")?.value || "";
        }
        const res = await casesApiFetch(`/api/v1/crm/appointments/mom/${encodeURIComponent(momId)}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (res?.mom) apPopulateMomResult(res.mom);
        return res?.mom || null;
      }

      if (document.getElementById("ap-mom-regen-msg-btn")) {
        const regBtn = document.getElementById("ap-mom-regen-msg-btn");
        regBtn.addEventListener("click", () => {
          withBusyBtn(regBtn, "Refreshing...", async () => {
            try {
              await apPersistMomEdits({ forceRegenMessages: true });
              showSaved("WhatsApp & Email previews refreshed from your edited MoM fields.");
            } catch (err) {
              showError((err && err.message) || "Could not refresh preview.");
            }
          });
        });
      }

      // Save MoM Edits & Re-Sync CRM
      if (document.getElementById("ap-mom-save-btn")) {
        const svBtn = document.getElementById("ap-mom-save-btn");
        svBtn.addEventListener("click", () => {
          if (!document.getElementById("ap-mom-id")?.value) return;
          withBusyBtn(svBtn, "Saving...", async () => {
            try {
              await apPersistMomEdits();
              await loadAppointmentsTracker();
              showSaved("MoM edits saved & re-synced to CRM.");
            } catch (err) {
              showError((err && err.message) || "Could not save MoM edits.");
            }
          });
        });
      }

      // Push Extracted Action Items -> CRM Tasks
      if (document.getElementById("ap-mom-push-tasks-btn")) {
        const tskBtn = document.getElementById("ap-mom-push-tasks-btn");
        tskBtn.addEventListener("click", () => {
          const momId = document.getElementById("ap-mom-id")?.value;
          if (!momId) return;
          withBusyBtn(tskBtn, "Creating Tasks...", async () => {
            try {
              await apPersistMomEdits();
              const res = await casesApiFetch(`/api/v1/crm/appointments/mom/${encodeURIComponent(momId)}/push-tasks`, {
                method: "POST",
              });
              showSaved(`Created ${res?.created_count || 0} CRM Task(s) from MoM Action Items.`);
            } catch (err) {
              showError((err && err.message) || "Could not push Action Items to CRM Tasks.");
            }
          });
        });
      }

      // Schedule Follow-Up 1-2-1 directly from MoM Next Date
      if (document.getElementById("ap-mom-book-next-btn")) {
        document.getElementById("ap-mom-book-next-btn").addEventListener("click", () => {
          const nextIso = (document.getElementById("ap-mom-next-date")?.value || "").trim();
          const curMom = apCurrentMom || {};
          closeMomModal();
          openBkModal(null);
          if (document.getElementById("ap-f-name")) document.getElementById("ap-f-name").value = document.getElementById("ap-mom-name-in")?.value || curMom.attendee_name || "";
          if (document.getElementById("ap-f-phone")) document.getElementById("ap-f-phone").value = document.getElementById("ap-mom-phone-in")?.value || curMom.attendee_phone || "";
          if (document.getElementById("ap-f-email")) document.getElementById("ap-f-email").value = document.getElementById("ap-mom-email-in")?.value || curMom.attendee_email || "";
          if (document.getElementById("ap-f-company")) document.getElementById("ap-f-company").value = curMom.attendee_company || "";
          if (document.getElementById("ap-f-title")) document.getElementById("ap-f-title").value = `Follow-Up: ${curMom.title || "1-2-1 Review"}`;
          if (nextIso && document.getElementById("ap-f-when")) document.getElementById("ap-f-when").value = `${nextIso}T11:00`;
        });
      }

      // Confirm & Send MoM to Customer (WhatsApp + Email Stream)
      if (document.getElementById("ap-mom-send-btn")) {
        document.getElementById("ap-mom-send-btn").addEventListener("click", async () => {
          const momId = document.getElementById("ap-mom-id")?.value;
          if (!momId) return;
          const ch = document.getElementById("ap-mom-send-ch")?.value || "both";
          const recName = (document.getElementById("ap-mom-name-in")?.value || apCurrentMom?.attendee_name || "Customer").trim();
          const phone = (document.getElementById("ap-mom-send-phone")?.value || document.getElementById("ap-mom-phone-in")?.value || apCurrentMom?.attendee_phone || "").trim();
          const email = (document.getElementById("ap-mom-send-email")?.value || document.getElementById("ap-mom-email-in")?.value || apCurrentMom?.attendee_email || "").trim();
          closeMomModal();
          await runCrmDeliveryStream({
            mode: "appointment",
            itemId: apCurrentMom?.lead_id || 0,
            url: `/api/v1/crm/appointments/mom/${encodeURIComponent(momId)}/send-stream`,
            payload: {
              channel: ch,
              recipient_name: recName,
              recipient_phone: phone,
              recipient_email: email,
              whatsapp_message: document.getElementById("ap-mom-wa-preview")?.value || "",
              email_subject: document.getElementById("ap-mom-em-subj")?.value || "",
              email_body: document.getElementById("ap-mom-em-preview")?.value || "",
            },
            modalTitle: ch === "both" ? "Sending MoM via WhatsApp & Email" : (ch === "email" ? "Sending MoM via Email / Gmail" : "Sending MoM via WhatsApp"),
            modalSub: `To ${recName}`,
            initialStepLabel: "Verifying safety guardrails, channels & sending formatted Minutes of Meeting...",
            recipientFallback: ch === "email" ? email : (phone || email),
            onDelivered: () => loadAppointmentsTracker(),
          });
        });
      }
    }

    /* ==== 30-SECOND WEEKLY PRESENTATION STUDIO ==== */
    const pitchState = {
      profiles: [],
      history: [],
      orgContext: {},
      angles: {},
      tones: {},
      currentWeek: "",
      activePitchId: "",
      archiveView: "table",
      filter: "all",
      memberFilter: "all",
      angleFilter: "all",
      search: "",
      page: 1,
      pageSize: 10,
      targetSeconds: 30,
      timerLeft: 30,
      timerHandle: null,
      audioCtx: null,
      audioSource: null,
      audioEl: null,
      audioUrl: "",
      bound: false,
    };

    async function pitchApi(path, opts = {}) {
      const headers = { ...(opts.headers || {}) };
      const tok = readSavedToken();
      if (tok) headers.Authorization = "Bearer " + tok;
      if (opts.body && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
      const res = await fetch(`/api/v1/crm/pitch${path}`, {
        method: opts.method || "GET",
        headers,
        body: opts.body,
      });
      if (!res.ok) {
        let detail = `Request failed (${res.status})`;
        try {
          const data = await res.json();
          detail = data.detail || data.message || detail;
        } catch (_e) {}
        throw new Error(detail);
      }
      return res.json();
    }

    function pitchComputeMetrics(text, targetSec) {
      const words = (String(text || "").trim().match(/\S+/g) || []).length;
      const est = Math.round((words / 2.5) * 10) / 10;
      const sec = Number(targetSec || 30) || 30;
      let status = "ideal";
      let label = `Ideal ${sec}s Pace`;
      let pillCls = "crm-pill is-ok";
      if (!words) {
        status = "empty";
        label = "Ready to Draft";
        pillCls = "crm-pill";
      } else if (est > sec + 6) {
        status = "too_long";
        label = `Tighten (~${Math.round(est - sec)}s over)`;
        pillCls = "crm-pill is-warn";
      } else if (est < Math.max(12, sec - 10)) {
        status = "too_short";
        label = "Short — Add Proof";
        pillCls = "crm-pill is-info";
      }
      return { words, est, status, label, pillCls };
    }

    function updatePitchStageMetrics() {
      const editor = document.getElementById("pitch-script-editor");
      const targetEl = document.getElementById("pitch-seconds");
      const targetSec = Number(targetEl?.value || pitchState.targetSeconds || 30);
      const m = pitchComputeMetrics(editor?.value || "", targetSec);
      const wEl = document.getElementById("pitch-word-count");
      const sEl = document.getElementById("pitch-est-sec");
      const fEl = document.getElementById("pitch-fit-pill");
      if (wEl) wEl.textContent = String(m.words);
      if (sEl) sEl.textContent = `${m.est.toFixed(1)}s`;
      if (fEl) {
        fEl.className = m.pillCls;
        fEl.textContent = m.label;
      }
    }

    function stopPitchAudio() {
      if (pitchState.audioSource) {
        try {
          pitchState.audioSource.onended = null;
          pitchState.audioSource.stop();
        } catch (_e) {}
        pitchState.audioSource = null;
      }
      if (pitchState.audioEl) {
        try {
          pitchState.audioEl.pause();
        } catch (_e) {}
        pitchState.audioEl = null;
      }
      if (pitchState.audioUrl) {
        try {
          URL.revokeObjectURL(pitchState.audioUrl);
        } catch (_e) {}
        pitchState.audioUrl = "";
      }
      if ("speechSynthesis" in window) {
        try {
          window.speechSynthesis.cancel();
        } catch (_e) {}
      }
      const btn = document.getElementById("pitch-speak-btn");
      if (btn) btn.innerHTML = '<i class="fas fa-volume-up"></i> Listen Aloud';
      const st = document.getElementById("pitch-voice-status");
      if (st) st.textContent = "Human Neural Studio Voice";
    }

    function pickBestHumanBrowserVoice(text) {
      if (!("speechSynthesis" in window)) return null;
      const voices = window.speechSynthesis.getVoices() || [];
      if (!voices.length) return null;
      const hasHindi = /[\u0900-\u097F]/.test(String(text || ""));
      const score = (v) => {
        let s = 0;
        const name = String(v.name || "").toLowerCase();
        const lang = String(v.lang || "").toLowerCase();
        if (name.includes("natural") || name.includes("online") || name.includes("neural")) s += 50;
        if (name.includes("google")) s += 30;
        if (name.includes("neerja") || name.includes("prabhat") || name.includes("ava") || name.includes("andrew") || name.includes("swara")) s += 25;
        if (hasHindi && lang.startsWith("hi")) s += 35;
        if (!hasHindi && lang.startsWith("en-in")) s += 20;
        else if (!hasHindi && lang.startsWith("en")) s += 10;
        if (name.includes("david") || name.includes("zira") || name.includes("mark")) s -= 20;
        return s;
      };
      return voices.slice().sort((a, b) => score(b) - score(a))[0] || null;
    }

    function stopPitchTimer(resetToTarget) {
      if (pitchState.timerHandle) {
        clearInterval(pitchState.timerHandle);
        pitchState.timerHandle = null;
      }
      const total = Number(document.getElementById("pitch-seconds")?.value || pitchState.targetSeconds || 30);
      pitchState.targetSeconds = total;
      if (resetToTarget) {
        pitchState.timerLeft = total;
      }
      const disp = document.getElementById("pitch-timer-display");
      const fill = document.getElementById("pitch-timer-fill");
      const btn = document.getElementById("pitch-timer-btn");
      if (disp) {
        disp.textContent = `${pitchState.timerLeft.toFixed(1)}s`;
        disp.classList.remove("is-warn", "is-done");
        if (pitchState.timerLeft <= 0) disp.classList.add("is-done");
        else if (pitchState.timerLeft <= 5) disp.classList.add("is-warn");
      }
      if (fill) {
        const pct = total > 0 ? Math.max(0, Math.min(100, (pitchState.timerLeft / total) * 100)) : 0;
        fill.style.width = `${pct}%`;
      }
      if (btn) {
        btn.innerHTML = '<i class="fas fa-play"></i> Start Rehearsal';
      }
    }

    function renderPitchMembers() {
      const sel = document.getElementById("pitch-member-select");
      if (!sel) return;
      const prev = sel.value;
      const rows = pitchState.profiles || [];
      sel.innerHTML = rows
        .map(
          (p) =>
            `<option value="${escapeHtml(p.member_id)}">${escapeHtml(p.member_name)} — ${escapeHtml(p.profession)}</option>`
        )
        .join("");
      if (prev && rows.some((r) => r.member_id === prev)) {
        sel.value = prev;
      } else if (rows.length) {
        sel.value = rows[0].member_id;
      }
      const mf = document.getElementById("pitch-member-filter");
      if (mf) {
        const curMf = pitchState.memberFilter || "all";
        mf.innerHTML =
          '<option value="all">All Presenters</option>' +
          rows.map((p) => `<option value="${escapeHtml(p.member_id)}">${escapeHtml(p.member_name)}</option>`).join("");
        mf.value = rows.some((r) => r.member_id === curMf) ? curMf : "all";
      }
      applySelectedPitchMember(false);
      const kpiMem = document.getElementById("pitch-kpi-members");
      if (kpiMem) kpiMem.textContent = String(rows.length);
      const heroMem = document.getElementById("pitch-hero-mem-count");
      if (heroMem) heroMem.textContent = String(rows.length);
    }

    function applySelectedPitchMember(forceAsk) {
      const sel = document.getElementById("pitch-member-select");
      const prof = (pitchState.profiles || []).find((p) => p.member_id === sel?.value);
      const delBtn = document.getElementById("pitch-del-member-btn");
      if (delBtn) delBtn.disabled = !prof || prof.member_id === "default";
      const myBtn = document.getElementById("pitch-my-profile-btn");
      if (myBtn) myBtn.classList.toggle("is-active", Boolean(prof && prof.member_id === "default"));
      if (!prof) return;
      const profInput = document.getElementById("pitch-profession");
      const specInput = document.getElementById("pitch-specialty");
      const askInput = document.getElementById("pitch-weekly-ask");
      if (profInput) profInput.value = prof.profession || "";
      if (specInput) specInput.value = prof.specialty || "";
      if (askInput && (forceAsk || !askInput.value.trim()) && prof.ideal_referral) {
        askInput.value = prof.ideal_referral;
      }
    }

    function renderPitchSuggestedAsks() {
      const box = document.getElementById("pitch-suggested-asks");
      if (!box) return;
      const asks = (pitchState.orgContext && pitchState.orgContext.suggested_asks) || [];
      box.innerHTML = asks
        .slice(0, 4)
        .map(
          (ask) =>
            `<button type="button" class="pitch-ask-chip" data-ask-txt="${escapeHtml(ask)}">+ ${escapeHtml(ask)}</button>`
        )
        .join("");
      box.querySelectorAll("[data-ask-txt]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const askEl = document.getElementById("pitch-weekly-ask");
          if (askEl) {
            askEl.value = btn.getAttribute("data-ask-txt") || "";
            askEl.focus();
          }
        });
      });
    }

    function loadPitchIntoStage(pitch) {
      if (!pitch) return;
      pitchState.activePitchId = pitch.pitch_id || "";
      pitchState.targetSeconds = Number(pitch.target_seconds || 30) || 30;
      const secSel = document.getElementById("pitch-seconds");
      if (secSel && ["20", "30", "45", "60"].includes(String(pitchState.targetSeconds))) {
        secSel.value = String(pitchState.targetSeconds);
      }
      const editor = document.getElementById("pitch-script-editor");
      if (editor) editor.value = pitch.script_text || "";

      const angBadge = document.getElementById("pitch-stage-angle-badge");
      if (angBadge) {
        angBadge.textContent = pitch.angle_label || pitch.angle || "Fresh Angle";
        angBadge.hidden = false;
      }
      const wkBadge = document.getElementById("pitch-stage-week-badge");
      if (wkBadge) {
        wkBadge.textContent = pitch.week_label || "This Week";
        wkBadge.hidden = false;
      }
      const subEl = document.getElementById("pitch-stage-sub");
      if (subEl) {
        subEl.textContent = `${pitch.member_name || "Presenter"} · ${pitch.profession || ""} (${pitch.tone_label || pitch.tone || "English"})`;
      }
      const memEl = document.getElementById("pitch-memory-hint");
      if (memEl) {
        const note = pitch.non_repeat_note || pitch.variation_hint || "";
        if (note) {
          memEl.textContent = note;
          memEl.hidden = false;
        } else {
          memEl.hidden = true;
        }
      }

      const favBtn = document.getElementById("pitch-fav-btn");
      if (favBtn) {
        favBtn.disabled = false;
        favBtn.innerHTML = pitch.is_favorite
          ? '<i class="fas fa-star" style="color:#F59E0B;"></i>'
          : '<i class="far fa-star"></i>';
      }

      ["pitch-copy-btn", "pitch-speak-btn", "pitch-save-btn", "pitch-share-em-btn", "pitch-share-wa-btn"].forEach((id) => {
        const b = document.getElementById(id);
        if (b) b.disabled = false;
      });

      stopPitchAudio();
      stopPitchTimer(true);
      updatePitchStageMetrics();
      renderPitchArchive();
    }

    function bindPitchArchiveRowActions(container) {
      if (!container) return;
      container.querySelectorAll(".js-pitch-load").forEach((btn) => {
        btn.addEventListener("click", () => {
          const id = btn.getAttribute("data-id");
          const item = (pitchState.history || []).find((x) => x.pitch_id === id);
          if (item) {
            loadPitchIntoStage(item);
            const profIn = document.getElementById("pitch-profession");
            const askIn = document.getElementById("pitch-weekly-ask");
            const memSel = document.getElementById("pitch-member-select");
            if (memSel && item.member_id && (pitchState.profiles || []).some((p) => p.member_id === item.member_id)) {
              memSel.value = item.member_id;
              const myBtn = document.getElementById("pitch-my-profile-btn");
              if (myBtn) myBtn.classList.toggle("is-active", item.member_id === "default");
            }
            if (profIn && item.profession) profIn.value = item.profession;
            if (askIn && item.weekly_ask) askIn.value = item.weekly_ask;
            document.getElementById("pitch-script-editor")?.scrollIntoView({ behavior: "smooth", block: "center" });
          }
        });
      });

      container.querySelectorAll(".js-pitch-share-row").forEach((btn) => {
        btn.addEventListener("click", () => {
          const id = btn.getAttribute("data-id");
          const item = (pitchState.history || []).find((x) => x.pitch_id === id);
          if (item) {
            loadPitchIntoStage(item);
            openPitchShareModal("whatsapp");
          }
        });
      });

      container.querySelectorAll(".js-pitch-star").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.getAttribute("data-id");
          const item = (pitchState.history || []).find((x) => x.pitch_id === id);
          if (!item) return;
          try {
            const resp = await pitchApi(`/${encodeURIComponent(id)}`, {
              method: "PATCH",
              body: JSON.stringify({ is_favorite: !item.is_favorite }),
            });
            Object.assign(item, resp.pitch || {});
            if (pitchState.activePitchId === id) loadPitchIntoStage(item);
            else renderPitchArchive();
          } catch (err) {
            showError(err.message);
          }
        });
      });

      container.querySelectorAll(".js-pitch-del").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.getAttribute("data-id");
          if (!id) return;
          try {
            await pitchApi(`/${encodeURIComponent(id)}`, { method: "DELETE" });
            pitchState.history = (pitchState.history || []).filter((x) => x.pitch_id !== id);
            if (pitchState.activePitchId === id) {
              pitchState.activePitchId = "";
              if (pitchState.history.length) loadPitchIntoStage(pitchState.history[0]);
              else {
                const ed = document.getElementById("pitch-script-editor");
                if (ed) ed.value = "";
                updatePitchStageMetrics();
              }
            }
            renderPitchArchive();
          } catch (err) {
            showError(err.message);
          }
        });
      });
    }

    function renderPitchArchive() {
      const tableWrap = document.getElementById("pitch-archive-table-wrap");
      const tbody = document.getElementById("pitch-archive-tbody");
      const grid = document.getElementById("pitch-history-grid");
      if (!tbody && !grid) return;

      const rows = pitchState.history || [];
      const curWk = String(pitchState.currentWeek || "");
      const allCnt = document.getElementById("pitch-count-all");
      const favCnt = document.getElementById("pitch-count-fav");
      const wkCnt = document.getElementById("pitch-count-week");
      const kpiTot = document.getElementById("pitch-kpi-total");
      if (allCnt) allCnt.textContent = String(rows.length);
      if (favCnt) favCnt.textContent = String(rows.filter((r) => Boolean(r.is_favorite)).length);
      if (wkCnt) wkCnt.textContent = String(rows.filter((r) => !curWk || r.week_label === curWk).length);
      if (kpiTot) kpiTot.textContent = String(rows.length);

      const q = String(pitchState.search || "").trim().toLowerCase();
      const filtered = rows.filter((r) => {
        if (pitchState.filter === "favorites" && !r.is_favorite) return false;
        if (pitchState.filter === "this_week" && curWk && r.week_label !== curWk) return false;
        if (pitchState.memberFilter !== "all" && r.member_id !== pitchState.memberFilter) return false;
        if (pitchState.angleFilter !== "all" && r.angle !== pitchState.angleFilter) return false;
        if (!q) return true;
        const hay = `${r.member_name || ""} ${r.profession || ""} ${r.weekly_ask || ""} ${r.angle_label || ""} ${r.tone_label || ""} ${r.week_label || ""} ${r.script_text || ""}`.toLowerCase();
        return hay.includes(q);
      });

      const pageSize = Math.max(5, Number(pitchState.pageSize || 10));
      const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
      pitchState.page = Math.max(1, Math.min(totalPages, Number(pitchState.page || 1)));
      const startIdx = (pitchState.page - 1) * pageSize;
      const paged = filtered.slice(startIdx, startIdx + pageSize);

      const sumEl = document.getElementById("pitch-page-summary");
      const numEl = document.getElementById("pitch-page-num");
      const prevBtn = document.getElementById("pitch-page-prev");
      const nextBtn = document.getElementById("pitch-page-next");
      if (sumEl) {
        sumEl.textContent = filtered.length
          ? `Showing ${startIdx + 1}–${startIdx + paged.length} of ${filtered.length} pitch(es)`
          : "Showing 0 pitches";
      }
      if (numEl) numEl.textContent = `Page ${pitchState.page} of ${totalPages}`;
      if (prevBtn) prevBtn.disabled = pitchState.page <= 1;
      if (nextBtn) nextBtn.disabled = pitchState.page >= totalPages;

      const isTable = (pitchState.archiveView || "table") === "table";
      if (tableWrap) tableWrap.hidden = !isTable;
      if (grid) grid.hidden = isTable;

      if (isTable && tbody) {
        if (!paged.length) {
          tbody.innerHTML = `
            <tr>
              <td colspan="7" class="hint" style="padding:26px;text-align:center;">
                ${rows.length ? "No archived pitches match your filters or search." : "No 30-second pitches saved yet. Enter This Week's Ask above and click Generate Fresh 30-Sec Pitch."}
              </td>
            </tr>`;
        } else {
          tbody.innerHTML = paged
            .map((r) => {
              const isActive = r.pitch_id === pitchState.activePitchId;
              const starCls = r.is_favorite ? "fas fa-star" : "far fa-star";
              const starStyle = r.is_favorite ? "color:#F59E0B;" : "";
              const fitCls = r.pacing_color === "success" ? "is-ok" : "is-info";
              return `
                <tr class="${isActive ? "is-active" : ""}" data-pitch-id="${escapeHtml(r.pitch_id)}">
                  <td>
                    <span class="crm-pill">${escapeHtml(r.week_label || "This Week")}</span>
                  </td>
                  <td>
                    <strong>${escapeHtml(r.member_name || "Member")}</strong>
                    <div class="hint" style="margin:2px 0 0;font-size:11.5px;">${escapeHtml(r.profession || "")}</div>
                  </td>
                  <td>
                    <div class="pitch-tbl-ask">${escapeHtml(r.weekly_ask || "General introduction")}</div>
                  </td>
                  <td>
                    <span class="crm-pill is-info">${escapeHtml(r.angle_label || r.angle || "Pitch")}</span>
                    <div class="hint" style="margin:3px 0 0;font-size:11px;">${escapeHtml(r.tone_label || r.tone || "English")}</div>
                  </td>
                  <td>
                    <span class="crm-pill ${fitCls}">${escapeHtml(String(r.word_count || 0))}w · ~${escapeHtml(String(r.estimated_seconds || 0))}s</span>
                  </td>
                  <td>
                    <div class="pitch-tbl-script" title="${escapeHtml(r.script_text || "")}">${escapeHtml(r.script_text || "")}</div>
                  </td>
                  <td>
                    <div class="pitch-tbl-actions">
                      <button type="button" class="secondary-btn ap-btn-sm js-pitch-load" data-id="${escapeHtml(r.pitch_id)}" title="Load into Teleprompter Stage"><i class="fas fa-play"></i> Load</button>
                      <button type="button" class="secondary-btn ap-btn-sm js-pitch-share-row" data-id="${escapeHtml(r.pitch_id)}" title="Share via WhatsApp / Email"><i class="fab fa-whatsapp" style="color:#16A34A;"></i></button>
                      <button type="button" class="secondary-btn ap-btn-sm js-pitch-star" data-id="${escapeHtml(r.pitch_id)}" title="Toggle Star"><i class="${starCls}" style="${starStyle}"></i></button>
                      <button type="button" class="secondary-btn ap-btn-sm js-pitch-del" data-id="${escapeHtml(r.pitch_id)}" title="Delete Pitch"><i class="far fa-trash-alt"></i></button>
                    </div>
                  </td>
                </tr>`;
            })
            .join("");
          bindPitchArchiveRowActions(tbody);
        }
      }

      if (!isTable && grid) {
        if (!paged.length) {
          grid.innerHTML = `
            <div class="empty" style="grid-column:1/-1;padding:28px 16px;">
              ${rows.length ? "No archived pitches match your filter or search." : "No 30-second pitches generated yet. Fill your weekly ask above and click Generate Fresh 30-Sec Pitch."}
            </div>`;
        } else {
          grid.innerHTML = paged
            .map((r) => {
              const isActive = r.pitch_id === pitchState.activePitchId;
              const starCls = r.is_favorite ? "fas fa-star" : "far fa-star";
              const starStyle = r.is_favorite ? "color:#F59E0B;" : "";
              return `
                <article class="pitch-hist-card ${isActive ? "is-active" : ""}" data-pitch-id="${escapeHtml(r.pitch_id)}">
                  <div class="pitch-hist-head">
                    <div>
                      <strong>${escapeHtml(r.member_name || "Member")}</strong>
                      <div class="pitch-hist-meta">${escapeHtml(r.week_label || "This Week")} · ${escapeHtml(String(r.word_count || 0))}w (~${escapeHtml(String(r.estimated_seconds || 0))}s)</div>
                    </div>
                    <span class="crm-pill is-info">${escapeHtml(r.angle_label || r.angle || "Pitch")}</span>
                  </div>
                  <div class="pitch-hist-ask"><strong>Ask:</strong> ${escapeHtml(r.weekly_ask || "General introduction")}</div>
                  <div class="pitch-hist-script">${escapeHtml(r.script_text || "")}</div>
                  <div class="pitch-hist-actions">
                    <button type="button" class="secondary-btn ap-btn-sm js-pitch-load" data-id="${escapeHtml(r.pitch_id)}"><i class="fas fa-play"></i> Load &amp; Rehearse</button>
                    <div style="display:flex;gap:6px;">
                      <button type="button" class="secondary-btn ap-btn-sm js-pitch-share-row" data-id="${escapeHtml(r.pitch_id)}" title="Share"><i class="fab fa-whatsapp" style="color:#16A34A;"></i></button>
                      <button type="button" class="secondary-btn ap-btn-sm js-pitch-star" data-id="${escapeHtml(r.pitch_id)}" title="Toggle Favorite"><i class="${starCls}" style="${starStyle}"></i></button>
                      <button type="button" class="secondary-btn ap-btn-sm js-pitch-del" data-id="${escapeHtml(r.pitch_id)}" title="Delete Pitch"><i class="far fa-trash-alt"></i></button>
                    </div>
                  </div>
                </article>`;
            })
            .join("");
          bindPitchArchiveRowActions(grid);
        }
      }
    }

    function updatePitchProgressCard(ev) {
      const card = document.getElementById("pitch-live-progress");
      const title = document.getElementById("pitch-prog-title");
      const pctEl = document.getElementById("pitch-prog-pct");
      const fill = document.getElementById("pitch-prog-fill");
      const det = document.getElementById("pitch-prog-detail");
      if (!card) return;
      card.hidden = false;
      const pct = Math.max(5, Math.min(100, Number(ev?.progress || 15)));
      if (pctEl) pctEl.textContent = `${pct}%`;
      if (fill) fill.style.width = `${pct}%`;
      if (det && ev?.label) det.textContent = ev.label;
      if (title && ev?.type === "done") title.textContent = "Fresh 30-Sec Pitch Ready!";
      else if (title) title.textContent = "Generating Fresh Weekly Pitch...";

      const rawStep = String(ev?.step || "context");
      const mappedStep = rawStep === "timing" ? "ai_write" : rawStep;
      const order = ["context", "freshness", "ai_write", "done"];
      const activeIdx = order.indexOf(mappedStep);
      card.querySelectorAll("[data-pitch-step]").forEach((pill) => {
        const stepName = pill.getAttribute("data-pitch-step");
        const idx = order.indexOf(stepName);
        pill.classList.remove("is-active", "is-done");
        if (ev?.type === "done" || idx < activeIdx) pill.classList.add("is-done");
        else if (idx === activeIdx) pill.classList.add("is-active");
      });
    }

    function openPitchProfileModal(prof) {
      const modal = document.getElementById("pitch-profile-modal");
      if (!modal) return;
      document.getElementById("pitch-prof-modal-title").textContent = prof ? "Edit Member Profile" : "Add Member Presentation Profile";
      document.getElementById("pitch-pf-id").value = prof?.member_id || "";
      document.getElementById("pitch-pf-name").value = prof?.member_name || "";
      document.getElementById("pitch-pf-company").value = prof?.company_name || "";
      document.getElementById("pitch-pf-profession").value = prof?.profession || "";
      document.getElementById("pitch-pf-specialty").value = prof?.specialty || "";
      document.getElementById("pitch-pf-ideal").value = prof?.ideal_referral || "";
      document.getElementById("pitch-pf-city").value = prof?.city_region || "";
      modal.hidden = false;
    }

    function openPitchShareModal(channel) {
      const modal = document.getElementById("pitch-share-modal");
      const active = (pitchState.history || []).find((p) => p.pitch_id === pitchState.activePitchId);
      const scriptText = document.getElementById("pitch-script-editor")?.value?.trim() || active?.script_text || "";
      if (!modal || !pitchState.activePitchId || !scriptText) return;

      const ch = channel === "email" ? "email" : "whatsapp";
      setPitchShareChannel(ch);
      const subjEl = document.getElementById("pitch-sh-subject");
      const bodyEl = document.getElementById("pitch-sh-body");
      if (subjEl) {
        subjEl.value = `30-Sec Pitch (${active?.week_label || "This Week"}) — ${active?.member_name || "Presenter"}`;
      }
      if (bodyEl) {
        bodyEl.value = `*30-Sec Presentation (${active?.week_label || "This Week"})*\n\n${scriptText}\n\n_(Prepared with Wesal.ai)_`;
      }
      modal.hidden = false;
    }

    function setPitchShareChannel(ch) {
      const isEmail = ch === "email";
      const chInput = document.getElementById("pitch-sh-channel");
      if (chInput) chInput.value = isEmail ? "email" : "whatsapp";
      document.querySelectorAll("#pitch-sh-ch-pills [data-pitch-sh-ch]").forEach((b) => {
        b.classList.toggle("is-active", b.getAttribute("data-pitch-sh-ch") === (isEmail ? "email" : "whatsapp"));
      });
      const recLbl = document.getElementById("pitch-sh-rec-label");
      const recIn = document.getElementById("pitch-sh-recipient");
      const subjWrap = document.getElementById("pitch-sh-subj-wrap");
      const sendBtn = document.getElementById("pitch-sh-send-btn");
      if (recLbl) recLbl.innerHTML = isEmail ? 'Recipient Email Address <span class="crm-field-req">*</span>' : 'WhatsApp Mobile Number <span class="crm-field-req">*</span>';
      if (recIn) {
        recIn.type = isEmail ? "email" : "text";
        recIn.placeholder = isEmail ? "partner@company.com" : "+91 98250 11223";
      }
      if (subjWrap) subjWrap.hidden = !isEmail;
      if (sendBtn) {
        sendBtn.className = isEmail ? "fu-wa-send-btn is-lg is-theme-email" : "fu-wa-send-btn is-lg is-theme-whatsapp";
        sendBtn.innerHTML = isEmail
          ? '<i class="far fa-envelope"></i> Confirm &amp; Send via Email'
          : '<i class="fab fa-whatsapp"></i> Confirm &amp; Send via WhatsApp';
      }
    }

    function bindPitchWorkspaceEvents() {
      if (pitchState.bound) return;
      pitchState.bound = true;

      document.getElementById("pitch-refresh-btn")?.addEventListener("click", () => loadPitchWorkspace());
      document.getElementById("pitch-member-select")?.addEventListener("change", () => applySelectedPitchMember());
      document.getElementById("pitch-add-member-btn")?.addEventListener("click", () => openPitchProfileModal(null));
      document.getElementById("pitch-edit-member-btn")?.addEventListener("click", () => {
        const selId = document.getElementById("pitch-member-select")?.value;
        const prof = (pitchState.profiles || []).find((p) => p.member_id === selId);
        if (prof) openPitchProfileModal(prof);
      });
      document.getElementById("pitch-del-member-btn")?.addEventListener("click", async () => {
        const selId = document.getElementById("pitch-member-select")?.value;
        if (!selId || selId === "default") return;
        try {
          await pitchApi(`/profiles/${encodeURIComponent(selId)}`, { method: "DELETE" });
          pitchState.profiles = (pitchState.profiles || []).filter((p) => p.member_id !== selId);
          renderPitchMembers();
        } catch (err) {
          showError(err.message);
        }
      });

      document.getElementById("pitch-prof-close")?.addEventListener("click", () => {
        document.getElementById("pitch-profile-modal").hidden = true;
      });
      document.getElementById("pitch-pf-cancel")?.addEventListener("click", () => {
        document.getElementById("pitch-profile-modal").hidden = true;
      });
      document.getElementById("pitch-prof-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const saveBtn = document.getElementById("pitch-pf-save");
        if (saveBtn) saveBtn.disabled = true;
        try {
          const payload = {
            member_id: document.getElementById("pitch-pf-id").value.trim(),
            member_name: document.getElementById("pitch-pf-name").value.trim(),
            company_name: document.getElementById("pitch-pf-company").value.trim(),
            profession: document.getElementById("pitch-pf-profession").value.trim(),
            specialty: document.getElementById("pitch-pf-specialty").value.trim(),
            ideal_referral: document.getElementById("pitch-pf-ideal").value.trim(),
            city_region: document.getElementById("pitch-pf-city").value.trim(),
          };
          const resp = await pitchApi("/profiles", { method: "POST", body: JSON.stringify(payload) });
          const saved = resp.profile;
          const idx = (pitchState.profiles || []).findIndex((p) => p.member_id === saved.member_id);
          if (idx >= 0) pitchState.profiles[idx] = saved;
          else pitchState.profiles.push(saved);
          renderPitchMembers();
          const sel = document.getElementById("pitch-member-select");
          if (sel) sel.value = saved.member_id;
          applySelectedPitchMember();
          document.getElementById("pitch-profile-modal").hidden = true;
        } catch (err) {
          showError(err.message);
        } finally {
          if (saveBtn) saveBtn.disabled = false;
        }
      });

      document.getElementById("pitch-gen-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const genBtn = document.getElementById("pitch-generate-btn");
        if (genBtn) genBtn.disabled = true;
        const selId = document.getElementById("pitch-member-select")?.value || "default";
        const profObj = (pitchState.profiles || []).find((p) => p.member_id === selId);
        const payload = {
          member_id: selId,
          member_name: profObj?.member_name || "",
          company_name: profObj?.company_name || "",
          profession: document.getElementById("pitch-profession")?.value.trim() || "",
          specialty: document.getElementById("pitch-specialty")?.value.trim() || "",
          weekly_ask: document.getElementById("pitch-weekly-ask")?.value.trim() || "",
          recent_win: document.getElementById("pitch-recent-win")?.value.trim() || "",
          angle: document.getElementById("pitch-angle")?.value || "auto",
          tone: document.getElementById("pitch-tone")?.value || "crisp_english",
          target_seconds: Number(document.getElementById("pitch-seconds")?.value || 30),
        };
        updatePitchProgressCard({ step: "context", progress: 15, label: "Loading CRM & presenter context..." });

        try {
          const headers = { "Content-Type": "application/json" };
          const tok = readSavedToken();
          if (tok) headers.Authorization = "Bearer " + tok;
          const res = await fetch("/api/v1/crm/pitch/generate-stream", {
            method: "POST",
            headers,
            body: JSON.stringify(payload),
          });
          if (!res.ok) {
            const errJson = await res.json().catch(() => ({}));
            throw new Error(errJson.detail || `Generation failed (${res.status})`);
          }
          const ct = (res.headers.get("content-type") || "").toLowerCase();
          if (ct.includes("text/event-stream") && res.body) {
            const reader = res.body.getReader();
            const decoder = new TextDecoder("utf-8");
            let buf = "";
            let finalPitch = null;
            while (true) {
              const { value, done } = await reader.read();
              if (done) break;
              buf += decoder.decode(value, { stream: true });
              const lines = buf.split("\n");
              buf = lines.pop() || "";
              for (const raw of lines) {
                const ln = raw.trim();
                if (!ln.startsWith("data:")) continue;
                try {
                  const ev = JSON.parse(ln.slice(5).trim());
                  if (ev.type === "error") throw new Error(ev.message || "Pitch generation failed.");
                  updatePitchProgressCard(ev);
                  if (ev.type === "done" && ev.pitch) finalPitch = ev.pitch;
                } catch (parseErr) {
                  if (parseErr.message && !parseErr.message.includes("JSON")) throw parseErr;
                }
              }
            }
            if (finalPitch) {
              pitchState.history = [finalPitch, ...(pitchState.history || []).filter((x) => x.pitch_id !== finalPitch.pitch_id)];
              loadPitchIntoStage(finalPitch);
            }
          } else {
            const data = await res.json();
            if (data.pitch) {
              updatePitchProgressCard({ type: "done", step: "done", progress: 100, label: "Ready!" });
              pitchState.history = [data.pitch, ...(pitchState.history || [])];
              loadPitchIntoStage(data.pitch);
            }
          }
        } catch (err) {
          showError(err.message);
          const card = document.getElementById("pitch-live-progress");
          if (card) card.hidden = true;
        } finally {
          if (genBtn) genBtn.disabled = false;
        }
      });

      document.getElementById("pitch-script-editor")?.addEventListener("input", () => updatePitchStageMetrics());
      document.getElementById("pitch-seconds")?.addEventListener("change", () => {
        stopPitchTimer(true);
        updatePitchStageMetrics();
      });
      document.getElementById("pitch-font-btn")?.addEventListener("click", () => {
        document.getElementById("pitch-script-editor")?.classList.toggle("is-large");
      });

      document.getElementById("pitch-tts-voice")?.addEventListener("change", (e) => {
        const chosen = String(e.target?.value || "coral").toLowerCase();
        const safeVoice = ["coral", "alloy", "sage", "verse"].includes(chosen) ? chosen : "coral";
        const avatar = document.getElementById("pitch-voice-avatar");
        if (avatar) avatar.src = `/assets/img/voices/${safeVoice}.png`;
      });

      document.getElementById("pitch-copy-btn")?.addEventListener("click", async () => {
        const txt = document.getElementById("pitch-script-editor")?.value || "";
        if (!txt) return;
        try {
          await navigator.clipboard.writeText(txt);
          const btn = document.getElementById("pitch-copy-btn");
          if (btn) {
            btn.innerHTML = '<i class="fas fa-check"></i> Copied';
            setTimeout(() => {
              btn.innerHTML = '<i class="far fa-copy"></i> Copy Script';
            }, 1500);
          }
        } catch (_e) {}
      });

      document.getElementById("pitch-save-btn")?.addEventListener("click", async () => {
        if (!pitchState.activePitchId) return;
        const saveBtn = document.getElementById("pitch-save-btn");
        if (saveBtn) saveBtn.disabled = true;
        try {
          const resp = await pitchApi(`/${encodeURIComponent(pitchState.activePitchId)}`, {
            method: "PATCH",
            body: JSON.stringify({
              script_text: document.getElementById("pitch-script-editor")?.value || "",
              weekly_ask: document.getElementById("pitch-weekly-ask")?.value || "",
            }),
          });
          if (resp.pitch) {
            const idx = (pitchState.history || []).findIndex((x) => x.pitch_id === resp.pitch.pitch_id);
            if (idx >= 0) pitchState.history[idx] = resp.pitch;
            loadPitchIntoStage(resp.pitch);
          }
        } catch (err) {
          showError(err.message);
        } finally {
          if (saveBtn) saveBtn.disabled = false;
        }
      });

      document.getElementById("pitch-fav-btn")?.addEventListener("click", async () => {
        const item = (pitchState.history || []).find((x) => x.pitch_id === pitchState.activePitchId);
        if (!item) return;
        try {
          const resp = await pitchApi(`/${encodeURIComponent(item.pitch_id)}`, {
            method: "PATCH",
            body: JSON.stringify({ is_favorite: !item.is_favorite }),
          });
          if (resp.pitch) {
            Object.assign(item, resp.pitch);
            loadPitchIntoStage(item);
          }
        } catch (err) {
          showError(err.message);
        }
      });

      document.getElementById("pitch-timer-btn")?.addEventListener("click", () => {
        if (pitchState.timerHandle) {
          stopPitchTimer(false);
          return;
        }
        const total = Number(document.getElementById("pitch-seconds")?.value || pitchState.targetSeconds || 30);
        if (pitchState.timerLeft <= 0) pitchState.timerLeft = total;
        const btn = document.getElementById("pitch-timer-btn");
        if (btn) btn.innerHTML = '<i class="fas fa-pause"></i> Pause';
        pitchState.timerHandle = setInterval(() => {
          pitchState.timerLeft = Math.max(0, Math.round((pitchState.timerLeft - 0.1) * 10) / 10);
          const disp = document.getElementById("pitch-timer-display");
          const fill = document.getElementById("pitch-timer-fill");
          if (disp) {
            disp.textContent = pitchState.timerLeft <= 0 ? "0.0s · Done!" : `${pitchState.timerLeft.toFixed(1)}s`;
            disp.classList.remove("is-warn", "is-done");
            if (pitchState.timerLeft <= 0) disp.classList.add("is-done");
            else if (pitchState.timerLeft <= 5) disp.classList.add("is-warn");
          }
          if (fill) {
            fill.style.width = `${total > 0 ? Math.max(0, (pitchState.timerLeft / total) * 100) : 0}%`;
          }
          if (pitchState.timerLeft <= 0) stopPitchTimer(false);
        }, 100);
      });

      document.getElementById("pitch-timer-reset")?.addEventListener("click", () => stopPitchTimer(true));

      document.getElementById("pitch-speak-btn")?.addEventListener("click", async () => {
        if (pitchState.audioSource || pitchState.audioEl || (window.speechSynthesis && window.speechSynthesis.speaking)) {
          stopPitchAudio();
          return;
        }
        const text = document.getElementById("pitch-script-editor")?.value?.trim() || "";
        const id = pitchState.activePitchId;
        if (!text || !id) return;
        const btn = document.getElementById("pitch-speak-btn");
        const st = document.getElementById("pitch-voice-status");
        if (btn) btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Preparing Voice...';
        if (st) st.textContent = "Generating human neural audio...";
        try {
          const headers = { "Content-Type": "application/json" };
          const tok = readSavedToken();
          if (tok) headers.Authorization = "Bearer " + tok;
          const voice = document.getElementById("pitch-tts-voice")?.value || "coral";
          const res = await fetch(`/api/v1/crm/pitch/${encodeURIComponent(id)}/speak`, {
            method: "POST",
            headers,
            body: JSON.stringify({ text, voice }),
          });
          if (!res.ok) throw new Error("Neural TTS unavailable");
          const buf = await res.arrayBuffer();
          if (!buf.byteLength) throw new Error("Empty audio buffer");
          const Ctx = window.AudioContext || window.webkitAudioContext;
          if (Ctx) {
            if (!pitchState.audioCtx) pitchState.audioCtx = new Ctx();
            if (pitchState.audioCtx.state === "suspended") {
              await pitchState.audioCtx.resume();
            }
            const decoded = await pitchState.audioCtx.decodeAudioData(buf.slice(0));
            const src = pitchState.audioCtx.createBufferSource();
            src.buffer = decoded;
            src.connect(pitchState.audioCtx.destination);
            pitchState.audioSource = src;
            src.onended = () => {
              if (pitchState.audioSource === src) stopPitchAudio();
            };
            if (btn) btn.innerHTML = '<i class="fas fa-stop"></i> Stop Audio';
            if (st) st.textContent = `Playing ${voice.toUpperCase()} Studio Voice...`;
            src.start(0);
            return;
          }
          const blob = new Blob([buf], { type: "audio/mpeg" });
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          pitchState.audioUrl = url;
          pitchState.audioEl = audio;
          audio.onended = () => stopPitchAudio();
          audio.onerror = () => stopPitchAudio();
          if (btn) btn.innerHTML = '<i class="fas fa-stop"></i> Stop Audio';
          if (st) st.textContent = `Playing ${voice.toUpperCase()} Studio Voice...`;
          await audio.play();
        } catch (_err) {
          if ("speechSynthesis" in window) {
            const u = new SpeechSynthesisUtterance(text);
            const bestVoice = pickBestHumanBrowserVoice(text);
            if (bestVoice) u.voice = bestVoice;
            u.lang = /[\u0900-\u097F]/.test(text) ? "hi-IN" : "en-IN";
            u.rate = 0.98;
            u.onstart = () => {
              if (btn) btn.innerHTML = '<i class="fas fa-stop"></i> Stop Audio';
              if (st) st.textContent = bestVoice ? `Browser Voice (${bestVoice.name})` : "Browser Voice Fallback";
            };
            u.onend = () => stopPitchAudio();
            u.onerror = () => stopPitchAudio();
            window.speechSynthesis.speak(u);
          } else {
            stopPitchAudio();
          }
        }
      });

      document.getElementById("pitch-share-wa-btn")?.addEventListener("click", () => openPitchShareModal("whatsapp"));
      document.getElementById("pitch-share-em-btn")?.addEventListener("click", () => openPitchShareModal("email"));
      document.getElementById("pitch-sh-close")?.addEventListener("click", () => {
        document.getElementById("pitch-share-modal").hidden = true;
      });
      document.getElementById("pitch-sh-cancel")?.addEventListener("click", () => {
        document.getElementById("pitch-share-modal").hidden = true;
      });
      document.querySelectorAll("#pitch-sh-ch-pills [data-pitch-sh-ch]").forEach((btn) => {
        btn.addEventListener("click", () => setPitchShareChannel(btn.getAttribute("data-pitch-sh-ch")));
      });
      document.getElementById("pitch-sh-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!pitchState.activePitchId) return;
        const ch = document.getElementById("pitch-sh-channel")?.value || "whatsapp";
        const recipient = document.getElementById("pitch-sh-recipient")?.value.trim() || "";
        const recName = document.getElementById("pitch-sh-name")?.value.trim() || "Partner";
        const subject = document.getElementById("pitch-sh-subject")?.value.trim() || "";
        const body = document.getElementById("pitch-sh-body")?.value.trim() || "";
        document.getElementById("pitch-share-modal").hidden = true;
        await runCrmDeliveryStream({
          mode: ch === "email" ? "email" : "whatsapp",
          itemId: `pitch_${pitchState.activePitchId}`,
          url: `/api/v1/crm/pitch/${encodeURIComponent(pitchState.activePitchId)}/share-stream`,
          payload: {
            channel: ch,
            recipient,
            recipient_name: recName,
            subject,
            body,
          },
          modalTitle: ch === "email" ? "Sending 30-Sec Pitch via Email" : "Sending 30-Sec Pitch via WhatsApp",
          modalSub: `To ${recName}`,
          initialStepLabel: "Verifying safety guardrails & connected CRM channel...",
          recipientFallback: recipient,
        });
      });

      document.getElementById("pitch-my-profile-btn")?.addEventListener("click", () => {
        const sel = document.getElementById("pitch-member-select");
        if (!sel) return;
        const myProf = (pitchState.profiles || []).find((p) => p.member_id === "default") || (pitchState.profiles || [])[0];
        if (myProf) {
          sel.value = myProf.member_id;
          applySelectedPitchMember(true);
        }
      });

      document.querySelectorAll("#pitch-view-switcher [data-pitch-view]").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.querySelectorAll("#pitch-view-switcher [data-pitch-view]").forEach((b) => {
            b.classList.remove("is-active");
            b.setAttribute("aria-selected", "false");
          });
          btn.classList.add("is-active");
          btn.setAttribute("aria-selected", "true");
          pitchState.archiveView = btn.getAttribute("data-pitch-view") || "table";
          renderPitchArchive();
        });
      });

      document.querySelectorAll("#pitch-archive-filters [data-pitch-filter]").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.querySelectorAll("#pitch-archive-filters [data-pitch-filter]").forEach((b) => b.classList.remove("on"));
          btn.classList.add("on");
          pitchState.filter = btn.getAttribute("data-pitch-filter") || "all";
          pitchState.page = 1;
          renderPitchArchive();
        });
      });
      document.getElementById("pitch-member-filter")?.addEventListener("change", (e) => {
        pitchState.memberFilter = e.target.value || "all";
        pitchState.page = 1;
        renderPitchArchive();
      });
      document.getElementById("pitch-angle-filter")?.addEventListener("change", (e) => {
        pitchState.angleFilter = e.target.value || "all";
        pitchState.page = 1;
        renderPitchArchive();
      });
      document.getElementById("pitch-history-search")?.addEventListener("input", (e) => {
        pitchState.search = e.target.value || "";
        pitchState.page = 1;
        renderPitchArchive();
      });
      document.getElementById("pitch-page-size")?.addEventListener("change", (e) => {
        pitchState.pageSize = Number(e.target.value || 10) || 10;
        pitchState.page = 1;
        renderPitchArchive();
      });
      document.getElementById("pitch-page-prev")?.addEventListener("click", () => {
        if (pitchState.page > 1) {
          pitchState.page -= 1;
          renderPitchArchive();
        }
      });
      document.getElementById("pitch-page-next")?.addEventListener("click", () => {
        pitchState.page += 1;
        renderPitchArchive();
      });
    }

    async function loadPitchWorkspace() {
      bindPitchWorkspaceEvents();
      try {
        const data = await pitchApi("/workspace");
        pitchState.profiles = data.profiles || [];
        pitchState.history = data.history || [];
        pitchState.orgContext = data.org_context || {};
        pitchState.angles = data.angles || {};
        pitchState.tones = data.tones || {};
        pitchState.currentWeek = data.current_week || "";

        const wkEl = document.getElementById("pitch-kpi-week");
        if (wkEl && data.current_week) wkEl.textContent = data.current_week;
        const heroWk = document.getElementById("pitch-hero-week");
        if (heroWk && data.current_week) heroWk.textContent = data.current_week;
        const badge = document.getElementById("pitch-org-badge");
        if (badge && pitchState.orgContext.industry) {
          badge.textContent = pitchState.orgContext.industry;
        }

        renderPitchMembers();
        renderPitchSuggestedAsks();
        if (!pitchState.activePitchId && pitchState.history.length) {
          loadPitchIntoStage(pitchState.history[0]);
        } else {
          renderPitchArchive();
        }
      } catch (err) {
        showError(err.message);
      }
    }

    /* ==== REFERRALS, TRAINING TRACKER & SUNDAY REPORTS ==== */
    const repState = {
      data: null,
      activeTab: "sunday",
      activeReportId: "",
      sunPage: 1,
      sunPageSize: 10,
      refView: "table",
      refDir: "all",
      refStage: "all",
      refSearch: "",
      refPage: 1,
      refPageSize: 10,
      scFilter: "all",
      scSearch: "",
      scPage: 1,
      scPageSize: 10,
      trnFilter: "all",
      trnSearch: "",
      trnPage: 1,
      trnPageSize: 10,
      bound: false,
    };

    function crmInitials(name) {
      const parts = String(name || "W").trim().split(/\s+/).filter(Boolean);
      return ((parts[0] || "W")[0] + (parts[1] ? parts[1][0] : "")).toUpperCase();
    }

    async function repApi(path, opts = {}) {
      const headers = { ...(opts.headers || {}) };
      const tok = readSavedToken();
      if (tok) headers.Authorization = "Bearer " + tok;
      if (opts.body && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
      const res = await fetch(`/api/v1/crm/reports${path}`, {
        method: opts.method || "GET",
        headers,
        body: opts.body,
      });
      if (!res.ok) {
        let detail = `Request failed (${res.status})`;
        try {
          const d = await res.json();
          detail = d.detail || d.message || detail;
        } catch (_e) {}
        throw new Error(detail);
      }
      return res.json();
    }

    function fmtInr(n) {
      const val = Math.round(Number(n || 0));
      return "₹" + val.toLocaleString("en-IN");
    }

    function updateRepProgressCard(ev) {
      const card = document.getElementById("rep-sunday-progress");
      const title = document.getElementById("rep-prog-title");
      const pctEl = document.getElementById("rep-prog-pct");
      const fill = document.getElementById("rep-prog-fill");
      const det = document.getElementById("rep-prog-detail");
      if (!card) return;
      card.hidden = false;
      const pct = Math.max(10, Math.min(100, Number(ev?.progress || 20)));
      if (pctEl) pctEl.textContent = `${pct}%`;
      if (fill) fill.style.width = `${pct}%`;
      if (det && ev?.label) det.textContent = ev.label;
      if (title) {
        title.textContent = ev?.type === "done" ? "Sunday Executive Report Ready!" : "Compiling Sunday Weekly Executive Report...";
      }
      const order = ["collect", "referrals", "ai_summarize", "done"];
      const activeIdx = order.indexOf(String(ev?.step || "collect"));
      card.querySelectorAll("[data-rep-step]").forEach((pill) => {
        const idx = order.indexOf(pill.getAttribute("data-rep-step"));
        pill.classList.remove("is-active", "is-done");
        if (ev?.type === "done" || idx < activeIdx) pill.classList.add("is-done");
        else if (idx === activeIdx) pill.classList.add("is-active");
      });
    }

    function loadSundayReportIntoView(rep) {
      if (!rep) return;
      repState.activeReportId = rep.report_id || "";
      const pre = document.getElementById("rep-sunday-pre");
      const hiBox = document.getElementById("rep-sunday-highlights");
      const wkBadge = document.getElementById("rep-sunday-week-badge");
      const srcBadge = document.getElementById("rep-sunday-source-badge");
      if (pre) pre.textContent = rep.summary_text || "";
      if (wkBadge) {
        wkBadge.textContent = rep.week_label || "This Week";
        wkBadge.hidden = false;
      }
      if (srcBadge) {
        srcBadge.textContent = rep.triggered_by === "sunday_scheduler" ? "Auto Sunday Run" : "Generated On-Demand";
        srcBadge.hidden = false;
      }
      if (hiBox) {
        const bullets = Array.isArray(rep.ai_highlights) ? rep.ai_highlights : [];
        hiBox.innerHTML = bullets
          .map((b) => `<div class="rep-highlight-item"><i class="fas fa-check-circle"></i><span>${escapeHtml(b)}</span></div>`)
          .join("");
      }
      ["rep-sunday-copy-btn", "rep-sunday-print-btn", "rep-sunday-em-btn", "rep-sunday-wa-btn"].forEach((id) => {
        const b = document.getElementById(id);
        if (b) b.disabled = false;
      });
    }

    function renderSundayHistory() {
      const tbody = document.getElementById("rep-sunday-history-body");
      const pagEl = document.getElementById("rep-sunday-pagination");
      if (!tbody) return;
      const rows = (repState.data && repState.data.sunday_reports) || [];
      const pageSize = Math.max(5, Number(repState.sunPageSize || 10));
      const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
      repState.sunPage = Math.max(1, Math.min(totalPages, Number(repState.sunPage || 1)));
      const start = (repState.sunPage - 1) * pageSize;
      const paged = rows.slice(start, start + pageSize);

      if (!paged.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="hint" style="padding:24px;text-align:center;">No Sunday reports saved yet. Click Generate Sunday Summary Now above.</td></tr>';
        renderPagerInto(pagEl, { total: 0 });
        return;
      }
      tbody.innerHTML = paged
        .map((r) => {
          const sn = r.snapshot || {};
          const trig = r.triggered_by === "sunday_scheduler" ? '<span class="crm-pill is-ok">Auto Sunday</span>' : '<span class="crm-pill is-info">Manual Run</span>';
          const isCur = r.report_id === repState.activeReportId;
          return `
            <tr class="${isCur ? "is-active" : ""}">
              <td><strong>${escapeHtml(r.week_label || "")}</strong></td>
              <td>${trig}</td>
              <td>${escapeHtml(String(sn.meetings_total || 0))} total &middot; ${escapeHtml(String(sn.one_on_one_count || 0))} 1-2-1s</td>
              <td><strong>${escapeHtml(String(sn.referrals_given || 0))}</strong> G / <strong>${escapeHtml(String(sn.referrals_received || 0))}</strong> R</td>
              <td><strong>${escapeHtml(fmtInr(sn.total_tracked_revenue || 0))}</strong></td>
              <td>${escapeHtml(String(r.created_at || "").slice(0, 10))}</td>
              <td style="text-align:right;">
                <div class="pitch-tbl-actions" style="justify-content:flex-end;">
                  <button type="button" class="crm-ent-icon-btn js-rep-open" data-id="${escapeHtml(r.report_id)}" title="View Summary"><i class="fas fa-eye"></i></button>
                  <button type="button" class="crm-ent-icon-btn is-wa js-rep-share-row" data-id="${escapeHtml(r.report_id)}" title="Share via WhatsApp / Email"><i class="fab fa-whatsapp"></i></button>
                  <button type="button" class="crm-ent-icon-btn is-danger js-rep-del" data-id="${escapeHtml(r.report_id)}" title="Delete Report"><i class="far fa-trash-alt"></i></button>
                </div>
              </td>
            </tr>`;
        })
        .join("");

      renderPagerInto(pagEl, {
        total: rows.length,
        page: repState.sunPage,
        pageSize,
        totalPages,
        unitLabel: "Sunday reports",
        sizeOptions: [10, 25, 50],
        onPage: (next) => { repState.sunPage = next; renderSundayHistory(); },
        onSize: (sz) => { repState.sunPageSize = sz; repState.sunPage = 1; renderSundayHistory(); },
      });

      tbody.querySelectorAll(".js-rep-open").forEach((b) => {
        b.addEventListener("click", () => {
          const found = rows.find((x) => x.report_id === b.getAttribute("data-id"));
          if (found) {
            loadSundayReportIntoView(found);
            renderSundayHistory();
          }
        });
      });

      tbody.querySelectorAll(".js-rep-share-row").forEach((b) => {
        b.addEventListener("click", () => {
          const found = rows.find((x) => x.report_id === b.getAttribute("data-id"));
          if (found) {
            loadSundayReportIntoView(found);
            openRepShareModal("whatsapp");
          }
        });
      });

      tbody.querySelectorAll(".js-rep-del").forEach((b) => {
        b.addEventListener("click", async () => {
          const rid = b.getAttribute("data-id");
          try {
            await repApi(`/sunday-summary/${encodeURIComponent(rid)}`, { method: "DELETE" });
            if (repState.activeReportId === rid) repState.activeReportId = "";
            await loadReferralReportingWorkspace();
          } catch (err) {
            showError(err.message);
          }
        });
      });
    }

    function populateRepDatalists() {
      const mList = document.getElementById("rep-member-datalist");
      const pList = document.getElementById("rep-partner-datalist");
      const sc = (repState.data && repState.data.scorecard) || [];
      const refs = (repState.data && repState.data.referrals) || [];
      if (mList) {
        const names = Array.from(new Set(sc.map((m) => m.member_name).filter(Boolean)));
        mList.innerHTML = names.map((n) => `<option value="${escapeHtml(n)}"></option>`).join("");
      }
      if (pList) {
        const pNames = Array.from(new Set(refs.map((r) => r.partner_name).filter(Boolean)));
        pList.innerHTML = pNames.map((n) => `<option value="${escapeHtml(n)}"></option>`).join("");
      }
    }

    function openReferralModal(existing, prefillMember) {
      populateRepDatalists();
      document.getElementById("rep-ref-modal-title").textContent = existing ? "Edit Referral Entry" : "Log Business Referral";
      document.getElementById("rep-rf-id").value = existing ? (existing.ref_id || "") : "";
      document.getElementById("rep-rf-dir").value = existing ? (existing.direction || "given") : "given";
      document.getElementById("rep-rf-member").value = existing ? (existing.member_name || "") : (prefillMember || (activeAccount && activeAccount.name) || "");
      document.getElementById("rep-rf-partner").value = existing ? (existing.partner_name || "") : "";
      document.getElementById("rep-rf-group").value = existing ? (existing.group_tag || "BNI / Partner") : "BNI / Partner";
      document.getElementById("rep-rf-prospect").value = existing ? (existing.prospect_name || "") : "";
      document.getElementById("rep-rf-company").value = existing ? (existing.prospect_company || "") : "";
      document.getElementById("rep-rf-val").value = existing ? String(existing.deal_value || 0) : "0";
      document.getElementById("rep-rf-stage").value = existing ? (existing.stage || "pending") : "pending";
      document.getElementById("rep-rf-lead").value = existing ? (existing.lead_code || "") : "";
      document.getElementById("rep-rf-notes").value = existing ? (existing.notes || "") : "";
      document.getElementById("rep-ref-modal").hidden = false;
    }

    function openTrainingModal(existing, prefillMember) {
      populateRepDatalists();
      const todayIso = new Date().toISOString().slice(0, 10);
      document.getElementById("rep-trn-modal-title").textContent = existing ? "Edit Training Record" : "Log Training & Attendance";
      document.getElementById("rep-tr-id").value = existing ? (existing.training_id || "") : "";
      document.getElementById("rep-tr-title").value = existing ? (existing.title || "") : "";
      document.getElementById("rep-tr-member").value = existing ? (existing.member_name || "") : (prefillMember || (activeAccount && activeAccount.name) || "");
      document.getElementById("rep-tr-status").value = existing ? (existing.attendance_status || "attended") : "attended";
      document.getElementById("rep-tr-date").value = existing ? (existing.scheduled_date || todayIso) : todayIso;
      document.getElementById("rep-tr-cat").value = existing ? (existing.category || "MSP / Networking") : "MSP / Networking";
      document.getElementById("rep-tr-mins").value = existing ? String(existing.duration_mins || 60) : "60";
      document.getElementById("rep-tr-notes").value = existing ? (existing.notes || "") : "";
      document.getElementById("rep-trn-modal").hidden = false;
    }

    function renderReferralsSheet() {
      const rows = (repState.data && repState.data.referrals) || [];
      const tbody = document.getElementById("rep-ref-tbody");
      const cards = document.getElementById("rep-ref-cards");
      const wrap = document.getElementById("rep-ref-table-wrap");
      if (!tbody && !cards) return;

      document.getElementById("rep-tab-ref-cnt") && (document.getElementById("rep-tab-ref-cnt").textContent = String(rows.length));
      document.getElementById("rep-ref-cnt-all") && (document.getElementById("rep-ref-cnt-all").textContent = String(rows.length));
      document.getElementById("rep-ref-cnt-given") && (document.getElementById("rep-ref-cnt-given").textContent = String(rows.filter((r) => r.direction === "given").length));
      document.getElementById("rep-ref-cnt-recv") && (document.getElementById("rep-ref-cnt-recv").textContent = String(rows.filter((r) => r.direction === "received").length));

      const q = String(repState.refSearch || "").trim().toLowerCase();
      const filtered = rows.filter((r) => {
        if (repState.refDir !== "all" && r.direction !== repState.refDir) return false;
        if (repState.refStage !== "all" && r.stage !== repState.refStage) return false;
        if (!q) return true;
        const hay = `${r.member_name || ""} ${r.partner_name || ""} ${r.group_tag || ""} ${r.prospect_name || ""} ${r.prospect_company || ""} ${r.lead_code || ""}`.toLowerCase();
        return hay.includes(q);
      });

      const pageSize = Math.max(5, Number(repState.refPageSize || 10));
      const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
      repState.refPage = Math.max(1, Math.min(totalPages, repState.refPage || 1));
      const start = (repState.refPage - 1) * pageSize;
      const paged = filtered.slice(start, start + pageSize);

      renderPagerInto(document.getElementById("rep-ref-pagination"), {
        total: filtered.length,
        page: repState.refPage,
        pageSize,
        totalPages,
        unitLabel: "referrals",
        sizeOptions: [10, 25, 50],
        onPage: (next) => { repState.refPage = next; renderReferralsSheet(); },
        onSize: (sz) => { repState.refPageSize = sz; repState.refPage = 1; renderReferralsSheet(); },
      });

      const isTable = repState.refView === "table";
      if (wrap) wrap.hidden = !isTable;
      if (cards) cards.hidden = isTable;

      if (isTable && tbody) {
        if (!paged.length) {
          tbody.innerHTML = '<tr><td colspan="7" class="hint" style="padding:24px;text-align:center;">No referrals match your filters. Click + Log Referral to add one.</td></tr>';
        } else {
          tbody.innerHTML = paged
            .map((r) => {
              const dirPill = r.direction === "given"
                ? '<span class="crm-pill is-info">Given &uarr;</span>'
                : '<span class="crm-pill is-ok">Received &darr;</span>';
              const srcBadge = r.source === "inbox_auto" ? '<span class="crm-pill" style="font-size:10px;">AI Inbox Auto</span>' : '<span class="crm-pill" style="font-size:10px;">Manual</span>';
              return `
                <tr>
                  <td>
                    <strong>${escapeHtml(r.week_label || "This Week")}</strong>
                    <div style="margin-top:3px;">${srcBadge}</div>
                  </td>
                  <td>${dirPill}</td>
                  <td>
                    <div class="crm-ent-person">
                      <span class="crm-ent-avatar">${escapeHtml(crmInitials(r.partner_name || r.member_name))}</span>
                      <div>
                        <strong>${escapeHtml(r.partner_name || "Partner")}</strong>
                        <div class="hint" style="margin:2px 0 0;font-size:11px;">${escapeHtml(r.member_name || "")} · ${escapeHtml(r.group_tag || "")}</div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <strong>${escapeHtml(r.prospect_name || "Prospect")}</strong>
                    <div class="hint" style="margin:2px 0 0;font-size:11px;">${escapeHtml(r.prospect_company || "")}</div>
                  </td>
                  <td>
                    <strong>${escapeHtml(fmtInr(r.deal_value || 0))}</strong>
                    <div class="hint" style="margin:2px 0 0;font-size:11px;">${escapeHtml(r.lead_code || "No Lead #")}</div>
                  </td>
                  <td>
                    <select class="rep-stage-select js-ref-stage" data-id="${escapeHtml(r.ref_id)}">
                      ${["pending", "contacted", "quoted", "won", "lost"].map((st) => `<option value="${st}" ${r.stage === st ? "selected" : ""}>${escapeHtml(st.toUpperCase())}</option>`).join("")}
                    </select>
                  </td>
                  <td style="text-align:right;">
                    <div class="pitch-tbl-actions" style="justify-content:flex-end;">
                      <button type="button" class="crm-ent-icon-btn js-ref-edit" data-id="${escapeHtml(r.ref_id)}" title="Edit Details / Add Value"><i class="far fa-edit"></i></button>
                      <button type="button" class="crm-ent-icon-btn is-danger js-ref-del" data-id="${escapeHtml(r.ref_id)}" title="Delete Referral"><i class="far fa-trash-alt"></i></button>
                    </div>
                  </td>
                </tr>`;
            })
            .join("");
          tbody.querySelectorAll(".js-ref-stage").forEach((sel) => {
            sel.addEventListener("change", async () => {
              const id = sel.getAttribute("data-id");
              try {
                await repApi(`/referrals/${encodeURIComponent(id)}`, {
                  method: "PATCH",
                  body: JSON.stringify({ stage: sel.value }),
                });
                await loadReferralReportingWorkspace();
              } catch (err) {
                showError(err.message);
                await loadReferralReportingWorkspace();
              }
            });
          });
          tbody.querySelectorAll(".js-ref-edit").forEach((btn) => {
            btn.addEventListener("click", () => {
              const found = rows.find((x) => x.ref_id === btn.getAttribute("data-id"));
              if (found) openReferralModal(found, "");
            });
          });
          tbody.querySelectorAll(".js-ref-del").forEach((btn) => {
            btn.addEventListener("click", async () => {
              const id = btn.getAttribute("data-id");
              try {
                await repApi(`/referrals/${encodeURIComponent(id)}`, { method: "DELETE" });
                await loadReferralReportingWorkspace();
              } catch (err) {
                showError(err.message);
              }
            });
          });
        }
      }

      if (!isTable && cards) {
        cards.innerHTML = paged.length
          ? paged.map((r) => `
              <article class="pitch-hist-card">
                <div class="pitch-hist-head">
                  <strong>${escapeHtml(r.prospect_name || "Prospect")}</strong>
                  <span class="crm-pill ${r.direction === "given" ? "is-info" : "is-ok"}">${escapeHtml(String(r.direction || "").toUpperCase())}</span>
                </div>
                <div class="pitch-hist-meta">${escapeHtml(r.partner_name || "Partner")} · ${escapeHtml(r.group_tag || "")}</div>
                <div class="pitch-hist-ask"><strong>Value:</strong> ${escapeHtml(fmtInr(r.deal_value || 0))} · <strong>Stage:</strong> ${escapeHtml(String(r.stage || "").toUpperCase())}</div>
                <div class="pitch-hist-actions">
                  <button type="button" class="secondary-btn ap-btn-sm js-ref-card-edit" data-id="${escapeHtml(r.ref_id)}"><i class="far fa-edit"></i> Edit</button>
                  <button type="button" class="secondary-btn ap-btn-sm js-ref-card-del" data-id="${escapeHtml(r.ref_id)}"><i class="far fa-trash-alt"></i></button>
                </div>
              </article>`).join("")
          : '<div class="empty" style="grid-column:1/-1;padding:24px;">No referrals match your filters.</div>';
        cards.querySelectorAll(".js-ref-card-edit").forEach((b) => {
          b.addEventListener("click", () => {
            const found = rows.find((x) => x.ref_id === b.getAttribute("data-id"));
            if (found) openReferralModal(found, "");
          });
        });
        cards.querySelectorAll(".js-ref-card-del").forEach((b) => {
          b.addEventListener("click", async () => {
            try {
              await repApi(`/referrals/${encodeURIComponent(b.getAttribute("data-id"))}`, { method: "DELETE" });
              await loadReferralReportingWorkspace();
            } catch (err) { showError(err.message); }
          });
        });
      }
    }

    function renderScorecardAndTrainings() {
      const sc = (repState.data && repState.data.scorecard) || [];
      const inact = (repState.data && repState.data.inactive_members) || [];
      const trns = (repState.data && repState.data.trainings) || [];
      document.getElementById("rep-tab-mem-cnt") && (document.getElementById("rep-tab-mem-cnt").textContent = String(sc.length));

      const alertBox = document.getElementById("rep-inactive-alert");
      if (alertBox) {
        if (inact.length) {
          alertBox.hidden = false;
          alertBox.innerHTML = `<i class="fas fa-exclamation-triangle" style="color:#D97706;"></i><span><strong>Inactive Member Alert (${inact.length}):</strong> ${escapeHtml(inact.map((x) => x.member_name).slice(0, 6).join(", "))} have no recent referrals, 1-2-1 meetings, or training activity.</span>`;
        } else {
          alertBox.hidden = true;
        }
      }

      const scAll = document.getElementById("rep-sc-cnt-all");
      const scInact = document.getElementById("rep-sc-cnt-inact");
      const scRisk = document.getElementById("rep-sc-cnt-risk");
      const scAct = document.getElementById("rep-sc-cnt-act");
      if (scAll) scAll.textContent = String(sc.length);
      if (scInact) scInact.textContent = String(sc.filter((m) => m.activity_status === "Inactive").length);
      if (scRisk) scRisk.textContent = String(sc.filter((m) => m.activity_status === "At Risk").length);
      if (scAct) scAct.textContent = String(sc.filter((m) => m.activity_status === "Active").length);

      const scQ = String(repState.scSearch || "").trim().toLowerCase();
      const filteredSc = sc.filter((m) => {
        if (repState.scFilter !== "all" && m.activity_status !== repState.scFilter) return false;
        if (!scQ) return true;
        return `${m.member_name || ""} ${m.profession_or_company || ""} ${m.role_type || ""}`.toLowerCase().includes(scQ);
      });

      const scSize = Math.max(5, Number(repState.scPageSize || 10));
      const scPages = Math.max(1, Math.ceil(filteredSc.length / scSize));
      repState.scPage = Math.max(1, Math.min(scPages, repState.scPage || 1));
      const scStart = (repState.scPage - 1) * scSize;
      const pagedSc = filteredSc.slice(scStart, scStart + scSize);

      renderPagerInto(document.getElementById("rep-sc-pagination"), {
        total: filteredSc.length,
        page: repState.scPage,
        pageSize: scSize,
        totalPages: scPages,
        unitLabel: "members",
        sizeOptions: [10, 25, 50],
        onPage: (next) => { repState.scPage = next; renderScorecardAndTrainings(); },
        onSize: (sz) => { repState.scPageSize = sz; repState.scPage = 1; renderScorecardAndTrainings(); },
      });

      const scBody = document.getElementById("rep-scorecard-body");
      if (scBody) {
        scBody.innerHTML = pagedSc.length
          ? pagedSc.map((m) => {
              const stCls = m.activity_status === "Inactive" ? "is-danger" : (m.activity_status === "At Risk" ? "is-warn" : "is-ok");
              const inactText = m.days_inactive >= 999 ? "No activity yet" : `${m.days_inactive}d ago`;
              return `
                <tr>
                  <td>
                    <div class="crm-ent-person">
                      <span class="crm-ent-avatar">${escapeHtml(crmInitials(m.member_name))}</span>
                      <div>
                        <strong>${escapeHtml(m.member_name)}</strong>
                        <div class="hint" style="margin:2px 0 0;font-size:11px;">Last active: ${escapeHtml(inactText)}</div>
                      </div>
                    </div>
                  </td>
                  <td>${escapeHtml(m.profession_or_company || m.role_type)}</td>
                  <td><strong>${m.referrals_given}</strong> given &nbsp;/&nbsp; <strong>${m.referrals_received}</strong> recv</td>
                  <td>${m.won_referrals} won · ${escapeHtml(fmtInr(m.referral_revenue))}</td>
                  <td>${m.meetings_1on1} 1-2-1s · ${m.pitches_done} pitches</td>
                  <td>${m.trainings_attended} att &nbsp;/&nbsp; <strong style="color:${m.trainings_missed ? "#DC2626" : "inherit"};">${m.trainings_missed} missed</strong></td>
                  <td><span class="crm-pill ${stCls}">${escapeHtml(m.activity_status)}</span></td>
                  <td style="text-align:right;">
                    <div class="pitch-tbl-actions" style="justify-content:flex-end;">
                      <button type="button" class="secondary-btn ap-btn-sm js-sc-add-ref" data-member="${escapeHtml(m.member_name)}" title="Log Referral for Member">+ Ref</button>
                      <button type="button" class="secondary-btn ap-btn-sm js-sc-add-trn" data-member="${escapeHtml(m.member_name)}" title="Log Training for Member">+ Trn</button>
                    </div>
                  </td>
                </tr>`;
            }).join("")
          : '<tr><td colspan="8" class="hint" style="padding:20px;text-align:center;">No members match this filter.</td></tr>';

        scBody.querySelectorAll(".js-sc-add-ref").forEach((btn) => {
          btn.addEventListener("click", () => openReferralModal(null, btn.getAttribute("data-member") || ""));
        });
        scBody.querySelectorAll(".js-sc-add-trn").forEach((btn) => {
          btn.addEventListener("click", () => openTrainingModal(null, btn.getAttribute("data-member") || ""));
        });
      }

      document.getElementById("rep-trn-cnt-all") && (document.getElementById("rep-trn-cnt-all").textContent = String(trns.length));
      document.getElementById("rep-trn-cnt-missed") && (document.getElementById("rep-trn-cnt-missed").textContent = String(trns.filter((t) => t.attendance_status === "missed").length));
      document.getElementById("rep-trn-cnt-att") && (document.getElementById("rep-trn-cnt-att").textContent = String(trns.filter((t) => t.attendance_status === "attended").length));

      const q = String(repState.trnSearch || "").trim().toLowerCase();
      const filteredTrns = trns.filter((t) => {
        if (repState.trnFilter !== "all" && t.attendance_status !== repState.trnFilter) return false;
        if (!q) return true;
        return `${t.title || ""} ${t.member_name || ""} ${t.category || ""} ${t.trainer_name || ""}`.toLowerCase().includes(q);
      });

      const tSize = Math.max(5, Number(repState.trnPageSize || 10));
      const tPages = Math.max(1, Math.ceil(filteredTrns.length / tSize));
      repState.trnPage = Math.max(1, Math.min(tPages, repState.trnPage || 1));
      const tStart = (repState.trnPage - 1) * tSize;
      const pagedTrns = filteredTrns.slice(tStart, tStart + tSize);

      renderPagerInto(document.getElementById("rep-trn-pagination"), {
        total: filteredTrns.length,
        page: repState.trnPage,
        pageSize: tSize,
        totalPages: tPages,
        unitLabel: "trainings",
        sizeOptions: [10, 25, 50],
        onPage: (next) => { repState.trnPage = next; renderScorecardAndTrainings(); },
        onSize: (sz) => { repState.trnPageSize = sz; repState.trnPage = 1; renderScorecardAndTrainings(); },
      });

      const trnBody = document.getElementById("rep-trn-tbody");
      if (trnBody) {
        trnBody.innerHTML = pagedTrns.length
          ? pagedTrns.map((t) => {
              const stCls = t.attendance_status === "missed" ? "is-danger" : (t.attendance_status === "attended" ? "is-ok" : "is-info");
              const nextSt = t.attendance_status === "missed" ? "attended" : "missed";
              const nextLbl = nextSt === "attended" ? "Mark Attended" : "Mark Missed";
              return `
                <tr>
                  <td><strong>${escapeHtml(t.scheduled_date || "")}</strong></td>
                  <td><strong>${escapeHtml(t.title)}</strong><div class="hint" style="margin:2px 0 0;font-size:11px;">${escapeHtml(t.category || "")} · ${t.duration_mins} min</div></td>
                  <td>
                    <div class="crm-ent-person">
                      <span class="crm-ent-avatar">${escapeHtml(crmInitials(t.member_name))}</span>
                      <span>${escapeHtml(t.member_name)}</span>
                    </div>
                  </td>
                  <td>${Number(t.credits_earned || 0)}</td>
                  <td><span class="crm-pill ${stCls}">${escapeHtml(String(t.attendance_status || "").toUpperCase())}</span></td>
                  <td style="text-align:right;">
                    <div class="pitch-tbl-actions" style="justify-content:flex-end;">
                      <button type="button" class="secondary-btn ap-btn-sm js-trn-toggle" data-id="${escapeHtml(t.training_id)}" data-next="${nextSt}">${nextLbl}</button>
                      <button type="button" class="crm-ent-icon-btn js-trn-edit" data-id="${escapeHtml(t.training_id)}" title="Edit"><i class="far fa-edit"></i></button>
                      <button type="button" class="crm-ent-icon-btn is-danger js-trn-del" data-id="${escapeHtml(t.training_id)}" title="Delete"><i class="far fa-trash-alt"></i></button>
                    </div>
                  </td>
                </tr>`;
            }).join("")
          : '<tr><td colspan="6" class="hint" style="padding:20px;text-align:center;">No training records match this filter. Click + Log Training above.</td></tr>';

        trnBody.querySelectorAll(".js-trn-toggle").forEach((btn) => {
          btn.addEventListener("click", async () => {
            try {
              await repApi(`/trainings/${encodeURIComponent(btn.getAttribute("data-id"))}`, {
                method: "PATCH",
                body: JSON.stringify({ attendance_status: btn.getAttribute("data-next") }),
              });
              await loadReferralReportingWorkspace();
            } catch (err) {
              showError(err.message);
            }
          });
        });
        trnBody.querySelectorAll(".js-trn-edit").forEach((btn) => {
          btn.addEventListener("click", () => {
            const found = trns.find((x) => x.training_id === btn.getAttribute("data-id"));
            if (found) openTrainingModal(found, "");
          });
        });
        trnBody.querySelectorAll(".js-trn-del").forEach((btn) => {
          btn.addEventListener("click", async () => {
            try {
              await repApi(`/trainings/${encodeURIComponent(btn.getAttribute("data-id"))}`, { method: "DELETE" });
              await loadReferralReportingWorkspace();
            } catch (err) {
              showError(err.message);
            }
          });
        });
      }
    }

    function openRepShareModal(ch) {
      const pre = document.getElementById("rep-sunday-pre");
      const text = (pre && pre.textContent ? pre.textContent.trim() : "");
      if (!repState.activeReportId || !text) return;
      const isEm = ch === "email";
      document.getElementById("rep-sh-channel").value = isEm ? "email" : "whatsapp";
      document.querySelectorAll("#rep-sh-ch-pills [data-rep-sh-ch]").forEach((b) => {
        b.classList.toggle("is-active", b.getAttribute("data-rep-sh-ch") === (isEm ? "email" : "whatsapp"));
      });
      document.getElementById("rep-sh-rec-label").innerHTML = isEm ? 'Manager Email <span class="crm-field-req">*</span>' : 'Manager WhatsApp <span class="crm-field-req">*</span>';
      document.getElementById("rep-sh-subj-wrap").hidden = !isEm;
      const cfg = (repState.data && repState.data.settings) || {};
      document.getElementById("rep-sh-name").value = cfg.manager_name || "Manager";
      document.getElementById("rep-sh-recipient").value = isEm ? (cfg.manager_email || "") : (cfg.manager_phone || "");
      document.getElementById("rep-sh-subject").value = `Sunday Weekly Executive Summary (${(repState.data && repState.data.current_week) || "This Week"})`;
      document.getElementById("rep-sh-body").value = text;
      const sendBtn = document.getElementById("rep-sh-send-btn");
      sendBtn.className = isEm ? "fu-wa-send-btn is-lg is-theme-email" : "fu-wa-send-btn is-lg is-theme-whatsapp";
      sendBtn.innerHTML = isEm ? '<i class="far fa-envelope"></i> Confirm &amp; Send via Email' : '<i class="fab fa-whatsapp"></i> Confirm &amp; Send via WhatsApp';
      document.getElementById("rep-share-modal").hidden = false;
    }

    function bindReferralReportingEvents() {
      if (repState.bound) return;
      repState.bound = true;

      document.querySelectorAll("#rep-main-tabs [data-rep-tab]").forEach((tabBtn) => {
        tabBtn.addEventListener("click", () => {
          const target = tabBtn.getAttribute("data-rep-tab") || "sunday";
          repState.activeTab = target;
          document.querySelectorAll("#rep-main-tabs [data-rep-tab]").forEach((b) => {
            b.classList.toggle("is-active", b === tabBtn);
            b.setAttribute("aria-selected", b === tabBtn ? "true" : "false");
          });
          ["sunday", "referrals", "training", "analytics"].forEach((name) => {
            const pane = document.getElementById(`rep-pane-${name}`);
            if (pane) pane.hidden = name !== target;
          });
        });
      });

      document.getElementById("rep-gen-sunday-btn")?.addEventListener("click", async () => {
        const btn = document.getElementById("rep-gen-sunday-btn");
        if (btn) btn.disabled = true;
        updateRepProgressCard({ step: "collect", progress: 20, label: "Collecting live CRM & tracking metrics..." });
        try {
          const headers = { "Content-Type": "application/json" };
          const tok = readSavedToken();
          if (tok) headers.Authorization = "Bearer " + tok;
          const res = await fetch("/api/v1/crm/reports/sunday-summary/generate-stream", { method: "POST", headers });
          if (!res.ok) throw new Error(`Failed (${res.status})`);
          const ct = (res.headers.get("content-type") || "").toLowerCase();
          if (ct.includes("text/event-stream") && res.body) {
            const reader = res.body.getReader();
            const dec = new TextDecoder("utf-8");
            let buf = "";
            let finalRep = null;
            while (true) {
              const { value, done } = await reader.read();
              if (done) break;
              buf += dec.decode(value, { stream: true });
              const lines = buf.split("\n");
              buf = lines.pop() || "";
              for (const ln of lines) {
                const s = ln.trim();
                if (!s.startsWith("data:")) continue;
                try {
                  const ev = JSON.parse(s.slice(5).trim());
                  if (ev.type === "error") throw new Error(ev.message || "Summary error");
                  updateRepProgressCard(ev);
                  if (ev.type === "done" && ev.report) finalRep = ev.report;
                } catch (parseErr) {
                  if (parseErr.message && !parseErr.message.includes("JSON")) throw parseErr;
                }
              }
            }
            if (finalRep) {
              loadSundayReportIntoView(finalRep);
              await loadReferralReportingWorkspace();
            }
          }
        } catch (err) {
          showError(err.message);
        } finally {
          if (btn) btn.disabled = false;
        }
      });

      document.getElementById("rep-sunday-copy-btn")?.addEventListener("click", async () => {
        const t = document.getElementById("rep-sunday-pre")?.textContent || "";
        if (!t) return;
        try {
          await navigator.clipboard.writeText(t);
          showSaved("Sunday Executive Summary copied.");
        } catch (_e) {}
      });
      document.getElementById("rep-sunday-print-btn")?.addEventListener("click", () => {
        window.print();
      });
      document.getElementById("rep-sunday-wa-btn")?.addEventListener("click", () => openRepShareModal("whatsapp"));
      document.getElementById("rep-sunday-em-btn")?.addEventListener("click", () => openRepShareModal("email"));
      document.getElementById("rep-sh-close")?.addEventListener("click", () => { document.getElementById("rep-share-modal").hidden = true; });
      document.getElementById("rep-sh-cancel")?.addEventListener("click", () => { document.getElementById("rep-share-modal").hidden = true; });
      document.querySelectorAll("#rep-sh-ch-pills [data-rep-sh-ch]").forEach((b) => {
        b.addEventListener("click", () => openRepShareModal(b.getAttribute("data-rep-sh-ch")));
      });
      document.getElementById("rep-sh-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!repState.activeReportId) return;
        const ch = document.getElementById("rep-sh-channel").value || "whatsapp";
        const recipient = document.getElementById("rep-sh-recipient").value.trim();
        const recName = document.getElementById("rep-sh-name").value.trim() || "Manager";
        document.getElementById("rep-share-modal").hidden = true;
        await runCrmDeliveryStream({
          mode: ch === "email" ? "email" : "whatsapp",
          itemId: `wrep_${repState.activeReportId}`,
          url: `/api/v1/crm/reports/sunday-summary/${encodeURIComponent(repState.activeReportId)}/share-stream`,
          payload: {
            channel: ch,
            recipient,
            recipient_name: recName,
            subject: document.getElementById("rep-sh-subject").value.trim(),
            body: document.getElementById("rep-sh-body").value.trim(),
          },
          modalTitle: ch === "email" ? "Sending Sunday Report via Email" : "Sending Sunday Report via WhatsApp",
          modalSub: `To ${recName}`,
          initialStepLabel: "Verifying guardrails & sending weekly summary...",
          recipientFallback: recipient,
        });
      });

      document.getElementById("rep-xlsx-btn")?.addEventListener("click", async () => {
        try {
          const headers = {};
          const tok = readSavedToken();
          if (tok) headers.Authorization = "Bearer " + tok;
          const resp = await fetch("/api/v1/crm/reports/export-xlsx", { headers });
          if (!resp.ok) throw new Error("Export failed.");
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "wesal-referrals-training-sunday-report.xlsx";
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
        } catch (err) {
          showError(err.message);
        }
      });

      document.getElementById("rep-log-ref-btn")?.addEventListener("click", () => openReferralModal(null, ""));
      document.getElementById("rep-rf-close")?.addEventListener("click", () => { document.getElementById("rep-ref-modal").hidden = true; });
      document.getElementById("rep-rf-cancel")?.addEventListener("click", () => { document.getElementById("rep-ref-modal").hidden = true; });
      document.getElementById("rep-ref-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const saveBtn = document.getElementById("rep-rf-save");
        const editId = document.getElementById("rep-rf-id")?.value.trim() || "";
        const payload = {
          direction: document.getElementById("rep-rf-dir").value,
          member_name: document.getElementById("rep-rf-member").value.trim(),
          partner_name: document.getElementById("rep-rf-partner").value.trim(),
          group_tag: document.getElementById("rep-rf-group").value.trim(),
          prospect_name: document.getElementById("rep-rf-prospect").value.trim(),
          prospect_company: document.getElementById("rep-rf-company").value.trim(),
          deal_value: Number(document.getElementById("rep-rf-val").value || 0),
          stage: document.getElementById("rep-rf-stage").value,
          lead_code: document.getElementById("rep-rf-lead").value.trim(),
          notes: document.getElementById("rep-rf-notes").value.trim(),
        };
        await withBusyBtn(saveBtn, "Saving...", async () => {
          try {
            if (editId) {
              await repApi(`/referrals/${encodeURIComponent(editId)}`, { method: "PATCH", body: JSON.stringify(payload) });
            } else {
              await repApi("/referrals", { method: "POST", body: JSON.stringify(payload) });
            }
            document.getElementById("rep-ref-modal").hidden = true;
            document.getElementById("rep-ref-form").reset();
            await loadReferralReportingWorkspace();
          } catch (err) {
            showError(err.message);
          }
        });
      });

      document.getElementById("rep-log-trn-btn")?.addEventListener("click", () => openTrainingModal(null, ""));
      document.getElementById("rep-tr-close")?.addEventListener("click", () => { document.getElementById("rep-trn-modal").hidden = true; });
      document.getElementById("rep-tr-cancel")?.addEventListener("click", () => { document.getElementById("rep-trn-modal").hidden = true; });
      document.querySelectorAll(".js-trn-preset").forEach((chip) => {
        chip.addEventListener("click", () => {
          document.getElementById("rep-tr-title").value = chip.getAttribute("data-title") || "";
          document.getElementById("rep-tr-cat").value = chip.getAttribute("data-cat") || "MSP / Networking";
        });
      });
      document.getElementById("rep-trn-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const saveBtn = document.getElementById("rep-tr-save");
        const editId = document.getElementById("rep-tr-id")?.value.trim() || "";
        const payload = {
          title: document.getElementById("rep-tr-title").value.trim(),
          member_name: document.getElementById("rep-tr-member").value.trim(),
          attendance_status: document.getElementById("rep-tr-status").value,
          scheduled_date: document.getElementById("rep-tr-date").value,
          category: document.getElementById("rep-tr-cat").value,
          duration_mins: Number(document.getElementById("rep-tr-mins").value || 60),
          notes: document.getElementById("rep-tr-notes").value.trim(),
        };
        await withBusyBtn(saveBtn, "Saving...", async () => {
          try {
            if (editId) {
              await repApi(`/trainings/${encodeURIComponent(editId)}`, { method: "PATCH", body: JSON.stringify(payload) });
            } else {
              await repApi("/trainings", { method: "POST", body: JSON.stringify(payload) });
            }
            document.getElementById("rep-trn-modal").hidden = true;
            document.getElementById("rep-trn-form").reset();
            await loadReferralReportingWorkspace();
          } catch (err) {
            showError(err.message);
          }
        });
      });

      document.getElementById("rep-settings-btn")?.addEventListener("click", () => {
        const cfg = (repState.data && repState.data.settings) || {};
        document.getElementById("rep-st-enabled").checked = cfg.sunday_auto_enabled !== false;
        document.getElementById("rep-st-hour").value = String(cfg.sunday_hour_local || 20);
        document.getElementById("rep-st-days").value = String(cfg.inactivity_days_threshold || 14);
        document.getElementById("rep-st-mgr-name").value = cfg.manager_name || "";
        document.getElementById("rep-st-mgr-phone").value = cfg.manager_phone || "";
        document.getElementById("rep-st-mgr-email").value = cfg.manager_email || "";
        if (document.getElementById("rep-st-auto-wa")) document.getElementById("rep-st-auto-wa").checked = Boolean(cfg.auto_send_manager_whatsapp);
        if (document.getElementById("rep-st-auto-em")) document.getElementById("rep-st-auto-em").checked = Boolean(cfg.auto_send_manager_email);
        document.getElementById("rep-set-modal").hidden = false;
      });
      document.getElementById("rep-st-close")?.addEventListener("click", () => { document.getElementById("rep-set-modal").hidden = true; });
      document.getElementById("rep-st-cancel")?.addEventListener("click", () => { document.getElementById("rep-set-modal").hidden = true; });
      document.getElementById("rep-set-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const saveBtn = document.getElementById("rep-st-save");
        const autoWa = Boolean(document.getElementById("rep-st-auto-wa")?.checked);
        const autoEm = Boolean(document.getElementById("rep-st-auto-em")?.checked);
        const mgrPhone = document.getElementById("rep-st-mgr-phone").value.trim();
        const mgrEmail = document.getElementById("rep-st-mgr-email").value.trim();
        if (autoWa && !mgrPhone) {
          showError("Please enter Manager WhatsApp number to enable automatic WhatsApp delivery.");
          return;
        }
        if (autoEm && !mgrEmail) {
          showError("Please enter Manager Email address to enable automatic Email delivery.");
          return;
        }
        await withBusyBtn(saveBtn, "Saving...", async () => {
          try {
            await repApi("/settings", {
              method: "POST",
              body: JSON.stringify({
                sunday_auto_enabled: document.getElementById("rep-st-enabled").checked,
                sunday_hour_local: Number(document.getElementById("rep-st-hour").value || 20),
                inactivity_days_threshold: Number(document.getElementById("rep-st-days").value || 14),
                manager_name: document.getElementById("rep-st-mgr-name").value.trim(),
                manager_phone: mgrPhone,
                manager_email: mgrEmail,
                auto_send_manager_whatsapp: autoWa,
                auto_send_manager_email: autoEm,
              }),
            });
            document.getElementById("rep-set-modal").hidden = true;
            await loadReferralReportingWorkspace();
          } catch (err) {
            showError(err.message);
          }
        });
      });

      document.querySelectorAll("#rep-ref-view-switcher [data-ref-view]").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.querySelectorAll("#rep-ref-view-switcher [data-ref-view]").forEach((b) => b.classList.remove("is-active"));
          btn.classList.add("is-active");
          repState.refView = btn.getAttribute("data-ref-view") || "table";
          renderReferralsSheet();
        });
      });
      document.querySelectorAll("#rep-ref-dir-filters [data-ref-dir]").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.querySelectorAll("#rep-ref-dir-filters [data-ref-dir]").forEach((b) => b.classList.remove("on"));
          btn.classList.add("on");
          repState.refDir = btn.getAttribute("data-ref-dir") || "all";
          repState.refPage = 1;
          renderReferralsSheet();
        });
      });
      document.getElementById("rep-ref-stage-filter")?.addEventListener("change", (e) => {
        repState.refStage = e.target.value || "all";
        repState.refPage = 1;
        renderReferralsSheet();
      });
      document.getElementById("rep-ref-search")?.addEventListener("input", (e) => {
        repState.refSearch = e.target.value || "";
        repState.refPage = 1;
        renderReferralsSheet();
      });

      document.querySelectorAll("#rep-sc-filters [data-sc-filter]").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.querySelectorAll("#rep-sc-filters [data-sc-filter]").forEach((b) => b.classList.remove("on"));
          btn.classList.add("on");
          repState.scFilter = btn.getAttribute("data-sc-filter") || "all";
          repState.scPage = 1;
          renderScorecardAndTrainings();
        });
      });
      document.getElementById("rep-sc-search")?.addEventListener("input", (e) => {
        repState.scSearch = e.target.value || "";
        repState.scPage = 1;
        renderScorecardAndTrainings();
      });

      document.querySelectorAll("#rep-trn-filters [data-trn-filter]").forEach((btn) => {
        btn.addEventListener("click", () => {
          document.querySelectorAll("#rep-trn-filters [data-trn-filter]").forEach((b) => b.classList.remove("on"));
          btn.classList.add("on");
          repState.trnFilter = btn.getAttribute("data-trn-filter") || "all";
          repState.trnPage = 1;
          renderScorecardAndTrainings();
        });
      });
      document.getElementById("rep-trn-search")?.addEventListener("input", (e) => {
        repState.trnSearch = e.target.value || "";
        repState.trnPage = 1;
        renderScorecardAndTrainings();
      });
    }

    async function loadReferralReportingWorkspace() {
      bindReferralReportingEvents();
      if (!readSavedToken()) return;
      try {
        const data = await repApi("/workspace");
        repState.data = data;
        const k = data.kpis || {};
        const cfg = data.settings || {};

        if (document.getElementById("rep-hero-week")) document.getElementById("rep-hero-week").textContent = data.current_week || "This Week";
        if (document.getElementById("rep-sunday-pill")) {
          document.getElementById("rep-sunday-pill").textContent = cfg.sunday_auto_enabled ? "Sunday Auto-Summary ON" : "Sunday Auto-Summary Paused";
        }
        if (document.getElementById("rep-hero-sched")) {
          const hr = Number(cfg.sunday_hour_local || 20);
          const lbl = hr >= 12 ? `${hr === 12 ? 12 : hr - 12}:00 PM` : `${hr}:00 AM`;
          document.getElementById("rep-hero-sched").textContent = cfg.sunday_auto_enabled ? `Sundays at ${lbl}` : "Manual Run Only";
        }

        if (document.getElementById("rep-trk-ref-ratio")) document.getElementById("rep-trk-ref-ratio").textContent = `${k.referrals_given || 0} / ${k.referrals_received || 0}`;
        if (document.getElementById("rep-trk-ref-sub")) document.getElementById("rep-trk-ref-sub").textContent = `${k.won_referrals || 0} closed won · ${fmtInr(k.referral_revenue || 0)}`;
        if (document.getElementById("rep-trk-inactive")) document.getElementById("rep-trk-inactive").textContent = `${k.inactive_members_count || 0} / ${k.missed_trainings_count || 0}`;
        if (document.getElementById("rep-trk-inactive-sub")) document.getElementById("rep-trk-inactive-sub").textContent = `${k.inactive_members_count || 0} inactive · ${k.missed_trainings_count || 0} missed trainings`;
        if (document.getElementById("rep-trk-meetings")) document.getElementById("rep-trk-meetings").textContent = `${k.meetings_total || 0} / ${k.followups_pending || 0}`;
        if (document.getElementById("rep-trk-meetings-sub")) document.getElementById("rep-trk-meetings-sub").textContent = `${k.one_on_one_count || 0} 1-2-1s · ${k.followups_pending || 0} follow-ups pending`;
        if (document.getElementById("rep-trk-revenue")) document.getElementById("rep-trk-revenue").textContent = fmtInr(k.total_tracked_revenue || 0);
        if (document.getElementById("rep-trk-revenue-sub")) document.getElementById("rep-trk-revenue-sub").textContent = `${k.crm_pi_count || 0} PIs · ${k.crm_order_count || 0} Sales Orders`;

        if ((data.sunday_reports || []).length) {
          loadSundayReportIntoView(data.sunday_reports[0]);
        } else {
          repState.activeReportId = "";
          const pre = document.getElementById("rep-sunday-pre");
          if (pre) pre.textContent = 'Click "Generate Sunday Summary Now" above to compile your live executive report across all CRM & Wesal modules.';
          const hi = document.getElementById("rep-sunday-highlights");
          if (hi) hi.innerHTML = '<div class="rep-highlight-item"><i class="fas fa-sparkles"></i><span>Click <strong>Generate Sunday Summary Now</strong> above to build this week\'s live bullet highlights.</span></div>';
          ["rep-sunday-copy-btn", "rep-sunday-print-btn", "rep-sunday-em-btn", "rep-sunday-wa-btn"].forEach((id) => {
            const b = document.getElementById(id);
            if (b) b.disabled = true;
          });
        }
        renderSundayHistory();
        renderReferralsSheet();
        renderScorecardAndTrainings();
      } catch (err) {
        showError(err.message);
      }
    }

    // ---- Daily Bhagavad Gita & Consulting Video Studio ----
    var vidState = {
      bound: false,
      logs: [],
      stats: {},
      settings: {},
      shlokas: [],
      consultingTopics: [],
      orgContext: {},
      activeVideoId: "",
      activeCapPlat: "instagram",
      activeMode: "gita",
      replaceVideoId: "",
      filter: "all",
      search: "",
      expandedScripts: new Set(),
      page: 1,
      pageSize: 10,
      timerHandle: null,
      remainingSec: 45,
      targetSeconds: 45,
      audioEl: null,
      audioUrl: "",
      camStream: null,
      camRecorder: null,
      camChunks: [],
      camDownloadUrl: "",
      camTimerHandle: null,
      camSeconds: 0,
    };

    async function vidApi(path, opts = {}) {
      const tok = readSavedToken();
      const headers = { ...(opts.headers || {}), ...(tok ? { Authorization: `Bearer ${tok}` } : {}) };
      if (opts.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
      const res = await fetch(`/api/v1/crm/videos${path}`, { ...opts, headers });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || err.message || `Video Studio error (${res.status})`);
      }
      return res;
    }

    function stopVideoCameraTracks() {
      if (!vidState) return;
      if (vidState.camTimerHandle) {
        clearInterval(vidState.camTimerHandle);
        vidState.camTimerHandle = null;
      }
      if (vidState.camRecorder && vidState.camRecorder.state !== "inactive") {
        try { vidState.camRecorder.stop(); } catch {}
      }
      vidState.camRecorder = null;
      if (vidState.camStream) {
        try {
          vidState.camStream.getTracks().forEach((tr) => tr.stop());
        } catch {}
        vidState.camStream = null;
      }
      const prev = document.getElementById("vid-cam-preview");
      if (prev) prev.srcObject = null;
    }

    function stopVideoAudio() {
      if (vidState.audioEl) {
        try { vidState.audioEl.pause(); } catch {}
        vidState.audioEl = null;
      }
      if (vidState.audioUrl) {
        try { URL.revokeObjectURL(vidState.audioUrl); } catch {}
        vidState.audioUrl = "";
      }
      if (window.speechSynthesis) {
        try { window.speechSynthesis.cancel(); } catch {}
      }
      const btn = document.getElementById("vid-speak-btn");
      if (btn) btn.innerHTML = '<i class="fas fa-volume-up"></i> Listen';
    }

    function stopVideoTimer(reset = false) {
      if (vidState.timerHandle) {
        clearInterval(vidState.timerHandle);
        vidState.timerHandle = null;
      }
      if (reset) {
        vidState.remainingSec = Number(document.getElementById("vid-duration")?.value || vidState.targetSeconds || 45);
      }
      const val = `${Math.max(0, Number(vidState.remainingSec || 0)).toFixed(1)}s`;
      const disp = document.getElementById("vid-timer-display");
      const focClock = document.getElementById("vid-focus-clock");
      const fill = document.getElementById("vid-timer-fill");
      if (disp) disp.textContent = val;
      if (focClock) focClock.textContent = val;
      const tot = Math.max(30, Number(document.getElementById("vid-duration")?.value || 45));
      if (fill) fill.style.width = `${Math.max(0, Math.min(100, (vidState.remainingSec / tot) * 100))}%`;
      const b1 = document.getElementById("vid-timer-btn");
      const b2 = document.getElementById("vid-focus-start-btn");
      if (b1) b1.innerHTML = '<i class="fas fa-play"></i> Practice Timer';
      if (b2) b2.innerHTML = '<i class="fas fa-play"></i> Start Timer';
    }

    function toggleVideoTimer() {
      if (vidState.timerHandle) {
        stopVideoTimer(false);
        return;
      }
      const tot = Math.max(30, Number(document.getElementById("vid-duration")?.value || 45));
      if (vidState.remainingSec <= 0.1 || vidState.remainingSec > tot) vidState.remainingSec = tot;
      const b1 = document.getElementById("vid-timer-btn");
      const b2 = document.getElementById("vid-focus-start-btn");
      if (b1) b1.innerHTML = '<i class="fas fa-pause"></i> Pause';
      if (b2) b2.innerHTML = '<i class="fas fa-pause"></i> Pause';
      vidState.timerHandle = setInterval(() => {
        vidState.remainingSec = Math.max(0, Number((vidState.remainingSec - 0.1).toFixed(1)));
        const val = `${vidState.remainingSec.toFixed(1)}s`;
        const disp = document.getElementById("vid-timer-display");
        const focClock = document.getElementById("vid-focus-clock");
        const fill = document.getElementById("vid-timer-fill");
        if (disp) disp.textContent = val;
        if (focClock) focClock.textContent = val;
        if (fill) fill.style.width = `${Math.max(0, Math.min(100, (vidState.remainingSec / tot) * 100))}%`;
        if (vidState.remainingSec <= 0) stopVideoTimer(false);
      }, 100);
    }

    function computeVidMetrics(text, targetSec) {
      const clean = String(text || "").trim();
      const words = clean ? clean.split(/\s+/).filter(Boolean) : [];
      const wc = words.length;
      const target = Math.max(30, Math.min(60, Number(targetSec || 45)));
      const est = wc ? Math.round(wc / 2.5) : 0;
      const low = Math.max(22, target - 7);
      const high = target + 6;
      if (!wc) return { wc: 0, est: 0, label: "Ready to Draft", cls: "crm-pill" };
      if (est < low) return { wc, est, label: `Too Short (~${est}s · add ~${Math.max(6, Math.round((low - est) * 2.5))} words)`, cls: "crm-pill is-warn" };
      if (est > high) return { wc, est, label: `Slightly Long (~${est}s · trim ~${Math.max(6, Math.round((est - target) * 2.5))} words)`, cls: "crm-pill is-warn" };
      return { wc, est, label: `Spot On (~${est}s for ${target}s Reel/Short)`, cls: "crm-pill is-success" };
    }

    function updateVidStageMetrics() {
      const txt = document.getElementById("vid-script-editor")?.value || "";
      const target = Number(document.getElementById("vid-duration")?.value || vidState.targetSeconds || 45);
      const m = computeVidMetrics(txt, target);
      const wcEl = document.getElementById("vid-word-count");
      const estEl = document.getElementById("vid-est-sec");
      const pill = document.getElementById("vid-fit-pill");
      if (wcEl) wcEl.textContent = String(m.wc);
      if (estEl) estEl.textContent = `${m.est}s`;
      if (pill) {
        pill.textContent = m.label;
        pill.className = m.cls;
      }
      const focusTxt = document.getElementById("vid-focus-text");
      if (focusTxt) focusTxt.textContent = txt || "Generate or type your video script first.";
    }

    function setVideoContentMode(mode) {
      const clean = mode === "consulting" ? "consulting" : "gita";
      vidState.activeMode = clean;
      document.querySelectorAll("#vid-mode-switcher [data-vid-mode]").forEach((btn) => {
        btn.classList.toggle("is-active", btn.getAttribute("data-vid-mode") === clean);
      });
      const gitaBox = document.getElementById("vid-gita-box");
      const consBox = document.getElementById("vid-consulting-box");
      if (gitaBox) gitaBox.hidden = clean === "consulting";
      if (consBox) consBox.hidden = clean !== "consulting";
      const genBtn = document.getElementById("vid-generate-btn");
      if (genBtn) {
        genBtn.innerHTML = clean === "consulting"
          ? '<i class="fas fa-magic"></i> Generate Consulting Script &amp; Captions'
          : '<i class="fas fa-magic"></i> Generate Gita Script &amp; Captions';
      }
    }

    function setReplaceVideoTarget(entry) {
      vidState.replaceVideoId = entry ? String(entry.video_id || "") : "";
      const ban = document.getElementById("vid-replace-banner");
      const ttl = document.getElementById("vid-replace-title");
      if (ban) ban.hidden = !vidState.replaceVideoId;
      if (ttl && entry) ttl.textContent = `${entry.date_ist || ""} · ${entry.title || "Current Video"}`;
    }

    function applyVideoToStage(entry) {
      if (!entry) return;
      vidState.activeVideoId = entry.video_id || "";
      vidState.targetSeconds = Number(entry.target_seconds || 45);
      const durEl = document.getElementById("vid-duration");
      if (durEl && [30, 45, 60].includes(vidState.targetSeconds)) durEl.value = String(vidState.targetSeconds);

      const refBadge = document.getElementById("vid-stage-ref-badge");
      const stBadge = document.getElementById("vid-stage-status-badge");
      if (refBadge) {
        refBadge.textContent = entry.shloka_ref || (entry.video_mode === "consulting" ? "Consulting" : "Gita");
        refBadge.hidden = false;
      }
      if (stBadge) {
        const st = String(entry.status || "drafted").toUpperCase();
        stBadge.textContent = st;
        stBadge.className = st === "POSTED" ? "crm-pill is-success" : "crm-pill is-info";
        stBadge.hidden = false;
      }

      const vEl = document.getElementById("vid-part-verse");
      const mEl = document.getElementById("vid-part-meaning");
      const lEl = document.getElementById("vid-part-lesson");
      const aEl = document.getElementById("vid-part-action");
      const sEl = document.getElementById("vid-script-editor");
      if (vEl) vEl.value = entry.verse_text || "";
      if (mEl) mEl.value = entry.meaning_text || "";
      if (lEl) lEl.value = entry.business_lesson || "";
      if (aEl) aEl.value = entry.one_action || "";
      if (sEl) sEl.value = entry.spoken_script || "";

      const caps = entry.captions || {};
      const capEl = document.getElementById("vid-caption-editor");
      if (capEl) capEl.value = caps[vidState.activeCapPlat] || caps.instagram || caps.linkedin || "";

      ["vid-copy-script-btn", "vid-speak-btn", "vid-copy-cap-btn", "vid-save-edits-btn", "vid-share-em-btn", "vid-share-wa-btn"].forEach((id) => {
        const b = document.getElementById(id);
        if (b) b.disabled = false;
      });
      const mp4Btn = document.getElementById("vid-mp4-render-btn");
      if (mp4Btn) mp4Btn.disabled = vidState.mp4ComingSoon !== false;
      syncVideoMp4Player(entry);
      updateVidStageMetrics();
      stopVideoTimer(true);
    }

    async function syncVideoMp4Player(entry) {
      const badge = document.getElementById("vid-mp4-meta-badge");
      const dlBtn = document.getElementById("vid-mp4-download-btn");
      const wrap = document.getElementById("vid-mp4-player-wrap");
      const player = document.getElementById("vid-mp4-player");
      const vNotice = document.getElementById("vid-mp4-voice-notice");
      if (!wrap || !player) return;
      if (vidState.mp4ComingSoon !== false) {
        if (badge) badge.hidden = true;
        if (dlBtn) dlBtn.hidden = true;
        if (vNotice) vNotice.hidden = true;
        wrap.hidden = true;
        return;
      }
      if (vidState.mp4BlobUrl) {
        try { URL.revokeObjectURL(vidState.mp4BlobUrl); } catch {}
        vidState.mp4BlobUrl = "";
      }
      const meta = entry && entry.rendered_video;
      if (!meta || !meta.filename) {
        if (badge) badge.hidden = true;
        if (dlBtn) dlBtn.hidden = true;
        if (vNotice) vNotice.hidden = true;
        wrap.hidden = true;
        player.removeAttribute("src");
        return;
      }
      if (vNotice) {
        if (meta.voice_notice) {
          vNotice.innerHTML = `<i class="fas fa-info-circle" style="color:#D97706;"></i><span>${escapeHtml(meta.voice_notice)}</span>`;
          vNotice.style.background = "#FEF3C7";
          vNotice.style.borderColor = "#F59E0B";
          vNotice.hidden = false;
        } else if (meta.voice_provider === "openai_realtime") {
          vNotice.innerHTML = '<i class="fas fa-microphone-alt" style="color:#059669;"></i><span>Rendered with <strong>Wesal Realtime Human Voice</strong> (same natural voice as Wesal Voice Assistant).</span>';
          vNotice.style.background = "#ECFDF5";
          vNotice.style.borderColor = "#6EE7B7";
          vNotice.hidden = false;
        } else {
          vNotice.hidden = true;
        }
      }
      if (badge) {
        const mb = meta.size_bytes ? `${(meta.size_bytes / 1024 / 1024).toFixed(2)} MB` : "";
        badge.textContent = `${meta.resolution || "HD"} · ${meta.duration_sec || 0}s${mb ? ` · ${mb}` : ""}`;
        badge.className = "crm-pill is-success";
        badge.hidden = false;
      }
      if (dlBtn) dlBtn.hidden = false;
      try {
        const res = await vidApi(`/${encodeURIComponent(entry.video_id)}/media`);
        const blob = await res.blob();
        vidState.mp4BlobUrl = URL.createObjectURL(blob);
        player.src = vidState.mp4BlobUrl;
        wrap.hidden = false;
      } catch {
        wrap.hidden = true;
      }
    }

    async function downloadVideoMp4File(videoId) {
      if (!videoId) return;
      const res = await vidApi(`/${encodeURIComponent(videoId)}/media?download=1`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `wesal-daily-video-${videoId}.mp4`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
    }

    async function runVideoMp4RenderStream() {
      if (!vidState.activeVideoId) return;
      const btn = document.getElementById("vid-mp4-render-btn");
      const prog = document.getElementById("vid-mp4-progress");
      const fill = document.getElementById("vid-mp4-prog-fill");
      const pct = document.getElementById("vid-mp4-prog-pct");
      const ttl = document.getElementById("vid-mp4-prog-title");
      const det = document.getElementById("vid-mp4-prog-detail");
      if (btn) btn.disabled = true;
      if (prog) prog.hidden = false;
      if (fill) fill.style.width = "14%";
      if (pct) pct.textContent = "14%";
      if (ttl) ttl.textContent = "Rendering HD MP4 Video...";
      if (det) det.textContent = "Syncing latest edits & preparing 4 HD scenes...";
      try {
        // Auto-save any stage text edits before rendering so the MP4 matches the screen
        await vidApi(`/entries/${encodeURIComponent(vidState.activeVideoId)}`, {
          method: "PATCH",
          body: JSON.stringify({
            verse_text: document.getElementById("vid-part-verse")?.value || "",
            meaning_text: document.getElementById("vid-part-meaning")?.value || "",
            business_lesson: document.getElementById("vid-part-lesson")?.value || "",
            one_action: document.getElementById("vid-part-action")?.value || "",
            spoken_script: document.getElementById("vid-script-editor")?.value || "",
          }),
        }).catch(() => {});

        const tok = readSavedToken();
        const res = await fetch(`/api/v1/crm/videos/${encodeURIComponent(vidState.activeVideoId)}/render-mp4-stream`, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...(tok ? { Authorization: `Bearer ${tok}` } : {}) },
          body: JSON.stringify({
            aspect_format: document.getElementById("vid-mp4-format")?.value || "portrait",
            theme: document.getElementById("vid-mp4-theme")?.value || "auto",
            voice: document.getElementById("vid-voice-select")?.value || "coral",
          }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || `Video render failed (${res.status})`);
        }
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          const frames = buf.split("\n\n");
          buf = frames.pop() || "";
          for (const frame of frames) {
            const line = frame.split("\n").find((l) => l.startsWith("data:"));
            if (!line) continue;
            let ev;
            try { ev = JSON.parse(line.slice(5).trim()); } catch (_e) { continue; }
            if (ev.type === "error") throw new Error(ev.message || "MP4 render failed.");
            const p = Math.max(12, Math.min(100, Number(ev.progress || 25)));
            if (fill) fill.style.width = `${p}%`;
            if (pct) pct.textContent = `${p}%`;
            if (det && ev.label) det.textContent = ev.label;
            if (ev.type === "done" && ev.video) {
              if (ttl) ttl.textContent = "HD Video (.mp4) Ready!";
              const idx = vidState.logs.findIndex((x) => x.video_id === ev.video.video_id);
              if (idx >= 0) vidState.logs[idx] = ev.video;
              await syncVideoMp4Player(ev.video);
              renderVideoTrackerTable();
            }
          }
        }
      } catch (err) {
        showError(err.message);
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    function updateVidProgressCard(ev) {
      const card = document.getElementById("vid-live-progress");
      const title = document.getElementById("vid-prog-title");
      const pctEl = document.getElementById("vid-prog-pct");
      const fill = document.getElementById("vid-prog-fill");
      const det = document.getElementById("vid-prog-detail");
      if (!card) return;
      card.hidden = false;
      const pct = Math.max(8, Math.min(100, Number(ev?.progress || 18)));
      if (pctEl) pctEl.textContent = `${pct}%`;
      if (fill) fill.style.width = `${pct}%`;
      if (det && ev?.label) det.textContent = ev.label;
      if (title) title.textContent = ev?.type === "done" ? "Script & Captions Ready!" : "Preparing Today's 30–60s Video...";
      const order = ["context", "topic", "ai_write", "done"];
      const activeIdx = order.indexOf(String(ev?.step || "context"));
      card.querySelectorAll("[data-vid-step]").forEach((pill) => {
        const idx = order.indexOf(pill.getAttribute("data-vid-step"));
        pill.classList.remove("is-active", "is-done");
        if (ev?.type === "done" || idx < activeIdx) pill.classList.add("is-done");
        else if (idx === activeIdx) pill.classList.add("is-active");
      });
    }

    function renderVideoKpis(stats) {
      const s = stats || {};
      const stEl = document.getElementById("vid-kpi-streak");
      const tdEl = document.getElementById("vid-kpi-today-state");
      const wkEl = document.getElementById("vid-kpi-week");
      const tpEl = document.getElementById("vid-kpi-total-posted");
      const mxEl = document.getElementById("vid-kpi-mix");
      const plEl = document.getElementById("vid-kpi-platforms");
      const navBadge = document.getElementById("nav-videos");

      const streak = Number(s.current_streak_days || 0);
      if (stEl) stEl.textContent = `${streak} ${streak === 1 ? "Day" : "Days"}`;
      if (tdEl) tdEl.textContent = s.today_done ? "Today's video drafted/posted ✓" : "Today's script pending";
      if (wkEl) wkEl.textContent = `${Number(s.this_week_posted || 0)} / 7`;
      if (tpEl) tpEl.textContent = `${Number(s.posted_count || 0)} total videos posted`;
      if (mxEl) mxEl.textContent = `${Number(s.gita_count || 0)} / ${Number(s.consulting_count || 0)}`;
      if (plEl) plEl.textContent = `${Number(s.instagram_count || 0)} · ${Number(s.youtube_count || 0)} · ${Number(s.linkedin_count || 0)}`;
      if (navBadge) {
        if (!s.today_done) {
          navBadge.textContent = "Today";
          navBadge.hidden = false;
        } else {
          navBadge.hidden = true;
        }
      }
      const dateInput = document.getElementById("vid-date-ist");
      if (dateInput && !dateInput.value && s.today_ist) dateInput.value = s.today_ist;
      const heroToday = document.getElementById("vid-hero-today");
      if (heroToday && s.today_ist) heroToday.textContent = s.today_ist;
    }

    function renderVideoTrackerTable() {
      const tbody = document.getElementById("vid-tracker-tbody");
      const pagerEl = document.getElementById("vid-tracker-pagination");
      if (!tbody) return;

      const f = vidState.filter || "all";
      const q = String(vidState.search || "").trim().toLowerCase();
      document.querySelectorAll("#vid-trk-pills .vid-filter-pill").forEach((btn) => {
        btn.classList.toggle("is-active", btn.getAttribute("data-filter") === f);
      });
      const filterSel = document.getElementById("vid-trk-filter");
      if (filterSel && filterSel.value !== f) filterSel.value = f;

      const rows = (vidState.logs || []).filter((r) => {
        if (f === "posted" && r.status !== "posted") return false;
        if (f === "pending" && r.status === "posted") return false;
        if (f === "gita" && (r.video_mode || "gita") !== "gita") return false;
        if (f === "consulting" && r.video_mode !== "consulting") return false;
        if (q) {
          const hay = `${r.date_ist || ""} ${r.shloka_ref || ""} ${r.title || ""} ${r.one_action || ""} ${r.notes || ""} ${r.spoken_script || ""} ${r.verse_text || ""} ${r.business_lesson || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const totalPages = Math.max(1, Math.ceil(rows.length / vidState.pageSize));
      if (vidState.page > totalPages) vidState.page = totalPages;
      const startIdx = (vidState.page - 1) * vidState.pageSize;
      const paged = rows.slice(startIdx, startIdx + vidState.pageSize);
      const showMp4 = vidState.mp4ComingSoon === false;

      if (!paged.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="hint" style="padding:24px;text-align:center;">No videos match your filter. Click <strong>Create Today\'s Script</strong> or <strong>Log Video</strong>.</td></tr>';
      } else {
        tbody.innerHTML = paged.map((r) => {
          const isCons = r.video_mode === "consulting";
          const typePill = isCons
            ? '<span class="crm-pill is-warn"><i class="fas fa-briefcase"></i> Consulting</span>'
            : '<span class="crm-pill is-info"><i class="fas fa-om"></i> Gita</span>';
          const plats = r.platforms || {};
          const igOn = Boolean(plats.instagram && plats.instagram.posted);
          const ytOn = Boolean(plats.youtube && plats.youtube.posted);
          const liOn = Boolean(plats.linkedin && plats.linkedin.posted);
          const stageOpts = [
            ["drafted", "Drafted"],
            ["recorded", "Recorded"],
            ["edited", "Edited (CapCut)"],
            ["posted", "Posted"],
            ["skipped", "Skipped"],
          ].map(([k, lbl]) => `<option value="${k}" ${r.status === k ? "selected" : ""}>${lbl}</option>`).join("");

          const rawScript = String(r.spoken_script || "").replace(/\s+/g, " ").trim();
          const isExpanded = Boolean(vidState.expandedScripts && vidState.expandedScripts.has(r.video_id));
          const shortScript = rawScript.length > 55 ? `${rawScript.slice(0, 55).trim()}...` : rawScript;
          const canExpand = rawScript.length > 55 || Boolean(r.verse_text) || Boolean(r.business_lesson);
          let scriptCellHtml = '<span class="hint">Manual log &mdash; click Play to write script</span>';
          if (rawScript) {
            if (isExpanded) {
              scriptCellHtml = `
                <div class="vid-script-cell is-expanded">
                  <div class="vid-script-full-box">
                    ${r.verse_text ? `<div class="vid-script-verse"><i class="fas fa-om"></i> ${escapeHtml(r.verse_text)}</div>` : ""}
                    <div class="vid-script-full-text">${escapeHtml(r.spoken_script || rawScript)}</div>
                    ${r.business_lesson ? `<div class="vid-script-lesson"><strong>Business Lesson:</strong> ${escapeHtml(r.business_lesson)}</div>` : ""}
                  </div>
                  <button type="button" class="vid-script-expand-btn js-vid-script-toggle" data-id="${escapeHtml(r.video_id)}">Hide <i class="fas fa-chevron-up"></i></button>
                </div>`;
            } else {
              scriptCellHtml = `
                <div class="vid-script-cell">
                  <span class="vid-script-snippet" title="${escapeHtml(rawScript)}">${escapeHtml(shortScript)}</span>
                  ${canExpand ? `<button type="button" class="vid-script-expand-btn js-vid-script-toggle" data-id="${escapeHtml(r.video_id)}">Show Full <i class="fas fa-chevron-down"></i></button>` : ""}
                </div>`;
            }
          }

          return `
            <tr data-vid-id="${escapeHtml(r.video_id)}">
              <td class="vid-col-date">
                <strong>${escapeHtml(r.date_ist || "Today")}</strong><br/>
                <span class="hint">${escapeHtml(r.shloka_ref || (isCons ? "Consulting" : "Gita"))}</span>
              </td>
              <td class="vid-col-title">
                <div class="vid-title-text" title="${escapeHtml(r.title || "Daily Video")}">${escapeHtml(r.title || "Daily Video")}</div>
                <div class="hint vid-action-text" title="${escapeHtml(r.one_action || r.notes || "")}">${escapeHtml(r.one_action || r.notes || "30–60s short business lesson")}</div>
              </td>
              <td class="vid-col-type">
                ${typePill}<br/>
                <span class="hint">${escapeHtml(String(r.word_count || 0))}w &middot; ~${escapeHtml(String(r.estimated_seconds || 0))}s</span>
                ${showMp4 && r.rendered_video && r.rendered_video.filename ? '<br/><span class="crm-pill is-success" style="font-size:10px;margin-top:2px;"><i class="fas fa-film"></i> HD .mp4</span>' : ""}
              </td>
              <td class="vid-col-script">${scriptCellHtml}</td>
              <td class="vid-col-stage">
                <select class="rep-stage-select js-vid-stage" data-id="${escapeHtml(r.video_id)}">${stageOpts}</select>
              </td>
              <td class="vid-col-plats">
                <div class="vid-plat-group">
                  <button type="button" class="vid-plat-pill is-ig ${igOn ? "is-on" : ""} js-vid-plat" data-id="${escapeHtml(r.video_id)}" data-plat="instagram" data-on="${igOn ? "1" : "0"}" title="Toggle Instagram Posted"><i class="fab fa-instagram"></i> IG</button>
                  <button type="button" class="vid-plat-pill is-yt ${ytOn ? "is-on" : ""} js-vid-plat" data-id="${escapeHtml(r.video_id)}" data-plat="youtube" data-on="${ytOn ? "1" : "0"}" title="Toggle YouTube Shorts Posted"><i class="fab fa-youtube"></i> YT</button>
                  <button type="button" class="vid-plat-pill is-li ${liOn ? "is-on" : ""} js-vid-plat" data-id="${escapeHtml(r.video_id)}" data-plat="linkedin" data-on="${liOn ? "1" : "0"}" title="Toggle LinkedIn Video Posted"><i class="fab fa-linkedin"></i> LI</button>
                </div>
              </td>
              <td class="vid-col-actions" style="text-align:right;">
                <div class="vid-row-actions">
                  ${showMp4 && r.rendered_video && r.rendered_video.filename ? `<button type="button" class="crm-ent-icon-btn is-view js-vid-dl-mp4" data-id="${escapeHtml(r.video_id)}" title="Download Rendered HD .mp4"><i class="fas fa-download"></i></button>` : ""}
                  <button type="button" class="crm-ent-icon-btn is-view js-vid-load" data-id="${escapeHtml(r.video_id)}" title="Load into Teleprompter"><i class="fas fa-play"></i></button>
                  <button type="button" class="crm-ent-icon-btn js-vid-swap" data-id="${escapeHtml(r.video_id)}" title="Replace this date with a Consulting or fresh Gita video"><i class="fas fa-exchange-alt"></i></button>
                  <button type="button" class="crm-ent-icon-btn is-wa js-vid-share-row" data-id="${escapeHtml(r.video_id)}" title="Send Script to WhatsApp"><i class="fab fa-whatsapp"></i></button>
                  <button type="button" class="crm-ent-icon-btn js-vid-edit-row" data-id="${escapeHtml(r.video_id)}" title="Edit Links &amp; Notes"><i class="far fa-edit"></i></button>
                  <button type="button" class="crm-ent-icon-btn is-del js-vid-del-row" data-id="${escapeHtml(r.video_id)}" title="Delete Entry"><i class="far fa-trash-alt"></i></button>
                </div>
              </td>
            </tr>`;
        }).join("");
      }

      if (pagerEl && typeof renderPagerInto === "function") {
        renderPagerInto(pagerEl, {
          total: rows.length,
          page: vidState.page,
          pageSize: vidState.pageSize,
          totalPages,
          unitLabel: "videos",
          sizeOptions: [10, 25, 50],
          onPage: (nextPage) => { vidState.page = nextPage; renderVideoTrackerTable(); },
          onSize: (nextSize) => { vidState.pageSize = nextSize; vidState.page = 1; renderVideoTrackerTable(); },
        });
      }

      tbody.querySelectorAll(".js-vid-script-toggle").forEach((btn) => {
        btn.addEventListener("click", () => {
          const id = btn.getAttribute("data-id");
          if (!id) return;
          if (!vidState.expandedScripts) vidState.expandedScripts = new Set();
          if (vidState.expandedScripts.has(id)) vidState.expandedScripts.delete(id);
          else vidState.expandedScripts.add(id);
          renderVideoTrackerTable();
        });
      });

      tbody.querySelectorAll(".js-vid-stage").forEach((sel) => {
        sel.addEventListener("change", async () => {
          const id = sel.getAttribute("data-id");
          try {
            const resp = await (await vidApi(`/entries/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ status: sel.value }) })).json();
            const idx = vidState.logs.findIndex((x) => x.video_id === id);
            if (idx >= 0) vidState.logs[idx] = resp.video;
            vidState.stats = resp.stats || vidState.stats;
            renderVideoKpis(vidState.stats);
            renderVideoTrackerTable();
          } catch (err) { showError(err.message); renderVideoTrackerTable(); }
        });
      });

      tbody.querySelectorAll(".js-vid-plat").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.getAttribute("data-id");
          const plat = btn.getAttribute("data-plat");
          const curOn = btn.getAttribute("data-on") === "1";
          btn.disabled = true;
          try {
            const resp = await (await vidApi(`/entries/${encodeURIComponent(id)}`, {
              method: "PATCH",
              body: JSON.stringify({ platforms: { [plat]: { posted: !curOn } } }),
            })).json();
            const idx = vidState.logs.findIndex((x) => x.video_id === id);
            if (idx >= 0) vidState.logs[idx] = resp.video;
            vidState.stats = resp.stats || vidState.stats;
            renderVideoKpis(vidState.stats);
            renderVideoTrackerTable();
          } catch (err) { showError(err.message); }
          finally { btn.disabled = false; }
        });
      });

      tbody.querySelectorAll(".js-vid-load").forEach((btn) => {
        btn.addEventListener("click", () => {
          const row = vidState.logs.find((x) => x.video_id === btn.getAttribute("data-id"));
          if (row) {
            applyVideoToStage(row);
            setReplaceVideoTarget(null);
            window.scrollTo({ top: 0, behavior: "smooth" });
          }
        });
      });

      tbody.querySelectorAll(".js-vid-dl-mp4").forEach((btn) => {
        btn.addEventListener("click", () => {
          downloadVideoMp4File(btn.getAttribute("data-id")).catch((err) => showError(err.message));
        });
      });

      tbody.querySelectorAll(".js-vid-swap").forEach((btn) => {
        btn.addEventListener("click", () => {
          const row = vidState.logs.find((x) => x.video_id === btn.getAttribute("data-id"));
          if (!row) return;
          setReplaceVideoTarget(row);
          setVideoContentMode(row.video_mode === "consulting" ? "gita" : "consulting");
          const dEl = document.getElementById("vid-date-ist");
          if (dEl && row.date_ist) dEl.value = row.date_ist;
          document.getElementById("vid-custom-topic")?.focus();
          window.scrollTo({ top: 0, behavior: "smooth" });
        });
      });

      tbody.querySelectorAll(".js-vid-share-row").forEach((btn) => {
        btn.addEventListener("click", () => {
          const row = vidState.logs.find((x) => x.video_id === btn.getAttribute("data-id"));
          if (row) {
            applyVideoToStage(row);
            openVideoShareModal("whatsapp", row);
          }
        });
      });

      tbody.querySelectorAll(".js-vid-edit-row").forEach((btn) => {
        btn.addEventListener("click", () => {
          const row = vidState.logs.find((x) => x.video_id === btn.getAttribute("data-id"));
          if (row) openVideoEntryModal(row);
        });
      });

      tbody.querySelectorAll(".js-vid-del-row").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.getAttribute("data-id");
          if (!confirm("Remove this video entry from Daily Video Tracker?")) return;
          try {
            const resp = await (await vidApi(`/entries/${encodeURIComponent(id)}`, { method: "DELETE" })).json();
            vidState.logs = vidState.logs.filter((x) => x.video_id !== id);
            vidState.stats = resp.stats || vidState.stats;
            renderVideoKpis(vidState.stats);
            renderVideoTrackerTable();
          } catch (err) { showError(err.message); }
        });
      });
    }

    function openVideoEntryModal(entry) {
      const modal = document.getElementById("vid-entry-modal");
      if (!modal) return;
      const plats = entry?.platforms || {};
      document.getElementById("vid-entry-modal-title").textContent = entry ? "Edit Video Log & Platform Links" : "Log Daily / Consulting Video";
      document.getElementById("vid-em-id").value = entry?.video_id || "";
      document.getElementById("vid-em-date").value = entry?.date_ist || vidState.stats?.today_ist || new Date().toISOString().slice(0, 10);
      document.getElementById("vid-em-mode").value = entry?.video_mode || "consulting";
      document.getElementById("vid-em-title").value = entry?.title || "";
      document.getElementById("vid-em-status").value = entry?.status || "drafted";
      document.getElementById("vid-em-action").value = entry?.one_action || "";
      document.getElementById("vid-em-ig").checked = Boolean(plats.instagram?.posted);
      document.getElementById("vid-em-ig-url").value = plats.instagram?.url || "";
      document.getElementById("vid-em-yt").checked = Boolean(plats.youtube?.posted);
      document.getElementById("vid-em-yt-url").value = plats.youtube?.url || "";
      document.getElementById("vid-em-li").checked = Boolean(plats.linkedin?.posted);
      document.getElementById("vid-em-li-url").value = plats.linkedin?.url || "";
      document.getElementById("vid-em-notes").value = entry?.notes || "";
      modal.hidden = false;
    }

    function openVideoShareModal(ch, entryObj = null) {
      const modal = document.getElementById("vid-share-modal");
      const active = entryObj || vidState.logs.find((x) => x.video_id === vidState.activeVideoId);
      if (!modal || !active) return;
      const isEmail = ch === "email";
      document.getElementById("vid-sh-channel").value = isEmail ? "email" : "whatsapp";
      document.getElementById("vid-sh-id").value = active.video_id;
      document.getElementById("vid-share-title").textContent = isEmail ? "Send Script & Captions via Email" : "Send Script & Captions to WhatsApp";
      document.getElementById("vid-sh-rec-label").innerHTML = isEmail ? 'Email Address <span class="crm-field-req">*</span>' : 'WhatsApp Mobile Number <span class="crm-field-req">*</span>';
      const rec = document.getElementById("vid-sh-recipient");
      rec.type = isEmail ? "email" : "text";
      rec.placeholder = isEmail ? "founder@company.com" : "+91 98250 11223";
      rec.value = isEmail ? (vidState.settings?.recipient_email || "") : (vidState.settings?.recipient_phone || "");
      document.getElementById("vid-sh-name").value = vidState.settings?.recipient_name || vidState.orgContext?.user_name || "Business Owner";
      document.getElementById("vid-sh-subj-wrap").hidden = !isEmail;
      document.getElementById("vid-sh-subject").value = `Today's Video Script (${active.shloka_ref || "Daily"} · ${active.date_ist || ""})`;

      const scriptTxt = document.getElementById("vid-script-editor")?.value?.trim() || active.spoken_script || "";
      const capTxt = document.getElementById("vid-caption-editor")?.value?.trim() || active.captions?.instagram || "";
      document.getElementById("vid-sh-body").value =
        `🎥 *${active.title || "Daily Video"}* (${active.date_ist || ""})\n\n` +
        `1. *Verse / Hook:* ${active.verse_text || ""}\n` +
        `2. *Meaning:* ${active.meaning_text || ""}\n` +
        `3. *Business Lesson:* ${active.business_lesson || ""}\n` +
        `4. *One Action:* ${active.one_action || ""}\n\n` +
        `🎙️ *READY TO RECORD SCRIPT:*\n${scriptTxt}\n\n` +
        `📱 *SOCIAL CAPTION:*\n${capTxt}`;

      const btn = document.getElementById("vid-sh-send-btn");
      btn.className = isEmail ? "fu-wa-send-btn is-lg is-theme-email" : "fu-wa-send-btn is-lg is-theme-whatsapp";
      btn.innerHTML = isEmail ? '<i class="far fa-envelope"></i> Confirm &amp; Send Email' : '<i class="fab fa-whatsapp"></i> Confirm &amp; Send WhatsApp';
      document.getElementById("vid-sh-progress").hidden = true;
      modal.hidden = false;
    }

    async function runVideoStreamGeneration(e) {
      if (e) e.preventDefault();
      const genBtn = document.getElementById("vid-generate-btn");
      const qBtn = document.getElementById("vid-quick-gen-btn");
      if (genBtn) genBtn.disabled = true;
      if (qBtn) qBtn.disabled = true;
      updateVidProgressCard({ progress: 18, step: "context", label: "Checking organization & past video log..." });
      try {
        const tok = readSavedToken();
        const payload = {
          video_mode: vidState.activeMode,
          shloka_id: document.getElementById("vid-shloka-select")?.value || "auto",
          custom_topic: document.getElementById("vid-custom-topic")?.value?.trim() || "",
          tone: document.getElementById("vid-tone")?.value || "warm_hinglish",
          target_seconds: Number(document.getElementById("vid-duration")?.value || 45),
          date_ist: document.getElementById("vid-date-ist")?.value || "",
          replace_video_id: vidState.replaceVideoId || "",
        };
        const res = await fetch("/api/v1/crm/videos/generate-stream", {
          method: "POST",
          headers: { "Content-Type": "application/json", ...(tok ? { Authorization: `Bearer ${tok}` } : {}) },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || `Could not generate script (${res.status})`);
        }
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          const frames = buf.split("\n\n");
          buf = frames.pop() || "";
          for (const frame of frames) {
            const line = frame.split("\n").find((l) => l.startsWith("data:"));
            if (!line) continue;
            let ev;
            try { ev = JSON.parse(line.slice(5).trim()); } catch (_e) { continue; }
            if (ev.type === "error") throw new Error(ev.message || "Script generation failed.");
            updateVidProgressCard(ev);
            if (ev.type === "done" && ev.video) {
              const idx = vidState.logs.findIndex((x) => x.video_id === ev.video.video_id);
              if (idx >= 0) vidState.logs[idx] = ev.video;
              else vidState.logs.unshift(ev.video);
              vidState.stats = ev.stats || vidState.stats;
              applyVideoToStage(ev.video);
              setReplaceVideoTarget(null);
              renderVideoKpis(vidState.stats);
              renderVideoTrackerTable();
            }
          }
        }
      } catch (err) {
        showError(err.message);
      } finally {
        if (genBtn) genBtn.disabled = false;
        if (qBtn) qBtn.disabled = false;
      }
    }

    async function speakDailyVideo() {
      const txt = document.getElementById("vid-script-editor")?.value?.trim();
      if (!txt) return;
      const btn = document.getElementById("vid-speak-btn");
      if (vidState.audioEl || (window.speechSynthesis && window.speechSynthesis.speaking)) {
        stopVideoAudio();
        return;
      }
      stopVideoAudio();
      if (btn) btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Loading...';
      try {
        const voice = document.getElementById("vid-voice-select")?.value || "coral";
        const res = await vidApi("/speak", { method: "POST", body: JSON.stringify({ text: txt, voice }) });
        const blob = await res.blob();
        vidState.audioUrl = URL.createObjectURL(blob);
        const audio = new Audio(vidState.audioUrl);
        vidState.audioEl = audio;
        audio.onended = () => stopVideoAudio();
        audio.onerror = () => stopVideoAudio();
        await audio.play();
        if (btn) btn.innerHTML = '<i class="fas fa-stop"></i> Stop';
      } catch {
        // Fallback to browser SpeechSynthesis so pronunciation rehearsal always works offline too.
        if (window.speechSynthesis) {
          const u = new SpeechSynthesisUtterance(txt);
          u.lang = "en-IN";
          u.rate = 0.95;
          u.onend = () => stopVideoAudio();
          u.onerror = () => stopVideoAudio();
          window.speechSynthesis.speak(u);
          if (btn) btn.innerHTML = '<i class="fas fa-stop"></i> Stop';
        } else {
          stopVideoAudio();
          showError("Audio playback is unavailable in this browser.");
        }
      }
    }

    async function openVideoCameraPanel() {
      const panel = document.getElementById("vid-camera-panel");
      const errBox = document.getElementById("vid-cam-error");
      const prev = document.getElementById("vid-cam-preview");
      const play = document.getElementById("vid-cam-playback");
      const dl = document.getElementById("vid-cam-download-link");
      if (!panel) return;
      panel.hidden = false;
      if (errBox) { errBox.hidden = true; errBox.textContent = ""; }
      if (play) play.hidden = true;
      if (prev) prev.hidden = false;
      if (dl) dl.hidden = true;

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        if (errBox) {
          errBox.innerHTML = '<i class="fas fa-exclamation-triangle"></i><span>Camera recording requires a secure browser context (HTTPS or localhost). Click <strong>Send Script to My WhatsApp</strong> to record easily on your mobile phone!</span>';
          errBox.hidden = false;
        }
        return;
      }
      try {
        stopVideoCameraTracks();
        vidState.camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: true });
        if (prev) prev.srcObject = vidState.camStream;
        const recBtn = document.getElementById("vid-cam-rec-btn");
        if (recBtn) recBtn.disabled = false;
      } catch (err) {
        const name = String(err?.name || "");
        let friendly = "Could not open camera/microphone. Use Send Script to My WhatsApp to film on your phone!";
        if (name === "NotAllowedError" || name === "PermissionDeniedError") {
          friendly = "Camera/microphone permission was denied. Allow access in your browser address bar, or film on mobile using WhatsApp share.";
        } else if (name === "NotFoundError" || name === "DevicesNotFoundError") {
          friendly = "No webcam or microphone detected on this PC. Click Send Script to My WhatsApp to record cleanly on your phone!";
        }
        if (errBox) {
          errBox.innerHTML = `<i class="fas fa-exclamation-circle"></i><span>${escapeHtml(friendly)}</span>`;
          errBox.hidden = false;
        }
        const recBtn = document.getElementById("vid-cam-rec-btn");
        if (recBtn) recBtn.disabled = true;
      }
    }

    function bindVideoStudioEvents() {
      if (vidState.bound) return;
      vidState.bound = true;

      document.querySelectorAll("#vid-mode-switcher [data-vid-mode]").forEach((btn) => {
        btn.addEventListener("click", () => setVideoContentMode(btn.getAttribute("data-vid-mode")));
      });
      document.getElementById("vid-cancel-replace-btn")?.addEventListener("click", () => setReplaceVideoTarget(null));
      document.getElementById("vid-gen-form")?.addEventListener("submit", runVideoStreamGeneration);
      document.getElementById("vid-quick-gen-btn")?.addEventListener("click", () => runVideoStreamGeneration(null));
      document.getElementById("vid-script-editor")?.addEventListener("input", updateVidStageMetrics);
      document.getElementById("vid-duration")?.addEventListener("change", () => {
        updateVidStageMetrics();
        stopVideoTimer(true);
      });

      document.getElementById("vid-timer-btn")?.addEventListener("click", toggleVideoTimer);
      document.getElementById("vid-focus-start-btn")?.addEventListener("click", toggleVideoTimer);
      document.getElementById("vid-timer-reset")?.addEventListener("click", () => stopVideoTimer(true));
      document.getElementById("vid-focus-reset-btn")?.addEventListener("click", () => stopVideoTimer(true));
      document.getElementById("vid-focus-btn")?.addEventListener("click", () => {
        updateVidStageMetrics();
        document.getElementById("vid-focus-modal").hidden = false;
      });
      document.getElementById("vid-focus-close")?.addEventListener("click", () => {
        document.getElementById("vid-focus-modal").hidden = true;
      });

      document.getElementById("vid-voice-select")?.addEventListener("change", (e) => {
        const av = document.getElementById("vid-voice-avatar");
        const v = String(e.target.value || "coral");
        if (av) av.src = `/assets/img/voices/${v === "shimmer" ? "coral" : v}.png`;
        stopVideoAudio();
      });
      document.getElementById("vid-speak-btn")?.addEventListener("click", speakDailyVideo);

      document.getElementById("vid-copy-script-btn")?.addEventListener("click", async () => {
        const txt = document.getElementById("vid-script-editor")?.value?.trim();
        if (txt && navigator.clipboard) {
          await navigator.clipboard.writeText(txt).catch(() => {});
          const btn = document.getElementById("vid-copy-script-btn");
          if (btn) {
            btn.innerHTML = '<i class="fas fa-check"></i> Copied!';
            setTimeout(() => { btn.innerHTML = '<i class="far fa-copy"></i> Copy Script'; }, 1500);
          }
        }
      });

      document.querySelectorAll("#vid-cap-tabs [data-cap-plat]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const prevPlat = vidState.activeCapPlat;
          const active = vidState.logs.find((x) => x.video_id === vidState.activeVideoId);
          const ed = document.getElementById("vid-caption-editor");
          if (active) {
            active.captions = active.captions || {};
            if (ed) active.captions[prevPlat] = ed.value;
          }
          vidState.activeCapPlat = btn.getAttribute("data-cap-plat") || "instagram";
          document.querySelectorAll("#vid-cap-tabs [data-cap-plat]").forEach((b) => {
            b.classList.toggle("is-active", b.getAttribute("data-cap-plat") === vidState.activeCapPlat);
          });
          if (ed && active) ed.value = (active.captions && active.captions[vidState.activeCapPlat]) || "";
        });
      });

      document.getElementById("vid-copy-cap-btn")?.addEventListener("click", async () => {
        const txt = document.getElementById("vid-caption-editor")?.value?.trim();
        if (txt && navigator.clipboard) {
          await navigator.clipboard.writeText(txt).catch(() => {});
          const btn = document.getElementById("vid-copy-cap-btn");
          if (btn) {
            btn.innerHTML = '<i class="fas fa-check"></i> Copied!';
            setTimeout(() => { btn.innerHTML = '<i class="far fa-copy"></i> Copy Caption'; }, 1500);
          }
        }
      });

      document.getElementById("vid-save-edits-btn")?.addEventListener("click", async () => {
        if (!vidState.activeVideoId) return;
        const active = vidState.logs.find((x) => x.video_id === vidState.activeVideoId);
        const capTxt = document.getElementById("vid-caption-editor")?.value || "";
        const nextCaps = { ...(active?.captions || {}), [vidState.activeCapPlat]: capTxt };
        const btn = document.getElementById("vid-save-edits-btn");
        if (btn) btn.disabled = true;
        try {
          const resp = await (await vidApi(`/entries/${encodeURIComponent(vidState.activeVideoId)}`, {
            method: "PATCH",
            body: JSON.stringify({
              verse_text: document.getElementById("vid-part-verse")?.value || "",
              meaning_text: document.getElementById("vid-part-meaning")?.value || "",
              business_lesson: document.getElementById("vid-part-lesson")?.value || "",
              one_action: document.getElementById("vid-part-action")?.value || "",
              spoken_script: document.getElementById("vid-script-editor")?.value || "",
              target_seconds: Number(document.getElementById("vid-duration")?.value || 45),
              captions: nextCaps,
            }),
          })).json();
          const idx = vidState.logs.findIndex((x) => x.video_id === resp.video.video_id);
          if (idx >= 0) vidState.logs[idx] = resp.video;
          renderVideoTrackerTable();
          if (btn) {
            btn.innerHTML = '<i class="fas fa-check"></i> Saved!';
            setTimeout(() => { btn.innerHTML = '<i class="fas fa-save"></i> Save Script &amp; Caption Edits'; }, 1600);
          }
        } catch (err) { showError(err.message); }
        finally { if (btn) btn.disabled = false; }
      });

      // Automated HD MP4 Generator & Download
      document.getElementById("vid-mp4-render-btn")?.addEventListener("click", runVideoMp4RenderStream);
      document.getElementById("vid-mp4-download-btn")?.addEventListener("click", () => {
        downloadVideoMp4File(vidState.activeVideoId).catch((err) => showError(err.message));
      });

      // Built-in Camera Studio
      document.getElementById("vid-cam-toggle-btn")?.addEventListener("click", () => openVideoCameraPanel());
      document.getElementById("vid-cam-close-btn")?.addEventListener("click", () => {
        stopVideoCameraTracks();
        document.getElementById("vid-camera-panel").hidden = true;
      });
      document.getElementById("vid-cam-rec-btn")?.addEventListener("click", () => {
        if (!vidState.camStream || typeof MediaRecorder === "undefined") {
          showError("Camera recording is not supported in this browser. Share the script to WhatsApp to film on mobile.");
          return;
        }
        try {
          if (vidState.camDownloadUrl) { URL.revokeObjectURL(vidState.camDownloadUrl); vidState.camDownloadUrl = ""; }
          vidState.camChunks = [];
          const mimeOpts = ["video/webm;codecs=vp8,opus", "video/webm"].find((m) => MediaRecorder.isTypeSupported(m));
          const rec = mimeOpts ? new MediaRecorder(vidState.camStream, { mimeType: mimeOpts }) : new MediaRecorder(vidState.camStream);
          vidState.camRecorder = rec;
          rec.ondataavailable = (ev) => { if (ev.data && ev.data.size > 0) vidState.camChunks.push(ev.data); };
          rec.onstop = () => {
            const blob = new Blob(vidState.camChunks, { type: "video/webm" });
            vidState.camDownloadUrl = URL.createObjectURL(blob);
            const prev = document.getElementById("vid-cam-preview");
            const play = document.getElementById("vid-cam-playback");
            const dl = document.getElementById("vid-cam-download-link");
            if (prev) prev.hidden = true;
            if (play) { play.src = vidState.camDownloadUrl; play.hidden = false; }
            if (dl) { dl.href = vidState.camDownloadUrl; dl.hidden = false; }
          };
          rec.start(250);
          vidState.camSeconds = 0;
          const timerEl = document.getElementById("vid-cam-timer");
          vidState.camTimerHandle = setInterval(() => {
            vidState.camSeconds += 1;
            const mm = String(Math.floor(vidState.camSeconds / 60)).padStart(2, "0");
            const ss = String(vidState.camSeconds % 60).padStart(2, "0");
            if (timerEl) timerEl.textContent = `REC ${mm}:${ss}`;
          }, 1000);
          document.getElementById("vid-cam-rec-btn").hidden = true;
          document.getElementById("vid-cam-stop-btn").hidden = false;
        } catch (err) {
          showError(err.message || "Could not start recording.");
        }
      });
      document.getElementById("vid-cam-stop-btn")?.addEventListener("click", () => {
        if (vidState.camTimerHandle) { clearInterval(vidState.camTimerHandle); vidState.camTimerHandle = null; }
        if (vidState.camRecorder && vidState.camRecorder.state !== "inactive") vidState.camRecorder.stop();
        document.getElementById("vid-cam-rec-btn").hidden = false;
        document.getElementById("vid-cam-stop-btn").hidden = true;
      });

      // Tracker filters & search
      document.querySelectorAll("#vid-trk-pills .vid-filter-pill").forEach((pill) => {
        pill.addEventListener("click", () => {
          vidState.filter = pill.getAttribute("data-filter") || "all";
          vidState.page = 1;
          renderVideoTrackerTable();
        });
      });
      document.getElementById("vid-trk-filter")?.addEventListener("change", (e) => {
        vidState.filter = e.target.value || "all";
        vidState.page = 1;
        renderVideoTrackerTable();
      });
      document.getElementById("vid-trk-search")?.addEventListener("input", (e) => {
        vidState.search = e.target.value || "";
        vidState.page = 1;
        renderVideoTrackerTable();
      });

      // Manual entry modal
      document.getElementById("vid-log-manual-btn")?.addEventListener("click", () => openVideoEntryModal(null));
      ["vid-entry-close", "vid-em-cancel"].forEach((id) => {
        document.getElementById(id)?.addEventListener("click", () => { document.getElementById("vid-entry-modal").hidden = true; });
      });
      document.getElementById("vid-entry-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const saveBtn = document.getElementById("vid-em-save");
        if (saveBtn) saveBtn.disabled = true;
        try {
          const eid = document.getElementById("vid-em-id").value.trim();
          const payload = {
            date_ist: document.getElementById("vid-em-date").value,
            video_mode: document.getElementById("vid-em-mode").value,
            title: document.getElementById("vid-em-title").value.trim(),
            status: document.getElementById("vid-em-status").value,
            one_action: document.getElementById("vid-em-action").value.trim(),
            platforms: {
              instagram: { posted: document.getElementById("vid-em-ig").checked, url: document.getElementById("vid-em-ig-url").value.trim() },
              youtube: { posted: document.getElementById("vid-em-yt").checked, url: document.getElementById("vid-em-yt-url").value.trim() },
              linkedin: { posted: document.getElementById("vid-em-li").checked, url: document.getElementById("vid-em-li-url").value.trim() },
            },
            notes: document.getElementById("vid-em-notes").value.trim(),
          };
          const resp = eid
            ? await (await vidApi(`/entries/${encodeURIComponent(eid)}`, { method: "PATCH", body: JSON.stringify(payload) })).json()
            : await (await vidApi("/entries", { method: "POST", body: JSON.stringify(payload) })).json();
          const idx = vidState.logs.findIndex((x) => x.video_id === resp.video.video_id);
          if (idx >= 0) vidState.logs[idx] = resp.video;
          else vidState.logs.unshift(resp.video);
          vidState.stats = resp.stats || vidState.stats;
          renderVideoKpis(vidState.stats);
          renderVideoTrackerTable();
          document.getElementById("vid-entry-modal").hidden = true;
        } catch (err) { showError(err.message); }
        finally { if (saveBtn) saveBtn.disabled = false; }
      });

      // Share modal (WhatsApp / Email)
      document.getElementById("vid-share-wa-btn")?.addEventListener("click", () => openVideoShareModal("whatsapp"));
      document.getElementById("vid-share-em-btn")?.addEventListener("click", () => openVideoShareModal("email"));
      ["vid-sh-close", "vid-sh-cancel"].forEach((id) => {
        document.getElementById(id)?.addEventListener("click", () => { document.getElementById("vid-share-modal").hidden = true; });
      });
      document.getElementById("vid-share-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const btn = document.getElementById("vid-sh-send-btn");
        const prog = document.getElementById("vid-sh-progress");
        const fill = document.getElementById("vid-sh-prog-fill");
        const pct = document.getElementById("vid-sh-prog-pct");
        const ttl = document.getElementById("vid-sh-prog-title");
        if (btn) btn.disabled = true;
        if (prog) prog.hidden = false;
        try {
          const tok = readSavedToken();
          const vidId = document.getElementById("vid-sh-id").value;
          const res = await fetch(`/api/v1/crm/videos/${encodeURIComponent(vidId)}/share-stream`, {
            method: "POST",
            headers: { "Content-Type": "application/json", ...(tok ? { Authorization: `Bearer ${tok}` } : {}) },
            body: JSON.stringify({
              channel: document.getElementById("vid-sh-channel").value,
              recipient: document.getElementById("vid-sh-recipient").value.trim(),
              recipient_name: document.getElementById("vid-sh-name").value.trim(),
              subject: document.getElementById("vid-sh-subject").value.trim(),
              body: document.getElementById("vid-sh-body").value.trim(),
            }),
          });
          if (!res.ok || !res.body) {
            const errBody = await res.json().catch(() => ({}));
            throw new Error(errBody.detail || "Could not share video script right now.");
          }
          const reader = res.body.getReader();
          const dec = new TextDecoder();
          let buf = "";
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buf += dec.decode(value, { stream: true });
            const frames = buf.split("\n\n");
            buf = frames.pop() || "";
            for (const frame of frames) {
              const line = frame.split("\n").find((l) => l.startsWith("data:"));
              if (!line) continue;
              let ev;
              try { ev = JSON.parse(line.slice(5).trim()); } catch (_e) { continue; }
              if (ev.type === "error") throw new Error(ev.message || "Delivery failed.");
              if (fill) fill.style.width = `${Number(ev.progress || 50)}%`;
              if (pct) pct.textContent = `${Number(ev.progress || 50)}%`;
              if (ttl && ev.label) ttl.textContent = ev.label;
              if (ev.type === "done") {
                setTimeout(() => { document.getElementById("vid-share-modal").hidden = true; }, 650);
              }
            }
          }
        } catch (err) { showError(err.message); }
        finally { if (btn) btn.disabled = false; }
      });

      // Settings modal
      document.getElementById("vid-settings-btn")?.addEventListener("click", () => {
        const s = vidState.settings || {};
        document.getElementById("vid-set-auto").checked = s.auto_generate_daily !== false;
        document.getElementById("vid-set-hour").value = String(s.morning_hour_ist ?? 7);
        document.getElementById("vid-set-min").value = String(s.morning_minute_ist ?? 30);
        document.getElementById("vid-set-tone").value = s.default_tone || "warm_hinglish";
        document.getElementById("vid-set-dur").value = String(s.default_duration || 45);
        document.getElementById("vid-set-name").value = s.recipient_name || vidState.orgContext?.user_name || "";
        document.getElementById("vid-set-wa-auto").checked = Boolean(s.auto_send_whatsapp);
        document.getElementById("vid-set-wa-phone").value = s.recipient_phone || "";
        document.getElementById("vid-set-em-auto").checked = Boolean(s.auto_send_email);
        document.getElementById("vid-set-em-addr").value = s.recipient_email || "";
        document.getElementById("vid-settings-modal").hidden = false;
      });
      ["vid-set-close", "vid-set-cancel"].forEach((id) => {
        document.getElementById(id)?.addEventListener("click", () => { document.getElementById("vid-settings-modal").hidden = true; });
      });
      document.getElementById("vid-settings-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const autoWa = document.getElementById("vid-set-wa-auto").checked;
        const phone = document.getElementById("vid-set-wa-phone").value.trim();
        const autoEm = document.getElementById("vid-set-em-auto").checked;
        const email = document.getElementById("vid-set-em-addr").value.trim();
        if (autoWa && !phone) { showError("Enter a WhatsApp number to enable morning WhatsApp delivery."); return; }
        if (autoEm && !email) { showError("Enter an Email address to enable morning Email delivery."); return; }
        const btn = document.getElementById("vid-set-save");
        if (btn) btn.disabled = true;
        try {
          const resp = await (await vidApi("/settings", {
            method: "POST",
            body: JSON.stringify({
              auto_generate_daily: document.getElementById("vid-set-auto").checked,
              morning_hour_ist: Number(document.getElementById("vid-set-hour").value),
              morning_minute_ist: Number(document.getElementById("vid-set-min").value),
              default_tone: document.getElementById("vid-set-tone").value,
              default_duration: Number(document.getElementById("vid-set-dur").value),
              recipient_name: document.getElementById("vid-set-name").value.trim(),
              auto_send_whatsapp: autoWa,
              recipient_phone: phone,
              auto_send_email: autoEm,
              recipient_email: email,
            }),
          })).json();
          vidState.settings = resp.settings;
          const autoPill = document.getElementById("vid-auto-pill");
          if (autoPill) {
            autoPill.innerHTML = resp.settings.auto_generate_daily
              ? '<i class="far fa-clock"></i> Morning Auto-Script ON'
              : '<i class="far fa-clock"></i> Morning Auto-Script OFF';
            autoPill.className = resp.settings.auto_generate_daily ? "crm-pill is-success" : "crm-pill is-slate";
          }
          document.getElementById("vid-settings-modal").hidden = true;
        } catch (err) { showError(err.message); }
        finally { if (btn) btn.disabled = false; }
      });

      // Excel workbook export
      document.getElementById("vid-xlsx-btn")?.addEventListener("click", async () => {
        const btn = document.getElementById("vid-xlsx-btn");
        if (btn) btn.disabled = true;
        try {
          const res = await vidApi("/export-xlsx");
          const blob = await res.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "wesal-daily-video-tracker.xlsx";
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(url), 1500);
        } catch (err) { showError(err.message); }
        finally { if (btn) btn.disabled = false; }
      });
    }

    async function loadVideoWorkspace() {
      bindVideoStudioEvents();
      try {
        const data = await (await vidApi("/workspace")).json();
        vidState.mp4ComingSoon = data.mp4_render_coming_soon !== false;
        const overlay = document.getElementById("vid-mp4-cs-overlay");
        const blurred = document.getElementById("vid-mp4-blurred");
        if (vidState.mp4ComingSoon) {
          if (overlay) overlay.hidden = false;
          if (blurred) {
            blurred.classList.add("vid-blurred-content");
            blurred.setAttribute("inert", "");
            blurred.setAttribute("aria-hidden", "true");
          }
        } else {
          if (overlay) overlay.hidden = true;
          if (blurred) {
            blurred.classList.remove("vid-blurred-content");
            blurred.removeAttribute("inert");
            blurred.removeAttribute("aria-hidden");
          }
        }
        vidState.logs = data.logs || [];
        vidState.stats = data.stats || {};
        vidState.settings = data.settings || {};
        vidState.shlokas = data.shloka_library || [];
        vidState.consultingTopics = data.consulting_topics || [];
        vidState.orgContext = data.org_context || {};

        const shSelect = document.getElementById("vid-shloka-select");
        if (shSelect) {
          shSelect.innerHTML = '<option value="auto">AI Auto-Select Fresh Shloka (All 18 Chapters · Never Repeats)</option>' +
            vidState.shlokas.map((s) => `<option value="${escapeHtml(s.shloka_id)}">${escapeHtml(s.ref)} — ${escapeHtml(s.theme)}</option>`).join("");
        }

        const chipsEl = document.getElementById("vid-consulting-chips");
        if (chipsEl) {
          chipsEl.innerHTML = vidState.consultingTopics.map((t) =>
            `<button type="button" class="pitch-chip js-vid-topic-chip" data-topic="${escapeHtml(t)}">${escapeHtml(t)}</button>`
          ).join("");
          chipsEl.querySelectorAll(".js-vid-topic-chip").forEach((c) => {
            c.addEventListener("click", () => {
              const box = document.getElementById("vid-custom-topic");
              if (box) box.value = c.getAttribute("data-topic") || "";
            });
          });
        }

        const nextBadge = document.getElementById("vid-hero-next-shloka");
        if (nextBadge && data.next_fresh_shloka) {
          nextBadge.textContent = `${data.next_fresh_shloka.ref} · ${data.next_fresh_shloka.theme}`;
        }
        const orgLbl = document.getElementById("vid-org-label");
        if (orgLbl && vidState.orgContext.company_name) orgLbl.textContent = vidState.orgContext.company_name;

        const schedEl = document.getElementById("vid-hero-sched");
        if (schedEl && vidState.settings) {
          const hr = Number(vidState.settings.morning_hour_ist ?? 7);
          const mn = String(vidState.settings.morning_minute_ist ?? 30).padStart(2, "0");
          const ap = hr >= 12 ? "PM" : "AM";
          const hr12 = ((hr + 11) % 12) + 1;
          schedEl.textContent = vidState.settings.auto_generate_daily
            ? `Morning Auto-Script: ${hr12}:${mn} ${ap} IST`
            : "Morning Auto-Script: Paused";
        }
        const autoPill = document.getElementById("vid-auto-pill");
        if (autoPill && vidState.settings) {
          autoPill.innerHTML = vidState.settings.auto_generate_daily
            ? '<i class="far fa-clock"></i> Morning Auto-Script ON'
            : '<i class="far fa-clock"></i> Morning Auto-Script OFF';
          autoPill.className = vidState.settings.auto_generate_daily ? "crm-pill is-success" : "crm-pill is-slate";
        }

        const toneSel = document.getElementById("vid-tone");
        const durSel = document.getElementById("vid-duration");
        if (toneSel && vidState.settings.default_tone && !vidState.activeVideoId) toneSel.value = vidState.settings.default_tone;
        if (durSel && vidState.settings.default_duration && !vidState.activeVideoId) durSel.value = String(vidState.settings.default_duration);

        renderVideoKpis(vidState.stats);
        renderVideoTrackerTable();
        if (vidState.logs.length && !vidState.activeVideoId) applyVideoToStage(vidState.logs[0]);
      } catch (err) {
        showError(err.message);
      }
    }

    el("gate-forgot").addEventListener("click", () => {
      el("gate-error").textContent = "Password resets are managed in your Wesal CRM Portal. Use 'Continue with Wesal CRM Account' or contact your organization administrator.";
    });
    el("gate-google").addEventListener("click", () => {
      window.location.href = crmLaunchUrl();
    });
    async function signOut() {
      const tok = readSavedToken();
      if (tok) {
        fetch("/api/v1/auth/logout", {
          method: "POST",
          headers: { Authorization: "Bearer " + tok }
        }).catch(() => {});
      }
      localStorage.removeItem(tokenKey);
      sessionStorage.removeItem(tokenKey);
      localStorage.removeItem(legacyTokenKey);
      sessionStorage.removeItem(legacyTokenKey);
      showGate();
    }
    el("profile-sign-out").addEventListener("click", signOut);
    const urlParams = new URLSearchParams(window.location.search);
    const ssoTokenParam = urlParams.get("sso_token");
    const savedToken = readSavedToken();

    function clearStoredTokens() {
      localStorage.removeItem(tokenKey);
      sessionStorage.removeItem(tokenKey);
      localStorage.removeItem(legacyTokenKey);
      sessionStorage.removeItem(legacyTokenKey);
    }

    async function verifyBootSession(token, attempt = 0, existingSyncId = 0) {
      if (isPageUnloading) return;
      const bootSyncId = existingSyncId || beginGlobalSync("Verifying CRM workspace...", 32);
      if (attempt > 0) setGlobalSyncWarn(`Syncing with CRM — retrying (${attempt}/3)...`);

      const controller = new AbortController();
      const timer = setTimeout(() => {
        try { controller.abort(); } catch (_e) {}
      }, 16000);
      let response;
      try {
        response = await fetch("/api/account/me", {
          headers: { Authorization: "Bearer " + token },
          signal: controller.signal
        });
      } catch (_err) {
        clearTimeout(timer);
        if (isPageUnloading) return;
        showDesk(null, { offlineBoot: true });
        if (attempt < 3) {
          const delayMs = [2500, 5000, 8000][attempt] || 5000;
          setGlobalSyncWarn("CRM response delayed — keeping your workspace open, retrying...");
          setTimeout(() => verifyBootSession(token, attempt + 1, bootSyncId), delayMs);
        } else {
          endGlobalSync(false, "CRM connection delayed", bootSyncId);
          showError("CRM sync is taking longer than expected. Your session is preserved — try refreshing in a moment.");
        }
        return;
      }
      clearTimeout(timer);
      if (isPageUnloading) return;

      if (response.status === 401) {
        clearStoredTokens();
        resetGlobalSync();
        if (el("gate-error")) {
          el("gate-error").textContent = "Your session expired. Please sign in to continue.";
        }
        showGate();
        return;
      }

      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        if (response.status === 403 && errBody && String(errBody.detail || "").toLowerCase().includes("entitlement")) {
          clearStoredTokens();
          endGlobalSync(false, "Workspace access restricted", bootSyncId);
          if (el("gate-error")) el("gate-error").textContent = errBody.detail;
          showGate();
          return;
        }
        showDesk(null, { offlineBoot: true });
        if (attempt < 3) {
          const delayMs = [2500, 5000, 8000][attempt] || 5000;
          setGlobalSyncWarn("Server busy syncing with CRM — retrying shortly...");
          setTimeout(() => verifyBootSession(token, attempt + 1, bootSyncId), delayMs);
        } else {
          endGlobalSync(false, "CRM sync delayed", bootSyncId);
          showError(errBody.detail || "Workspace sync took too long. Your session is safe — please retry in a moment.");
        }
        return;
      }

      const account = await response.json().catch(() => null);
      showDesk(account);
      endGlobalSync(true, "Synced with CRM", bootSyncId);
    }

    if (ssoTokenParam) {
      el("gate-error").textContent = "";
      if (el("gate-title")) el("gate-title").innerHTML = "Connecting to <span>Wesal.ai</span>...";
      const ssoSyncId = beginGlobalSync("Connecting CRM Workspace...", 35);
      fetch("/api/v1/auth/sso-exchange", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sso_token: ssoTokenParam })
      })
        .then(async (res) => {
          const data = await res.json().catch(() => ({}));
          if (!res.ok) throw new Error(data.detail || "CRM SSO exchange failed.");
          keepToken(data.token, true);
          urlParams.delete("sso_token");
          const cleanQs = urlParams.toString();
          window.history.replaceState({}, document.title, window.location.pathname + (cleanQs ? "?" + cleanQs : ""));
          paintAccount(data);
          showDesk();
          endGlobalSync(true, "CRM Workspace connected", ssoSyncId);
        })
        .catch((err) => {
          if (isPageUnloading) return;
          endGlobalSync(false, "CRM login failed", ssoSyncId);
          if (el("gate-title")) el("gate-title").innerHTML = "Sign In to <span>Wesal.ai</span>";
          el("gate-error").textContent = err.message || "CRM SSO login failed.";
          showGate();
        });
    } else if (!savedToken) {
      resetGlobalSync();
      showGate();
    } else {
      verifyBootSession(savedToken, 0);
    }
  