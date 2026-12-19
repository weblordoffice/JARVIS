/* Auto-extracted CRM Management Copilot Card Renderer Engine (All 96 Tools) for Wesal.ai */
(function () {
    "use strict";

    function scrollResponseIntoReadingPosition(container) {
        if (!container || typeof container.scrollIntoView !== "function") return 0;
        try {
            container.scrollIntoView({ behavior: "smooth", block: "nearest" });
        } catch (e) {}
        return 0;
    }

    function scheduleScrollCueCheck(container, _anchorTop) {
        if (!container || typeof window.requestAnimationFrame !== "function") return;
        window.requestAnimationFrame(function () {
            try {
                scrollResponseIntoReadingPosition(container);
            } catch (_e) {}
        });
    }

    window.sendPromptFromEl = function (el) {
        if (!el) return;
        const prompt = el.getAttribute("data-prompt") || "";
        if (prompt.trim()) sendQuickPrompt(prompt);
    };

    function safeHref(raw) {
        const s = String(raw || "").trim();
        if (!s) return "#";
        if ((s.startsWith("/") && !s.startsWith("//")) || /^https?:\/\//i.test(s)) {
            return escapeHtml(s);
        }
        return "#";
    }

    window.recordFeedback = function (btn, type) {
        if (!btn) return;
        const row = btn.closest(".message-feedback-row");
        if (row) {
            row.querySelectorAll(".btn-feedback").forEach(function (el) {
                el.classList.remove("is-active");
            });
        }
        btn.classList.add("is-active");
        btn.setAttribute("data-feedback", type);
    };

    window.copyMessageText = function (btn) {
        const wrap = btn ? btn.closest(".wesal-copilot-bot-wrap") : null;
        if (!wrap || !navigator.clipboard) return;
        const txt = wrap.innerText || "";
        navigator.clipboard.writeText(txt).then(function () {
            const prev = btn.innerHTML;
            btn.innerHTML = '<i class="fa fa-check text-success"></i>';
            setTimeout(function () { btn.innerHTML = prev; }, 1400);
        }).catch(function () {});
    };

    window.sendQuickPrompt = function (text) {
        if (!text) return;
        if (window.WESAL_COPILOT_BRIDGE && typeof window.WESAL_COPILOT_BRIDGE.sendPrompt === "function") {
            window.WESAL_COPILOT_BRIDGE.sendPrompt(String(text));
        }
    };

    window.dispatchCopilotCadence = function (channel, cardId, leadId, quoteId, encRecipient, encCompany) {
        const msgEl = document.getElementById(cardId + (channel === "email" ? "-email-body" : "-wa-body"));
        const message = msgEl ? msgEl.innerText.trim() : "";
        if (message && navigator.clipboard) {
            navigator.clipboard.writeText(message).catch(function () {});
        }
        const company = decodeURIComponent(encCompany || "");
        window.sendQuickPrompt("Approve cadence touchpoint for " + (company || ("quote #" + quoteId)));
    };

        function escapeHtml(str) {
            if (!str) return '';
            return String(str)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#039;');
        }

        function formatNumber(num) {
            if (!num && num !== 0) return '0.00';
            return Number(num).toLocaleString('en-IN', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
            });
        }

        function formatInlineMarkdown(str) {
            let escaped = escapeHtml(str);
            escaped = escaped.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
            escaped = escaped.replace(/\*(.*?)\*/g, '<em>$1</em>');
            escaped = escaped.replace(/`([^`]+)`/g, '<code class="ai-code-span">$1</code>');
            return escaped;
        }

        function formatMarkdownText(text) {
            if (!text) return '';
            
            // Split into paragraphs / blocks by double newlines
            const rawBlocks = text.split(/\n{2,}/);
            const htmlBlocks = rawBlocks.map(block => {
                let trimmed = block.trim();
                if (!trimmed) return '';

                // Check for block-level dividers, headings, or blockquotes
                if (trimmed === '---' || trimmed === '***') {
                    return '<hr class="ai-md-divider">';
                }
                if (trimmed.startsWith('#### ')) {
                    return `<div class="ai-text-subheading">${formatInlineMarkdown(trimmed.slice(5))}</div>`;
                }
                if (trimmed.startsWith('### ')) {
                    return `<div class="ai-text-heading">${formatInlineMarkdown(trimmed.slice(4))}</div>`;
                }
                if (trimmed.startsWith('## ')) {
                    return `<div class="ai-text-heading" style="font-size: 14.5px;">${formatInlineMarkdown(trimmed.slice(3))}</div>`;
                }
                if (trimmed.startsWith('> ')) {
                    return `<blockquote class="ai-blockquote">${formatInlineMarkdown(trimmed.slice(2))}</blockquote>`;
                }

                // Process lines inside block
                const lines = trimmed.split('\n');
                let isList = false;
                let listHtml = '';
                let normalLines = [];

                for (let i = 0; i < lines.length; i++) {
                    const rawLine = lines[i];
                    const leadingSpaces = (rawLine.match(/^\s*/) || [''])[0].length;
                    const line = rawLine.trim();
                    if (!line) continue;
                    const numMatch = line.match(/^(\d+)\.\s+(.*)$/);
                    const bulletMatch = line.match(/^[-*•]\s+(.*)$/);

                    if (numMatch) {
                        isList = true;
                        const content = formatInlineMarkdown(numMatch[2]);
                        const nestCls = leadingSpaces >= 2 ? ' is-nested' : '';
                        listHtml += `<li class="ai-list-item${nestCls}"><span class="ai-list-num">${numMatch[1]}.</span><span>${content}</span></li>`;
                    } else if (bulletMatch) {
                        isList = true;
                        const content = formatInlineMarkdown(bulletMatch[1]);
                        const nestCls = leadingSpaces >= 2 ? ' is-nested' : '';
                        listHtml += `<li class="ai-list-item${nestCls}"><span class="ai-list-bullet">&bull;</span><span>${content}</span></li>`;
                    } else {
                        if (isList) {
                            normalLines.push(`<ul class="ai-list-group">${listHtml}</ul>`);
                            listHtml = '';
                            isList = false;
                        }
                        if (line === '---' || line === '***') {
                            normalLines.push('<hr class="ai-md-divider">');
                        } else if (line.startsWith('#### ')) {
                            normalLines.push(`<div class="ai-text-subheading">${formatInlineMarkdown(line.slice(5))}</div>`);
                        } else if (line.startsWith('### ')) {
                            normalLines.push(`<div class="ai-text-heading">${formatInlineMarkdown(line.slice(4))}</div>`);
                        } else if (line.startsWith('> ')) {
                            normalLines.push(`<blockquote class="ai-blockquote">${formatInlineMarkdown(line.slice(2))}</blockquote>`);
                        } else {
                            normalLines.push(formatInlineMarkdown(line));
                        }
                    }
                }

                if (isList) {
                    normalLines.push(`<ul class="ai-list-group">${listHtml}</ul>`);
                }

                return `<p>${normalLines.join('<br>')}</p>`;
            });

            return htmlBlocks.filter(b => b.length > 0).join('');
        }

        window.copyDraftBody = function(btn, draftId) {
            const el = document.getElementById(draftId);
            if (!el) return;
            navigator.clipboard.writeText(el.innerText).then(() => {
                const orig = btn.innerHTML;
                btn.innerHTML = '<i class="fa fa-check text-success mr-1"></i> Copied!';
                setTimeout(() => { btn.innerHTML = orig; }, 1500);
            });
        };

        function getCalloutToneMeta(tone) {
            const t = String(tone || 'executive').toLowerCase();
            if (t === 'cautionary') return { cls: 'is-cautionary', icon: 'fas fa-exclamation-triangle text-warning' };
            if (t === 'celebratory') return { cls: 'is-celebratory', icon: 'fas fa-trophy text-success' };
            if (t === 'action') return { cls: 'is-action', icon: 'fas fa-shield-alt text-primary' };
            return { cls: '', icon: 'fas fa-lightbulb text-primary' };
        }

        function formatMarkdownInline(str) {
            return formatMarkdownText(String(str || '')).replace(/^<p>|<\/p>$/gi, '');
        }

        function createCopilotResponseShell(containerId) {
            return `
                <div class="copilot-agent-header">
                    <div class="copilot-agent-icon-wrap">
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                            <circle cx="12" cy="12" r="3.5" fill="#f59e0b" />
                            <ellipse cx="12" cy="12" rx="9" ry="3.8" stroke="#3b82f6" stroke-width="1.8" transform="rotate(-30 12 12)" />
                            <ellipse cx="12" cy="12" rx="9" ry="3.8" stroke="#f59e0b" stroke-width="1.8" transform="rotate(45 12 12)" />
                        </svg>
                    </div>
                    <span class="copilot-agent-name">Copilot</span>
                </div>
                <div class="copilot-blocks-stack" id="${containerId}-blocks"></div>
                <div class="message-feedback-row" id="${containerId}-footer" style="display: none;">
                    <button type="button" class="btn-feedback" title="Helpful" onclick="recordFeedback(this, 'like')"><i class="fa fa-thumbs-up"></i></button>
                    <button type="button" class="btn-feedback" title="Not helpful" onclick="recordFeedback(this, 'dislike')"><i class="fa fa-thumbs-down"></i></button>
                    <button type="button" class="btn-feedback" title="Copy response" onclick="copyMessageText(this)"><i class="fa fa-copy"></i></button>
                </div>
            `;
        }

        function buildTraceMirrorHtml(containerId, trace, payload = {}) {
            if (!trace) return '';
            const toolName = trace.tool_name || (payload.tool_call && payload.tool_call.name) || 'crm-lookup';
            const latency = (trace.telemetry && trace.telemetry.latency_ms) || (payload.tool_call && payload.tool_call.latency_ms) || 38;
            const hasScanned = trace.telemetry && trace.telemetry.scanned_count !== undefined && trace.telemetry.scanned_count !== null;
            const scanned = hasScanned ? Number(trace.telemetry.scanned_count).toLocaleString() : '';
            const hasMatched = trace.telemetry && trace.telemetry.matched_count !== undefined && trace.telemetry.matched_count !== null;
            const matched = hasMatched ? Number(trace.telemetry.matched_count).toLocaleString() : '';
            const intent = trace.intent || 'Retrieved workspace CRM data.';
            const reasoning = trace.reasoning || trace.summary || 'Processed workspace query using active permissions.';
            const security = trace.security_status || 'Workspace scoped';
            const paramsStr = JSON.stringify(trace.parameters || {}, null, 2);
            const elapsedSec = (window.copilotThinkingElapsed && window.copilotThinkingElapsed[containerId]) || null;

            let summaryMetric = 'Completed';
            if (hasScanned && hasMatched) {
                summaryMetric = `Reviewed ${scanned} records · ${matched} matched`;
            } else if (hasMatched) {
                summaryMetric = `${matched} record${Number(trace.telemetry.matched_count) === 1 ? '' : 's'} matched`;
            } else {
                summaryMetric = intent;
            }
            const headerTitle = elapsedSec ? `Thought for ${elapsedSec}s` : summaryMetric;
            const headerSubtitle = elapsedSec ? summaryMetric : '';

            return `
                <div class="inline-brain-mirror completed collapsed" id="${containerId}-brain-mirror">
                    <div class="ibm-header" onclick="toggleInlineBrainMirror('${containerId}-brain-mirror')">
                        <div class="ibm-header-left">
                            <span class="ibm-live-beacon"></span>
                            <span class="ibm-title">${escapeHtml(headerTitle)}</span>
                            ${headerSubtitle ? `<span class="ibm-status-tag">${escapeHtml(headerSubtitle)}</span>` : ''}
                        </div>
                        <div class="ibm-header-right">
                            <span class="ibm-timer">${latency} ms</span>
                            <span class="font-11 text-muted">Thought trace</span>
                            <i class="fa fa-chevron-down ibm-chevron"></i>
                        </div>
                    </div>
                    <div class="ibm-body-wrap">
                        <div class="ibm-body-inner">
                            <div class="ibm-body" id="${containerId}-ibm-body">
                                <div class="ibm-timeline-rail mb-2">
                                    <div class="ibm-step-row done">
                                        <div class="ibm-step-icon"><i class="fa fa-check"></i></div>
                                        <div class="flex-grow-1">
                                            <div class="ibm-step-title">Intent &amp; Scope Checked <span class="ent-badge ent-badge-neutral ml-1" style="font-size: 10px; padding: 1px 6px;">${escapeHtml(security)}</span></div>
                                            <div class="ibm-step-detail">${escapeHtml(intent)}</div>
                                        </div>
                                    </div>
                                    <div class="ibm-step-row done">
                                        <div class="ibm-step-icon"><i class="fa fa-check"></i></div>
                                        <div class="flex-grow-1">
                                            <div class="ibm-step-title">Reasoning Summary</div>
                                            <div class="ibm-step-detail">${escapeHtml(reasoning)}</div>
                                        </div>
                                    </div>
                                </div>
                                <div class="ibm-dev-toggle-wrap">
                                    <span class="ibm-dev-toggle" onclick="toggleTechTrace('${containerId}-tech')">
                                        <span class="font-11 text-muted">View step details</span>
                                        <i class="fa fa-chevron-right font-9 ml-1 text-muted" id="${containerId}-tech-icon"></i>
                                    </span>
                                    <div class="ibm-dev-details" id="${containerId}-tech" style="display: none;">
                                        <div class="ibm-tool-badge-row mb-2">
                                            <span class="ibm-tool-pill">${escapeHtml(toolName)}</span>
                                            ${scanned ? `<span class="ibm-meta-pill">Checked: <strong>${scanned}</strong></span>` : ''}
                                            ${matched !== '' ? `<span class="ibm-meta-pill">Found: <strong>${matched}</strong></span>` : ''}
                                        </div>
                                        <div class="d-flex align-items-center justify-content-between mb-1 font-10 text-muted">
                                            <span>Request Summary</span>
                                            <button type="button" class="btn btn-xs btn-link p-0 text-primary font-10" onclick="copyTraceParams(this, '${containerId}')">Copy</button>
                                        </div>
                                        <pre class="ibm-params-code" id="${containerId}-params">${escapeHtml(paramsStr)}</pre>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }

        function renderSingleResponseBlock(containerId, blk, idx) {
            if (!blk || !blk.type) return '';
            if (blk.type === 'trace') {
                window.copilotMessageTraces = window.copilotMessageTraces || {};
                window.copilotMessageTraces[containerId] = blk.trace_data;
                return buildTraceMirrorHtml(containerId, blk.trace_data, { tool_call: { latency_ms: blk.latency_ms, name: blk.tool_name } });
            }
            if (blk.type === 'narrative') {
                const cls = blk.variant === 'closing' ? 'is-closing' : (blk.variant === 'analysis' ? 'is-analysis' : '');
                return `<div class="ai-text-content copilot-block-narrative ${cls}" id="${containerId}-blk-${idx}">${formatMarkdownText(blk.markdown || '')}</div>`;
            }
            if (blk.type === 'widget' && blk.renderer_type && blk.data) {
                const wrapCls = blk.suppress_internal_pills ? 'copilot-widget-in-block' : '';
                const widgetData = blk.suppress_internal_pills ? Object.assign({}, blk.data, { follow_up_pills: [] }) : blk.data;
                return `<div class="${wrapCls}">${renderDomainGenerativeComponent(blk.renderer_type, widgetData)}</div>`;
            }
            if (blk.type === 'callout') {
                const meta = getCalloutToneMeta(blk.tone);
                const bullets = Array.isArray(blk.bullets) ? blk.bullets.filter(Boolean) : [];
                return `
                    <div class="copilot-insight-callout ${meta.cls}">
                        <div class="copilot-callout-head"><i class="${meta.icon}"></i><span>${escapeHtml(blk.title || 'Key Signal')}</span></div>
                        ${blk.summary ? `<div class="copilot-callout-body">${formatMarkdownText(blk.summary)}</div>` : ''}
                        ${bullets.length ? `<ul class="copilot-callout-bullets">${bullets.map(b => `<li>${formatMarkdownInline(b)}</li>`).join('')}</ul>` : ''}
                    </div>
                `;
            }
            if (blk.type === 'suggestions' && Array.isArray(blk.pills) && blk.pills.length) {
                return `<div class="copilot-suggestions-dock">${entRenderFollowUpBar(blk.pills, blk.label || 'Suggested next steps')}</div>`;
            }
            return '';
        }

        function renderAiResponse(containerId, payload, animate = true, options = {}) {
            const container = document.getElementById(containerId);
            if (!container) return;

            if (window.copilotThinkingStarts && window.copilotThinkingStarts[containerId]) {
                window.copilotThinkingElapsed = window.copilotThinkingElapsed || {};
                if (!window.copilotThinkingElapsed[containerId]) {
                    window.copilotThinkingElapsed[containerId] = ((Date.now() - window.copilotThinkingStarts[containerId]) / 1000).toFixed(1);
                }
            }

            // Clear any running live timer for this message
            if (window.copilotTimers && window.copilotTimers[containerId]) {
                clearInterval(window.copilotTimers[containerId]);
                delete window.copilotTimers[containerId];
            }

            if (window.copilotActiveStreamInterval) {
                clearInterval(window.copilotActiveStreamInterval);
                window.copilotActiveStreamInterval = null;
            }

            // Modern Interleaved Multi-Block Pipeline (with automatic instant playback for saved history)
            if (Array.isArray(payload.response_blocks) && payload.response_blocks.length > 0) {
                container.innerHTML = createCopilotResponseShell(containerId);
                const stackEl = document.getElementById(`${containerId}-blocks`);
                const footEl = document.getElementById(`${containerId}-footer`);
                if (stackEl) {
                    stackEl.innerHTML = payload.response_blocks.map((blk, i) => renderSingleResponseBlock(containerId, blk, i)).join('');
                }
                if (footEl) footEl.style.display = 'flex';
                if (!options || !options.isHistorical) {
                    const anchorTop = scrollResponseIntoReadingPosition(container);
                    scheduleScrollCueCheck(container, anchorTop);
                }
                return;
            }

            let headerHtml = `
                <div class="copilot-agent-header">
                    <div class="copilot-agent-icon-wrap">
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                            <circle cx="12" cy="12" r="3.5" fill="#f59e0b" />
                            <ellipse cx="12" cy="12" rx="9" ry="3.8" stroke="#3b82f6" stroke-width="1.8" transform="rotate(-30 12 12)" />
                            <ellipse cx="12" cy="12" rx="9" ry="3.8" stroke="#f59e0b" stroke-width="1.8" transform="rotate(45 12 12)" />
                        </svg>
                    </div>
                    <span class="copilot-agent-name">Copilot</span>
                </div>
            `;

            let mirrorHtml = '';

            // If an execution trace exists, render an understated collapsed summary bar
            if (payload.execution_trace) {
                window.copilotMessageTraces = window.copilotMessageTraces || {};
                window.copilotMessageTraces[containerId] = payload.execution_trace;
                mirrorHtml = buildTraceMirrorHtml(containerId, payload.execution_trace, payload);
            }

            let cardHtml = '';
            if (payload.renderer_type && payload.data) {
                cardHtml += renderDomainGenerativeComponent(payload.renderer_type, payload.data);
            }

            // Only render an action card if the response explicitly states that action drafts were prepared
            const hasDrafts = payload.has_action_drafts === true || 
                (payload.data && payload.data.drafts_count > 0 && payload.renderer_type !== 'deals_table' && payload.renderer_type !== 'cadence_script_card');

            if (hasDrafts) {
                cardHtml += `
                    <div class="action-card-draft my-2">
                        <div class="d-flex align-items-center">
                            <div class="action-card-icon">
                                <i class="ti-email font-18"></i>
                            </div>
                            <div>
                                <div class="font-weight-bold font-14 text-dark">Action drafts prepared</div>
                                <small class="text-muted">Review recipients and message content before execution.</small>
                            </div>
                        </div>
                        <div class="action-card-buttons">
                            <button type="button" class="btn-draft-primary" onclick="sendQuickPrompt('Review prepared actions')">Review drafts</button>
                            <button type="button" class="btn-draft-secondary" onclick="sendQuickPrompt('Edit request parameters')">Edit request</button>
                        </div>
                    </div>
                    <div class="action-card-subnote">No messages sent. No CRM records changed.</div>
                `;
            }

            const footerHtml = `
                <div class="message-feedback-row">
                    <button type="button" class="btn-feedback" title="Helpful" onclick="recordFeedback(this, 'like')"><i class="fa fa-thumbs-up"></i></button>
                    <button type="button" class="btn-feedback" title="Not helpful" onclick="recordFeedback(this, 'dislike')"><i class="fa fa-thumbs-down"></i></button>
                    <button type="button" class="btn-feedback" title="Copy response" onclick="copyMessageText(this)"><i class="fa fa-copy"></i></button>
                </div>
            `;

            container.innerHTML = headerHtml + mirrorHtml + `<div class="ai-text-content mb-2" id="${containerId}-text"></div>` + cardHtml + footerHtml;

            const textEl = document.getElementById(`${containerId}-text`);
            const rawText = payload.answer || '';

            if (options && options.isHistorical) {
                if (textEl) textEl.innerHTML = formatMarkdownText(rawText);
                return;
            }

            if (!animate || rawText.length < 40) {
                if (textEl) textEl.innerHTML = formatMarkdownText(rawText);
                const anchorTop = scrollResponseIntoReadingPosition(container);
                scheduleScrollCueCheck(container, anchorTop);
                return;
            }

            // Anchor viewport smoothly to the top of Copilot's response before streaming begins
            const anchorTop = scrollResponseIntoReadingPosition(container);

            // Word-by-word streaming typewriter animation (keeps top anchored so reading stays smooth)
            const words = rawText.split(' ');
            let wordIdx = 0;
            let currentText = '';

            window.copilotActiveStreamInterval = setInterval(() => {
                if (wordIdx < words.length) {
                    currentText += (wordIdx === 0 ? '' : ' ') + words[wordIdx];
                    wordIdx++;
                    if (textEl) textEl.innerHTML = formatMarkdownText(currentText);
                } else {
                    clearInterval(window.copilotActiveStreamInterval);
                    window.copilotActiveStreamInterval = null;
                    if (textEl) textEl.innerHTML = formatMarkdownText(rawText);
                    scheduleScrollCueCheck(container, anchorTop);
                }
            }, 20);
        }

        window.toggleInlineBrainMirror = function(mirrorId) {
            const el = document.getElementById(mirrorId);
            if (!el) return;
            el.classList.toggle('collapsed');
        };

        window.copyTraceParams = function(btn, containerId) {
            const codeEl = document.getElementById(`${containerId}-params`);
            if (!codeEl) return;
            navigator.clipboard.writeText(codeEl.innerText).then(() => {
                const orig = btn.innerText;
                btn.innerText = 'Copied!';
                setTimeout(() => { btn.innerText = orig; }, 1500);
            });
        };

        window.toggleTechTrace = function(techId) {
            const el = document.getElementById(techId);
            const icon = document.getElementById(`${techId}-icon`);
            if (!el) return;
            if (el.style.display === 'none') {
                el.style.display = 'block';
                if (icon) icon.className = 'fa fa-chevron-down font-9 ml-1 text-muted';
            } else {
                el.style.display = 'none';
                if (icon) icon.className = 'fa fa-chevron-right font-9 ml-1 text-muted';
            }
        };

        function renderAiError(containerId, errorMsg, lastQuery = '') {
            if (window.copilotTimers && window.copilotTimers[containerId]) {
                clearInterval(window.copilotTimers[containerId]);
                delete window.copilotTimers[containerId];
            }
            const container = document.getElementById(containerId);
            if (!container) return;
            container.innerHTML = `
                <div class="copilot-agent-header">
                    <div class="copilot-agent-icon-wrap">
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                            <circle cx="12" cy="12" r="3.5" fill="#f59e0b" />
                            <ellipse cx="12" cy="12" rx="9" ry="3.8" stroke="#3b82f6" stroke-width="1.8" transform="rotate(-30 12 12)" />
                            <ellipse cx="12" cy="12" rx="9" ry="3.8" stroke="#f59e0b" stroke-width="1.8" transform="rotate(45 12 12)" />
                        </svg>
                    </div>
                    <span class="copilot-agent-name">Copilot</span>
                </div>
                <div class="copilot-generative-card bg-white rounded-lg border shadow-sm overflow-hidden mb-2" style="border-color: #fed7aa; border-left: 4px solid #f97316;">
                    <div class="p-3 bg-light border-bottom d-flex align-items-center justify-content-between">
                        <div class="d-flex align-items-center">
                            <span class="badge badge-warning text-dark font-11 px-2 py-0.5 mr-2"><i class="fa fa-exclamation-triangle mr-1"></i> Request Advisory</span>
                            <span class="font-weight-600 font-12 text-dark">Action Could Not Complete</span>
                        </div>
                        <span class="text-muted font-11">Safety Check Enforced</span>
                    </div>
                    <div class="p-3">
                        <div class="text-secondary font-12 mb-2 leading-relaxed">
                            ${escapeHtml(errorMsg)}
                        </div>
                        <div class="d-flex align-items-center flex-wrap gap-2 pt-1 border-top mt-2" style="border-color: #f1f5f9 !important;">
                            ${lastQuery ? `<button type="button" class="btn btn-xs btn-outline-primary px-2.5 py-1 font-11 rounded" data-prompt="${escapeHtml(lastQuery)}" onclick="sendPromptFromEl(this)"><i class="fa fa-sync-alt mr-1"></i> Retry Request</button>` : ''}
                            <button type="button" class="btn btn-xs btn-outline-secondary px-2.5 py-1 font-11 rounded" onclick="sendQuickPrompt('List priority leads')"><i class="fa fa-list mr-1"></i> Show Priority Leads</button>
                            <button type="button" class="btn btn-xs btn-outline-secondary px-2.5 py-1 font-11 rounded" onclick="sendQuickPrompt('Audit uncontacted stale leads')"><i class="fa fa-clock mr-1"></i> Inactivity Audit</button>
                        </div>
                    </div>
                </div>
            `;
            scrollResponseIntoReadingPosition(container);
        }

        // Shared Enterprise Tool Rendering Helpers
        window.copilotAppUrl = function(path) {
            const rawBase = (window.CRM_WORKSPACE_BASE || (window.WESAL_COPILOT_BRIDGE && window.WESAL_COPILOT_BRIDGE.crmBaseUrl) || (window.WESAL_ENV && window.WESAL_ENV.crmBaseUrl) || '/');
            const base = String(rawBase).replace(/\/+$/, '') + '/';
            return base + String(path || '').replace(/^\/+/, '');
        };

        window.sendPromptFromEl = function(el) {
            if (!el) return;
            const prompt = el.getAttribute('data-prompt') || '';
            if (prompt.trim()) sendQuickPrompt(prompt);
        };

        function entGetStageDotClass(status) {
            const s = String(status || '').toLowerCase();
            if (s === 'won' || s === 'closed won' || s === 'converted') return 'ent-dot-success';
            if (s === 'lost' || s === 'closed lost' || s === 'dead') return 'ent-dot-danger';
            if (s === 'negotiation' || s === 'quotation sent' || s === 'meeting' || s === 'proposal') return 'ent-dot-warn';
            return 'ent-dot-muted';
        }

        function entRenderHeatBadge(score, tier) {
            const t = String(tier || 'COLD').toUpperCase();
            const s = (score !== undefined && score !== null) ? Number(score) : 0;
            if (t === 'HOT') {
                return `<span class="ent-badge ent-badge-danger"><span class="ent-badge-dot ent-dot-danger"></span>${s} · Hot</span>`;
            }
            if (t === 'WARM') {
                return `<span class="ent-badge ent-badge-warn"><span class="ent-badge-dot ent-dot-warn"></span>${s} · Warm</span>`;
            }
            return `<span class="ent-badge ent-badge-neutral"><span class="ent-badge-dot ent-dot-muted"></span>${s} · Cold</span>`;
        }

        function entRenderSourcesBar(sources) {
            if (!sources || !sources.length) return '';
            let html = '<div class="response-sources-row mb-2"><span>Sources:</span>';
            sources.forEach((s, idx) => {
                if (idx > 0) html += '<span class="text-muted">|</span>';
                html += `<a href="${safeHref(s.url)}"><i class="${escapeHtml(s.icon || 'ti-link')} font-11"></i> ${escapeHtml(s.label)}</a>`;
            });
            html += '</div>';
            return html;
        }

        function entRenderFollowUpBar(pills, label = 'Next steps') {
            if (!pills || !pills.length) return '';
            let html = `<div class="copilot-suggested-header">${escapeHtml(label)}</div><div class="copilot-suggested-pills-wrap">`;
            pills.forEach(p => {
                const promptVal = (typeof p === 'string') ? p : (p.prompt || p.label || '');
                const labelVal = (typeof p === 'string') ? p : (p.label || p.prompt || '');
                html += `<button type="button" class="btn-next-action-pill" data-prompt="${escapeHtml(promptVal)}" onclick="sendPromptFromEl(this)"><i class="fa fa-arrow-right font-10 text-muted"></i> <span>${escapeHtml(labelVal)}</span></button>`;
            });
            html += '</div>';
            return html;
        }

        function renderDomainGenerativeComponent(type, data) {
            if (type === 'deals_table') {
                return renderDealsTable(data);
            } else if (type === 'leads_table') {
                return renderLeadsTable(data);
            } else if (type === 'lead_dossier_card') {
                return renderLeadDossierCard(data);
            } else if (type === 'stale_leads_card') {
                return renderStaleLeadsCard(data);
            } else if (type === 'unassigned_leads_card') {
                return renderUnassignedLeadsCard(data);
            } else if (type === 'leads_by_source_card') {
                return renderLeadsBySourceCard(data);
            } else if (type === 'lead_heat_score_card') {
                return renderLeadHeatScoreCard(data);
            } else if (type === 'duplicate_leads_card') {
                return renderDuplicateLeadsCard(data);
            } else if (type === 'action_confirmation_card') {
                return renderActionConfirmationCard(data);
            } else if (type === 'lead_activity_timeline_card') {
                return renderLeadActivityTimelineCard(data);
            } else if (type === 'cadence_script_card') {
                return renderCadenceCard(data);
            } else if (type === 'order_collection_card') {
                return renderOrderCollectionCard(data);
            } else if (type === 'orders_summary_card') {
                return renderOrdersSummaryCard(data);
            } else if (type === 'order_detail_card') {
                return renderOrderDetailCard(data);
            } else if (type === 'order_payments_card') {
                return renderOrderPaymentsCard(data);
            } else if (type === 'products_catalog_card') {
                return renderProductsCatalogCard(data);
            } else if (type === 'product_detail_card') {
                return renderProductDetailCard(data);
            } else if (type === 'product_catalog_stats_card') {
                return renderProductCatalogStatsCard(data);
            } else if (type === 'top_quoted_products_card') {
                return renderTopQuotedProductsCard(data);
            } else if (type === 'product_usage_dependencies_card') {
                return renderProductUsageDependenciesCard(data);
            } else if (type === 'outstanding_aging_card') {
                return renderOutstandingAgingCard(data);
            } else if (type === 'customer_360_card') {
                return renderCustomer360Card(data);
            } else if (type === 'dashboard_kpis_card') {
                return renderDashboardKpisCard(data);
            } else if (type === 'deal_slippage_card') {
                return renderDealSlippageCard(data);
            } else if (type === 'revenue_forecast_card') {
                return renderRevenueForecastCard(data);
            } else if (type === 'next_best_actions_card') {
                return renderNextBestActionsCard(data);
            } else if (type === 'opportunity_prediction_card') {
                return renderOpportunityPredictionCard(data);
            } else if (type === 'monthly_crm_trends_card') {
                return renderMonthlyCrmTrendsCard(data);
            } else if (type === 'lead_status_distribution_card') {
                return renderLeadStatusDistributionCard(data);
            } else if (type === 'lead_timeline_summary_card') {
                return renderLeadTimelineSummaryCard(data);
            } else if (type === 'staff_directory_card') {
                return renderStaffDirectoryCard(data);
            } else if (type === 'aging_export_card') {
                return renderAgingExportCard(data);
            } else if (type === 'sales_performance_export_card') {
                return renderSalesPerformanceExportCard(data);
            } else if (type === 'staff_profile_card') {
                return renderStaffProfileCard(data);
            } else if (type === 'company_settings_card') {
                return renderCompanySettingsCard(data);
            } else if (type === 'lead_ai_score_card') {
                return renderLeadAiScoreCard(data);
            } else if (type === 'cadence_queue_card') {
                return renderCadenceQueueCard(data);
            } else if (type === 'cadence_summary_card') {
                return renderCadenceSummaryCard(data);
            } else if (type === 'cadence_scorecard_card') {
                return renderCadenceScorecardCard(data);
            } else if (type === 'snoozed_reminders_card') {
                return renderSnoozedRemindersCard(data);
            } else if (type === 'cold_candidates_card') {
                return renderColdCandidatesCard(data);
            } else if (type === 'multithreading_score_card') {
                return renderMultithreadingScoreCard(data);
            } else if (type === 'pipeline_weekly_delta_card') {
                return renderPipelineWeeklyDeltaCard(data);
            } else if (type === 'deal_slippage_alerts_card') {
                return renderDealSlippageAlertsCard(data);
            } else if (type === 'single_threaded_risk_deals_card') {
                return renderSingleThreadedRiskDealsCard(data);
            } else if (type === 'opportunity_strategy_sim_card') {
                return renderOpportunityStrategySimCard(data);
            } else if (type === 'staff_leaderboard') {
                return renderStaffLeaderboardCard(data);
            } else if (type === 'lead_export_card') {
                return renderLeadExportCard(data);
            } else if (type === 'quotation_export_card') {
                return renderQuotationExportCard(data);
            } else if (type === 'proforma_browser_card') {
                return renderProformaBrowserCard(data);
            } else if (type === 'pi_detail_card') {
                return renderPiDetailCard(data);
            } else if (type === 'pi_line_items_card') {
                return renderPiLineItemsCard(data);
            } else if (type === 'account_pis_history_card') {
                return renderAccountPisHistoryCard(data);
            } else if (type === 'quotations_browser_card') {
                return renderQuotationsBrowserCard(data);
            } else if (type === 'quotation_detail_card') {
                return renderQuotationDetailCard(data);
            } else if (type === 'quotation_line_items_card') {
                return renderQuotationLineItemsCard(data);
            } else if (type === 'high_discount_quotations_card') {
                return renderHighDiscountQuotationsCard(data);
            } else if (type === 'account_quotations_history_card') {
                return renderAccountQuotationsHistoryCard(data);
            } else if (type === 'discount_simulation_card') {
                return renderDiscountSimulationCard(data);
            } else if (type === 'quotation_card') {
                return renderQuotationCard(data);
            } else if (type === 'lead_card') {
                return renderLeadCard(data);
            } else if (type === 'guidance_card') {
                return renderGuidanceCard(data);
            } else if (type === 'permission_denied_card') {
                return renderPermissionDeniedCard(data);
            }
            return '';
        }

        function renderPermissionDeniedCard(data) {
            const role = data.role_name || 'Current Role';
            const reason = data.reason || 'You do not have permission to perform this action.';
            return `
                <div class="ent-card" style="border-top: 2px solid #dc2626;">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-lock text-danger"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Access Restricted</div>
                                <div class="ent-card-subtitle">Limited to Sales Managers and Administrators.</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-danger">${escapeHtml(role)}</span>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="ent-note-panel mb-2" style="background: #fef2f2; border-color: #fecaca; color: #991b1b;">
                            ${escapeHtml(reason)}
                        </div>
                        <div class="text-muted font-11.5">
                            Ask your <strong>Sales Manager</strong> or <strong>Administrator</strong> to run or approve this change.
                        </div>
                    </div>
                </div>
            `;
        }

        function renderGuidanceCard(data) {
            const title = data.title || 'More Details Needed';
            const desc = data.description || 'Please add a few more details so I can prepare this update.';
            const examples = data.examples || [];
            const quickFill = data.quick_fill || null;
            const gId = 'guideCard_' + Math.random().toString(36).substr(2, 8);

            let quickFillHtml = '';
            if (quickFill && quickFill.prefix) {
                quickFillHtml = `
                    <div class="ent-note-panel mt-3">
                        <label class="copilot-action-field-label mb-1" for="${gId}_qf">${escapeHtml(quickFill.label || 'Enter value')}</label>
                        <div class="d-flex align-items-center flex-wrap" style="gap: 8px;">
                            <input id="${gId}_qf" type="text" class="copilot-inline-input" style="flex: 1 1 180px;" placeholder="${escapeHtml(quickFill.placeholder || 'Type new value...')}" onkeydown="if(event.key==='Enter'){event.preventDefault();submitGuidanceQuickFill('${gId}_qf');}">
                            <button type="button" class="ent-btn-sm is-primary" style="padding: 6px 14px; font-size: 12px;" data-prefix="${escapeHtml(quickFill.prefix)}" onclick="submitGuidanceQuickFill('${gId}_qf', this.getAttribute('data-prefix'))">
                                Apply &rarr;
                            </button>
                        </div>
                    </div>
                `;
            }

            const examplesHtml = entRenderFollowUpBar(examples, 'Examples');

            return `
                <div class="ent-card" style="border-top: 2px solid #4f46e5;">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-info-circle text-primary"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(title)}</div>
                                <div class="ent-card-subtitle">Additional input required before making changes</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-neutral">Input Needed</span>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <p class="font-12.5 text-secondary mb-0" style="line-height: 1.55;">
                            ${escapeHtml(desc)}
                        </p>
                        ${quickFillHtml}
                        ${examplesHtml}
                    </div>
                </div>
            `;
        }

        window.submitGuidanceQuickFill = function (inputId, prefix) {
            const inp = document.getElementById(inputId);
            if (!inp) return;
            const val = (inp.value || '').trim();
            if (!val) {
                inp.focus();
                return;
            }
            const btn = inp.parentElement ? inp.parentElement.querySelector('button[data-prefix]') : null;
            const cmdPrefix = prefix || (btn ? btn.getAttribute('data-prefix') : '');
            if (cmdPrefix) {
                sendQuickPrompt(cmdPrefix + val);
            }
        };

        function renderDealsTable(data) {
            let rows = '';
            (data.deals || []).forEach(d => {
                rows += `
                    <tr>
                        <td class="font-weight-bold text-dark">${escapeHtml(d.company_name)}</td>
                        <td class="font-weight-600">${escapeHtml(d.val_formatted)}</td>
                        <td><span class="status-dot ${escapeHtml(d.risk_class || 'dot-warning')}"></span> ${escapeHtml(d.risk_label || 'Overdue')}</td>
                        <td>
                            <a href="javascript:void(0)" onclick="handleQuickDraft(this)" data-company="${escapeHtml(d.company_name)}" class="action-link">
                                Review draft <i class="fa fa-arrow-up font-10" style="transform: rotate(45deg);"></i>
                            </a>
                        </td>
                    </tr>
                `;
            });

            if (!rows) {
                rows = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted">
                            <i class="fa fa-info-circle font-16 mb-2 d-block text-secondary"></i>
                            No lead records found matching the specified criteria.
                        </td>
                    </tr>
                `;
            }

            let sourcesHtml = '';
            if (data.sources && data.sources.length) {
                sourcesHtml = '<div class="response-sources-row"><span>Sources:</span>';
                data.sources.forEach((s, idx) => {
                    if (idx > 0) sourcesHtml += '<span class="text-muted">|</span>';
                    sourcesHtml += `<a href="${escapeHtml(s.url)}"><i class="${escapeHtml(s.icon || 'ti-link')} font-11"></i> ${escapeHtml(s.label)}</a>`;
                });
                sourcesHtml += '</div>';
            }

            let stagedDraftsHtml = '';
            if (data.action_drafts && data.action_drafts.length) {
                stagedDraftsHtml = `
                    <div class="ai-staged-drafts-wrap">
                        <div class="ai-staged-drafts-title">
                            <i class="fa fa-envelope text-primary mr-1"></i>
                            Staged Follow-Up Outreach Drafts (${data.action_drafts.length})
                        </div>
                        ${data.action_drafts.map((d, idx) => `
                            <div class="ai-draft-card">
                                <div class="ai-draft-header">
                                    <div class="ai-draft-recipient">
                                        <i class="fa fa-building text-primary font-12 mr-1"></i>
                                        <strong>${escapeHtml(d.company_name)}</strong>
                                        <span class="text-muted font-11 font-weight-normal">(${escapeHtml(d.contact_name)}) &middot; ${escapeHtml(d.value)}</span>
                                    </div>
                                    <span class="ai-draft-channel-pill"><i class="fa fa-envelope font-10 mr-1"></i> ${escapeHtml(d.channel || 'Email / WhatsApp')}</span>
                                </div>
                                <div class="ai-draft-subject"><span class="text-muted mr-1">Subject:</span> ${escapeHtml(d.subject)}</div>
                                <pre class="ai-draft-body" id="draft-body-${d.id || idx}">${escapeHtml(d.body)}</pre>
                                <div class="ai-draft-actions">
                                    <button type="button" class="btn-copy-draft" onclick="copyDraftBody(this, 'draft-body-${d.id || idx}')">
                                        <i class="fa fa-copy mr-1"></i> Copy Message
                                    </button>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                `;
            }

            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            return `
                <div id="responseHeadlineBlock" class="mb-2">
                    <div class="response-heading-bold">${escapeHtml(data.heading || 'Deals needing attention')}</div>
                    <p class="response-subtext mb-2">${escapeHtml(data.subtext || '')}</p>
                    ${sourcesHtml}
                </div>
                <div class="copilot-table-container mb-2">
                    <table class="copilot-data-table">
                        <thead>
                            <tr>
                                <th>Opportunity</th>
                                <th>Value</th>
                                <th>Risk</th>
                                <th>Next step</th>
                            </tr>
                        </thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>
                ${data.summary_note ? `<div class="table-summary-note mb-2">${escapeHtml(data.summary_note)}</div>` : ''}
                ${stagedDraftsHtml}
                ${footerActionsHtml}
            `;
        }

        function renderCadenceCard(data) {
            const cardId = 'cadence-' + Date.now() + '-' + Math.floor(Math.random() * 1000);
            const ch = data.channels || {};
            const wa = ch.whatsapp || {};
            const em = ch.email || {};
            const cl = ch.call || {};
            const activeCh = data.default_channel || 'email';

            const buyer = data.buyer_name || 'Customer';
            const company = data.company_name || buyer;
            const leadId = Number(data.lead_id || 0);
            const quoteId = Number(data.quote_id || 0);
            const queueId = Number(data.queue_id || 0);
            const stepNumber = Number(data.step_number || 0);
            const quoteNo = data.quote_no || '';
            const quoteVal = data.quote_val || '';
            const validity = data.validity || '';
            const email = data.email || '';
            const rawMobile = data.mobile || '';
            const cleanMobile = rawMobile.replace(/[^0-9]/g, '');
            const isEmailConn = !!(window.CrmChannelDispatch && window.CrmChannelDispatch.isConnected('email'));
            const isWaConn = !!(window.CrmChannelDispatch && window.CrmChannelDispatch.isConnected('whatsapp'));

            const initials = buyer.substring(0, 2).toUpperCase();

            // Next steps pills with 8px gap
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            return `
                <div class="cadence-card-container" id="${cardId}">
                    <!-- Card Header -->
                    <div class="cadence-header">
                        <div class="d-flex align-items-center">
                            <div style="width:38px; height:38px; border-radius:50%; background:#eef2ff; color:#4f46e5; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:13px; margin-right:12px; border:1px solid #e0e7ff;">
                                ${escapeHtml(initials)}
                            </div>
                            <div>
                                <div class="font-weight-bold font-15 text-dark d-flex align-items-center flex-wrap gap-2">
                                    <span>${escapeHtml(buyer)}</span>
                                    ${company !== buyer ? `<span class="text-muted font-13 font-weight-normal">&middot; ${escapeHtml(company)}</span>` : ''}
                                </div>
                                <div class="d-flex align-items-center flex-wrap gap-2 mt-1">
                                    <span class="badge badge-light border text-dark font-11 py-0.5 px-2">
                                        <i class="fa fa-receipt text-primary mr-1"></i>${escapeHtml(quoteNo)}
                                    </span>
                                    <span class="badge badge-light border text-dark font-11 py-0.5 px-2">
                                        <i class="fa fa-tag text-success mr-1"></i>${escapeHtml(quoteVal)}
                                    </span>
                                    ${validity ? `
                                        <span class="badge badge-light border text-muted font-11 py-0.5 px-2">
                                            <i class="far fa-calendar-alt mr-1"></i>Valid until ${escapeHtml(validity)}
                                        </span>
                                    ` : ''}
                                </div>
                            </div>
                        </div>
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            ${queueId > 0 ? `
                                <span class="badge badge-pill badge-light border font-11 px-2.5 py-1 ent-num" style="background:#ecfdf5; border-color:#a7f3d0; color:#047857;">
                                    <i class="fa fa-layer-group mr-1"></i> Cadence #${queueId}${stepNumber > 0 ? ` &middot; Touch #${stepNumber}` : ''}
                                </span>
                            ` : ''}
                            <span class="badge badge-pill badge-light border font-11 px-2.5 py-1" style="background:#f5f3ff; border-color:#ddd6fe; color:#5b21b6;">
                                <i class="fa fa-check-circle mr-1 text-indigo"></i> Multi-Channel Staging
                            </span>
                        </div>
                    </div>

                    <!-- Channel Navigation Tabs -->
                    <div class="cadence-tabs-nav">
                        <button type="button" class="cadence-tab-btn ${activeCh === 'email' ? 'active' : ''}" onclick="switchCadenceTab('${cardId}', 'email', this)">
                            <i class="far fa-envelope text-primary"></i> Email Follow-up
                        </button>
                        <button type="button" class="cadence-tab-btn ${activeCh === 'whatsapp' ? 'active' : ''}" onclick="switchCadenceTab('${cardId}', 'whatsapp', this)">
                            <i class="fab fa-whatsapp text-success"></i> WhatsApp Message
                        </button>
                        <button type="button" class="cadence-tab-btn ${activeCh === 'call' ? 'active' : ''}" onclick="switchCadenceTab('${cardId}', 'call', this)">
                            <i class="fas fa-phone text-warning"></i> Call Script Hook
                        </button>
                    </div>

                    <!-- Email Channel Panel -->
                    <div class="cadence-channel-panel ${activeCh === 'email' ? 'active' : ''}" id="${cardId}-panel-email">
                        <div class="cadence-field-box">
                            <div class="cadence-field-header">
                                <span class="cadence-field-label">Subject Line</span>
                                <button type="button" class="btn btn-sm btn-cadence-copy py-0 px-2 font-11" onclick="copyCadenceField(this, '${cardId}-subject')">
                                    <i class="fa fa-copy mr-1"></i> Copy Subject
                                </button>
                            </div>
                            <div class="cadence-field-content font-weight-600" id="${cardId}-subject">${escapeHtml(em.subject || '')}</div>
                        </div>

                        <div class="cadence-field-box">
                            <div class="cadence-field-header">
                                <span class="cadence-field-label">Email Body &middot; ${escapeHtml(em.word_count || '78 words')}</span>
                                <button type="button" class="btn btn-sm btn-cadence-copy py-0 px-2 font-11" onclick="copyCadenceField(this, '${cardId}-email-body')">
                                    <i class="fa fa-copy mr-1"></i> Copy Email
                                </button>
                            </div>
                            <div class="cadence-field-content" id="${cardId}-email-body">${escapeHtml(em.script || '')}</div>
                        </div>

                        <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mt-2">
                            <div class="d-flex align-items-center flex-wrap gap-2">
                                ${email ? (isEmailConn ? `
                                    <button type="button" class="btn btn-sm btn-cadence-action btn-primary" onclick="dispatchCopilotCadence('email', '${cardId}', ${leadId}, ${quoteId}, '${encodeURIComponent(email)}', '${encodeURIComponent(company)}')">
                                        <i class="fa fa-paper-plane mr-1"></i> Send via Email
                                    </button>
                                ` : `
                                    <a href="mailto:${encodeURIComponent(email)}?subject=${encodeURIComponent(em.subject || '')}&body=${encodeURIComponent(em.script || '')}" onclick="if(window.CrmChannelDispatch){window.CrmChannelDispatch.showNotConnectedNotice('email');}" class="btn btn-sm btn-cadence-action btn-outline-primary">
                                        <i class="fa fa-external-link-alt mr-1"></i> Open in Email Client
                                    </a>
                                `) : ''}
                                <button type="button" class="btn btn-sm btn-cadence-action btn-light border" onclick="copyCadenceField(this, '${cardId}-email-body')">
                                    <i class="fa fa-copy mr-1"></i> Copy Email
                                </button>
                            </div>
                            <span class="text-muted font-11">${isEmailConn ? '<i class="fa fa-check-circle text-success mr-1"></i> Company Email ready' : '<i class="fa fa-info-circle mr-1"></i> Opens email app'}</span>
                        </div>
                    </div>

                    <!-- WhatsApp Channel Panel -->
                    <div class="cadence-channel-panel ${activeCh === 'whatsapp' ? 'active' : ''}" id="${cardId}-panel-whatsapp">
                        <div class="cadence-field-box">
                            <div class="cadence-field-header">
                                <span class="cadence-field-label">WhatsApp Copy &middot; ${escapeHtml(wa.word_count || '46 words')}</span>
                                <button type="button" class="btn btn-sm btn-cadence-copy py-0 px-2 font-11" onclick="copyCadenceField(this, '${cardId}-wa-body')">
                                    <i class="fa fa-copy mr-1"></i> Copy Message
                                </button>
                            </div>
                            <div class="cadence-field-content" id="${cardId}-wa-body">${escapeHtml(wa.script || '')}</div>
                        </div>

                        <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mt-2">
                            <div class="d-flex align-items-center flex-wrap gap-2">
                                ${cleanMobile ? (isWaConn ? `
                                    <button type="button" class="btn btn-sm btn-cadence-action btn-success" style="background:#16a34a; border-color:#16a34a;" onclick="dispatchCopilotCadence('whatsapp', '${cardId}', ${leadId}, ${quoteId}, '${encodeURIComponent(cleanMobile)}', '${encodeURIComponent(company)}')">
                                        <i class="fab fa-whatsapp mr-1"></i> Send via WhatsApp
                                    </button>
                                ` : `
                                    <a href="https://wa.me/${encodeURIComponent(cleanMobile)}?text=${encodeURIComponent(wa.script || '')}" target="_blank" onclick="if(window.CrmChannelDispatch){window.CrmChannelDispatch.showNotConnectedNotice('whatsapp');}" class="btn btn-sm btn-cadence-action btn-outline-success">
                                        <i class="fab fa-whatsapp mr-1"></i> Open WhatsApp Web
                                    </a>
                                `) : ''}
                                <button type="button" class="btn btn-sm btn-cadence-action btn-light border" onclick="copyCadenceField(this, '${cardId}-wa-body')">
                                    <i class="fa fa-copy mr-1"></i> Copy Message
                                </button>
                            </div>
                            <span class="text-muted font-11">${isWaConn ? '<i class="fa fa-check-circle text-success mr-1"></i> Company WhatsApp ready' : '<i class="fa fa-info-circle mr-1"></i> Opens WhatsApp Web'}</span>
                        </div>
                    </div>

                    <!-- Call Script Channel Panel -->
                    <div class="cadence-channel-panel ${activeCh === 'call' ? 'active' : ''}" id="${cardId}-panel-call">
                        <div class="cadence-field-box">
                            <div class="cadence-field-header">
                                <span class="cadence-field-label">30-Second Opening Hook</span>
                                <button type="button" class="btn btn-sm btn-cadence-copy py-0 px-2 font-11" onclick="copyCadenceField(this, '${cardId}-call-body')">
                                    <i class="fa fa-copy mr-1"></i> Copy Script
                                </button>
                            </div>
                            <div class="cadence-field-content" id="${cardId}-call-body">${escapeHtml(cl.script || '')}</div>
                        </div>

                        <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mt-2">
                            <div class="d-flex align-items-center gap-2">
                                <button type="button" class="btn btn-sm btn-cadence-action btn-warning text-dark font-weight-600" onclick="copyCadenceField(this, '${cardId}-call-body')">
                                    <i class="fa fa-copy mr-1"></i> Copy Call Script
                                </button>
                                ${rawMobile ? `
                                    <a href="tel:${encodeURIComponent(rawMobile)}" class="btn btn-sm btn-cadence-action btn-outline-secondary">
                                        <i class="fa fa-phone mr-1"></i> Call ${escapeHtml(rawMobile)}
                                    </a>
                                ` : ''}
                            </div>
                            <span class="text-muted font-11"><i class="fa fa-shield-alt mr-1 text-success"></i> Read-only staged copy</span>
                        </div>
                    </div>

                    <!-- Safety Notice -->
                    <div class="action-card-subnote mt-3">No messages sent. No CRM records changed. Review or copy content before dispatching.</div>

                    <!-- Suggested Next Steps -->
                    ${footerActionsHtml}
                </div>
            `;
        }

        window.switchCadenceTab = function(cardId, tabName, btn) {
            const card = document.getElementById(cardId);
            if (!card) return;

            // Update tab buttons
            const btns = card.querySelectorAll('.cadence-tab-btn');
            btns.forEach(b => b.classList.remove('active'));
            if (btn) btn.classList.add('active');

            // Update panels
            const panels = card.querySelectorAll('.cadence-channel-panel');
            panels.forEach(p => p.classList.remove('active'));

            const targetPanel = document.getElementById(`${cardId}-panel-${tabName}`);
            if (targetPanel) {
                targetPanel.classList.add('active');
            }
        };

        window.copyCadenceField = function(btn, elementId) {
            const el = document.getElementById(elementId);
            if (!el) return;
            const text = el.innerText;
            navigator.clipboard.writeText(text).then(() => {
                const orig = btn.innerHTML;
                btn.innerHTML = '<i class="fa fa-check text-success mr-1"></i> Copied!';
                setTimeout(() => { btn.innerHTML = orig; }, 1500);
            });
        };

        function renderOrderCollectionCard(data) {
            return `
                <div class="card border rounded p-3 mb-3 bg-white" style="box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
                    <div class="d-flex align-items-center justify-content-between pb-2 mb-2 border-bottom flex-wrap gap-2">
                        <div>
                            <div class="font-weight-bold font-14 text-dark">${escapeHtml(data.order_no)} &middot; <span class="text-primary">${escapeHtml(data.customer_name)}</span></div>
                            <small class="text-muted">Due Date: ${escapeHtml(data.due_date)} &middot; Status: <strong>${escapeHtml(data.status)}</strong></small>
                        </div>
                        <span class="badge badge-light border text-danger font-11 px-2.5 py-1">Pending Recovery</span>
                    </div>
                    <div class="row font-13 mb-3">
                        <div class="col-sm-4">
                            <div class="text-muted font-11">Total Order Value</div>
                            <div class="font-weight-bold text-dark font-15">₹${formatNumber(data.total_amount)}</div>
                        </div>
                        <div class="col-sm-4">
                            <div class="text-muted font-11">Advance Collected</div>
                            <div class="font-weight-bold text-success font-15">₹${formatNumber(data.collected_amount)}</div>
                        </div>
                        <div class="col-sm-4">
                            <div class="text-muted font-11">Pending Balance</div>
                            <div class="font-weight-bold text-danger font-15">₹${formatNumber(data.pending_amount)}</div>
                        </div>
                    </div>
                    <div class="progress mb-2" style="height: 6px;">
                        <div class="progress-bar bg-success" role="progressbar" style="width: ${data.collected_pct}%;" aria-valuenow="${data.collected_pct}" aria-valuemin="0" aria-valuemax="100"></div>
                    </div>
                    <div class="d-flex align-items-center justify-content-between text-muted font-11">
                        <span>Payment Terms: ${escapeHtml(data.payment_terms)}</span>
                        <span>${data.collected_pct}% Recovered</span>
                    </div>
                </div>
            `;
        }

        function renderOrdersSummaryCard(data) {
            const kpis = data.kpis || {};
            const orders = Array.isArray(data.orders) ? data.orders : [];

            const filtersHtml = (data.applied_filters || []).length
                ? (data.applied_filters || []).map(f =>
                    `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
                ).join('')
                : '<span class="ent-filter-tag">All Scoped Orders</span>';

            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            let rowsHtml = '';
            if (orders.length) {
                rowsHtml = orders.map(o => {
                    const isPaid = o.payment_status === 'Completed';
                    const isDel = o.delivery_status === 'Delivered';
                    const payBadge = `<span class="ent-badge ${isPaid ? 'ent-badge-success' : 'ent-badge-warn'}">${escapeHtml(o.payment_status || 'Pending')}</span>`;
                    const delBadge = `<span class="ent-badge ${isDel ? 'ent-badge-info' : 'ent-badge-neutral'}">${escapeHtml(o.delivery_status || 'Pending')}</span>`;

                    return `
                        <tr>
                            <td>
                                <div style="min-width: 0;">
                                    <div class="d-flex align-items-center flex-wrap gap-1">
                                        <span class="font-weight-700 text-dark" style="font-size: 12.5px;">${escapeHtml(o.order_number)}</span>
                                        ${o.pono ? `<span class="font-11 text-muted">&middot; PO: ${escapeHtml(o.pono)}</span>` : ''}
                                    </div>
                                    <div class="font-12 font-weight-600 text-dark mt-0.5">${escapeHtml(o.company_name)}</div>
                                    <div class="font-11 text-muted">
                                        ${o.pi_number && o.pi_number !== '—' ? (escapeHtml(o.pi_number) + ' &middot; ') : ''}${escapeHtml(o.rep_name || 'Sales Team')}
                                    </div>
                                    <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                        ${payBadge}
                                        ${delBadge}
                                        ${Number(o.overdue_days || 0) > 0 ? `<span class="ent-badge ent-badge-danger">${Number(o.overdue_days)}d overdue</span>` : ''}
                                        <span class="font-10 text-muted ent-num">Bal: ${escapeHtml(o.balance_due_formatted || '₹0')}</span>
                                    </div>
                                </div>
                            </td>
                            <td class="ent-hide-mobile">
                                <div class="mb-1">${payBadge}</div>
                                <div class="font-11 text-success ent-num">Collected: ${escapeHtml(o.collected_formatted || '₹0')} (${Number(o.collection_pct || 0)}%)</div>
                                <div class="font-10 text-muted">${Number(o.receipt_count || 0)} receipt${Number(o.receipt_count || 0) === 1 ? '' : 's'}${o.last_payment_date ? ' &middot; Last ' + escapeHtml(o.last_payment_date) : ''}</div>
                            </td>
                            <td class="ent-hide-mobile font-11">
                                <div class="mb-1 d-flex align-items-center flex-wrap gap-1">${delBadge}${Number(o.overdue_days || 0) > 0 ? `<span class="ent-badge ent-badge-danger" style="font-size:10px;">${Number(o.overdue_days)}d overdue</span>` : ''}</div>
                                <div class="text-muted">Due: ${escapeHtml(o.delivery_date || 'TBD')}</div>
                            </td>
                            <td class="text-right">
                                <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(o.order_total_formatted || '₹0')}</div>
                                <div class="font-11 ${Number(o.balance_due || 0) > 0 ? 'text-danger font-weight-600' : 'text-success'} ent-num">
                                    ${Number(o.balance_due || 0) > 0 ? ('Due: ' + escapeHtml(o.balance_due_formatted)) : 'Settled'}
                                </div>
                                <div class="d-flex align-items-center flex-wrap justify-content-end gap-1 mt-1">
                                    <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get details for order #${Number(o.order_id)}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;">Details</button>
                                    <button type="button" class="ent-btn-sm is-subtle" data-prompt="Show payment receipts for order #${Number(o.order_id)}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;">Receipts</button>
                                    ${o.customer_360_url ? `<a href="${escapeHtml(o.customer_360_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">360</a>` : ''}
                                </div>
                            </td>
                        </tr>
                    `;
                }).join('');
            } else {
                rowsHtml = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted font-12">
                            No Sales Orders matched those filters. Try one of the quick presets above.
                        </td>
                    </tr>
                `;
            }

            const isUnpaidMode = Boolean(data.unpaid_mode);
            const isDispatchMode = Boolean(data.dispatch_mode);
            const isCompletedMode = Boolean(data.completed_mode);
            const iconBg = isUnpaidMode ? '#fef2f2' : (isDispatchMode ? '#fffbeb' : '#ecfdf5');
            const iconBorder = isUnpaidMode ? '#fecaca' : (isDispatchMode ? '#fde68a' : '#a7f3d0');
            const iconColor = isUnpaidMode ? '#dc2626' : (isDispatchMode ? '#b45309' : '#047857');
            const iconClass = isUnpaidMode ? 'fa-exclamation-circle' : (isDispatchMode ? 'fa-truck' : (isCompletedMode ? 'fa-check-circle' : 'fa-shopping-cart'));
            const kpi1Label = isUnpaidMode ? 'Unpaid / Partial' : (isDispatchMode ? 'Due for Dispatch' : (isCompletedMode ? 'Settled Orders' : 'Matching Orders'));
            const kpi1Sub = isUnpaidMode
                ? `${Number(kpis.partial_count || 0)} Partial &middot; ${Number(kpis.overdue_count || 0)} Overdue`
                : (isDispatchMode
                    ? `${Number(kpis.overdue_count || 0)} Overdue &middot; ${Number(kpis.pending_payment_count || 0)} Pending Pay`
                    : (isCompletedMode ? 'Delivered &amp; 100% Paid' : `${Number(kpis.pending_payment_count || 0)} Pending Pay &middot; ${Number(kpis.pending_delivery_count || 0)} Dispatch Due`));
            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: ${iconBg}; border-color: ${iconBorder}; color: ${iconColor};">
                                <i class="fa ${iconClass}"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Sales Orders & Cash Collections')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'Real-time order ledger, receipts, and dispatch status')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(copilotAppUrl('order-list'))}" target="_blank" class="ent-btn-sm is-subtle is-mobile-full">
                                Open Orders List <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">${kpi1Label}</div>
                            <div class="ent-kpi-val">${Number(kpis.matched_count || 0)}</div>
                            <div class="ent-kpi-sub">${kpi1Sub}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Billed Order Value</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub text-success">Collected ${escapeHtml(kpis.total_collected_formatted || '₹0')} (${Number(kpis.collection_pct || 0)}%)</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Outstanding Balance</div>
                            <div class="ent-kpi-val ${Number(kpis.total_balance_due || 0) > 0 ? 'text-danger' : 'text-success'}">${escapeHtml(kpis.total_balance_due_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(kpis.delivered_count || 0)} Delivered &middot; ${Number(kpis.pending_delivery_count || 0)} Pending Dispatch</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Filters:</span>
                        ${filtersHtml}
                        ${presetsHtml ? `<span class="text-muted mx-1">|</span><span class="font-11 text-muted">Quick view:</span>${presetsHtml}` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Order &amp; Client</th>
                                    <th class="ent-hide-mobile">Collection Status</th>
                                    <th class="ent-hide-mobile">Delivery Stage</th>
                                    <th class="text-right">Value &amp; Due</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Click Details or Receipts on any row to inspect milestones or payment entries</span>
                        <a href="${escapeHtml(copilotAppUrl('order-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Manage Orders <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderProductsCatalogCard(data) {
            const kpis = data.kpis || {};
            const products = Array.isArray(data.products) ? data.products : [];

            const filtersHtml = (data.applied_filters || []).length
                ? (data.applied_filters || []).map(f =>
                    `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
                ).join('')
                : '<span class="ent-filter-tag">All Catalog Products</span>';

            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            let rowsHtml = '';
            if (products.length) {
                rowsHtml = products.map(p => `
                    <tr>
                        <td>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-badge ent-badge-neutral ent-num">${escapeHtml(p.product_code || ('PRD-' + p.product_id))}</span>
                                    ${p.hsn && p.hsn !== '—' ? `<span class="font-10 text-muted ent-num">HSN ${escapeHtml(p.hsn)}</span>` : ''}
                                </div>
                                <div class="font-weight-700 text-dark mt-0.5" style="font-size: 12.5px; line-height: 1.3;">${escapeHtml(p.product_name || '')}</div>
                                ${p.description_preview ? `<div class="font-11 text-muted mt-0.5" style="line-height: 1.3;">${escapeHtml(p.description_preview)}</div>` : ''}
                                <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                    <span class="ent-badge ent-badge-info ent-num">${Number(p.times_quoted || 0)} quotes</span>
                                    <span class="ent-badge ent-badge-success ent-num">${Number(p.times_ordered || 0)} orders</span>
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile font-11">
                            <div class="font-weight-600 text-dark ent-num">Qty: ${escapeHtml(String(p.qnty || '1'))}</div>
                            <div class="text-muted ent-num">HSN: ${escapeHtml(p.hsn || '—')}</div>
                        </td>
                        <td class="ent-hide-mobile font-11">
                            <div class="mb-1"><span class="ent-badge ent-badge-info ent-num">${Number(p.times_quoted || 0)} Quoted</span></div>
                            <div class="text-muted ent-num">${Number(p.times_ordered || 0)} Billed in PIs</div>
                        </td>
                        <td class="text-right">
                            <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(p.sell_price_formatted || '₹0')}</div>
                            <div class="d-flex align-items-center flex-wrap justify-content-end gap-1 mt-1">
                                ${p.edit_url ? `<a href="${escapeHtml(p.edit_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">Edit <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                            </div>
                        </td>
                    </tr>
                `).join('');
            } else {
                rowsHtml = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted font-12">
                            No catalog products matched those filters. Try another search or quick filter above.
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-cubes"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Product Catalog & Pricing Inventory')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'SKU pricing, HSN codes, and quote usage')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(copilotAppUrl('product-list'))}" target="_blank" class="ent-btn-sm is-subtle is-mobile-full">
                                Open Product Catalog <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Matching SKUs</div>
                            <div class="ent-kpi-val">${Number(kpis.matched_count || 0)}</div>
                            <div class="ent-kpi-sub">Out of ${Number(kpis.total_catalog_count || 0)} total SKUs</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Average Base Price</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.avg_price_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Peak price ${escapeHtml(kpis.max_price_formatted || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quote Appearances</div>
                            <div class="ent-kpi-val text-primary">${Number(kpis.total_quotes_usage || 0)}</div>
                            <div class="ent-kpi-sub">Across matched models</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Filters:</span>
                        ${filtersHtml}
                        ${presetsHtml ? `<span class="text-muted mx-1">|</span><span class="font-11 text-muted">Quick view:</span>${presetsHtml}` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>SKU &amp; Product Model</th>
                                    <th class="ent-hide-mobile">Unit Qty &amp; HSN</th>
                                    <th class="ent-hide-mobile">Commercial Usage</th>
                                    <th class="text-right">Base Sell Price</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Showing ${Number(kpis.shown_count || products.length)} of ${Number(kpis.matched_count || products.length)} matching catalog products</span>
                        <a href="${escapeHtml(copilotAppUrl('product-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Manage Catalog <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderProductDetailCard(data) {
            const quotes = Array.isArray(data.recent_quotes) ? data.recent_quotes : [];
            const quotesHtml = quotes.length ? quotes.map(q => `
                <tr>
                    <td>
                        <div class="font-weight-700 text-dark ent-num" style="font-size: 12px;">${escapeHtml(q.quote_number)}</div>
                        <div class="font-11 text-muted">${escapeHtml(q.quote_date || '—')}</div>
                    </td>
                    <td>
                        <div class="font-weight-600 text-dark font-12">${escapeHtml(q.company_name)}</div>
                        <div class="font-10"><span class="ent-badge ent-badge-neutral">${escapeHtml(q.status)}</span></div>
                    </td>
                    <td class="text-right ent-num">
                        <div class="font-weight-700 text-dark font-12">${escapeHtml(q.amount_formatted || '₹0')}</div>
                        <div class="font-10 text-muted">Qty ${escapeHtml(String(q.quantity || 1))} &middot; ${escapeHtml(q.rate_formatted || '₹0')}${Number(q.discount_pct || 0) > 0 ? ' (-' + Number(q.discount_pct) + '%)' : ''}</div>
                    </td>
                </tr>
            `).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">No recent scoped quotations linked to this product yet.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-cube"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.product_name || 'Product Specifications')}</div>
                                <div class="ent-card-subtitle ent-num">SKU: ${escapeHtml(data.product_code || '')} &middot; HSN: ${escapeHtml(data.hsn || '—')} &middot; Default Unit Qty: ${escapeHtml(String(data.qnty || '1'))}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            ${data.edit_url ? `<a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-primary">Edit Product <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Base List Price</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(data.sell_price_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">HSN ${escapeHtml(data.hsn || '—')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quotation Demand</div>
                            <div class="ent-kpi-val">${Number(data.times_quoted || 0)} Quotes</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.quoted_value_formatted || '₹0')} total (${escapeHtml(String(data.quoted_qty_total || 0))} units)</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Proforma Billing</div>
                            <div class="ent-kpi-val text-success">${Number(data.times_ordered || 0)} PIs</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.ordered_value_formatted || '₹0')} billed (${escapeHtml(String(data.ordered_qty_total || 0))} units)</div>
                        </div>
                    </div>
                    <div class="p-3 border-bottom" style="background: #f8fafc;">
                        <div class="copilot-action-field-label mb-1">Technical Specification &amp; Description</div>
                        <div class="font-12 text-dark" style="line-height: 1.5; white-space: pre-line;">${escapeHtml(data.item_description || '')}</div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Recent Quote</th>
                                    <th>Account &amp; Stage</th>
                                    <th class="text-right">Line Amount</th>
                                </tr>
                            </thead>
                            <tbody>${quotesHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Showing up to 5 recent quotations referencing ${escapeHtml(data.product_code || 'SKU')}</span>
                        <a href="${escapeHtml(data.catalog_url || copilotAppUrl('product-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Browse Catalog <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderProductCatalogStatsCard(data) {
            const kpis = data.kpis || {};
            const tiers = Array.isArray(data.price_tiers) ? data.price_tiers : [];
            const hsnGroups = Array.isArray(data.hsn_groups) ? data.hsn_groups : [];
            const topSku = data.top_sku || null;

            const tiersHtml = tiers.map(t => `
                <button type="button" class="ent-filter-chip d-flex align-items-center justify-content-between" style="min-width: 140px; flex: 1 1 140px;" data-prompt="${escapeHtml(t.prompt || '')}" onclick="sendPromptFromEl(this)">
                    <span>${escapeHtml(t.label)}</span>
                    <strong class="ml-2 ent-num">${Number(t.count || 0)} (${Number(t.share_pct || 0)}%)</strong>
                </button>
            `).join('');

            const hsnRowsHtml = hsnGroups.length ? hsnGroups.map(h => `
                <tr>
                    <td><span class="ent-badge ent-badge-neutral ent-num">${escapeHtml(h.hsn)}</span></td>
                    <td class="ent-num font-weight-600 text-dark">${Number(h.sku_count || 0)} SKUs (${Number(h.share_pct || 0)}%)</td>
                    <td class="ent-num text-muted">${escapeHtml(h.avg_price_formatted || '₹0')}</td>
                    <td class="text-right ent-num font-weight-600 text-primary">${Number(h.quoted_count || 0)} Quotes</td>
                </tr>
            `).join('') : `<tr><td colspan="4" class="text-center py-3 text-muted font-12">No HSN categories recorded yet.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0fdf4; border-color: #bbf7d0; color: #15803d;">
                                <i class="fa fa-chart-bar"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Product Catalog Inventory Statistics')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(copilotAppUrl('product-list'))}" target="_blank" class="ent-btn-sm is-subtle is-mobile-full">
                                Open Catalog <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Active Catalog SKUs</div>
                            <div class="ent-kpi-val">${Number(kpis.total_products || 0)}</div>
                            <div class="ent-kpi-sub">${Number(kpis.in_stock_count || 0)} with Qty &gt; 0 &middot; ${Number(kpis.quoted_skus_count || 0)} Quoted</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Average List Price</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.avg_price_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Range ${escapeHtml(kpis.min_price_formatted || '₹0')} &ndash; ${escapeHtml(kpis.max_price_formatted || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Commercial Adoption</div>
                            <div class="ent-kpi-val text-primary">${Number(kpis.ordered_skus_count || 0)} Billed</div>
                            <div class="ent-kpi-sub">${Number(kpis.unquoted_skus_count || 0)} SKUs never quoted yet</div>
                        </div>
                    </div>
                    ${topSku ? `
                        <div class="px-3 py-2 border-bottom font-12 d-flex align-items-center justify-content-between flex-wrap gap-2" style="background: #f8fafc;">
                            <span><i class="fa fa-star text-warning mr-1"></i> Most Quoted SKU: <strong>${escapeHtml(topSku.product_name)}</strong> (${escapeHtml(topSku.product_code)}, ${Number(topSku.times_quoted)} quotes &middot; ${escapeHtml(topSku.sell_price_formatted)})</span>
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get specs for product #${Number(topSku.product_id)}" onclick="sendPromptFromEl(this)">View Specs</button>
                        </div>
                    ` : ''}
                    <div class="ent-chip-row" style="gap: 8px;">
                        <span class="font-11 font-weight-600 text-muted w-100">Price Tier Distribution (click to browse):</span>
                        ${tiersHtml}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Top HSN Group</th>
                                    <th>SKU Count</th>
                                    <th>Avg Base Price</th>
                                    <th class="text-right">Quote Usage</th>
                                </tr>
                            </thead>
                            <tbody>${hsnRowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Calculated live from tenant product, quotation, and PI line items</span>
                        <a href="${escapeHtml(copilotAppUrl('product-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Manage Catalog <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderTopQuotedProductsCard(data) {
            const kpis = data.kpis || {};
            const products = Array.isArray(data.products) ? data.products : [];
            const filtersHtml = (data.applied_filters || []).length
                ? (data.applied_filters || []).map(f => `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`).join('')
                : '<span class="ent-filter-tag">All Quoted SKUs</span>';

            const rowsHtml = products.length ? products.map(p => `
                <tr>
                    <td>
                        <div class="d-flex align-items-center gap-2">
                            <span class="ent-badge ${Number(p.rank) <= 3 ? 'ent-badge-info' : 'ent-badge-neutral'} ent-num">#${Number(p.rank)}</span>
                            <div style="min-width: 0;">
                                <div class="font-weight-700 text-dark" style="font-size: 12.5px; line-height: 1.3;">${escapeHtml(p.product_name)}</div>
                                <div class="font-11 text-muted ent-num">${escapeHtml(p.product_code)} &middot; HSN ${escapeHtml(p.hsn || '—')} &middot; List ${escapeHtml(p.sell_price_formatted || '₹0')}</div>
                            </div>
                        </div>
                    </td>
                    <td class="ent-hide-mobile font-11 ent-num">
                        <div class="font-weight-700 text-primary">${Number(p.times_quoted || 0)} Quotes</div>
                        <div class="text-muted">${escapeHtml(String(p.quoted_qty_total || 0))} units quoted</div>
                    </td>
                    <td class="ent-hide-mobile font-11 ent-num">
                        <div class="font-weight-600 text-success">${Number(p.times_ordered || 0)} PIs</div>
                        <div class="text-muted">${Number(p.pi_conversion_pct || 0)}% quote-to-PI</div>
                    </td>
                    <td class="text-right">
                        <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(p.quoted_value_formatted || '₹0')}</div>
                        <div class="d-flex align-items-center justify-content-end gap-1 mt-1">
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get specs for product #${Number(p.product_id)}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;">Specs</button>
                        </div>
                    </td>
                </tr>
            `).join('') : `<tr><td colspan="4" class="text-center py-4 text-muted font-12">No quoted products found for these filters.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #fffbeb; border-color: #fde68a; color: #b45309;">
                                <i class="fa fa-trophy"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Most Popular Quoted Products')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(copilotAppUrl('product-list?filter=high_demand'))}" target="_blank" class="ent-btn-sm is-subtle is-mobile-full">
                                High-Demand SKUs <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quoted Quote Lines</div>
                            <div class="ent-kpi-val">${Number(kpis.total_quote_lines || 0)}</div>
                            <div class="ent-kpi-sub">Across ${Number(kpis.ranked_count || 0)} catalog models</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Quoted Volume</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(kpis.total_quotes_volume_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(String(kpis.total_quoted_units || 0))} total units</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Top Leader</div>
                            <div class="ent-kpi-val" style="font-size: 13px;">${Number(kpis.top_sku_quotes || 0)} Quotes</div>
                            <div class="ent-kpi-sub">${escapeHtml(String(kpis.top_sku_name || 'N/A').slice(0, 32))}</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Filters:</span>
                        ${filtersHtml}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Rank &amp; Product Model</th>
                                    <th class="ent-hide-mobile">Quote Frequency</th>
                                    <th class="ent-hide-mobile">PI Conversion</th>
                                    <th class="text-right">Quoted Volume</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Showing top ${Number(kpis.shown_count || products.length)} of ${Number(kpis.ranked_count || products.length)} quoted SKUs</span>
                        <a href="${escapeHtml(copilotAppUrl('product-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open Catalog <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderProductUsageDependenciesCard(data) {
            const p = data.product || {};
            const kpis = data.kpis || {};
            const quotes = Array.isArray(data.quotations) ? data.quotations : [];
            const pis = Array.isArray(data.proforma_invoices) ? data.proforma_invoices : [];
            const safe = Boolean(kpis.safe_to_delete);
            const hiddenDeps = Number(kpis.hidden_scoped_dependencies || 0);

            const qRowsHtml = quotes.length ? quotes.map(q => `
                <tr>
                    <td>
                        <div class="font-weight-600 text-dark ent-num">${escapeHtml(q.quote_number)}</div>
                        <div class="font-10 text-muted mt-0.5">${escapeHtml(q.company_name || 'Client Account')} &middot; ${escapeHtml(q.quote_date || '—')}</div>
                    </td>
                    <td class="ent-hide-mobile"><span class="ent-badge ent-badge-neutral">${escapeHtml(q.status || 'Pending')}</span></td>
                    <td class="ent-num text-right">
                        <div class="font-weight-600 text-dark">${escapeHtml(q.amount_formatted || '₹0')}</div>
                        <div class="font-10 text-muted">${escapeHtml(String(q.quantity || 1))} &times; ${escapeHtml(q.rate_formatted || '₹0')}</div>
                    </td>
                    <td class="text-right" style="width: 66px;">
                        ${q.url ? `<a href="${escapeHtml(q.url)}" target="_blank" class="ent-btn-sm is-subtle">View</a>` : ''}
                    </td>
                </tr>
            `).join('') : `<tr><td colspan="4" class="text-center py-2.5 text-muted font-11">No visible quotation line items referencing this SKU.</td></tr>`;

            const piRowsHtml = pis.length ? pis.map(pi => `
                <tr>
                    <td>
                        <div class="font-weight-600 text-dark ent-num">${escapeHtml(pi.pi_number)}</div>
                        <div class="font-10 text-muted mt-0.5">${escapeHtml(pi.company_name || 'Client Account')} &middot; ${escapeHtml(pi.pi_date || '—')}</div>
                    </td>
                    <td class="ent-hide-mobile"><span class="ent-badge ent-badge-neutral">${escapeHtml(pi.status || 'Pending')}</span></td>
                    <td class="ent-num text-right">
                        <div class="font-weight-600 text-dark">${escapeHtml(pi.amount_formatted || '₹0')}</div>
                        <div class="font-10 text-muted">${escapeHtml(String(pi.quantity || 1))} &times; ${escapeHtml(pi.rate_formatted || '₹0')}</div>
                    </td>
                    <td class="text-right" style="width: 66px;">
                        ${pi.url ? `<a href="${escapeHtml(pi.url)}" target="_blank" class="ent-btn-sm is-subtle">View</a>` : ''}
                    </td>
                </tr>
            `).join('') : `<tr><td colspan="4" class="text-center py-2.5 text-muted font-11">No Proforma Invoice line items referencing this SKU.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: ${safe ? '#ecfdf5' : '#fffbeb'}; border-color: ${safe ? '#a7f3d0' : '#fde68a'}; color: ${safe ? '#047857' : '#b45309'};">
                                <i class="fa ${safe ? 'fa-check-circle' : 'fa-link'}"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Proposal Dependencies')}</span>
                                    <span class="ent-badge ${safe ? 'ent-badge-success' : 'ent-badge-warn'}">${safe ? 'Safe to Remove (0 Refs)' : (Number(kpis.total_dependencies || 0) + ' Active Refs')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-neutral ent-num">${escapeHtml(p.sell_price_formatted || '₹0')}</span>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quotes Using SKU</div>
                            <div class="ent-kpi-val">${Number(kpis.quote_count || 0)}</div>
                            <div class="ent-kpi-sub">${escapeHtml(kpis.quoted_value_formatted || '₹0')} quoted</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">PIs Using SKU</div>
                            <div class="ent-kpi-val">${Number(kpis.pi_count || 0)}</div>
                            <div class="ent-kpi-sub">${escapeHtml(kpis.pi_value_formatted || '₹0')} billed</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quoted Units</div>
                            <div class="ent-kpi-val">${Number(kpis.quoted_qty || 0)}</div>
                            <div class="ent-kpi-sub">Across all proposals</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Deletion Safety</div>
                            <div class="ent-kpi-val ${safe ? 'text-success' : 'text-warning'}">${safe ? 'Clear' : 'Locked'}</div>
                            <div class="ent-kpi-sub">${safe ? 'No proposal links' : 'Has active references'}</div>
                        </div>
                    </div>
                    ${hiddenDeps > 0 ? `<div class="copilot-notice-banner is-info mb-0 rounded-0 border-left-0 border-right-0"><span><i class="fa fa-lock mr-1"></i> ${hiddenDeps} additional proposal reference(s) belong to other sales reps in this company and are excluded from your detailed list.</span></div>` : ''}
                    <div class="ent-card-body">
                        <div class="ent-section-label">Linked Quotations (${Number(kpis.quote_count || 0)})</div>
                        <div class="ent-table-wrap mb-3">
                            <table class="ent-table"><tbody>${qRowsHtml}</tbody></table>
                        </div>
                        <div class="ent-section-label">Linked Proforma Invoices (${Number(kpis.pi_count || 0)})</div>
                        <div class="ent-table-wrap">
                            <table class="ent-table"><tbody>${piRowsHtml}</tbody></table>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span class="ent-num">SKU ${escapeHtml(p.product_code || '')} &middot; HSN ${escapeHtml(p.hsn || '—')}</span>
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            ${p.edit_url ? `<a href="${escapeHtml(p.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Edit Product <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderOutstandingAgingCard(data) {
            const kpis = data.kpis || {};
            const buckets = data.buckets || {};
            const records = Array.isArray(data.records) ? data.records : [];
            const bKeys = ['0_30', '31_60', '61_90', 'over_90'];
            const bColors = { '0_30': '#0284c7', '31_60': '#d97706', '61_90': '#ea580c', 'over_90': '#dc2626' };

            const bucketStrip = bKeys.map(k => {
                const b = buckets[k] || { label: k, count: 0, due_formatted: '₹0', share_pct: 0 };
                return `
                    <div class="ent-kpi">
                        <div class="ent-kpi-label">${escapeHtml(b.label)}</div>
                        <div class="ent-kpi-val" style="color: ${bColors[k]};">${escapeHtml(b.due_formatted || '₹0')}</div>
                        <div class="ent-kpi-sub">${Number(b.count || 0)} orders &middot; ${Number(b.share_pct || 0)}%</div>
                    </div>
                `;
            }).join('');

            const rowsHtml = records.length ? records.map(r => {
                const badgeCls = r.bucket_tone === 'danger' ? 'ent-badge-danger' : (r.bucket_tone === 'warn' ? 'ent-badge-warn' : 'ent-badge-info');
                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark">${escapeHtml(r.client_name)}</div>
                            <div class="font-10 text-muted mt-0.5 ent-num">${escapeHtml(r.order_number)} &middot; ${escapeHtml(r.pi_number)} &middot; ${escapeHtml(r.rep_name)}</div>
                            <div class="ent-show-mobile mt-1"><span class="ent-badge ${badgeCls}">${escapeHtml(r.bucket_label)} (${Number(r.age_days || 0)}d)</span></div>
                        </td>
                        <td class="ent-hide-mobile">
                            <span class="ent-badge ${badgeCls}">${escapeHtml(r.bucket_label)} (${Number(r.age_days || 0)}d)</span>
                        </td>
                        <td class="ent-num text-right">
                            <div class="font-weight-bold text-danger">${escapeHtml(r.due_amount_formatted || '₹0')}</div>
                            <div class="font-10 text-muted">of ${escapeHtml(r.total_amount_formatted || '₹0')}</div>
                        </td>
                        <td class="text-right" style="width: 82px;">
                            <button type="button" class="ent-btn-sm is-subtle" onclick="sendQuickPrompt('Send payment reminder for order #${Number(r.order_id)}')">Remind</button>
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="4" class="text-center py-3 text-muted font-12">No overdue balances match this filter criteria.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #fef2f2; border-color: #fecaca; color: #dc2626;">
                                <i class="fa fa-hourglass-half"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Outstanding Receivables Aging')}</span>
                                    <span class="ent-badge ent-badge-danger ent-num">${escapeHtml(kpis.total_due_all_formatted || '₹0')} Total Due</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            ${data.export_url ? `<a href="${escapeHtml(data.export_url)}" target="_blank" class="ent-btn-sm is-primary is-mobile-full">Export CSV <i class="fa fa-download font-10"></i></a>` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        ${bucketStrip}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Customer &amp; Order</th>
                                    <th class="ent-hide-mobile">Aging Bucket</th>
                                    <th class="text-right">Balance Due</th>
                                    <th class="text-right">Action</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Showing ${records.length} of ${Number(kpis.filtered_count || records.length)} matching overdue orders (${escapeHtml(kpis.filtered_due_formatted || '₹0')})</span>
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            ${data.report_url ? `<a href="${escapeHtml(data.report_url)}" target="_blank" class="ent-btn-sm is-subtle">Full Aging Report <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderCustomer360Card(data) {
            const ld = data.lead || {};
            const fin = data.financials || {};
            const quotes = Array.isArray(data.quotations) ? data.quotations : [];
            const orders = Array.isArray(data.orders) ? data.orders : [];
            const acts = Array.isArray(data.activities) ? data.activities : [];

            const quotesHtml = quotes.length ? quotes.map(q => `
                <div class="d-flex justify-content-between align-items-center py-1 border-bottom font-11" style="gap: 8px;">
                    <span><strong class="ent-num">${escapeHtml(q.quote_number)}</strong> &middot; <span class="text-muted">${escapeHtml(q.status)}</span></span>
                    <strong class="ent-num">${escapeHtml(q.grand_total_formatted)}</strong>
                </div>
            `).join('') : `<div class="font-11 text-muted py-1">No quotations generated yet.</div>`;

            const ordersHtml = orders.length ? orders.map(o => `
                <div class="d-flex justify-content-between align-items-center py-1 border-bottom font-11" style="gap: 8px;">
                    <span><strong class="ent-num">${escapeHtml(o.order_number)}</strong> &middot; <span class="text-muted">${escapeHtml(o.delivery_status)} / ${escapeHtml(o.payment_status)}</span></span>
                    <span class="ent-num"><strong>${escapeHtml(o.total_amount_formatted)}</strong> <span class="text-danger">(${escapeHtml(o.due_amount_formatted)} due)</span></span>
                </div>
            `).join('') : `<div class="font-11 text-muted py-1">No confirmed orders yet.</div>`;

            const actsHtml = acts.length ? acts.slice(0, 4).map(a => `
                <div class="font-11 py-1 border-bottom d-flex justify-content-between" style="gap: 8px;">
                    <span><span class="ent-badge ent-badge-neutral font-10">${escapeHtml(a.activity_type)}</span> ${escapeHtml(a.title)}</span>
                    <span class="text-muted ent-num font-10">${escapeHtml(a.date_label)}</span>
                </div>
            `).join('') : `<div class="font-11 text-muted py-1">No logged timeline activities yet.</div>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-address-card"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || ld.company || 'Customer 360')}</span>
                                    <span class="ent-badge ent-badge-info">${escapeHtml(ld.status || 'Active')}</span>
                                    <span class="ent-badge ent-badge-neutral ent-num">Score ${Number(ld.ai_score || 0)}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(ld.contact_name)} &middot; ${escapeHtml(ld.mobile)} &middot; ${escapeHtml(ld.location)} &middot; Owner: ${escapeHtml(ld.assigned_staff_name)}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            ${ld.customer_360_url ? `<a href="${escapeHtml(ld.customer_360_url)}" target="_blank" class="ent-btn-sm is-primary is-mobile-full">Full Customer 360 <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Lifetime Orders</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(fin.lifetime_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(fin.order_count || 0)} confirmed orders</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Collected</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(fin.lifetime_paid_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(fin.pi_count || 0)} Proforma Invoices</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Balance Due</div>
                            <div class="ent-kpi-val text-danger">${escapeHtml(fin.lifetime_due_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Across open orders</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quoted Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(fin.active_quote_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(fin.quote_count || 0)} total quotes</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid mb-3">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Recent Quotations</div>
                                ${quotesHtml}
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Confirmed Orders</div>
                                ${ordersHtml}
                            </div>
                        </div>
                        <div class="ent-section-label">Recent Timeline Activity (${Number(fin.activity_count || 0)})</div>
                        ${actsHtml}
                    </div>
                    <div class="ent-card-foot">
                        <span class="ent-num">Code ${escapeHtml(ld.lead_code || '')} &middot; GST: ${escapeHtml(ld.gst || 'N/A')}</span>
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            ${ld.lead_url ? `<a href="${escapeHtml(ld.lead_url)}" target="_blank" class="ent-btn-sm is-subtle">Open Lead <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderDashboardKpisCard(data) {
            const k = data.kpis || {};
            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-tachometer-alt"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Dashboard Executive KPIs')}</span>
                                    <span class="ent-badge ent-badge-info">${escapeHtml(data.window_label || 'All Time')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            ${data.dashboard_url ? `<a href="${escapeHtml(data.dashboard_url)}" target="_blank" class="ent-btn-sm is-primary is-mobile-full">Open Dashboard <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Active Pipeline</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(k.open_pipeline_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.total_leads || 0)} leads &middot; ${Number(k.hot_leads || 0)} Hot</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quoted Value</div>
                            <div class="ent-kpi-val">${escapeHtml(k.quoted_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.quotation_count || 0)} quotes &middot; ${Number(k.win_rate_pct || 0)}% Win Rate</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Booked &amp; Collected</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(k.collected_amount_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(k.booked_revenue_formatted || '₹0')} booked (${Number(k.collection_rate_pct || 0)}%)</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Outstanding &amp; Ops</div>
                            <div class="ent-kpi-val text-danger">${escapeHtml(k.outstanding_due_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.due_followups || 0)} follow-ups &middot; ${Number(k.pending_dispatch_orders || 0)} dispatch</div>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span>${Number(k.won_leads || 0)} Won Deals &middot; ${Number(k.pi_count || 0)} PIs &middot; ${Number(k.order_count || 0)} Orders</span>
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            ${data.performance_url ? `<a href="${escapeHtml(data.performance_url)}" target="_blank" class="ent-btn-sm is-subtle">Sales Performance <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderDealSlippageCard(data) {
            const k = data.kpis || {};
            const deals = Array.isArray(data.deals) ? data.deals : [];
            const rowsHtml = deals.length ? deals.map(d => {
                const badgeCls = d.risk_tone === 'danger' ? 'ent-badge-danger' : (d.risk_tone === 'warn' ? 'ent-badge-warn' : 'ent-badge-info');
                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark" style="word-break: break-word;">${escapeHtml(d.company_name)}</div>
                            <div class="font-10 text-muted mt-0.5 ent-num">${escapeHtml(d.quote_number)} &middot; ${escapeHtml(d.status)} &middot; ${escapeHtml(d.rep_name)}</div>
                            <div class="ent-show-mobile font-11 text-muted mt-1">
                                <span class="ent-badge ${badgeCls}">${escapeHtml(d.risk_tier)} (${Number(d.risk_score || 0)})</span>
                                <span>${escapeHtml(d.primary_signal || '')}</span>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="max-width: 170px;">
                            <span class="ent-badge ${badgeCls}">${escapeHtml(d.risk_tier)} &middot; ${Number(d.risk_score || 0)}</span>
                            <div class="font-10 text-muted mt-0.5" style="white-space: normal;">${escapeHtml(d.primary_signal || '')}</div>
                        </td>
                        <td class="ent-num text-right" style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark">${escapeHtml(d.grand_total_formatted || '₹0')}</div>
                            ${d.url ? `<div><a href="${escapeHtml(d.url)}" target="_blank" class="font-10 font-weight-600 text-primary">Open Quote &rarr;</a></div>` : ''}
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">Zero open quotations show slippage risk signals right now.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #fff7ed; border-color: #fed7aa; color: #c2410c;">
                                <i class="fa fa-exclamation-triangle"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Deal Slippage Risk Audit')}</span>
                                    <span class="ent-badge ent-badge-warn ent-num">${Number(k.flagged_count || 0)} Deals &middot; ${escapeHtml(k.at_risk_value_formatted || '₹0')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Critical Risk</div>
                            <div class="ent-kpi-val text-danger">${Number(k.critical_count || 0)}</div>
                            <div class="ent-kpi-sub">Score &ge; 60 (immediate)</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">High Risk</div>
                            <div class="ent-kpi-val text-warning">${Number(k.high_count || 0)}</div>
                            <div class="ent-kpi-sub">Score 35&ndash;59</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Watch List</div>
                            <div class="ent-kpi-val text-primary">${Number(k.watch_count || 0)}</div>
                            <div class="ent-kpi-sub">Early drift signals</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">At-Risk Value</div>
                            <div class="ent-kpi-val">${escapeHtml(k.at_risk_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Across flagged quotes</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Deal &amp; Account</th>
                                    <th class="ent-hide-mobile">Risk &amp; Signal</th>
                                    <th class="text-right">Quote Value</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Showing top ${deals.length} of ${Number(k.flagged_count || deals.length)} slipping proposals</span>
                        <a href="${escapeHtml(copilotAppUrl('quotation-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open Quotations <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderRevenueForecastCard(data) {
            const k = data.kpis || {};
            const stages = Array.isArray(data.stage_breakdown) ? data.stage_breakdown : [];
            const topDeals = Array.isArray(data.top_deals) ? data.top_deals : [];

            const stageHtml = stages.length ? stages.map(s => `
                <div class="d-flex justify-content-between align-items-center py-1 border-bottom font-11" style="gap: 8px;">
                    <span><strong>${escapeHtml(s.stage)}</strong> <span class="text-muted">(${Number(s.count || 0)} &times; ${Number(s.prob_pct || 0)}%)</span></span>
                    <span class="ent-num"><strong class="text-primary">${escapeHtml(s.weighted_formatted)}</strong> <span class="text-muted">/ ${escapeHtml(s.gross_formatted)}</span></span>
                </div>
            `).join('') : `<div class="font-11 text-muted py-1">No open qualifying pipeline in period.</div>`;

            const dealHtml = topDeals.length ? topDeals.slice(0, 5).map(d => `
                <div class="d-flex justify-content-between align-items-center py-1 border-bottom font-11" style="gap: 8px;">
                    <span><strong class="ent-num">${escapeHtml(d.quote_number)}</strong> &middot; ${escapeHtml(d.company_name)}</span>
                    <span class="ent-num"><strong class="text-success">${escapeHtml(d.weighted_formatted)}</strong> <span class="text-muted">(${Number(d.prob_pct || 0)}%)</span></span>
                </div>
            `).join('') : `<div class="font-11 text-muted py-1">No active qualifying deals in this window.</div>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #ecfdf5; border-color: #a7f3d0; color: #047857;">
                                <i class="fa fa-chart-line"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Monthly Revenue Forecast')}</span>
                                    <span class="ent-badge ent-badge-success ent-num">${escapeHtml(k.expected_revenue_formatted || '₹0')} Expected</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Expected Revenue</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(k.expected_revenue_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Closed + weighted pipeline</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Closed Booked</div>
                            <div class="ent-kpi-val">${escapeHtml(k.closed_booked_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.closed_order_count || 0)} orders &middot; ${escapeHtml(k.closed_collected_formatted || '₹0')} paid</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Weighted Pipeline</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(k.weighted_pipeline_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">From ${Number(k.qualifying_quote_count || 0)} open quotes</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Best-Case Upside</div>
                            <div class="ent-kpi-val">${escapeHtml(k.best_case_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Last mo: ${escapeHtml(k.last_month_closed_formatted || '₹0')}</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Stage Weighting Breakdown</div>
                                ${stageHtml}
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Top Weighted Closing Deals</div>
                                ${dealHtml}
                            </div>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span>Includes stage probabilities or explicit rep confidence % overrides</span>
                        <a href="${escapeHtml(copilotAppUrl('sales-performance'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Sales Performance <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderNextBestActionsCard(data) {
            const k = data.kpis || {};
            const actions = Array.isArray(data.actions) ? data.actions : [];

            const urgencyBadgeCls = (u) => {
                const s = String(u || '').toLowerCase();
                if (s === 'critical') return 'ent-badge-danger';
                if (s === 'high') return 'ent-badge-warn';
                if (s === 'medium') return 'ent-badge-info';
                return 'ent-badge-neutral';
            };

            const rowsHtml = actions.length ? actions.map(a => {
                const badgeCls = urgencyBadgeCls(a.urgency);
                const quoteMeta = a.quote_number ? ` &middot; ${escapeHtml(a.quote_number)}` : '';
                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark" style="word-break: break-word;">${escapeHtml(a.company_name)}</div>
                            <div class="font-10 text-muted mt-0.5 ent-num">${escapeHtml(a.lead_code || '')}${quoteMeta} &middot; ${escapeHtml(a.stage || '')}</div>
                            <div class="ent-show-mobile font-11 mt-1">
                                <span class="ent-badge ${badgeCls}">${escapeHtml(a.urgency)} &middot; ${Number(a.priority_score || 0)}</span>
                                <div class="text-dark font-weight-600 mt-0.5">${escapeHtml(a.recommended_action)}</div>
                                <div class="font-10 text-muted">${escapeHtml(a.reason_summary || '')}</div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="max-width: 210px;">
                            <div class="d-flex align-items-center flex-wrap" style="gap: 6px;">
                                <span class="ent-badge ${badgeCls}">${escapeHtml(a.urgency)} &middot; ${Number(a.priority_score || 0)}</span>
                                <span class="font-weight-600 text-dark font-11">${escapeHtml(a.recommended_action)}</span>
                            </div>
                            <div class="font-10 text-muted mt-0.5" style="white-space: normal;">${escapeHtml(a.reason_summary || '')}</div>
                        </td>
                        <td class="ent-num text-right" style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark">${escapeHtml(a.deal_value_formatted || '₹0')}</div>
                            ${a.quick_prompt ? `
                                <button type="button" class="ent-btn-sm is-subtle mt-1" data-prompt="${escapeHtml(a.quick_prompt)}" onclick="sendPromptFromEl(this)" style="padding: 2px 7px; font-size: 10.5px;">
                                    <i class="fa fa-bolt font-10 text-primary"></i> Run Move
                                </button>
                            ` : ''}
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">Zero open priority actions match this filter in your pipeline.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-bolt"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Next Best Actions Today')}</span>
                                    <span class="ent-badge ent-badge-info ent-num">${Number(k.actionable_count || 0)} Queued</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Actionable Deals</div>
                            <div class="ent-kpi-val text-primary">${Number(k.actionable_count || 0)}</div>
                            <div class="ent-kpi-sub">Active non-terminal</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Critical / High</div>
                            <div class="ent-kpi-val text-danger">${Number(k.critical_high_count || 0)}</div>
                            <div class="ent-kpi-sub">Immediate focus today</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Priority Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(k.at_risk_pipeline_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Across top urgency tiers</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Overdue Follow-ups</div>
                            <div class="ent-kpi-val text-warning">${Number(k.overdue_followup_count || 0)}</div>
                            <div class="ent-kpi-sub">Past scheduled date</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Account &amp; Stage</th>
                                    <th class="ent-hide-mobile">Recommended Next Step</th>
                                    <th class="text-right">Value &amp; Action</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Sorted by urgency score, overdue SLA &amp; deal size</span>
                        <a href="${escapeHtml(copilotAppUrl('leads-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open Leads <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderOpportunityPredictionCard(data) {
            const k = data.kpis || {};
            const qInfo = data.quotation || {};
            const positives = Array.isArray(data.positive_signals) ? data.positive_signals : [];
            const risks = Array.isArray(data.risk_drivers) ? data.risk_drivers : [];
            const prob = Number(k.probability_pct || 0);
            const band = String(k.confidence_band || 'Likely');
            const badgeCls = prob >= 70 ? 'ent-badge-success' : (prob >= 45 ? 'ent-badge-info' : (prob >= 28 ? 'ent-badge-warn' : 'ent-badge-danger'));
            const valCls = prob >= 70 ? 'text-success' : (prob >= 45 ? 'text-primary' : (prob >= 28 ? 'text-warning' : 'text-danger'));

            const posHtml = positives.map(p => `
                <div class="py-1 border-bottom font-11 d-flex align-items-start" style="gap: 6px;">
                    <i class="fa fa-check-circle text-success mt-0.5 font-11"></i>
                    <span>${escapeHtml(p)}</span>
                </div>
            `).join('');

            const riskHtml = risks.map(r => `
                <div class="py-1 border-bottom font-11 d-flex align-items-start" style="gap: 6px;">
                    <i class="fa fa-exclamation-circle text-warning mt-0.5 font-11"></i>
                    <span>${escapeHtml(r)}</span>
                </div>
            `).join('');

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0fdf4; border-color: #bbf7d0; color: #15803d;">
                                <i class="fa fa-bullseye"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Opportunity Win Prediction')}</span>
                                    <span class="ent-badge ${badgeCls} ent-num">${prob}% &middot; ${escapeHtml(band)}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Win Probability</div>
                            <div class="ent-kpi-val ${valCls}">${prob}%</div>
                            <div class="ent-kpi-sub">${escapeHtml(band)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quote Value</div>
                            <div class="ent-kpi-val">${escapeHtml(k.quote_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Avg disc: ${Number(qInfo.avg_discount_pct || 0)}%</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Expected Value</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(k.expected_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Weighted forecast share</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">14d Touchpoints</div>
                            <div class="ent-kpi-val">${Number(k.activities_14d || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.activities_total || 0)} lifetime &middot; ${Number(qInfo.quote_age_days || 0)}d old</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Positive Win Signals</div>
                                ${posHtml}
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Risk &amp; Stall Drivers</div>
                                ${riskHtml}
                            </div>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span><strong>Next Move:</strong> ${escapeHtml(data.recommended_action || '')}</span>
                        ${data.quick_prompt ? `
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(data.quick_prompt)}" onclick="sendPromptFromEl(this)">
                                Execute Move <i class="fa fa-arrow-right font-10"></i>
                            </button>
                        ` : ''}
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderMonthlyCrmTrendsCard(data) {
            const k = data.kpis || {};
            const months = Array.isArray(data.months) ? data.months : [];
            const mom = k.mom_delta_pct;
            const momBadge = (mom === null || mom === undefined)
                ? `<span class="ent-badge ent-badge-neutral">MoM: N/A</span>`
                : `<span class="ent-badge ${Number(mom) >= 0 ? 'ent-badge-success' : 'ent-badge-danger'} ent-num">${Number(mom) >= 0 ? '+' : ''}${Number(mom)}% MoM</span>`;

            const rowsHtml = months.length ? months.map(m => {
                const barW = Math.max(4, Math.min(100, Number(m.bar_pct || 0)));
                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark">${escapeHtml(m.label)}</div>
                            <div class="ent-show-mobile font-10 text-muted mt-0.5 ent-num">
                                ${Number(m.new_leads || 0)} leads (${Number(m.won_leads || 0)} won) &middot; ${Number(m.quotes_count || 0)} quotes &middot; ${Number(m.orders_count || 0)} orders
                            </div>
                            <div class="mt-1" style="background: #f1f5f9; height: 5px; border-radius: 999px; overflow: hidden; max-width: 140px;">
                                <div style="width: ${m.booked_revenue > 0 ? barW : 0}%; height: 100%; background: #0284c7; border-radius: 999px;"></div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile ent-num">
                            <span class="font-weight-600 text-dark">${Number(m.new_leads || 0)}</span> <span class="text-muted font-10">(${Number(m.won_leads || 0)} won &middot; ${Number(m.win_rate_pct || 0)}%)</span>
                        </td>
                        <td class="ent-hide-mobile ent-num">
                            <span class="font-weight-600 text-dark">${Number(m.quotes_count || 0)}</span> <span class="text-muted font-10">(${escapeHtml(m.quoted_formatted || '₹0')})</span>
                        </td>
                        <td class="ent-num text-right" style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark">${escapeHtml(m.booked_formatted || '₹0')}</div>
                            <div class="font-10 text-success">Cash: ${escapeHtml(m.collected_formatted || '₹0')}</div>
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="4" class="text-center py-3 text-muted font-12">No monthly activity records found for this horizon.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0f9ff; border-color: #bae6fd; color: #0369a1;">
                                <i class="fa fa-chart-bar"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Monthly Sales Velocity')}</span>
                                    ${momBadge}
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Booked Revenue</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(k.total_booked_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.total_orders || 0)} confirmed orders</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Cash Collected</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(k.total_collected_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Advances + receipts</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Lead Funnel</div>
                            <div class="ent-kpi-val">${Number(k.total_leads || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.won_leads || 0)} won (${Number(k.win_rate_pct || 0)}%)</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Peak Month</div>
                            <div class="ent-kpi-val" style="font-size: 13.5px;">${escapeHtml(k.peak_month_label || 'N/A')}</div>
                            <div class="ent-kpi-sub">${Number(k.total_quotes || 0)} quotes (${escapeHtml(k.total_quoted_formatted || '₹0')})</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Month</th>
                                    <th class="ent-hide-mobile">Leads &amp; Wins</th>
                                    <th class="ent-hide-mobile">Quotations</th>
                                    <th class="text-right">Booked / Cash</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Excludes cancelled quotations &middot; Gapless ${Number(data.months_count || 6)}-month window</span>
                        <a href="${escapeHtml(copilotAppUrl('sales-performance'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Analytics <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderLeadStatusDistributionCard(data) {
            const k = data.kpis || {};
            const stages = Array.isArray(data.stages) ? data.stages : [];
            const toneBadge = (t) => {
                if (t === 'success') return 'ent-badge-success';
                if (t === 'danger') return 'ent-badge-danger';
                if (t === 'info') return 'ent-badge-info';
                return 'ent-badge-neutral';
            };
            const barColor = (t) => {
                if (t === 'success') return '#059669';
                if (t === 'danger') return '#dc2626';
                if (t === 'info') return '#2563eb';
                return '#64748b';
            };

            const rowsHtml = stages.length ? stages.map(s => {
                const pct = Math.max(0, Math.min(100, Number(s.share_pct || 0)));
                return `
                    <tr>
                        <td>
                            <div class="d-flex align-items-center flex-wrap" style="gap: 6px;">
                                <span class="ent-badge ${toneBadge(s.tone)}">${escapeHtml(s.stage)}</span>
                                <span class="ent-show-mobile font-11 ent-num font-weight-600 text-dark">${Number(s.count || 0)} leads (${pct}%)</span>
                            </div>
                            <div class="mt-1" style="background: #f1f5f9; height: 5px; border-radius: 999px; overflow: hidden; max-width: 150px;">
                                <div style="width: ${pct > 0 ? Math.max(4, pct) : 0}%; height: 100%; background: ${barColor(s.tone)}; border-radius: 999px;"></div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile ent-num">
                            <span class="font-weight-600 text-dark">${Number(s.count || 0)}</span> <span class="text-muted font-10">(${pct}%)</span>
                        </td>
                        <td class="ent-num text-right" style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark">${escapeHtml(s.value_formatted || '₹0')}</div>
                            ${s.drill_prompt ? `
                                <button type="button" class="ent-btn-sm is-subtle mt-1" data-prompt="${escapeHtml(s.drill_prompt)}" onclick="sendPromptFromEl(this)" style="padding: 2px 7px; font-size: 10.5px;">
                                    View <i class="fa fa-arrow-right font-10"></i>
                                </button>
                            ` : ''}
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">No leads found for this funnel window.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-filter"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Lead Funnel Stage Breakdown')}</span>
                                    <span class="ent-badge ent-badge-info ent-num">${Number(k.stage_count || stages.length)} Stages</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Leads</div>
                            <div class="ent-kpi-val text-primary">${Number(k.total_leads || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.active_count || 0)} active in funnel</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Won Rate</div>
                            <div class="ent-kpi-val text-success">${Number(k.win_rate_pct || 0)}%</div>
                            <div class="ent-kpi-sub">${Number(k.won_count || 0)} won &middot; ${Number(k.lost_count || 0)} closed</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Funnel Value</div>
                            <div class="ent-kpi-val">${escapeHtml(k.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Total estimated deal value</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Stage</th>
                                    <th class="ent-hide-mobile">Count &amp; Share</th>
                                    <th class="text-right">Pipeline Value</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Scoped by role territory &middot; Excludes other tenants</span>
                        <a href="${escapeHtml(copilotAppUrl('leads-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            All Leads <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderLeadTimelineSummaryCard(data) {
            const l = data.lead || {};
            const k = data.kpis || {};
            const mix = data.channel_mix || {};
            const takeaways = Array.isArray(data.takeaways) ? data.takeaways : [];
            const events = Array.isArray(data.recent_events) ? data.recent_events : [];

            const tierLower = String(l.ai_tier || '').toLowerCase();
            const tierBadge = tierLower === 'hot' ? 'ent-badge-danger' : (tierLower === 'warm' ? 'ent-badge-warn' : 'ent-badge-neutral');

            const takeHtml = takeaways.map(t => `
                <div class="py-1 border-bottom font-11" style="line-height: 1.4;">${formatInlineMarkdown(t)}</div>
            `).join('');

            const evHtml = events.length ? events.map(ev => `
                <div class="py-1 border-bottom font-11">
                    <div class="d-flex justify-content-between align-items-center" style="gap: 6px;">
                        <strong class="text-dark">${escapeHtml(ev.type)}: ${escapeHtml(ev.title)}</strong>
                        <span class="font-10 text-muted ent-num" style="white-space: nowrap;">${escapeHtml(ev.date_label)}</span>
                    </div>
                    ${ev.description ? `<div class="font-10 text-muted mt-0.5">${escapeHtml(ev.description)}</div>` : ''}
                </div>
            `).join('') : `<div class="font-11 text-muted py-1">No logged interaction events yet.</div>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f5f3ff; border-color: #ddd6fe; color: #6d28d9;">
                                <i class="fa fa-file-alt"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Executive Lead Summary')}</span>
                                    <span class="ent-badge ${tierBadge} ent-num">${Number(l.ai_score || 0)} &middot; ${escapeHtml(l.ai_tier || 'WARM')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Stage &amp; Value</div>
                            <div class="ent-kpi-val" style="font-size: 13px;">${escapeHtml(l.stage || 'New')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(l.lead_value_formatted || '₹0')} est.</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Touchpoints</div>
                            <div class="ent-kpi-val text-primary">${Number(k.total_activities || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.activities_30d || 0)} in 30d (${Number(mix.calls || 0)}c/${Number(mix.meetings || 0)}m/${Number(mix.emails || 0)}e)</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quoted</div>
                            <div class="ent-kpi-val">${escapeHtml(k.quoted_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.quotes_count || 0)} quotes &middot; ${Number(k.pis_count || 0)} PIs</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Orders Booked</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(k.booked_revenue_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.orders_count || 0)} confirmed orders</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Executive Brief</div>
                                ${takeHtml}
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Recent Milestones</div>
                                ${evHtml}
                            </div>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span><strong>Next Move:</strong> ${escapeHtml(data.recommended_action || '')}</span>
                        ${data.quick_prompt ? `
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(data.quick_prompt)}" onclick="sendPromptFromEl(this)">
                                Run Next Step <i class="fa fa-arrow-right font-10"></i>
                            </button>
                        ` : ''}
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderStaffDirectoryCard(data) {
            const k = data.kpis || {};
            const members = Array.isArray(data.staff) ? data.staff : [];

            const rowsHtml = members.length ? members.map(m => {
                const stBadge = m.is_active
                    ? `<span class="ent-badge ent-badge-success">Active</span>`
                    : `<span class="ent-badge ent-badge-neutral">Inactive</span>`;
                return `
                    <tr>
                        <td>
                            <div class="d-flex align-items-center flex-wrap" style="gap: 6px;">
                                <span class="font-weight-600 text-dark">${escapeHtml(m.name)}</span>
                                ${stBadge}
                            </div>
                            <div class="font-10 text-muted mt-0.5 ent-num">${escapeHtml(m.employee_code || '')} &middot; ${escapeHtml(m.role || '')}</div>
                            <div class="ent-show-mobile font-10 text-muted mt-1">
                                ${escapeHtml(m.email || '')}${m.mobile ? ' &middot; ' + escapeHtml(m.mobile) : ''}
                            </div>
                        </td>
                        <td class="ent-hide-mobile font-11">
                            <div class="text-dark">${escapeHtml(m.email || '—')}</div>
                            <div class="font-10 text-muted ent-num">${escapeHtml(m.mobile || '—')}</div>
                        </td>
                        <td class="ent-num text-right" style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark">${Number(m.open_leads || 0)} leads</div>
                            <div class="font-10 text-muted">${Number(m.open_quotes || 0)} open quotes</div>
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">No team members matched this filter.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-users"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Workspace Staff Directory')}</span>
                                    <span class="ent-badge ent-badge-info ent-num">${Number(k.matched_count || members.length)} Matched</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Active Staff</div>
                            <div class="ent-kpi-val text-success">${Number(k.active_count || 0)}</div>
                            <div class="ent-kpi-sub">Of ${Number(k.total_staff || 0)} total users</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Sales Execs</div>
                            <div class="ent-kpi-val text-primary">${Number(k.exec_count || 0)}</div>
                            <div class="ent-kpi-sub">Active territory owners</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Assigned Leads</div>
                            <div class="ent-kpi-val">${Number(k.open_assigned_leads || 0)}</div>
                            <div class="ent-kpi-sub">Open leads across result</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Employee &amp; Role</th>
                                    <th class="ent-hide-mobile">Contact</th>
                                    <th class="text-right">Open Workload</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Scoped to current company workspace</span>
                        <a href="${escapeHtml(data.staff_url || copilotAppUrl('staff-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Staff Directory <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderReportCsvExportShell(opts) {
            const filtersHtml = (opts.applied_filters || []).map(f =>
                `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
            ).join('');
            const dlBtn = Number(opts.total_count || 0) > 0
                ? `<a href="${escapeHtml(opts.download_url)}" download="${escapeHtml(opts.file_name || 'export.csv')}" class="ent-btn-sm is-success is-mobile-full">
                        <i class="fa fa-download"></i> Download CSV (${Number(opts.total_count)})
                   </a>`
                : '';
            return `
                ${entRenderSourcesBar(opts.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0fdf4; border-color: #bbf7d0; color: #15803d;">
                                <i class="fa ${escapeHtml(opts.icon || 'fa-file-csv')}"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(opts.heading || 'CSV Export Ready')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(opts.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">${dlBtn}</div>
                    </div>
                    ${opts.kpiHtml || ''}
                    ${filtersHtml ? `<div class="ent-filter-bar">${filtersHtml}</div>` : ''}
                    <div class="ent-table-wrap">${opts.tableHtml || ''}</div>
                    <div class="ent-card-foot">
                        <span>${escapeHtml(opts.footText || 'UTF-8 BOM Excel CSV · Formula-injection sanitized')}</span>
                        ${dlBtn}
                    </div>
                </div>
                ${entRenderFollowUpBar(opts.follow_up_pills)}
            `;
        }

        function renderAgingExportCard(data) {
            const rows = Array.isArray(data.preview_rows) ? data.preview_rows : [];
            const kpiHtml = `
                <div class="ent-kpi-strip">
                    <div class="ent-kpi">
                        <div class="ent-kpi-label">Overdue Orders</div>
                        <div class="ent-kpi-val text-primary">${Number(data.total_count || 0)}</div>
                        <div class="ent-kpi-sub">Rows ready in CSV</div>
                    </div>
                    <div class="ent-kpi">
                        <div class="ent-kpi-label">Total Balance Due</div>
                        <div class="ent-kpi-val">${escapeHtml(data.total_due_formatted || '₹0')}</div>
                        <div class="ent-kpi-sub">Matching aging filter</div>
                    </div>
                    <div class="ent-kpi">
                        <div class="ent-kpi-label">&gt;60 Days Overdue</div>
                        <div class="ent-kpi-val text-danger">${escapeHtml(data.over_60_due_formatted || '₹0')}</div>
                        <div class="ent-kpi-sub">${Number(data.over_60_count || 0)} critical invoices</div>
                    </div>
                </div>
            `;
            const bodyRows = rows.length ? rows.map(r => `
                <tr>
                    <td>
                        <div class="font-weight-600 text-dark">${escapeHtml(r.client_name)}</div>
                        <div class="font-10 text-muted ent-num">${escapeHtml(r.order_number)} &middot; ${Number(r.age_days || 0)}d</div>
                        <div class="ent-show-mobile font-10 text-danger mt-0.5">${escapeHtml(r.bucket_label || '')}</div>
                    </td>
                    <td class="ent-hide-mobile"><span class="ent-badge ent-badge-warn">${escapeHtml(r.bucket_label || '')}</span></td>
                    <td class="ent-num text-right font-weight-600 text-danger" style="white-space: nowrap;">${escapeHtml(r.due_amount_formatted || '₹0')}</td>
                </tr>
            `).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">Zero overdue orders matched this aging filter.</td></tr>`;

            return renderReportCsvExportShell({
                icon: 'fa-file-csv',
                heading: data.heading,
                subtext: data.subtext,
                total_count: data.total_count,
                download_url: data.download_url,
                file_name: data.file_name,
                applied_filters: data.applied_filters,
                sources: data.sources,
                follow_up_pills: data.follow_up_pills,
                kpiHtml: kpiHtml,
                tableHtml: `<table class="ent-table"><thead><tr><th>Account &amp; Order</th><th class="ent-hide-mobile">Bucket</th><th class="text-right">Balance Due</th></tr></thead><tbody>${bodyRows}</tbody></table>`,
            });
        }

        function renderSalesPerformanceExportCard(data) {
            const rows = Array.isArray(data.preview_rows) ? data.preview_rows : [];
            const kpiHtml = `
                <div class="ent-kpi-strip">
                    <div class="ent-kpi">
                        <div class="ent-kpi-label">Active Reps</div>
                        <div class="ent-kpi-val text-primary">${Number(data.total_count || 0)}</div>
                        <div class="ent-kpi-sub">${escapeHtml(data.period || 'All Time')}</div>
                    </div>
                    <div class="ent-kpi">
                        <div class="ent-kpi-label">Booked Revenue</div>
                        <div class="ent-kpi-val">${escapeHtml(data.team_booked_formatted || '₹0')}</div>
                        <div class="ent-kpi-sub">${Number(data.team_won_leads || 0)} won leads</div>
                    </div>
                    <div class="ent-kpi">
                        <div class="ent-kpi-label">Cash Collected</div>
                        <div class="ent-kpi-val text-success">${escapeHtml(data.team_collected_formatted || '₹0')}</div>
                        <div class="ent-kpi-sub">Advances + receipts</div>
                    </div>
                </div>
            `;
            const bodyRows = rows.length ? rows.map(r => `
                <tr>
                    <td>
                        <div class="font-weight-600 text-dark">#${Number(r.rank || 0)} ${escapeHtml(r.name)}</div>
                        <div class="font-10 text-muted">${escapeHtml(r.role || '')}</div>
                        <div class="ent-show-mobile font-10 text-muted mt-0.5 ent-num">${Number(r.order_count || 0)} orders &middot; ${Number(r.win_rate_pct || 0)}% win</div>
                    </td>
                    <td class="ent-hide-mobile ent-num">${Number(r.order_count || 0)} orders &middot; ${Number(r.win_rate_pct || 0)}% win</td>
                    <td class="ent-num text-right" style="white-space: nowrap;">
                        <div class="font-weight-600 text-dark">${escapeHtml(r.achieved_formatted || '₹0')}</div>
                        <div class="font-10 text-success">Cash: ${escapeHtml(r.collected_formatted || '₹0')}</div>
                    </td>
                </tr>
            `).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">No active rep performance rows found.</td></tr>`;

            return renderReportCsvExportShell({
                icon: 'fa-file-excel',
                heading: data.heading,
                subtext: data.subtext,
                total_count: data.total_count,
                download_url: data.download_url,
                file_name: data.file_name,
                applied_filters: data.applied_filters,
                sources: data.sources,
                follow_up_pills: data.follow_up_pills,
                kpiHtml: kpiHtml,
                tableHtml: `<table class="ent-table"><thead><tr><th>Rep</th><th class="ent-hide-mobile">Orders &amp; Win Rate</th><th class="text-right">Booked / Cash</th></tr></thead><tbody>${bodyRows}</tbody></table>`,
            });
        }

        function renderStaffProfileCard(data) {
            const s = data.staff || {};
            const k = data.kpis || {};
            const acts = Array.isArray(data.recent_activities) ? data.recent_activities : [];
            const stBadge = s.is_active
                ? `<span class="ent-badge ent-badge-success">Active</span>`
                : `<span class="ent-badge ent-badge-neutral">Inactive</span>`;

            const actsHtml = acts.length ? acts.map(a => `
                <div class="d-flex justify-content-between align-items-center py-1 border-bottom font-11" style="gap: 8px;">
                    <span><strong>${escapeHtml(a.type)}</strong>: ${escapeHtml(a.title)}${a.company ? ' <span class="text-muted">&middot; ' + escapeHtml(a.company) + '</span>' : ''}</span>
                    <span class="font-10 text-muted ent-num" style="white-space: nowrap;">${escapeHtml(a.date)}</span>
                </div>
            `).join('') : `<div class="font-11 text-muted py-1">No logged sales activities recorded for this employee yet.</div>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-id-badge"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(s.name || data.heading || 'Staff Member Profile')}</span>
                                    ${stBadge}
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Assigned Leads</div>
                            <div class="ent-kpi-val text-primary">${Number(k.leads_count || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.won_leads || 0)} won (${Number(k.win_rate_pct || 0)}%)</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quotations</div>
                            <div class="ent-kpi-val">${Number(k.quote_count || 0)}</div>
                            <div class="ent-kpi-sub">${escapeHtml(k.quoted_value_formatted || '₹0')} quoted</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Booked Revenue</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(k.booked_revenue_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.order_count || 0)} orders &middot; ${escapeHtml(k.collected_formatted || '₹0')} paid</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Contact &amp; Account</div>
                                <div class="py-1 border-bottom font-11"><strong>Email:</strong> ${escapeHtml(s.email || '—')}</div>
                                <div class="py-1 border-bottom font-11 ent-num"><strong>Phone:</strong> ${escapeHtml(s.mobile || '—')}</div>
                                <div class="py-1 border-bottom font-11 ent-num"><strong>Code:</strong> ${escapeHtml(s.employee_code || '—')}</div>
                                <div class="py-1 font-11 ent-num"><strong>Joined:</strong> ${escapeHtml(s.joined_date || 'N/A')}</div>
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Recent Logged Activities</div>
                                ${actsHtml}
                            </div>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span>Scoped to current workspace company</span>
                        <a href="${escapeHtml(data.staff_url || copilotAppUrl('staff-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open Staff Directory <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderCompanySettingsCard(data) {
            const id = data.identity || {};
            const tax = data.tax || {};
            const bank = data.bank || {};
            const prefixes = data.prefixes || {};

            const prefixBadges = Object.entries(prefixes).map(([k, v]) =>
                `<span class="ent-filter-tag ent-num"><span class="text-muted">${escapeHtml(k)}:</span> <strong>${escapeHtml(v)}</strong></span>`
            ).join('');

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0f9ff; border-color: #bae6fd; color: #0369a1;">
                                <i class="fa fa-building"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Company Configuration')}</span>
                                    <span class="ent-badge ent-badge-info ent-num">${escapeHtml(id.currency || 'INR')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Tax &amp; Organization</div>
                                <div class="py-1 border-bottom font-11 ent-num"><strong>GSTIN:</strong> ${escapeHtml(tax.gstin || '—')}</div>
                                <div class="py-1 border-bottom font-11 ent-num"><strong>PAN / CIN:</strong> ${escapeHtml(tax.pan_no || '—')} / ${escapeHtml(tax.cin_no || '—')}</div>
                                <div class="py-1 border-bottom font-11"><strong>Contact:</strong> ${escapeHtml(id.email || '—')} &middot; ${escapeHtml(id.phone || '—')}</div>
                                <div class="py-1 font-11"><strong>Address:</strong> ${escapeHtml(id.address || '—')}</div>
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Bank &amp; UPI Settlement</div>
                                <div class="py-1 border-bottom font-11"><strong>Bank:</strong> ${escapeHtml(bank.bank_name || '—')} (${escapeHtml(bank.branch || '—')})</div>
                                <div class="py-1 border-bottom font-11"><strong>A/C Name:</strong> ${escapeHtml(bank.account_name || '—')}</div>
                                <div class="py-1 border-bottom font-11 ent-num"><strong>A/C No:</strong> ${escapeHtml(bank.account_number || '—')}</div>
                                <div class="py-1 font-11 ent-num"><strong>IFSC / UPI:</strong> ${escapeHtml(bank.ifsc_code || '—')} &middot; ${escapeHtml(bank.upi_id || '—')}</div>
                            </div>
                        </div>
                        <div class="ent-section-label mt-3">Document Numbering Prefixes</div>
                        <div class="d-flex flex-wrap" style="gap: 6px;">${prefixBadges}</div>
                    </div>
                    <div class="ent-card-foot">
                        <span>Authorized Signatory: ${escapeHtml(id.signatory_title || 'Authorized Signatory')}</span>
                        <a href="${escapeHtml(data.settings_url || copilotAppUrl('company-settings'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Edit Settings <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderLeadAiScoreCard(data) {
            const k = data.kpis || {};
            const l = data.lead || {};
            const positives = Array.isArray(data.positive_signals) ? data.positive_signals : [];
            const negatives = Array.isArray(data.negative_drivers) ? data.negative_drivers : [];
            const tier = String(k.tier || 'WARM').toUpperCase();
            const tierBadge = tier === 'HOT' ? 'ent-badge-danger' : (tier === 'WARM' ? 'ent-badge-warn' : 'ent-badge-neutral');

            const posHtml = positives.map(p => `
                <div class="py-1 border-bottom font-11">
                    <div class="font-weight-600 text-success"><i class="fa fa-check-circle mr-1"></i>${escapeHtml(p.factor)}</div>
                    <div class="font-10 text-muted mt-0.5">${escapeHtml(p.detail)}</div>
                </div>
            `).join('');

            const negHtml = negatives.map(n => `
                <div class="py-1 border-bottom font-11">
                    <div class="font-weight-600 text-warning"><i class="fa fa-exclamation-triangle mr-1"></i>${escapeHtml(n.factor)}</div>
                    <div class="font-10 text-muted mt-0.5">${escapeHtml(n.detail)}</div>
                </div>
            `).join('');

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #fffbeb; border-color: #fde68a; color: #b45309;">
                                <i class="fa fa-tachometer-alt"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Lead AI Score Explanation')}</span>
                                    <span class="ent-badge ${tierBadge} ent-num">${Number(k.stored_score || 0)}/100 &middot; ${escapeHtml(tier)}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">CRM Stored Score</div>
                            <div class="ent-kpi-val text-primary">${Number(k.stored_score || 0)}/100</div>
                            <div class="ent-kpi-sub">Tier: ${escapeHtml(tier)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Signal Eval</div>
                            <div class="ent-kpi-val">${Number(k.evaluated_score || 0)}/100</div>
                            <div class="ent-kpi-sub">${escapeHtml(k.lead_value_formatted || '₹0')} est. value</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Engagement</div>
                            <div class="ent-kpi-val text-success">${Number(k.activities_14d || 0)} (14d)</div>
                            <div class="ent-kpi-sub">${Number(k.activities_total || 0)} total &middot; ${Number(k.quotes_count || 0)} quotes</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Positive Buying Signals</div>
                                ${posHtml}
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Score Drag Drivers</div>
                                ${negHtml}
                            </div>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span><strong>Next Move:</strong> ${escapeHtml(data.recommended_action || '')}</span>
                        ${data.quick_prompt ? `
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(data.quick_prompt)}" onclick="sendPromptFromEl(this)">
                                Run Next Step <i class="fa fa-arrow-right font-10"></i>
                            </button>
                        ` : ''}
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function cadenceChannelMeta(ch) {
            const c = String(ch || 'whatsapp').toLowerCase();
            if (c === 'email') return { label: 'Email', icon: 'fas fa-envelope', color: '#2563eb', badge: 'ent-badge-info' };
            if (c === 'call') return { label: 'Phone Call', icon: 'fas fa-phone', color: '#d97706', badge: 'ent-badge-warn' };
            return { label: 'WhatsApp', icon: 'fab fa-whatsapp', color: '#16a34a', badge: 'ent-badge-success' };
        }

        function renderCadenceQueueCard(data) {
            const k = data.kpis || {};
            const items = Array.isArray(data.items) ? data.items : [];
            const af = data.active_filters || {};
            const tc = k.touch_counts || {};
            const topMeta = cadenceChannelMeta(k.top_channel || 'whatsapp');

            const stageFilters = [
                { key: '', label: 'All Pending', prompt: 'Show today\'s pending cadence follow-up queue' },
                { key: 'touch_1', label: `Touch #1 (${Number(tc.touch_1 || 0)})`, prompt: 'Show Touch 1 pending cadence follow-ups' },
                { key: 'touch_2', label: `Touch #2 (${Number(tc.touch_2 || 0)})`, prompt: 'Show Touch 2 pending cadence follow-ups' },
                { key: 'touch_3', label: `Touch #3 (${Number(tc.touch_3 || 0)})`, prompt: 'Show Touch 3 pending cadence follow-ups' },
                { key: 'suggest_cold', label: `Suggest Cold (${Number(tc.suggest_cold || 0)})`, prompt: 'Show Suggest Cold pending cadence follow-ups' },
            ];
            const filterChipsHtml = stageFilters.map(f => {
                const isActive = (af.cadence_stage || '') === f.key;
                return `<button type="button" class="ent-btn-sm ${isActive ? 'is-primary' : 'is-subtle'}" data-prompt="${escapeHtml(f.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(f.label)}</button>`;
            }).join('');

            const rowsHtml = items.length ? items.map(it => {
                const ch = cadenceChannelMeta(it.recommended_channel);
                const stageBadge = it.stage_tone === 'danger' ? 'ent-badge-danger' : (it.stage_tone === 'warn' ? 'ent-badge-warn' : (it.stage_tone === 'info' ? 'ent-badge-info' : 'ent-badge-neutral'));
                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark" style="word-break: break-word;">${escapeHtml(it.company_name || 'Account')}</div>
                            <div class="font-10 text-muted mt-0.5 ent-num">
                                ${escapeHtml(it.quote_no || ('QT-' + it.quote_id))} &middot; ${escapeHtml(it.rep_name || 'Sales Team')}
                                ${it.track_label ? ` &middot; <span class="text-primary font-weight-600">${escapeHtml(it.track_label)}</span>` : ''}
                            </div>
                            ${it.draft_preview ? `<div class="font-11 text-muted mt-1 ent-hide-mobile" style="white-space: normal; line-height: 1.35;">${escapeHtml(it.draft_preview)}</div>` : ''}
                            <div class="ent-show-mobile mt-1.5">
                                <div class="d-flex align-items-center flex-wrap gap-1 mb-1">
                                    <span class="ent-badge ${stageBadge}">${escapeHtml(it.stage_label || 'Touch #1')}</span>
                                    <span class="ent-badge ${ch.badge}"><i class="${ch.icon} mr-1"></i>${escapeHtml(ch.label)}</span>
                                    <span class="ent-badge ent-badge-neutral ent-num">${Number(it.days_silent || 0)}d silent</span>
                                </div>
                                ${it.draft_preview ? `<div class="font-11 text-muted mb-1" style="white-space: normal; line-height: 1.35;">${escapeHtml(it.draft_preview)}</div>` : ''}
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    ${it.draft_prompt ? `<button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(it.draft_prompt)}" onclick="sendPromptFromEl(this)"><i class="fas fa-paper-plane mr-1"></i>Draft</button>` : ''}
                                    ${it.edit_url ? `<a href="${escapeHtml(it.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Open Quote <i class="fas fa-external-link-alt font-10 ml-1"></i></a>` : ''}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="min-width: 150px;">
                            <div class="d-flex align-items-center flex-wrap gap-1">
                                <span class="ent-badge ${stageBadge}">${escapeHtml(it.stage_label || 'Touch #1')}</span>
                                <span class="ent-badge ${ch.badge}"><i class="${ch.icon} mr-1"></i>${escapeHtml(ch.label)}</span>
                            </div>
                            <div class="font-10 text-muted mt-1 ent-num">Silent ${Number(it.days_silent || 0)}d &middot; Quote age ${Number(it.days_since_quote || 0)}d</div>
                        </td>
                        <td class="text-right ent-num" style="white-space: nowrap; vertical-align: top;">
                            <div class="font-weight-700 text-dark">${escapeHtml(it.deal_value_formatted || '₹0')}</div>
                            <div class="ent-hide-mobile mt-1 d-inline-flex align-items-center gap-1">
                                ${it.draft_prompt ? `<button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(it.draft_prompt)}" onclick="sendPromptFromEl(this)">Draft</button>` : ''}
                                ${it.edit_url ? `<a href="${escapeHtml(it.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Quote <i class="fas fa-external-link-alt font-10 ml-1"></i></a>` : ''}
                            </div>
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">${data.table_missing ? 'Follow-up cadence table is not initialized yet.' : 'No pending cadence reminders match the selected filter.'}</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fas fa-tasks"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Pending Follow-Up Cadence Queue')}</span>
                                    <span class="ent-badge ent-badge-warn ent-num">${Number(k.pending_count || 0)} Due &middot; ${escapeHtml(k.pipeline_value_formatted || '₹0')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get cadence queue summary" onclick="sendPromptFromEl(this)">Summary</button>
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="Show cadence recovery scorecard" onclick="sendPromptFromEl(this)">Scorecard</button>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Pending Due</div>
                            <div class="ent-kpi-val text-warning">${Number(k.pending_count || 0)}</div>
                            <div class="ent-kpi-sub">Showing ${Number(k.shown_count || items.length)} items</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Active Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(k.pipeline_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">At-stake quote value</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Top Channel</div>
                            <div class="ent-kpi-val" style="color: ${topMeta.color};"><i class="${topMeta.icon} mr-1 font-13"></i>${escapeHtml(k.top_channel_label || topMeta.label)}</div>
                            <div class="ent-kpi-sub">Primary recommended hook</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Avg Silence</div>
                            <div class="ent-kpi-val">${Number(k.avg_days_silent || 0)}d</div>
                            <div class="ent-kpi-sub">Days since buyer reply</div>
                        </div>
                    </div>
                    <div class="ent-card-body py-2 border-bottom">
                        <div class="d-flex align-items-center flex-wrap gap-1">${filterChipsHtml}</div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Account, Quote &amp; Draft Preview</th>
                                    <th class="ent-hide-mobile">Stage &amp; Channel</th>
                                    <th class="text-right">Deal Value</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Sorted by urgency &amp; deal size (tenant + RBAC isolated)</span>
                        <span class="ent-num font-weight-600">${Number(k.shown_count || items.length)} / ${Number(k.pending_count || 0)} shown</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderCadenceSummaryCard(data) {
            const k = data.kpis || {};
            const statuses = Array.isArray(data.status_breakdown) ? data.status_breakdown : [];
            const stages = Array.isArray(data.stage_breakdown) ? data.stage_breakdown : [];
            const tracks = Array.isArray(data.track_mix) ? data.track_mix : [];

            const stageHtml = stages.map(s => `
                <div class="py-1.5 border-bottom">
                    <div class="d-flex justify-content-between align-items-center flex-wrap font-11 mb-1" style="gap: 4px 8px;">
                        <button type="button" class="btn btn-link p-0 font-11 font-weight-600 text-dark text-left" style="white-space: nowrap;" data-prompt="${escapeHtml(s.prompt || 'Show today\'s pending cadence follow-up queue')}" onclick="sendPromptFromEl(this)">
                            ${escapeHtml(s.label)} <i class="fas fa-arrow-right font-10 text-muted ml-1"></i>
                        </button>
                        <span class="ent-num font-weight-600 text-dark" style="white-space: nowrap;">${Number(s.pending_count || 0)} pending &middot; ${escapeHtml(s.value_formatted || '₹0')}</span>
                    </div>
                    <div class="progress" style="height: 5px; border-radius: 3px; background: #e2e8f0;">
                        <div class="progress-bar bg-primary" style="width: ${Math.min(100, Math.max(0, Number(s.pct_of_pending || 0)))}%; border-radius: 3px;"></div>
                    </div>
                </div>
            `).join('');

            const statusHtml = statuses.filter(st => Number(st.count || 0) > 0 || st.key === 'pending' || st.key === 'snoozed').map(st => {
                const badgeCls = st.tone === 'success' ? 'ent-badge-success' : (st.tone === 'warn' ? 'ent-badge-warn' : (st.tone === 'info' ? 'ent-badge-info' : 'ent-badge-neutral'));
                return `
                    <div class="d-flex justify-content-between align-items-center py-1 border-bottom font-11" style="gap: 8px;">
                        <span class="ent-badge ${badgeCls}">${escapeHtml(st.label)}</span>
                        <span class="ent-num text-dark font-weight-600">${Number(st.count || 0)} items &middot; ${escapeHtml(st.value_formatted || '₹0')}</span>
                    </div>
                `;
            }).join('') || '<div class="font-11 text-muted">No status buckets recorded yet.</div>';

            const tracksHtml = tracks.map(t => `
                <span class="ent-badge ${Number(t.count || 0) > 0 ? 'ent-badge-info' : 'ent-badge-neutral'} ent-num">
                    ${escapeHtml(t.label)}: ${Number(t.count || 0)}
                </span>
            `).join('');

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0f9ff; border-color: #bae6fd; color: #0284c7;">
                                <i class="fas fa-chart-pie"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Cadence Operational Summary')}</span>
                                    <span class="ent-badge ent-badge-info ent-num">${Number(k.total_count || 0)} Tracked Items</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="Show today's pending cadence follow-up queue" onclick="sendPromptFromEl(this)">View Queue</button>
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Show cadence recovery scorecard" onclick="sendPromptFromEl(this)">Scorecard</button>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Pending Queue</div>
                            <div class="ent-kpi-val text-warning">${Number(k.pending_count || 0)}</div>
                            <div class="ent-kpi-sub">${escapeHtml(k.pending_value_formatted || '₹0')} due</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Sent &amp; Logged</div>
                            <div class="ent-kpi-val text-success">${Number(k.sent_logged_count || 0)}</div>
                            <div class="ent-kpi-sub">Completed touches</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Snoozed</div>
                            <div class="ent-kpi-val text-primary">${Number(k.snoozed_count || 0)}</div>
                            <div class="ent-kpi-sub">Scheduled wake-up</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Cold / Closed</div>
                            <div class="ent-kpi-val">${Number(k.closed_cold_count || 0)}</div>
                            <div class="ent-kpi-sub">Archived or PI converted</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Pending Backlog by Touch Step</div>
                                ${stageHtml}
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Operational Status Breakdown</div>
                                ${statusHtml}
                                <div class="ent-section-label mt-3">Adaptive Track Mix</div>
                                <div class="d-flex flex-wrap gap-1 mt-1">${tracksHtml}</div>
                            </div>
                        </div>
                    </div>
                    <div class="ent-card-foot">
                        <span>Click any Touch Step above to drill directly into matching pending reminders</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderCadenceScorecardCard(data) {
            const k = data.kpis || {};
            const channels = Array.isArray(data.channels) ? data.channels : [];
            const steps = Array.isArray(data.steps) ? data.steps : [];
            const wins = Array.isArray(data.recent_recoveries) ? data.recent_recoveries : [];

            const chRowsHtml = channels.map(ch => {
                const cm = cadenceChannelMeta(ch.channel);
                return `
                    <tr>
                        <td>
                            <span class="font-weight-600 text-dark"><i class="${cm.icon} mr-1" style="color: ${cm.color};"></i>${escapeHtml(cm.label)}</span>
                            <div class="ent-show-mobile font-10 text-muted mt-0.5 ent-num">${Number(ch.sent || 0)} sent &middot; ${Number(ch.positive || 0)} replies (${Number(ch.reply_rate_pct || 0)}%)</div>
                        </td>
                        <td class="ent-hide-mobile ent-num text-right">${Number(ch.sent || 0)}</td>
                        <td class="ent-hide-mobile ent-num text-right">${Number(ch.positive || 0)} (${Number(ch.reply_rate_pct || 0)}%)</td>
                        <td class="ent-num text-right font-weight-700 text-success">${escapeHtml(ch.recovered_revenue_formatted || '₹0')}</td>
                    </tr>
                `;
            }).join('');

            const stepsHtml = steps.map(st => `
                <div class="d-flex justify-content-between align-items-center flex-wrap py-1 border-bottom font-11" style="gap: 4px 8px;">
                    <span class="font-weight-600 text-dark" style="min-width: 0;">${escapeHtml(st.label)} <span class="text-muted font-weight-normal ent-num">(${Number(st.actioned || 0)} sent)</span></span>
                    <span class="ent-num" style="white-space: nowrap;">
                        <strong class="text-primary">${Number(st.reply_rate_pct || 0)}%</strong> reply &middot;
                        <strong class="text-success">${escapeHtml(st.recovered_revenue_formatted || '₹0')}</strong>
                    </span>
                </div>
            `).join('');

            const winsHtml = wins.length ? wins.map(w => `
                <div class="d-flex justify-content-between align-items-start py-1.5 border-bottom font-11" style="gap: 10px;">
                    <div style="flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere;">
                        <div class="font-weight-600 text-dark">${escapeHtml(w.company_name)}</div>
                        <div class="font-10 text-muted ent-num" style="line-height: 1.35;">${escapeHtml(w.quote_no)} &middot; ${escapeHtml(w.stage_label)} (${escapeHtml(w.outcome_status)})</div>
                    </div>
                    <div class="text-right ent-num flex-shrink-0" style="white-space: nowrap;">
                        <span class="font-weight-700 text-success">${escapeHtml(w.deal_value_formatted)}</span>
                        ${w.edit_url ? `<div><a href="${escapeHtml(w.edit_url)}" target="_blank" class="font-10 text-primary font-weight-600">Open Quote &rarr;</a></div>` : ''}
                    </div>
                </div>
            `).join('') : '<div class="font-11 text-muted">No won/recovered cadence conversions logged in this period yet.</div>';

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #ecfdf5; border-color: #a7f3d0; color: #059669;">
                                <i class="fas fa-trophy"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Cadence Recovery & ROI Scorecard')}</span>
                                    <span class="ent-badge ent-badge-success ent-num">${escapeHtml(data.period_label || 'All Time')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="Show today's pending cadence follow-up queue" onclick="sendPromptFromEl(this)">Pending Queue</button>
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get cadence queue summary" onclick="sendPromptFromEl(this)">Summary</button>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Recovered Revenue</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(k.recovered_revenue_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.recovered_count || 0)} deals recovered</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Reply Rate</div>
                            <div class="ent-kpi-val text-primary">${Number(k.reply_rate_pct || 0)}%</div>
                            <div class="ent-kpi-sub">${Number(k.positive_replies || 0)} / ${Number(k.actioned_count || 0)} actioned</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Top Channel</div>
                            <div class="ent-kpi-val">${escapeHtml(k.best_channel || 'N/A')}</div>
                            <div class="ent-kpi-sub">Highest engagement</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Best Touch Step</div>
                            <div class="ent-kpi-val">${escapeHtml(k.best_step || 'N/A')}</div>
                            <div class="ent-kpi-sub">${Number(k.recovery_rate_pct || 0)}% win conversion</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Outreach Channel</th>
                                    <th class="ent-hide-mobile text-right">Sent</th>
                                    <th class="ent-hide-mobile text-right">Positive Replies</th>
                                    <th class="text-right">Recovered Revenue</th>
                                </tr>
                            </thead>
                            <tbody>${chRowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Effectiveness by Cadence Step</div>
                                ${stepsHtml}
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Recovered Quotation Wins</div>
                                ${winsHtml}
                            </div>
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderSnoozedRemindersCard(data) {
            const k = data.kpis || {};
            const items = Array.isArray(data.items) ? data.items : [];
            const rowsHtml = items.length ? items.map(it => {
                const ch = cadenceChannelMeta(it.recommended_channel);
                const countdown = it.is_due_now ? 'Due Today' : (`In ${Number(it.days_until_wake || 0)}d`);
                const badgeCls = it.is_due_now ? 'ent-badge-danger' : (Number(it.days_until_wake || 99) <= 3 ? 'ent-badge-warn' : 'ent-badge-info');
                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark" style="word-break: break-word;">${escapeHtml(it.company_name || 'Account')}</div>
                            <div class="font-10 text-muted mt-0.5 ent-num">
                                #${Number(it.queue_id)} &middot; ${escapeHtml(it.quote_no || ('QT-' + it.quote_id))} &middot; ${escapeHtml(it.rep_name || 'Sales Team')}
                            </div>
                            ${it.outcome_note ? `<div class="font-11 text-muted mt-1" style="white-space: normal; line-height: 1.35;">${escapeHtml(it.outcome_note)}</div>` : ''}
                            <div class="ent-show-mobile mt-1.5">
                                <div class="d-flex align-items-center flex-wrap gap-1 mb-1">
                                    <span class="ent-badge ${badgeCls} ent-num"><i class="fas fa-clock mr-1"></i>${escapeHtml(it.snooze_until_formatted || '')} (${countdown})</span>
                                    <span class="ent-badge ${ch.badge}"><i class="${ch.icon} mr-1"></i>${escapeHtml(ch.label)}</span>
                                </div>
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    ${it.resnooze_prompt ? `<button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(it.resnooze_prompt)}" onclick="sendPromptFromEl(this)">Re-Snooze</button>` : ''}
                                    ${it.edit_url ? `<a href="${escapeHtml(it.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Quote <i class="fas fa-external-link-alt font-10 ml-1"></i></a>` : ''}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="min-width: 150px;">
                            <span class="ent-badge ${badgeCls} ent-num"><i class="fas fa-clock mr-1"></i>${escapeHtml(it.snooze_until_formatted || '')} &middot; ${countdown}</span>
                            <div class="font-10 text-muted mt-1">${escapeHtml(it.stage_label || 'Touch #1')} &middot; <i class="${ch.icon} mr-1" style="color: ${ch.color};"></i>${escapeHtml(ch.label)}</div>
                        </td>
                        <td class="text-right ent-num" style="white-space: nowrap; vertical-align: top;">
                            <div class="font-weight-700 text-dark">${escapeHtml(it.deal_value_formatted || '₹0')}</div>
                            <div class="ent-hide-mobile mt-1 d-inline-flex align-items-center gap-1">
                                ${it.resnooze_prompt ? `<button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(it.resnooze_prompt)}" onclick="sendPromptFromEl(this)">Re-Snooze</button>` : ''}
                                ${it.edit_url ? `<a href="${escapeHtml(it.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Quote <i class="fas fa-external-link-alt font-10 ml-1"></i></a>` : ''}
                            </div>
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">Zero snoozed follow-up reminders are currently deferred in this workspace.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fas fa-pause-circle"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Snoozed Follow-Up Reminders')}</span>
                                    <span class="ent-badge ent-badge-info ent-num">${Number(k.snoozed_count || 0)} Deferred &middot; ${escapeHtml(k.pipeline_value_formatted || '₹0')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="Show today's pending cadence follow-up queue" onclick="sendPromptFromEl(this)">Pending Queue</button>
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get cadence queue summary" onclick="sendPromptFromEl(this)">Summary</button>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Snoozed Items</div>
                            <div class="ent-kpi-val text-primary">${Number(k.snoozed_count || 0)}</div>
                            <div class="ent-kpi-sub">Showing ${Number(k.shown_count || items.length)} items</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Waking Soon</div>
                            <div class="ent-kpi-val text-warning">${Number(k.waking_soon_count || 0)}</div>
                            <div class="ent-kpi-sub">Within next 3 days</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Due Today</div>
                            <div class="ent-kpi-val text-danger">${Number(k.due_today_count || 0)}</div>
                            <div class="ent-kpi-sub">Ready for outreach</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Deferred Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(k.pipeline_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Quote value scheduled</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Account, Quote &amp; Snooze Reason</th>
                                    <th class="ent-hide-mobile">Wake-Up Schedule</th>
                                    <th class="text-right">Deal Value</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Sorted by soonest wake-up date (tenant + RBAC isolated)</span>
                        <span class="ent-num font-weight-600">${Number(k.shown_count || items.length)} / ${Number(k.snoozed_count || 0)} shown</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderColdCandidatesCard(data) {
            const k = data.kpis || {};
            const items = Array.isArray(data.items) ? data.items : [];
            const rowsHtml = items.length ? items.map(it => {
                const badgeCls = it.is_exhausted ? 'ent-badge-danger' : 'ent-badge-warn';
                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark" style="word-break: break-word;">${escapeHtml(it.company_name || 'Account')}</div>
                            <div class="font-10 text-muted mt-0.5 ent-num">
                                #${Number(it.queue_id)} &middot; ${escapeHtml(it.quote_no || ('QT-' + it.quote_id))} &middot; ${escapeHtml(it.rep_name || 'Sales Team')}
                            </div>
                            ${it.escalation_hint || it.ai_reason ? `<div class="font-11 text-muted mt-1 ent-hide-mobile" style="white-space: normal; line-height: 1.35;">${escapeHtml(it.escalation_hint || it.ai_reason)}</div>` : ''}
                            <div class="ent-show-mobile mt-1.5">
                                <div class="d-flex align-items-center flex-wrap gap-1 mb-1">
                                    <span class="ent-badge ${badgeCls}">${escapeHtml(it.candidate_reason || 'Dormant')}</span>
                                    <span class="ent-badge ent-badge-neutral ent-num">${Number(it.days_silent || 0)}d silent &middot; Touch #${Number(it.touch_number || 1)}</span>
                                </div>
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    ${it.snooze_prompt ? `<button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(it.snooze_prompt)}" onclick="sendPromptFromEl(this)">Snooze 7d</button>` : ''}
                                    ${it.draft_prompt ? `<button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(it.draft_prompt)}" onclick="sendPromptFromEl(this)">Last Check</button>` : ''}
                                    ${it.edit_url ? `<a href="${escapeHtml(it.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Quote <i class="fas fa-external-link-alt font-10 ml-1"></i></a>` : ''}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="min-width: 150px;">
                            <span class="ent-badge ${badgeCls}">${escapeHtml(it.candidate_reason || 'Dormant')}</span>
                            <div class="font-10 text-muted mt-1 ent-num">Silent ${Number(it.days_silent || 0)}d &middot; Touch #${Number(it.touch_number || 1)}</div>
                        </td>
                        <td class="text-right ent-num" style="white-space: nowrap; vertical-align: top;">
                            <div class="font-weight-700 text-dark">${escapeHtml(it.deal_value_formatted || '₹0')}</div>
                            <div class="ent-hide-mobile mt-1 d-inline-flex align-items-center gap-1">
                                ${it.snooze_prompt ? `<button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(it.snooze_prompt)}" onclick="sendPromptFromEl(this)">Snooze 7d</button>` : ''}
                                ${it.edit_url ? `<a href="${escapeHtml(it.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Quote <i class="fas fa-external-link-alt font-10 ml-1"></i></a>` : ''}
                            </div>
                        </td>
                    </tr>
                `;
            }).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">Zero quotes currently meet dormant Cold criteria.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f1f5f9; border-color: #cbd5e1; color: #475569;">
                                <i class="fas fa-archive"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Dormant Cold Follow-Up Candidates')}</span>
                                    <span class="ent-badge ent-badge-neutral ent-num">${Number(k.candidate_count || 0)} Candidates &middot; ${escapeHtml(k.dormant_value_formatted || '₹0')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="Show today's pending cadence follow-up queue" onclick="sendPromptFromEl(this)">Pending Queue</button>
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get cadence queue summary" onclick="sendPromptFromEl(this)">Summary</button>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Cold Candidates</div>
                            <div class="ent-kpi-val text-danger">${Number(k.candidate_count || 0)}</div>
                            <div class="ent-kpi-sub">Showing ${Number(k.shown_count || items.length)} quotes</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Dormant Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(k.dormant_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">At-risk unresponsive value</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">3+ Touches</div>
                            <div class="ent-kpi-val text-warning">${Number(k.exhausted_touch_count || 0)}</div>
                            <div class="ent-kpi-sub">Exhausted cadence steps</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Silence Threshold</div>
                            <div class="ent-kpi-val">&ge; ${Number(k.min_silent_days || 14)}d</div>
                            <div class="ent-kpi-sub">No buyer response</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Account, Quote &amp; AI Note</th>
                                    <th class="ent-hide-mobile">Cold Signal</th>
                                    <th class="text-right">Deal Value</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Snooze active deals or draft a final check-in before closing to Cold</span>
                        <span class="ent-num font-weight-600">${Number(k.shown_count || items.length)} / ${Number(k.candidate_count || 0)} shown</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderMultithreadingScoreCard(data) {
            const score = Number(data.score || 0);
            const tier = String(data.risk_tier || 'single_threaded');
            const badgeCls = tier === 'multi_threaded' ? 'ent-badge-success' : (tier === 'moderate_threaded' ? 'ent-badge-warning' : 'ent-badge-danger');
            const scoreCls = tier === 'multi_threaded' ? 'text-success' : (tier === 'moderate_threaded' ? 'text-warning' : 'text-danger');
            const depts = Array.isArray(data.departments) ? data.departments : [];
            const contacts = Array.isArray(data.known_contacts) ? data.known_contacts : [];

            const deptHtml = depts.map(d => {
                const ok = Boolean(d.covered);
                return `
                    <span class="ent-badge ${ok ? 'ent-badge-success' : 'ent-badge-neutral'}" style="padding:5px 10px;">
                        <i class="fa ${ok ? 'fa-check-circle' : 'fa-times-circle'} mr-1"></i>${escapeHtml(d.label || '')}
                    </span>
                `;
            }).join('');

            const contactRows = contacts.length
                ? contacts.map(c => `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark font-12">${escapeHtml(c.name || 'Contact')}</div>
                            <div class="text-muted font-11">${escapeHtml(c.role || 'Stakeholder')}</div>
                        </td>
                        <td class="ent-hide-mobile font-11 text-muted ent-num">
                            ${c.mobile ? `<span><i class="fa fa-phone mr-1"></i>${escapeHtml(c.mobile)}</span>` : ''}
                            ${c.email ? `<span class="ml-2"><i class="far fa-envelope mr-1"></i>${escapeHtml(c.email)}</span>` : (!c.mobile ? 'Timeline reference' : '')}
                        </td>
                    </tr>
                `).join('')
                : `<tr><td colspan="2" class="text-center text-muted font-12 py-3">Only 1 primary contact mapped so far.</td></tr>`;

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-users text-primary"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.company_name || 'Account')} &middot; Multi-Threading Audit</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.quote_no ? data.quote_no + ' · ' : '')}Buying-committee depth &amp; stakeholder risk assessment</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ${badgeCls}">${escapeHtml(data.risk_label || 'Audited')}</span>
                            ${data.customer_360_url ? `
                                <a href="${escapeHtml(data.customer_360_url)}" target="_blank" class="ent-btn-sm is-primary">
                                    Customer 360 <i class="fa fa-external-link-alt font-10"></i>
                                </a>
                            ` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Threading Score</div>
                            <div class="ent-kpi-val ent-num ${scoreCls}">${score}/100</div>
                            <div class="ent-kpi-sub">Committee strength index</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Active Contacts</div>
                            <div class="ent-kpi-val ent-num">${Number(data.contact_count || 1)}</div>
                            <div class="ent-kpi-sub">${Number(data.activity_count || 0)} timeline interactions</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Pillars Covered</div>
                            <div class="ent-kpi-val ent-num">${Number(data.pillars_covered || 0)} / 3</div>
                            <div class="ent-kpi-sub">Tech &middot; Purchase &middot; Owner</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Deal Exposure</div>
                            <div class="ent-kpi-val ent-num">${escapeHtml(data.deal_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Scoped account value</div>
                        </div>
                    </div>
                    <div class="p-3 border-bottom bg-light">
                        <div class="font-11 font-weight-bold text-uppercase text-muted mb-2">Buying-Committee Pillars</div>
                        <div class="d-flex align-items-center flex-wrap" style="gap:8px;">${deptHtml}</div>
                        ${data.recommendation ? `<div class="mt-2 font-12 text-dark">${escapeHtml(data.recommendation)}</div>` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Identified Stakeholder</th>
                                    <th class="ent-hide-mobile">Contact / Channel</th>
                                </tr>
                            </thead>
                            <tbody>${contactRows}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Scoped across company leads, quotes &amp; activity logs</span>
                        <span class="ent-num font-weight-600">${score}/100 score</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderPipelineWeeklyDeltaCard(data) {
            const netVal = Number(data.net_change_value || 0);
            const netCls = netVal >= 0 ? 'text-success' : 'text-danger';
            const netPct = Number(data.net_change_pct || 0);
            const netPctStr = `${netVal >= 0 ? '+' : '-'}${Math.abs(netPct)}%`;
            const waterfall = Array.isArray(data.waterfall_bridge) ? data.waterfall_bridge : [];
            const buckets = Array.isArray(data.buckets) ? data.buckets : [];

            const wfHtml = waterfall.map(step => {
                const tp = String(step.type || 'total');
                const cls = tp === 'plus' || tp === 'won' ? 'ent-badge-success' : (tp === 'minus' ? 'ent-badge-danger' : 'ent-badge-neutral');
                return `
                    <span class="ent-badge ${cls}" style="padding:5px 10px;">
                        ${escapeHtml(step.label || '')}: <strong class="ml-1 ent-num">${escapeHtml(step.amount_formatted || '₹0')}</strong>
                    </span>
                `;
            }).join('');

            const bucketRows = buckets.length
                ? buckets.map(b => {
                    const topDeal = (Array.isArray(b.deals) && b.deals.length) ? b.deals[0] : null;
                    return `
                        <tr>
                            <td>
                                <div class="font-weight-600 text-dark font-12">${escapeHtml(b.label || '')}</div>
                                <div class="text-muted font-11">${topDeal ? `Top: ${escapeHtml(topDeal.company_name || '')} (${escapeHtml(topDeal.quote_no || '')} · ${escapeHtml(topDeal.deal_value_formatted || '')})` : 'No movements recorded in window'}</div>
                            </td>
                            <td class="text-center ent-num font-12 font-weight-600">${Number(b.deal_count || 0)}</td>
                            <td class="text-right ent-num font-12 font-weight-bold text-dark">${escapeHtml(b.nominal_value_formatted || '₹0')}</td>
                        </tr>
                    `;
                }).join('')
                : `<tr><td colspan="3" class="text-center text-muted font-12 py-3">No pipeline movement events logged in this period.</td></tr>`;

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-chart-bar text-primary"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Pipeline Movement &amp; Delta &middot; ${escapeHtml(data.period_label || 'This Week')}</div>
                                <div class="ent-card-subtitle">${data.rep_filter_name ? `Filtered to ${escapeHtml(data.rep_filter_name)} · ` : ''}Started vs. current active pipeline waterfall</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ${netVal >= 0 ? 'ent-badge-success' : 'ent-badge-danger'} ent-num">${escapeHtml(data.net_change_formatted || '₹0')} (${netPctStr})</span>
                            ${data.quotations_url ? `
                                <a href="${escapeHtml(data.quotations_url)}" target="_blank" class="ent-btn-sm is-primary">
                                    Quotations <i class="fa fa-external-link-alt font-10"></i>
                                </a>
                            ` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Starting Baseline</div>
                            <div class="ent-kpi-val ent-num">${escapeHtml(data.starting_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(data.starting_deal_count || 0)} open quotes</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Current Pipeline</div>
                            <div class="ent-kpi-val ent-num">${escapeHtml(data.current_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(data.current_deal_count || 0)} open quotes</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Net Delta</div>
                            <div class="ent-kpi-val ent-num ${netCls}">${escapeHtml(data.net_change_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${netPctStr} net change</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Weighted Pipeline</div>
                            <div class="ent-kpi-val ent-num text-primary">${escapeHtml(data.weighted_current_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Coverage ${Number(data.coverage_ratio || 0)}x outflow</div>
                        </div>
                    </div>
                    ${wfHtml ? `
                        <div class="p-3 border-bottom bg-light">
                            <div class="font-11 font-weight-bold text-uppercase text-muted mb-2">Waterfall Bridge</div>
                            <div class="d-flex align-items-center flex-wrap" style="gap:8px;">${wfHtml}</div>
                        </div>
                    ` : ''}
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Movement Bucket &amp; Top Deal</th>
                                    <th class="text-center">Deals</th>
                                    <th class="text-right">Nominal Value</th>
                                </tr>
                            </thead>
                            <tbody>${bucketRows}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Synced from pipeline snapshots &amp; movement logs</span>
                        <span class="ent-num font-weight-600">${Number(data.current_deal_count || 0)} active deals</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderDealSlippageAlertsCard(data) {
            const k = data.kpis || {};
            const alerts = Array.isArray(data.alerts) ? data.alerts : [];
            const rowsHtml = alerts.length
                ? alerts.map(a => {
                    const isHigh = a.risk_level === 'HIGH_SLIPPAGE';
                    const bCls = isHigh ? 'ent-badge-danger' : 'ent-badge-warning';
                    const simPrompt = 'Simulate 60-day credit terms on quotation #' + Number(a.quote_id || 0);
                    return `
                        <tr>
                            <td>
                                <div class="font-weight-600 text-dark font-12">${escapeHtml(a.company_name || 'Account')}</div>
                                <div class="text-muted font-11 ent-num">
                                    <a href="${escapeHtml(a.quote_url || '#')}" target="_blank" class="text-primary">${escapeHtml(a.quote_no || '')}</a>
                                    &middot; Rep: ${escapeHtml(a.rep_name || 'Sales Team')}
                                </div>
                            </td>
                            <td class="ent-hide-mobile">
                                <span class="ent-badge ${bCls}">${escapeHtml(a.badge_text || 'Alert')}</span>
                                <div class="text-muted font-11 ent-num mt-1">Rep ${Number(a.rep_confidence_pct || 0)}% vs AI ${Number(a.ai_win_pct || 0)}% (Gap +${Number(a.optimism_gap_pct || 0)}%)</div>
                            </td>
                            <td class="text-right">
                                <div class="ent-num font-12 font-weight-bold text-dark">${escapeHtml(a.deal_value_formatted || '₹0')}</div>
                                ${Number(a.quote_id || 0) > 0 ? `<button type="button" class="btn btn-link btn-sm p-0 font-11" style="white-space: normal; text-align: right;" data-prompt="${escapeHtml(simPrompt)}" onclick="sendPromptFromEl(this)">Simulate Terms &rarr;</button>` : ''}
                            </td>
                        </tr>
                    `;
                }).join('')
                : `<tr><td colspan="3" class="text-center text-muted font-12 py-3">No forecast optimism gaps or close-date slippage alerts detected.</td></tr>`;

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-exclamation-triangle text-warning"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Deal Slippage & Optimism-Gap Alerts')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'Deals where team expectations exceed buyer activity signals')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ${Number(k.high_slippage_count || 0) > 0 ? 'ent-badge-danger' : 'ent-badge-success'} ent-num">${Number(k.alert_count || 0)} Alerts</span>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Flagged Alerts</div>
                            <div class="ent-kpi-val ent-num text-danger">${Number(k.alert_count || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.shown_count || alerts.length)} shown</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">High Slippage</div>
                            <div class="ent-kpi-val ent-num text-danger">${Number(k.high_slippage_count || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.over_optimistic_count || 0)} over-optimistic</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Avg Optimism Gap</div>
                            <div class="ent-kpi-val ent-num text-warning">+${Number(k.avg_gap_pct || 0)}%</div>
                            <div class="ent-kpi-sub">Rep vs AI forecast</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Exposed Value</div>
                            <div class="ent-kpi-val ent-num">${escapeHtml(k.exposed_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">At-risk quote revenue</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Account &amp; Quotation</th>
                                    <th class="ent-hide-mobile">Expectation vs AI Reality</th>
                                    <th class="text-right">Value &amp; Action</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Audited across open workspace quotations &amp; recent timeline signals</span>
                        <span class="ent-num font-weight-600">${Number(k.shown_count || alerts.length)} / ${Number(k.alert_count || 0)} shown</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderSingleThreadedRiskDealsCard(data) {
            const k = data.kpis || {};
            const deals = Array.isArray(data.deals) ? data.deals : [];
            const rowsHtml = deals.length
                ? deals.map(d => {
                    const missing = Array.isArray(d.missing_roles) ? d.missing_roles.slice(0, 2).join(', ') : '';
                    const auditPrompt = 'Check multi-threading coverage for ' + (d.company_name || ('lead #' + Number(d.lead_id || 0)));
                    return `
                        <tr>
                            <td style="word-break: break-word; overflow-wrap: anywhere;">
                                <div class="font-weight-600 text-dark font-12">${escapeHtml(d.company_name || 'Account')}</div>
                                <div class="text-muted font-11 ent-num">
                                    <a href="${escapeHtml(d.quote_url || '#')}" target="_blank" class="text-primary">${escapeHtml(d.quote_no || '')}</a>
                                    &middot; Contact: ${escapeHtml(d.primary_contact || '1 Contact')}
                                </div>
                            </td>
                            <td class="ent-hide-mobile">
                                <span class="ent-badge ent-badge-danger ent-num">${Number(d.contact_count || 1)} Contact &middot; ${Number(d.score || 0)}/100</span>
                                ${missing ? `<div class="text-muted font-11 mt-1">Missing: ${escapeHtml(missing)}</div>` : ''}
                            </td>
                            <td class="text-right" style="vertical-align: top;">
                                <div class="ent-num font-12 font-weight-bold text-dark">${escapeHtml(d.deal_value_formatted || '₹0')}</div>
                                <button type="button" class="btn btn-link btn-sm p-0 font-11" style="white-space: normal; text-align: right;" data-prompt="${escapeHtml(auditPrompt)}" onclick="sendPromptFromEl(this)">Audit Account &rarr;</button>
                            </td>
                        </tr>
                    `;
                }).join('')
                : `<tr><td colspan="3" class="text-center text-muted font-12 py-3">No single-threaded at-risk deals found above the active threshold.</td></tr>`;

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-users text-danger"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Single-Threaded At-Risk Deals')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'High-value quotes engaging only 1 buyer stakeholder')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ${Number(k.risk_deal_count || 0) > 0 ? 'ent-badge-danger' : 'ent-badge-success'} ent-num">${Number(k.risk_deal_count || 0)} At Risk</span>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Single-Threaded</div>
                            <div class="ent-kpi-val ent-num text-danger">${Number(k.risk_deal_count || 0)}</div>
                            <div class="ent-kpi-sub">${Number(k.shown_count || deals.length)} shown</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Exposed Pipeline</div>
                            <div class="ent-kpi-val ent-num">${escapeHtml(k.exposed_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Needs stakeholder expansion</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table" style="table-layout: fixed; width: 100%;">
                            <thead>
                                <tr>
                                    <th style="width: 46%;">Account &amp; Proposal</th>
                                    <th class="ent-hide-mobile" style="width: 28%;">Coverage Risk</th>
                                    <th class="text-right" style="width: 26%;">Value &amp; Audit</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Introduces Purchase or Decision-Makers before closing negotiations</span>
                        <span class="ent-num font-weight-600">${Number(k.shown_count || deals.length)} / ${Number(k.risk_deal_count || 0)} shown</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderOpportunityStrategySimCard(data) {
            const simId = 'stratsim-' + Date.now() + '-' + Math.floor(Math.random() * 1000);
            const levers = Array.isArray(data.applied_levers) ? data.applied_levers : [];
            const basePct = Number(data.baseline_win_pct || 0);
            const simPct = Number(data.simulated_win_pct || 0);
            const deltaPct = Number(data.win_delta_pct || 0);

            const leverRows = levers.map(lv => `
                <tr>
                    <td>
                        <div class="font-weight-600 text-dark font-12">${escapeHtml(lv.name || '')}</div>
                        <div class="text-muted font-11">${escapeHtml(lv.commercial_scope || '')}</div>
                    </td>
                    <td class="ent-hide-mobile font-11 text-muted">${escapeHtml(lv.category || '')}</td>
                    <td class="text-right ent-num font-12 font-weight-bold text-success">+${Number(lv.impact_boost_pct || 0)}%</td>
                </tr>
            `).join('');

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-chess-knight text-primary"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.company_name || 'Account')} &middot; Strategy Simulation</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.quote_no || '')} (${escapeHtml(data.deal_value_formatted || '₹0')}) &middot; Read-only closing model</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-success ent-num">+${deltaPct}% Win Lift</span>
                            ${data.quote_url ? `
                                <a href="${escapeHtml(data.quote_url)}" target="_blank" class="ent-btn-sm is-primary">
                                    Open Quote <i class="fa fa-external-link-alt font-10"></i>
                                </a>
                            ` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Baseline Odds</div>
                            <div class="ent-kpi-val ent-num">${basePct}%</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.baseline_weighted_formatted || '₹0')} weighted</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Simulated Odds</div>
                            <div class="ent-kpi-val ent-num text-success">${simPct}%</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.simulated_weighted_formatted || '₹0')} weighted</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Expected Lift</div>
                            <div class="ent-kpi-val ent-num text-primary">${escapeHtml(data.revenue_delta_formatted || '+₹0')}</div>
                            <div class="ent-kpi-sub">${levers.length} closing lever(s)</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Applied Closing Lever &amp; Scope</th>
                                    <th class="ent-hide-mobile">Category</th>
                                    <th class="text-right">Win Lift</th>
                                </tr>
                            </thead>
                            <tbody>${leverRows}</tbody>
                        </table>
                    </div>
                    ${(data.buyer_psychology || data.commercial_tradeoff) ? `
                        <div class="p-3 border-top border-bottom bg-light font-12">
                            ${data.buyer_psychology ? `<div class="mb-1"><strong class="text-dark">Buyer Psychology:</strong> <span class="text-muted">${escapeHtml(data.buyer_psychology)}</span></div>` : ''}
                            ${data.commercial_tradeoff ? `<div><strong class="text-dark">Margin / Ops Tradeoff:</strong> <span class="text-muted">${escapeHtml(data.commercial_tradeoff)}</span></div>` : ''}
                        </div>
                    ` : ''}
                    ${data.negotiation_pitch ? `
                        <div class="p-3">
                            <div class="d-flex align-items-center justify-content-between mb-1">
                                <span class="font-11 font-weight-bold text-uppercase text-muted">Ready-to-Send Negotiation Pitch</span>
                                <button type="button" class="btn btn-sm btn-light border py-0 px-2 font-11" onclick="copyCadenceField(this, '${simId}_pitch')">
                                    <i class="fa fa-copy mr-1"></i> Copy Pitch
                                </button>
                            </div>
                            <div id="${simId}_pitch" class="font-12 text-dark p-2 rounded border bg-white" style="white-space: pre-wrap; line-height: 1.45;">${escapeHtml(data.negotiation_pitch)}</div>
                        </div>
                    ` : ''}
                    <div class="ent-card-foot">
                        <span>Read-only strategy simulation &middot; No CRM quote prices modified</span>
                        <span class="ent-num font-weight-600">${basePct}% &rarr; ${simPct}%</span>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderOrderDetailCard(data) {
            const items = Array.isArray(data.items) ? data.items : [];
            const payments = Array.isArray(data.recent_payments) ? data.recent_payments : [];
            const isPaid = data.payment_status === 'Completed';
            const isDel = data.delivery_status === 'Delivered';

            const itemRowsHtml = items.length ? items.map(it => `
                <tr>
                    <td style="width: 54%;">
                        <div class="font-weight-600 text-dark" style="line-height: 1.35;">${escapeHtml(it.title)}</div>
                        <div class="font-10 text-muted mt-0.5">Rate: ${escapeHtml(it.rate_formatted || '₹0')}${it.hsn ? ' &middot; HSN ' + escapeHtml(it.hsn) : ''}</div>
                    </td>
                    <td style="width: 22%;" class="ent-num">
                        <div>${escapeHtml(String(it.quantity || '1'))} ${escapeHtml(it.unit || 'Nos')}</div>
                        ${Number(it.discount_pct || 0) > 0 ? `<div class="font-10 text-warning font-weight-600">${escapeHtml(String(it.discount_pct))}% off</div>` : ''}
                    </td>
                    <td style="width: 24%;" class="ent-num text-right font-weight-600 text-dark">${escapeHtml(it.amount_formatted || '₹0')}</td>
                </tr>
            `).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">No product line items linked on Proforma Invoice.</td></tr>`;

            const paySummaryHtml = payments.length ? payments.map(p => `
                <div class="d-flex justify-content-between align-items-center py-1 border-bottom font-11" style="gap: 8px;">
                    <span><strong class="text-dark">${escapeHtml(p.receipt_number)}</strong> &middot; ${escapeHtml(p.payment_date)} (${escapeHtml(p.payment_mode)}${p.reference_no ? ' &middot; ' + escapeHtml(p.reference_no) : ''})</span>
                    <strong class="text-success ent-num">${escapeHtml(p.amount_formatted)}</strong>
                </div>
            `).join('') : `<div class="font-11 text-muted">No subsequent receipt entries logged beyond initial advance.</div>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #ecfdf5; border-color: #a7f3d0; color: #047857;">
                                <i class="fa fa-truck"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">Sales Order ${escapeHtml(data.order_number || ('#' + data.order_id))}</span>
                                    <span class="ent-badge ${isDel ? 'ent-badge-info' : 'ent-badge-neutral'}">${escapeHtml(data.delivery_status || 'Pending')}</span>
                                    <span class="ent-badge ${isPaid ? 'ent-badge-success' : 'ent-badge-warn'}">${escapeHtml(data.payment_status || 'Pending')}</span>
                                </div>
                                <div class="ent-card-subtitle">
                                    ${escapeHtml(data.company_name)}${data.pono ? ' &middot; PO: ' + escapeHtml(data.pono) : ''}${data.pi_number && data.pi_number !== '—' ? ' &middot; From ' + escapeHtml(data.pi_number) : ''}
                                </div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="Show payment receipts for order #${Number(data.order_id)}" onclick="sendPromptFromEl(this)">Payment Ledger</button>
                            ${data.pi_print_url ? `<a href="${escapeHtml(data.pi_print_url)}" target="_blank" class="ent-btn-sm is-subtle">Print PI</a>` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Order Total</div>
                            <div class="ent-kpi-val">${escapeHtml(data.order_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.order_total_exact || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Collected</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(data.collected_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(data.collection_pct || 0)}% recovered &middot; Adv ${escapeHtml(data.advance_formatted || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Balance Due</div>
                            <div class="ent-kpi-val ${Number(data.balance_due || 0) > 0 ? 'text-danger' : 'text-success'}">${escapeHtml(data.balance_due_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.balance_due_exact || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Delivery Schedule</div>
                            <div class="ent-kpi-val">${escapeHtml(data.delivery_date || 'TBD')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.delivery_status || 'Pending')} &middot; ${escapeHtml(data.rep_name || 'Sales Team')}</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid mb-3">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Buyer &amp; Delivery Address</div>
                                <div class="font-12 font-weight-700 text-dark mb-1">${escapeHtml(data.company_name)}</div>
                                <div class="font-11 text-muted" style="line-height: 1.55;">
                                    <div>Contact: <strong class="text-dark">${escapeHtml(data.contact_name || 'Primary Contact')}</strong>${data.mobile ? ' &middot; ' + escapeHtml(data.mobile) : ''}</div>
                                    <div>Billing: ${escapeHtml(data.billing_summary || 'Not recorded')}</div>
                                    <div>Shipping: ${escapeHtml(data.shipping_summary || 'Same as billing')}</div>
                                </div>
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Payment Milestones (${Number(data.receipt_count || 0)} Receipt${Number(data.receipt_count || 0) === 1 ? '' : 's'})</div>
                                <div class="font-11 text-muted mb-1">Initial Advance: <strong class="text-dark ent-num">${escapeHtml(data.advance_formatted || '₹0')}</strong> &middot; Receipts Total: <strong class="text-success ent-num">${escapeHtml(data.ledger_paid_formatted || '₹0')}</strong></div>
                                ${paySummaryHtml}
                            </div>
                        </div>
                        <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-1">
                            <span class="ent-section-label mb-0">Ordered Products (${items.length})</span>
                            ${data.pono ? `<span class="font-11 text-muted">Buyer PO: <strong class="text-dark">${escapeHtml(data.pono)}</strong></span>` : ''}
                        </div>
                        <table class="ent-quote-subtable">
                            <thead>
                                <tr>
                                    <th style="width: 54%;">Product &amp; Rate</th>
                                    <th style="width: 22%;">Qty</th>
                                    <th style="width: 24%;" class="text-right">Amount</th>
                                </tr>
                            </thead>
                            <tbody>${itemRowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Order created ${escapeHtml(data.created_at || 'recently')}${data.quotation_number ? ' · Source Quote ' + escapeHtml(data.quotation_number) : ''}</span>
                        <div class="d-flex align-items-center flex-wrap gap-1">
                            ${data.customer_360_url ? `<a href="${escapeHtml(data.customer_360_url)}" target="_blank" class="ent-btn-sm is-subtle">Customer 360 <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                            <a href="${escapeHtml(data.order_list_url || copilotAppUrl('order-list'))}" target="_blank" class="ent-btn-sm is-subtle">Open Orders List <i class="fa fa-external-link-alt font-10"></i></a>
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderOrderPaymentsCard(data) {
            const payments = Array.isArray(data.payments) ? data.payments : [];
            const isPaid = data.payment_status === 'Completed';

            const rowsHtml = payments.length ? payments.map(p => `
                <tr>
                    <td>
                        <div class="font-weight-700 text-dark">${escapeHtml(p.receipt_number)}</div>
                        <div class="font-10 text-muted">${escapeHtml(p.payment_date)}</div>
                    </td>
                    <td>
                        <span class="ent-badge ent-badge-neutral">${escapeHtml(p.payment_mode || 'NEFT')}</span>
                        ${p.reference_no ? `<div class="font-10 text-muted mt-0.5 ent-num">Ref: ${escapeHtml(p.reference_no)}</div>` : ''}
                    </td>
                    <td class="ent-hide-mobile font-11 text-muted">${escapeHtml(p.remarks || '—')}</td>
                    <td class="text-right font-weight-700 text-success ent-num">${escapeHtml(p.amount_formatted || '₹0')}</td>
                </tr>
            `).join('') : `
                <tr>
                    <td colspan="4" class="text-center py-4 text-muted font-12">
                        No payment ledger receipts logged yet beyond the initial booking advance (${escapeHtml(data.advance_formatted || '₹0')}).
                    </td>
                </tr>
            `;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-rupee-sign"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">Payment Ledger &middot; ${escapeHtml(data.order_number || ('#' + data.order_id))}</span>
                                    <span class="ent-badge ${isPaid ? 'ent-badge-success' : 'ent-badge-warn'}">${escapeHtml(data.payment_status || 'Pending')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.company_name)}${data.pono ? ' &middot; PO: ' + escapeHtml(data.pono) : ''} &middot; ${payments.length} receipt${payments.length === 1 ? '' : 's'}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="Get details for order #${Number(data.order_id)}" onclick="sendPromptFromEl(this)">Order Details</button>
                            <a href="${escapeHtml(data.order_list_url || copilotAppUrl('order-list'))}" target="_blank" class="ent-btn-sm is-subtle">Orders List <i class="fa fa-external-link-alt font-10"></i></a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Order Total</div>
                            <div class="ent-kpi-val">${escapeHtml(data.order_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(data.collection_pct || 0)}% recovered</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Initial Advance</div>
                            <div class="ent-kpi-val">${escapeHtml(data.advance_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">At booking</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Ledger Receipts (${payments.length})</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(data.total_receipts_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Total Collected: ${escapeHtml(data.collected_formatted || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Balance Due</div>
                            <div class="ent-kpi-val ${Number(data.balance_due || 0) > 0 ? 'text-danger' : 'text-success'}">${escapeHtml(data.balance_due_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.balance_due_exact || '₹0')}</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Receipt &amp; Date</th>
                                    <th>Mode &amp; Reference</th>
                                    <th class="ent-hide-mobile">Remarks</th>
                                    <th class="text-right">Amount</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Total Collected = Initial Advance (${escapeHtml(data.advance_formatted || '₹0')}) + Receipts (${escapeHtml(data.total_receipts_formatted || '₹0')})</span>
                        <a href="${escapeHtml(data.order_list_url || copilotAppUrl('order-list'))}" target="_blank" class="ent-btn-sm is-subtle">Open Orders <i class="fa fa-external-link-alt font-10"></i></a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderStaffLeaderboardCard(data) {
            const k = data.kpis || {};
            const reps = Array.isArray(data.reps) ? data.reps : [];

            const rowsHtml = reps.length ? reps.map(r => `
                <tr>
                    <td>
                        <div class="d-flex align-items-center" style="gap: 8px; min-width: 0;">
                            <span class="ent-badge ${Number(r.rank) === 1 ? 'ent-badge-success' : 'ent-badge-neutral'} ent-num">#${Number(r.rank || 0)}</span>
                            <div style="min-width: 0;">
                                <div class="font-weight-600 text-dark">${escapeHtml(r.name)}</div>
                                <div class="font-10 text-muted">${escapeHtml(r.role)} &middot; ${Number(r.won_leads || 0)}/${Number(r.leads_count || 0)} Won (${Number(r.win_rate_pct || 0)}%)</div>
                            </div>
                        </div>
                    </td>
                    <td class="ent-hide-mobile ent-num">
                        <div class="font-weight-600 text-dark">${escapeHtml(r.quoted_value_formatted || '₹0')}</div>
                        <div class="font-10 text-muted">${Number(r.quote_count || 0)} quotes</div>
                    </td>
                    <td class="ent-hide-mobile ent-num">
                        <div class="text-success font-weight-600">${escapeHtml(r.collected_formatted || '₹0')}</div>
                        <div class="font-10 text-muted">${escapeHtml(r.outstanding_formatted || '₹0')} due</div>
                    </td>
                    <td class="ent-num text-right">
                        <div class="font-weight-bold text-dark">${escapeHtml(r.achieved_formatted || '₹0')}</div>
                        <div class="font-10 text-muted">${Number(r.order_count || 0)} orders &middot; ${Number(r.team_share_pct || 0)}%</div>
                    </td>
                </tr>
            `).join('') : `<tr><td colspan="4" class="text-center py-3 text-muted font-12">No active sales representatives found for this timeframe.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4f46e5;">
                                <i class="fa fa-trophy"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">${escapeHtml(data.heading || 'Sales Rep Performance Leaderboard')}</span>
                                    <span class="ent-badge ent-badge-info">${escapeHtml(data.period || 'All Time')}</span>
                                </div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            ${data.export_url ? `<a href="${escapeHtml(data.export_url)}" target="_blank" class="ent-btn-sm is-primary is-mobile-full">Export CSV <i class="fa fa-download font-10"></i></a>` : ''}
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Team Booked</div>
                            <div class="ent-kpi-val text-primary">${escapeHtml(k.team_booked_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.rep_count || reps.length)} active staff</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Cash Collected</div>
                            <div class="ent-kpi-val text-success">${escapeHtml(k.team_collected_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Advance + receipts</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quoted Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(k.team_quoted_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(k.team_won_leads || 0)} won leads</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Top Performer</div>
                            <div class="ent-kpi-val">${escapeHtml(k.top_rep_booked_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(k.top_rep_name || 'N/A')}</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Representative &amp; Win Rate</th>
                                    <th class="ent-hide-mobile">Quoted</th>
                                    <th class="ent-hide-mobile">Collected</th>
                                    <th class="text-right">Booked Orders</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Ranked live from CRM leads, quotations, orders, and payments</span>
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            ${data.performance_url ? `<a href="${escapeHtml(data.performance_url)}" target="_blank" class="ent-btn-sm is-subtle">Full Report <i class="fa fa-external-link-alt font-10"></i></a>` : ''}
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderQuotationCard(q) {
            return `
                <div class="copilot-table-container my-2">
                    <table class="copilot-data-table">
                        <thead>
                            <tr>
                                <th>Quotation</th>
                                <th>Company</th>
                                <th>Amount</th>
                                <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td class="font-weight-bold text-dark">#${escapeHtml(q.quote_no)}</td>
                                <td>${escapeHtml(q.company_name)}</td>
                                <td class="font-weight-600">₹${formatNumber(q.grand_total)}</td>
                                <td><span class="badge badge-pill badge-primary font-11">${escapeHtml(q.status)}</span></td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            `;
        }

        function renderLeadExportCard(data) {
            const totalCount = Number(data.total_count || 0);
            const filtersHtml = (data.applied_filters || []).map(f =>
                `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
            ).join('');

            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            let previewHtml = '';
            const previewRows = data.preview_rows || [];
            if (previewRows.length) {
                previewHtml = previewRows.map(r => `
                    <tr>
                        <td>
                            <div style="min-width: 0;">
                                <a href="${escapeHtml(r.customer_360 || copilotAppUrl('customer-360/' + r.id))}" target="_blank" class="font-weight-600 text-dark" style="text-decoration: none; font-size: 12.5px;">
                                    ${escapeHtml(r.company)} <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                </a>
                                <div class="font-11 text-muted">${escapeHtml(r.contact_name)}${r.city ? ' &middot; ' + escapeHtml(r.city) : ''}</div>
                                <div class="ent-show-mobile font-11 text-muted mt-1">
                                    ${escapeHtml(r.status)} &middot; ${escapeHtml(r.rep_name || 'Unassigned')}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="white-space: nowrap;">${entRenderHeatBadge(r.ai_score, r.ai_tier)}</td>
                        <td class="ent-hide-mobile">
                            <div class="font-12 text-dark">${escapeHtml(r.status)}</div>
                            <div class="font-11 text-muted">${escapeHtml(r.rep_name || 'Unassigned')} &middot; ${escapeHtml(r.source_name || 'Direct')}</div>
                        </td>
                        <td class="text-right ent-num font-weight-600 text-dark">${escapeHtml(r.val_formatted || '₹0')}</td>
                    </tr>
                `).join('');
            } else {
                previewHtml = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted font-12">
                            No leads matched the selected filters. Try one of the quick presets above to export leads.
                        </td>
                    </tr>
                `;
            }

            const downloadBtnHtml = totalCount > 0
                ? `<a href="${escapeHtml(data.download_url)}" download="${escapeHtml(data.file_name || 'leads_export.csv')}" class="ent-btn-sm is-success is-mobile-full">
                        <i class="fa fa-download"></i> Download CSV (${totalCount})
                   </a>`
                : `<button type="button" class="ent-btn-sm is-primary is-mobile-full" data-prompt="Export all leads to CSV" onclick="sendPromptFromEl(this)">
                        <i class="fa fa-sync-alt"></i> Export All Leads
                   </button>`;

            const moreNote = totalCount > previewRows.length
                ? `<div class="px-3 py-2 font-11 text-muted bg-light border-top">Showing first ${previewRows.length} of ${totalCount} matching leads. Download the CSV file to view all ${totalCount} rows in Excel.</div>`
                : '';

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0fdf4; border-color: #bbf7d0; color: #15803d;">
                                <i class="fa fa-table"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Leads CSV Export Ready')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'Excel-ready spreadsheet export')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">${downloadBtnHtml}</div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Matching Leads</div>
                            <div class="ent-kpi-val">${totalCount.toLocaleString('en-IN')}</div>
                            <div class="ent-kpi-sub" title="${escapeHtml(data.file_name || 'leads.csv')}">${escapeHtml(data.file_name || 'leads.csv')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Value</div>
                            <div class="ent-kpi-val">${escapeHtml(data.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Combined estimate</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">File Format</div>
                            <div class="ent-kpi-val">${Number(data.columns_count || 14)} Columns</div>
                            <div class="ent-kpi-sub">Excel UTF-8 CSV</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Filters:</span>
                        ${filtersHtml}
                        ${presetsHtml ? `<span class="text-muted mx-1">|</span><span class="font-11 text-muted">Quick export:</span>${presetsHtml}` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Lead &amp; Contact</th>
                                    <th class="ent-hide-mobile">Interest</th>
                                    <th class="ent-hide-mobile">Stage &amp; Owner</th>
                                    <th class="text-right">Value</th>
                                </tr>
                            </thead>
                            <tbody>${previewHtml}</tbody>
                        </table>
                    </div>
                    ${moreNote}
                    <div class="ent-card-foot">
                        <span>Saved to Files &amp; Drafts for this chat session</span>
                        <div class="d-flex align-items-center gap-2">
                            <a href="javascript:void(0)" onclick="showInWindowView('files')" class="ent-btn-sm is-subtle">
                                <i class="fa fa-folder-open"></i> Open Files Tab
                            </a>
                            <a href="${escapeHtml(copilotAppUrl('lead-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                                Open Leads List <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderQuotationExportCard(data) {
            const totalCount = Number(data.total_count || 0);
            const filtersHtml = (data.applied_filters || []).map(f =>
                `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
            ).join('');

            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            const previewRows = data.preview_rows || [];
            let previewHtml = '';
            if (previewRows.length) {
                previewHtml = previewRows.map(r => {
                    const stageBadge = entGetQuoteStageBadge(r.status);
                    return `
                        <tr>
                            <td>
                                <div style="min-width: 0;">
                                    <div class="font-weight-600 text-dark" style="font-size: 12.5px;">${escapeHtml(r.quote_no || ('#' + r.id))}</div>
                                    <div class="font-11 text-muted">${escapeHtml(r.company)} &middot; ${escapeHtml(r.quote_date || '')}</div>
                                    <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                        ${stageBadge}
                                        <span class="ent-badge ent-badge-neutral">${Number(r.item_count || 0)} items</span>
                                    </div>
                                </div>
                            </td>
                            <td class="ent-hide-mobile">${stageBadge}</td>
                            <td class="ent-hide-mobile font-11 text-muted">
                                <div>${Number(r.item_count || 0)} items</div>
                                ${r.linked_pi ? `<div class="text-success font-weight-600">PI: ${escapeHtml(r.linked_pi)}</div>` : ''}
                            </td>
                            <td class="text-right ent-num font-weight-600 text-dark">${escapeHtml(r.val_formatted || '₹0')}</td>
                        </tr>
                    `;
                }).join('');
            } else {
                previewHtml = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted font-12">
                            No quotations matched the selected filters. Try one of the quick presets above to export quotations.
                        </td>
                    </tr>
                `;
            }

            const downloadBtnHtml = totalCount > 0
                ? `<a href="${escapeHtml(data.download_url)}" download="${escapeHtml(data.file_name || 'quotations_export.csv')}" class="ent-btn-sm is-success is-mobile-full">
                        <i class="fa fa-download"></i> Download CSV (${totalCount})
                   </a>`
                : `<button type="button" class="ent-btn-sm is-primary is-mobile-full" data-prompt="Export all quotations to CSV" onclick="sendPromptFromEl(this)">
                        <i class="fa fa-sync-alt"></i> Export All Quotations
                   </button>`;

            const moreNote = totalCount > previewRows.length
                ? `<div class="px-3 py-2 font-11 text-muted bg-light border-top">Showing first ${previewRows.length} of ${totalCount} matching quotations. Download the CSV file to open all ${totalCount} rows in Excel.</div>`
                : '';

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0fdf4; border-color: #bbf7d0; color: #15803d;">
                                <i class="fa fa-file-excel"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Quotations CSV Export Ready')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'Excel-ready quotations spreadsheet')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">${downloadBtnHtml}</div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Matching Quotes</div>
                            <div class="ent-kpi-val">${totalCount.toLocaleString('en-IN')}</div>
                            <div class="ent-kpi-sub" title="${escapeHtml(data.file_name || 'quotations.csv')}">${escapeHtml(data.file_name || 'quotations.csv')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Value</div>
                            <div class="ent-kpi-val">${escapeHtml(data.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Combined grand total</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Order Done</div>
                            <div class="ent-kpi-val">${Number(data.won_count || 0)} Won</div>
                            <div class="ent-kpi-sub">Converted deals</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">File Format</div>
                            <div class="ent-kpi-val">${Number(data.columns_count || 19)} Columns</div>
                            <div class="ent-kpi-sub">Excel UTF-8 CSV</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Filters:</span>
                        ${filtersHtml}
                        ${presetsHtml ? `<span class="text-muted mx-1">|</span><span class="font-11 text-muted">Quick export:</span>${presetsHtml}` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Quotation &amp; Client</th>
                                    <th class="ent-hide-mobile">Stage</th>
                                    <th class="ent-hide-mobile">Items &amp; PI</th>
                                    <th class="text-right">Grand Total</th>
                                </tr>
                            </thead>
                            <tbody>${previewHtml}</tbody>
                        </table>
                    </div>
                    ${moreNote}
                    <div class="ent-card-foot">
                        <span>Saved to Files &amp; Drafts for this chat session</span>
                        <div class="d-flex align-items-center gap-2">
                            <a href="javascript:void(0)" onclick="showInWindowView('files')" class="ent-btn-sm is-subtle">
                                <i class="fa fa-folder-open"></i> Open Files Tab
                            </a>
                            <a href="${escapeHtml(copilotAppUrl('quotation-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                                Quotations List <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function entGetPiStatusBadge(status) {
            const st = String(status || '').trim().toLowerCase();
            if (st === 'booked') {
                return '<span class="ent-badge ent-badge-success">Booked</span>';
            }
            return '<span class="ent-badge ent-badge-warn">Pending</span>';
        }

        function renderProformaBrowserCard(data) {
            const kpis = data.kpis || {};
            const pis = Array.isArray(data.proforma_invoices) ? data.proforma_invoices : [];

            const filtersHtml = (data.applied_filters || []).map(f =>
                `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
            ).join('');

            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            let rowsHtml = '';
            if (pis.length) {
                rowsHtml = pis.map(p => {
                    const stBadge = entGetPiStatusBadge(p.status);
                    return `
                        <tr>
                            <td>
                                <div style="min-width: 0;">
                                    <div class="d-flex align-items-center flex-wrap gap-1">
                                        <a href="${escapeHtml(p.print_url)}" target="_blank" class="font-weight-700 text-dark" style="text-decoration: none; font-size: 12.5px;">
                                            ${escapeHtml(p.pi_no)} <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                        </a>
                                        <span class="font-11 text-muted">&middot; ${escapeHtml(p.pi_date || '')}</span>
                                    </div>
                                    <div class="font-12 font-weight-600 text-dark mt-0.5">${escapeHtml(p.company_name)}</div>
                                    <div class="font-11 text-muted">
                                        ${p.quotation_number ? ('Ref: ' + escapeHtml(p.quotation_number) + ' &middot; ') : ''}${escapeHtml(p.rep_name || 'Sales Team')}
                                    </div>
                                    <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                        ${stBadge}
                                        <span class="ent-badge ent-badge-neutral">${Number(p.item_count || 0)} items</span>
                                        ${Number(p.advance_total || 0) > 0 ? `<span class="font-10 text-success font-weight-600">Adv: ${escapeHtml(p.advance_formatted)}</span>` : ''}
                                    </div>
                                </div>
                            </td>
                            <td class="ent-hide-mobile">
                                <div class="mb-1">${stBadge}</div>
                                <div class="font-11 text-muted">${Number(p.item_count || 0)} items${p.order_number ? ' &middot; Order ' + escapeHtml(p.order_number) : ''}</div>
                            </td>
                            <td class="ent-hide-mobile font-11">
                                <div class="font-weight-600 text-dark ent-num">${escapeHtml(p.advance_formatted || '₹0')}</div>
                                <div class="text-muted">${escapeHtml(p.payment_status || 'Awaiting order')}</div>
                            </td>
                            <td class="text-right">
                                <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(p.val_formatted || '₹0')}</div>
                                <div class="d-flex align-items-center flex-wrap justify-content-end gap-1 mt-1">
                                    <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(p.inspect_prompt || ('Get details for PI #' + p.id))}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;">Details</button>
                                    <a href="${escapeHtml(p.print_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">PDF</a>
                                </div>
                            </td>
                        </tr>
                    `;
                }).join('');
            } else {
                rowsHtml = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted font-12">
                            No Proforma Invoices matched those filters. Try one of the quick presets above.
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-file-alt"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Proforma Invoices')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'Filtered Proforma Invoice records')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(copilotAppUrl('proformainvoice-list'))}" target="_blank" class="ent-btn-sm is-subtle is-mobile-full">
                                Open PI List <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">${data.pending_advance_mode ? 'Awaiting Advance' : 'Matching PIs'}</div>
                            <div class="ent-kpi-val">${Number(kpis.matched_count || 0)}</div>
                            <div class="ent-kpi-sub">${data.pending_advance_mode ? `${Number(kpis.pending_count || 0)} Zero Adv &middot; ${Number(kpis.booked_count || 0)} Partial` : `${Number(kpis.pending_count || 0)} Pending &middot; ${Number(kpis.booked_count || 0)} Booked`}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">${data.pending_advance_mode ? 'Pending Balance' : 'Total PI Value'}</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Avg ${escapeHtml(kpis.avg_value_formatted || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Advance Logged</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.advance_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${data.pending_advance_mode && Number(kpis.avg_age_days || 0) > 0 ? `Avg age ${Number(kpis.avg_age_days)}d` : 'From linked orders'}</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Filters:</span>
                        ${filtersHtml}
                        ${presetsHtml ? `<span class="text-muted mx-1">|</span><span class="font-11 text-muted">Quick view:</span>${presetsHtml}` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Proforma Invoice &amp; Client</th>
                                    <th class="ent-hide-mobile">Status &amp; Order</th>
                                    <th class="ent-hide-mobile">Advance</th>
                                    <th class="text-right">Value &amp; Actions</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Click Details on any row to view itemized GST &amp; bank payment instructions</span>
                        <a href="${escapeHtml(copilotAppUrl('proformainvoice-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open Proforma Invoices <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderPiDetailCard(data) {
            const items = Array.isArray(data.items) ? data.items : [];
            const bank = data.bank_details || {};
            const stBadge = entGetPiStatusBadge(data.status);
            const gstDetail = data.tax_type === 'INTER'
                ? ('IGST ' + (data.igst_formatted || data.tax_amount_formatted || '₹0'))
                : (data.tax_type === 'EXEMPT'
                    ? 'Tax Exempt'
                    : ('CGST ' + (data.cgst_formatted || '₹0') + ' · SGST ' + (data.sgst_formatted || '₹0')));

            let itemRowsHtml = '';
            if (items.length) {
                itemRowsHtml = items.map(it => `
                    <tr>
                        <td style="width: 54%;">
                            <div class="font-weight-600 text-dark" style="line-height: 1.35;">${escapeHtml(it.title)}</div>
                            <div class="font-10 text-muted mt-0.5">
                                Rate: ${escapeHtml(it.rate_formatted || '₹0')}${it.hsn ? ' &middot; HSN ' + escapeHtml(it.hsn) : ''}
                            </div>
                        </td>
                        <td style="width: 22%;" class="ent-num">
                            <div>${escapeHtml(String(it.quantity || '1'))} ${escapeHtml(it.unit || 'Nos')}</div>
                            ${Number(it.discount_pct || 0) > 0 ? `<div class="font-10 text-warning font-weight-600">${escapeHtml(String(it.discount_pct))}% off</div>` : ''}
                        </td>
                        <td style="width: 24%;" class="ent-num text-right font-weight-600 text-dark">${escapeHtml(it.amount_formatted || '₹0')}</td>
                    </tr>
                `).join('');
            } else {
                itemRowsHtml = `
                    <tr>
                        <td colspan="3" class="text-center py-3 text-muted font-12">
                            No line items are currently attached to this Proforma Invoice.
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-file-alt"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">Proforma Invoice ${escapeHtml(data.pi_no || ('#' + data.id))}</span>
                                    ${stBadge}
                                </div>
                                <div class="ent-card-subtitle">
                                    ${escapeHtml(data.company_name)} &middot; Dated ${escapeHtml(data.pi_date || '')}${data.quotation_number ? ' &middot; From ' + escapeHtml(data.quotation_number) : ''}
                                </div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(data.print_url)}" target="_blank" class="ent-btn-sm is-primary">Print / PDF</a>
                            <a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Edit</a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Grand Total</div>
                            <div class="ent-kpi-val">${escapeHtml(data.grand_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.grand_total_exact || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Advance Paid</div>
                            <div class="ent-kpi-val">${escapeHtml(data.advance_paid_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.payment_status || 'Awaiting Order')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Balance Due</div>
                            <div class="ent-kpi-val">${escapeHtml(data.balance_due_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${data.linked_order_number ? 'Order: ' + escapeHtml(data.linked_order_number) : 'Not booked to order'}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">GST (${escapeHtml(data.tax_rate || 'As per items')})</div>
                            <div class="ent-kpi-val">${escapeHtml(data.tax_amount_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub" title="${escapeHtml(gstDetail)}">${escapeHtml(gstDetail)}</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid mb-3">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Client &amp; Addresses</div>
                                <div class="font-12 font-weight-700 text-dark mb-1">
                                    ${data.customer_360_url ? `<a href="${escapeHtml(data.customer_360_url)}" target="_blank" class="text-dark" style="text-decoration: none;">${escapeHtml(data.company_name)} <i class="fa fa-external-link-alt font-10 text-muted"></i></a>` : escapeHtml(data.company_name)}
                                </div>
                                <div class="font-11 text-muted" style="line-height: 1.55;">
                                    <div>Contact: <strong class="text-dark">${escapeHtml(data.contact_name || 'Primary Contact')}</strong></div>
                                    ${data.mobile ? `<div>Phone: ${escapeHtml(data.mobile)}</div>` : ''}
                                    <div>Billing: ${escapeHtml(data.billing_summary || 'Not recorded')}</div>
                                    <div>Shipping: ${escapeHtml(data.shipping_summary || 'Same as billing')}</div>
                                </div>
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Bank &amp; Payment Instructions</div>
                                <div class="font-11 text-muted" style="line-height: 1.55;">
                                    ${bank.beneficiary ? `<div>Beneficiary: <strong class="text-dark">${escapeHtml(bank.beneficiary)}</strong></div>` : ''}
                                    ${bank.bank_name ? `<div>Bank: <strong class="text-dark">${escapeHtml(bank.bank_name)}</strong>${bank.branch ? ' (' + escapeHtml(bank.branch) + ')' : ''}</div>` : '<div>Bank details not configured in Company Settings</div>'}
                                    ${bank.account_number ? `<div>A/C No: <strong class="text-dark">${escapeHtml(bank.account_number)}</strong></div>` : ''}
                                    ${bank.ifsc_code ? `<div>IFSC: <strong class="text-dark">${escapeHtml(bank.ifsc_code)}</strong>${bank.upi_id ? ' &middot; UPI: <strong class="text-dark">' + escapeHtml(bank.upi_id) + '</strong>' : ''}</div>` : (bank.upi_id ? `<div>UPI: <strong class="text-dark">${escapeHtml(bank.upi_id)}</strong></div>` : '')}
                                    ${bank.gstin ? `<div>Company GSTIN: <strong class="text-dark">${escapeHtml(bank.gstin)}</strong></div>` : ''}
                                </div>
                            </div>
                        </div>
                        <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-1">
                            <span class="ent-section-label mb-0">Billed Items (${items.length})</span>
                            <span class="font-11 text-muted">Subtotal: <strong class="text-dark">${escapeHtml(data.subtotal_formatted || '₹0')}</strong></span>
                        </div>
                        <table class="ent-quote-subtable">
                            <thead>
                                <tr>
                                    <th style="width: 54%;">Product &amp; Rate</th>
                                    <th style="width: 22%;">Qty</th>
                                    <th style="width: 24%;" class="text-right">Amount</th>
                                </tr>
                            </thead>
                            <tbody>${itemRowsHtml}</tbody>
                        </table>
                        ${data.terms_conditions ? `<div class="ent-note-panel mt-2"><strong>Terms &amp; Payment Note:</strong> ${escapeHtml(data.terms_conditions)}</div>` : ''}
                    </div>
                    <div class="ent-card-foot">
                        <span>Subtotal ${escapeHtml(data.subtotal_formatted || '₹0')} + Tax ${escapeHtml(data.tax_amount_formatted || '₹0')} = <strong>${escapeHtml(data.grand_total_exact || '₹0')}</strong></span>
                        <div class="d-flex align-items-center flex-wrap gap-1">
                            ${Number(data.linked_quote_id || 0) > 0 ? `<button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml('Get quotation details for #' + data.linked_quote_id)}" onclick="sendPromptFromEl(this)">View Linked Quote</button>` : ''}
                            <a href="${escapeHtml(data.print_url)}" target="_blank" class="ent-btn-sm is-subtle">Open Printable PI <i class="fa fa-external-link-alt font-10"></i></a>
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderPiLineItemsCard(data) {
            const items = Array.isArray(data.items) ? data.items : [];
            const detailPrompt = 'Get details for PI #' + data.id;

            let rowsHtml = '';
            if (items.length) {
                rowsHtml = items.map(it => `
                    <tr>
                        <td class="ent-q-col-client" style="width: 52%;">
                            <div class="font-weight-600 text-dark" style="line-height: 1.35;">
                                <span class="text-muted mr-1">${Number(it.sr || 0)}.</span>${escapeHtml(it.title)}
                            </div>
                            ${it.description ? `<div class="font-10 text-muted mt-0.5">${escapeHtml(it.description)}</div>` : ''}
                            <div class="d-flex align-items-center flex-wrap gap-1 mt-1">
                                ${it.hsn ? `<span class="ent-badge ent-badge-neutral" style="font-size: 10px;">HSN ${escapeHtml(it.hsn)}</span>` : ''}
                                <span class="font-10 text-muted">Rate: ${escapeHtml(it.rate_formatted || '₹0')}</span>
                            </div>
                        </td>
                        <td style="width: 24%;" class="ent-num">
                            <div class="font-12 font-weight-600 text-dark">${escapeHtml(String(it.quantity || '1'))} ${escapeHtml(it.unit || 'Nos')}</div>
                            ${Number(it.discount_pct || 0) > 0
                                ? `<div class="mt-1"><span class="ent-badge ent-badge-warn" style="font-size: 10px;">${escapeHtml(String(it.discount_pct))}% off</span></div>
                                   <div class="font-10 text-success mt-0.5">Saved ${escapeHtml(it.discount_saved_formatted || '₹0')}</div>`
                                : '<div class="font-10 text-muted mt-1">No discount</div>'}
                        </td>
                        <td style="width: 24%;" class="ent-num text-right">
                            <div class="font-weight-700 text-dark" style="font-size: 12.5px;">${escapeHtml(it.amount_short || it.amount_formatted || '₹0')}</div>
                            <div class="font-10 text-muted">${escapeHtml(it.amount_formatted || '')}</div>
                        </td>
                    </tr>
                `).join('');
            } else {
                rowsHtml = `
                    <tr>
                        <td colspan="3" class="text-center py-4 text-muted font-12">
                            This Proforma Invoice has no product items attached yet.
                            <div class="mt-2">
                                <a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-primary">Edit PI to Add Items</a>
                            </div>
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-list-ul"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Products in ${escapeHtml(data.pi_no || ('PI #' + data.id))}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.company_name)} &middot; ${escapeHtml(data.pi_date || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(detailPrompt)}" onclick="sendPromptFromEl(this)">Full Details</button>
                            <a href="${escapeHtml(data.print_url)}" target="_blank" class="ent-btn-sm is-primary">PDF</a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Products</div>
                            <div class="ent-kpi-val">${Number(data.item_count || 0)} Lines</div>
                            <div class="ent-kpi-sub">${escapeHtml(String(data.total_qty || 0))} total units</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">List Price</div>
                            <div class="ent-kpi-val">${escapeHtml(data.gross_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Before discount</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Discount Saved</div>
                            <div class="ent-kpi-val">${escapeHtml(data.discount_saved_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(data.effective_discount_pct || 0) > 0 ? escapeHtml(String(data.effective_discount_pct)) + '% avg off' : 'Net list rate'}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Grand Total</div>
                            <div class="ent-kpi-val">${escapeHtml(data.grand_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Incl. ${escapeHtml(data.tax_rate || 'GST')}</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Product &amp; HSN</th>
                                    <th>Qty &amp; Discount</th>
                                    <th class="text-right">Line Total</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Subtotal ${escapeHtml(data.subtotal_formatted || '₹0')} + Tax ${escapeHtml(data.tax_amount_formatted || '₹0')} = <strong>${escapeHtml(data.grand_total_exact || '₹0')}</strong></span>
                        <a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">
                            Edit PI <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderAccountPisHistoryCard(data) {
            const kpis = data.kpis || {};
            const pis = Array.isArray(data.proforma_invoices) ? data.proforma_invoices : [];

            let rowsHtml = '';
            if (pis.length) {
                rowsHtml = pis.map(p => {
                    const stBadge = entGetPiStatusBadge(p.status);
                    const detailsPrompt = p.inspect_prompt || ('Get details for PI #' + p.id);
                    return `
                        <tr>
                            <td>
                                <div style="min-width: 0;">
                                    <div class="d-flex align-items-center flex-wrap gap-1">
                                        <a href="${escapeHtml(p.print_url)}" target="_blank" class="font-weight-700 text-dark" style="text-decoration: none; font-size: 12.5px;">
                                            ${escapeHtml(p.pi_no)} <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                        </a>
                                        ${p.quotation_number ? `<span class="ent-badge ent-badge-neutral" style="font-size: 10px;">${escapeHtml(p.quotation_number)}</span>` : ''}
                                    </div>
                                    <div class="font-11 text-muted mt-0.5">
                                        Dated ${escapeHtml(p.pi_date || '')}${p.rep_name ? ' &middot; ' + escapeHtml(p.rep_name) : ''}
                                    </div>
                                    <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                        ${stBadge}
                                        <span class="ent-badge ent-badge-neutral">${Number(p.item_count || 0)} items</span>
                                    </div>
                                </div>
                            </td>
                            <td class="ent-hide-mobile">
                                <div class="mb-1">${stBadge}</div>
                                <div class="font-11 text-muted">${Number(p.item_count || 0)} items${p.order_number ? ' &middot; Order ' + escapeHtml(p.order_number) : ''}</div>
                            </td>
                            <td class="ent-hide-mobile font-11">
                                <div class="font-weight-600 text-dark ent-num">Adv: ${escapeHtml(p.advance_formatted || '₹0')}</div>
                                <div class="text-muted">Bal: ${escapeHtml(p.balance_formatted || '₹0')}</div>
                            </td>
                            <td class="text-right">
                                <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(p.val_formatted || '₹0')}</div>
                                <div class="d-flex align-items-center flex-wrap justify-content-end gap-1 mt-1">
                                    <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(detailsPrompt)}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;">Details</button>
                                    <a href="${escapeHtml(p.print_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">PDF</a>
                                </div>
                            </td>
                        </tr>
                    `;
                }).join('');
            } else {
                rowsHtml = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted font-12">
                            No Proforma Invoices issued to this account yet.
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eff6ff; border-color: #bfdbfe; color: #1d4ed8;">
                                <i class="fa fa-building"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Proforma Invoices &middot; ${escapeHtml(data.company_name)}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.contact_name || 'Primary Contact')}${data.city ? ' &middot; ' + escapeHtml(data.city) : ''} &middot; Owner: ${escapeHtml(data.rep_name || 'Unassigned')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(data.customer_360)}" target="_blank" class="ent-btn-sm is-subtle">Customer 360 <i class="fa fa-external-link-alt font-10"></i></a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total PIs</div>
                            <div class="ent-kpi-val">${Number(kpis.total_pis || 0)}</div>
                            <div class="ent-kpi-sub">${Number(kpis.booked_count || 0)} Booked &middot; ${Number(kpis.pending_count || 0)} Pending</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Combined PI Value</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Total invoiced</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Advance / Balance</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.advance_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Bal: ${escapeHtml(kpis.balance_due_formatted || '₹0')}</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Proforma Invoice</th>
                                    <th class="ent-hide-mobile">Status &amp; Items</th>
                                    <th class="ent-hide-mobile">Advance &amp; Balance</th>
                                    <th class="text-right">Total &amp; Actions</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Lead #${Number(data.lead_id || 0)} (${escapeHtml(data.lead_status || 'Active')})</span>
                        <a href="${escapeHtml(copilotAppUrl('proformainvoice-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open PI List <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function entGetQuoteStageBadge(status) {
            const s = String(status || 'Open').toLowerCase();
            if (s === 'order done' || s === 'won') {
                return '<span class="ent-badge ent-badge-success"><span class="ent-badge-dot ent-dot-success"></span>Order Done</span>';
            }
            if (s === 'positive response') {
                return '<span class="ent-badge ent-badge-info">Positive Response</span>';
            }
            if (s === 'cold followup') {
                return '<span class="ent-badge ent-badge-warn"><span class="ent-badge-dot ent-dot-warn"></span>Cold Followup</span>';
            }
            if (s === 'cancel' || s === 'cancelled') {
                return '<span class="ent-badge ent-badge-danger">Cancelled</span>';
            }
            return `<span class="ent-badge ent-badge-neutral">${escapeHtml(status || 'Open')}</span>`;
        }

        window.toggleQuoteLineItems = function(btn) {
            if (!btn) return;
            const targetId = btn.getAttribute('data-target');
            const row = targetId ? document.getElementById(targetId) : null;
            if (!row) return;
            const isHidden = (row.style.display === 'none' || !row.style.display);
            row.style.display = isHidden ? 'table-row' : 'none';
            const count = btn.getAttribute('data-count') || '0';
            btn.innerHTML = isHidden
                ? `<i class="fa fa-chevron-up font-10"></i> Hide items (${escapeHtml(count)})`
                : `<i class="fa fa-list-ul font-10"></i> View ${escapeHtml(count)} items`;
        };

        function renderQuotationsBrowserCard(data) {
            const kpis = data.kpis || {};
            const quotes = data.quotations || [];
            const cardUid = 'qcard_' + Math.random().toString(36).slice(2, 8);

            const filtersHtml = (data.applied_filters || []).map(f =>
                `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
            ).join('');

            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            let rowsHtml = '';
            quotes.forEach((q, idx) => {
                const drawerId = cardUid + '_items_' + idx;
                const stageBadge = entGetQuoteStageBadge(q.status);
                const valBadgeClass = q.validity_state === 'danger' ? 'text-danger font-weight-600'
                    : (q.validity_state === 'warn' ? 'text-warning font-weight-600'
                    : (q.validity_state === 'success' ? 'text-success font-weight-600' : 'text-muted'));
                const itemCount = Number(q.item_count || (q.line_items ? q.line_items.length : 0));
                const hasItems = Array.isArray(q.line_items) && q.line_items.length > 0;
                const discountBadge = Number(q.max_discount || 0) > 0
                    ? `<span class="ent-badge ent-badge-warn ml-1">${escapeHtml(String(q.max_discount))}% off</span>`
                    : '';
                const followUpPrompt = 'Draft WhatsApp follow-up for quotation ' + (q.quote_no || ('#' + q.id));

                let itemSubRows = '';
                if (hasItems) {
                    itemSubRows = q.line_items.map(it => `
                        <tr>
                            <td style="width: 54%;">
                                <div class="font-weight-600 text-dark" style="line-height: 1.35;">${escapeHtml(it.name)}</div>
                                <div class="font-10 text-muted mt-0.5">
                                    Rate: ${escapeHtml(it.rate_formatted || '₹0')}${it.hsn ? ' &middot; HSN ' + escapeHtml(it.hsn) : ''}
                                </div>
                            </td>
                            <td style="width: 22%;" class="ent-num">
                                <div>${escapeHtml(String(it.qty || '1'))}${it.unit ? ' ' + escapeHtml(it.unit) : ''}</div>
                                ${Number(it.discount || 0) > 0 ? `<div class="font-10 text-warning font-weight-600">${escapeHtml(String(it.discount))}% off</div>` : ''}
                            </td>
                            <td style="width: 24%;" class="ent-num text-right font-weight-600 text-dark">${escapeHtml(it.line_total_formatted || '₹0')}</td>
                        </tr>
                    `).join('');
                }

                rowsHtml += `
                    <tr>
                        <td class="ent-q-col-client">
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <a href="${escapeHtml(q.print_url)}" target="_blank" class="font-weight-700 text-dark" style="text-decoration: none; font-size: 12.5px;">
                                        ${escapeHtml(q.quote_no)} <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                    </a>
                                    <span class="font-11 text-muted">&middot; ${escapeHtml(q.quote_date || '')}</span>
                                </div>
                                <div class="font-12 font-weight-600 text-dark mt-0.5" style="line-height: 1.35;">
                                    ${q.customer_360 ? `<a href="${escapeHtml(q.customer_360)}" target="_blank" class="text-dark" style="text-decoration: none;">${escapeHtml(q.company_name)}</a>` : escapeHtml(q.company_name)}
                                </div>
                                <div class="font-11 text-muted" style="line-height: 1.35;">
                                    ${escapeHtml(q.contact_name)}${q.rep_name ? ' &middot; ' + escapeHtml(q.rep_name) : ''}
                                </div>
                                <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                    ${stageBadge}
                                    <span class="font-11 ${valBadgeClass}">${escapeHtml(q.validity_label || '')}</span>
                                    <span class="ent-badge ent-badge-neutral">${itemCount} ${itemCount === 1 ? 'item' : 'items'}</span>
                                    ${discountBadge}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile ent-q-col-meta">
                            <div class="mb-1">${stageBadge}</div>
                            <div class="font-11 ${valBadgeClass} mb-1">${escapeHtml(q.validity_label || '')}</div>
                            <div class="d-flex align-items-center flex-wrap gap-1">
                                <span class="ent-badge ent-badge-neutral">${itemCount} ${itemCount === 1 ? 'item' : 'items'}</span>
                                ${discountBadge}
                            </div>
                            ${hasItems ? `<button type="button" class="ent-btn-sm is-subtle mt-1" data-target="${drawerId}" data-count="${itemCount}" onclick="toggleQuoteLineItems(this)" style="padding: 2px 7px; font-size: 11px;">
                                <i class="fa fa-list-ul font-10"></i> View ${itemCount} items
                            </button>` : ''}
                        </td>
                        <td class="text-right ent-q-col-actions">
                            <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(q.val_formatted || '₹0')}</div>
                            <div class="font-10 text-muted ent-num mb-1">${escapeHtml(q.val_exact || '')}</div>
                            <div class="d-flex align-items-center flex-wrap justify-content-end gap-1">
                                ${hasItems ? `<button type="button" class="ent-btn-sm is-subtle ent-show-mobile" data-target="${drawerId}" data-count="${itemCount}" onclick="toggleQuoteLineItems(this)" style="padding: 2px 6px; font-size: 10.5px;">Items (${itemCount})</button>` : ''}
                                <a href="${escapeHtml(q.print_url)}" target="_blank" class="ent-btn-sm is-subtle" title="Open printable PDF" style="padding: 2px 6px; font-size: 10.5px;">PDF</a>
                                <a href="${escapeHtml(q.edit_url)}" target="_blank" class="ent-btn-sm is-subtle" title="Edit quotation" style="padding: 2px 6px; font-size: 10.5px;">Edit</a>
                                <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(followUpPrompt)}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;" title="Draft follow-up message">
                                    Follow Up
                                </button>
                            </div>
                        </td>
                    </tr>
                    ${hasItems ? `
                    <tr id="${drawerId}" class="ent-quote-items-row" style="display: none;">
                        <td colspan="3">
                            <div class="ent-quote-items-box">
                                <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-1">
                                    <span class="font-11 font-weight-600 text-dark">Itemized Products &mdash; ${escapeHtml(q.quote_no)}</span>
                                    <span class="font-11 text-muted">Tax: ${escapeHtml(q.tax_type || 'GST')}${q.tax_rate ? ' (' + escapeHtml(q.tax_rate) + '%)' : ''}</span>
                                </div>
                                <table class="ent-quote-subtable">
                                    <thead>
                                        <tr>
                                            <th style="width: 54%;">Product &amp; Rate</th>
                                            <th style="width: 22%;">Qty</th>
                                            <th style="width: 24%;" class="text-right">Line Total</th>
                                        </tr>
                                    </thead>
                                    <tbody>${itemSubRows}</tbody>
                                </table>
                            </div>
                        </td>
                    </tr>` : ''}
                `;
            });

            if (!rowsHtml) {
                rowsHtml = `
                    <tr>
                        <td colspan="3" class="text-center py-4 text-muted font-12">
                            No quotations matched your filters. Select one of the quick filters above to browse proposals.
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-list-ul"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Quotations Overview')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'Commercial proposals and line items')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(copilotAppUrl('quotation-list'))}" target="_blank" class="ent-btn-sm is-subtle is-mobile-full">
                                Open Quotation List <i class="fa fa-external-link-alt font-10"></i>
                            </a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">${escapeHtml(kpis.matched_label || 'Matching Quotes')}</div>
                            <div class="ent-kpi-val">${Number(kpis.matched_count !== undefined ? kpis.matched_count : quotes.length).toLocaleString('en-IN')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(kpis.matched_sub || (Number(kpis.won_count || 0) + ' ordered'))}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">${escapeHtml(kpis.total_value_label || 'Total Value')}</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(kpis.total_value_sub || 'Across matched quotes')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">${escapeHtml(kpis.avg_value_label || 'Avg. Quote Size')}</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.avg_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(kpis.avg_value_sub || 'Per proposal')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">${escapeHtml(kpis.attention_label || 'Validity Check')}</div>
                            <div class="ent-kpi-val">${Number(kpis.attention_count || 0)}</div>
                            <div class="ent-kpi-sub" title="${escapeHtml(kpis.attention_sub || 'Validity status')}">${escapeHtml(kpis.attention_sub || 'Within 7 days / expired')}</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Active:</span>
                        ${filtersHtml}
                        ${presetsHtml ? `<span class="text-muted mx-1">|</span><span class="font-11 text-muted">Browse:</span>${presetsHtml}` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table ent-table-fixed">
                            <thead>
                                <tr>
                                    <th class="ent-q-col-client">Quote &amp; Client</th>
                                    <th class="ent-hide-mobile ent-q-col-meta">Stage &amp; Items</th>
                                    <th class="text-right ent-q-col-actions">Value &amp; Actions</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Click <strong>View items</strong> on any row to inspect product lines, HSN, and discounts</span>
                        <a href="${escapeHtml(copilotAppUrl('quotation-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            View Full Module <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderQuotationDetailCard(data) {
            const items = Array.isArray(data.items) ? data.items : [];
            const stageBadge = entGetQuoteStageBadge(data.status);
            const gstDetail = data.tax_type === 'INTER'
                ? ('IGST ' + (data.igst_exact || data.tax_exact || '₹0'))
                : (data.tax_type === 'EXEMPT'
                    ? 'Tax Exempt'
                    : ('CGST ' + (data.cgst_exact || '₹0') + ' · SGST ' + (data.sgst_exact || '₹0')));
            const valClass = data.validity_state === 'danger' ? 'text-danger font-weight-600'
                : (data.validity_state === 'warn' ? 'text-warning font-weight-600'
                : (data.validity_state === 'success' ? 'text-success font-weight-600' : 'text-muted'));

            let itemRowsHtml = '';
            if (items.length) {
                itemRowsHtml = items.map(it => `
                    <tr>
                        <td style="width: 54%;">
                            <div class="font-weight-600 text-dark" style="line-height: 1.35;">${escapeHtml(it.name)}</div>
                            <div class="font-10 text-muted mt-0.5">
                                Rate: ${escapeHtml(it.rate_formatted || '₹0')}${it.hsn ? ' &middot; HSN ' + escapeHtml(it.hsn) : ''}
                            </div>
                        </td>
                        <td style="width: 22%;" class="ent-num">
                            <div>${escapeHtml(String(it.qty || '1'))} ${escapeHtml(it.unit || 'Nos')}</div>
                            ${Number(it.discount || 0) > 0 ? `<div class="font-10 text-warning font-weight-600">${escapeHtml(String(it.discount))}% off</div>` : ''}
                        </td>
                        <td style="width: 24%;" class="ent-num text-right font-weight-600 text-dark">${escapeHtml(it.line_total_formatted || '₹0')}</td>
                    </tr>
                `).join('');
            } else {
                itemRowsHtml = `
                    <tr>
                        <td colspan="3" class="text-center py-3 text-muted font-12">
                            No product items attached to this quotation yet.
                        </td>
                    </tr>
                `;
            }

            const inspectItemsPrompt = 'List line items in quotation #' + data.id;
            const followUpPrompt = 'Draft WhatsApp follow-up for quotation ' + (data.quote_no || ('#' + data.id));

            return `
                ${entRenderSourcesBar([
                    { label: 'Quotations List', url: copilotAppUrl('quotation-list'), icon: 'ti-receipt' },
                    ...(data.customer_360 ? [{ label: 'Customer 360', url: data.customer_360, icon: 'ti-user' }] : [])
                ])}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-briefcase"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-card-title">Quotation ${escapeHtml(data.quote_no)}</span>
                                    ${stageBadge}
                                </div>
                                <div class="ent-card-subtitle">
                                    ${escapeHtml(data.company_name)} &middot; Dated ${escapeHtml(data.quote_date || '')}
                                </div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <a href="${escapeHtml(data.print_url)}" target="_blank" class="ent-btn-sm is-primary">PDF</a>
                            <a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Edit</a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Grand Total</div>
                            <div class="ent-kpi-val">${escapeHtml(data.grand_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.grand_total_exact || '₹0')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Subtotal</div>
                            <div class="ent-kpi-val">${escapeHtml(data.subtotal_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(data.effective_discount_pct || 0) > 0 ? escapeHtml(String(data.effective_discount_pct)) + '% avg discount' : 'Before GST'}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Tax (${escapeHtml(data.tax_rate || '0%')})</div>
                            <div class="ent-kpi-val">${escapeHtml(data.tax_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub" title="${escapeHtml(gstDetail)}">${escapeHtml(gstDetail)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Line Items</div>
                            <div class="ent-kpi-val">${Number(data.item_count || 0)} Items</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.rep_name || 'Unassigned')}</div>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        <div class="copilot-compare-grid mb-3">
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Client &amp; Contact</div>
                                <div class="font-12 font-weight-700 text-dark mb-1">
                                    ${data.customer_360 ? `<a href="${escapeHtml(data.customer_360)}" target="_blank" class="text-dark" style="text-decoration: none;">${escapeHtml(data.company_name)} <i class="fa fa-external-link-alt font-10 text-muted"></i></a>` : escapeHtml(data.company_name)}
                                </div>
                                <div class="font-11 text-muted" style="line-height: 1.55;">
                                    <div>Contact: <strong class="text-dark">${escapeHtml(data.contact_name || 'Key Contact')}</strong></div>
                                    ${data.mobile ? `<div>Phone: ${escapeHtml(data.mobile)}</div>` : ''}
                                    ${data.email ? `<div>Email: ${escapeHtml(data.email)}</div>` : ''}
                                    ${data.billing_summary ? `<div>Billing: ${escapeHtml(data.billing_summary)}</div>` : ''}
                                </div>
                            </div>
                            <div class="copilot-compare-box">
                                <div class="ent-section-label">Quote Dates &amp; Tax</div>
                                <div class="font-11 text-muted" style="line-height: 1.55;">
                                    <div>Valid Until: <span class="${valClass}">${escapeHtml(data.valid_until || 'Not set')} (${escapeHtml(data.validity_label || '')})</span></div>
                                    <div>Tax Mode: <strong class="text-dark">${escapeHtml(data.tax_type || 'INTRA')} ${escapeHtml(data.tax_rate || '')}</strong></div>
                                    <div>GST Split: ${escapeHtml(gstDetail)}</div>
                                    <div>Owner: <strong class="text-dark">${escapeHtml(data.rep_name || 'Unassigned')}</strong></div>
                                    ${Number(data.proforma_id || 0) > 0 ? `<div class="mt-1"><span class="ent-badge ent-badge-success">Proforma Invoice Linked</span></div>` : ''}
                                </div>
                            </div>
                        </div>
                        <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-1">
                            <span class="ent-section-label mb-0">Quoted Products (${items.length})</span>
                            ${items.length > 0 ? `<button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(inspectItemsPrompt)}" onclick="sendPromptFromEl(this)" style="padding: 2px 8px; font-size: 11px;">
                                <i class="fa fa-list-ul font-10"></i> Full Pricing &amp; HSN View
                            </button>` : ''}
                        </div>
                        <table class="ent-quote-subtable">
                            <thead>
                                <tr>
                                    <th style="width: 54%;">Product &amp; Rate</th>
                                    <th style="width: 22%;">Qty</th>
                                    <th style="width: 24%;" class="text-right">Amount</th>
                                </tr>
                            </thead>
                            <tbody>${itemRowsHtml}</tbody>
                        </table>
                        ${data.terms_summary ? `<div class="ent-note-panel mt-2"><strong>Terms:</strong> ${escapeHtml(data.terms_summary)}</div>` : ''}
                    </div>
                    <div class="ent-card-foot">
                        <span>Subtotal ${escapeHtml(data.subtotal_exact || '₹0')} + Tax ${escapeHtml(data.tax_exact || '₹0')} = <strong>${escapeHtml(data.grand_total_exact || '₹0')}</strong></span>
                        <div class="d-flex align-items-center flex-wrap gap-1">
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(followUpPrompt)}" onclick="sendPromptFromEl(this)">Draft Follow Up</button>
                            <a href="${escapeHtml(data.print_url)}" target="_blank" class="ent-btn-sm is-subtle">Open PDF <i class="fa fa-external-link-alt font-10"></i></a>
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderQuotationLineItemsCard(data) {
            const items = Array.isArray(data.items) ? data.items : [];
            const detailPrompt = 'Get quotation details for #' + data.id;

            let rowsHtml = '';
            if (items.length) {
                rowsHtml = items.map(it => `
                    <tr>
                        <td class="ent-q-col-client" style="width: 52%;">
                            <div class="font-weight-600 text-dark" style="line-height: 1.35;">
                                <span class="text-muted mr-1">${Number(it.sr || 0)}.</span>${escapeHtml(it.name)}
                            </div>
                            ${it.spec ? `<div class="font-10 text-muted mt-0.5">${escapeHtml(it.spec)}</div>` : ''}
                            <div class="d-flex align-items-center flex-wrap gap-1 mt-1">
                                ${it.hsn ? `<span class="ent-badge ent-badge-neutral" style="font-size: 10px;">HSN ${escapeHtml(it.hsn)}</span>` : ''}
                                <span class="font-10 text-muted">Rate: ${escapeHtml(it.rate_formatted || '₹0')}</span>
                            </div>
                        </td>
                        <td style="width: 24%;" class="ent-num">
                            <div class="font-12 font-weight-600 text-dark">${escapeHtml(String(it.qty || '1'))} ${escapeHtml(it.unit || 'Nos')}</div>
                            ${Number(it.discount || 0) > 0
                                ? `<div class="mt-1"><span class="ent-badge ent-badge-warn" style="font-size: 10px;">${escapeHtml(String(it.discount))}% off</span></div>
                                   <div class="font-10 text-success mt-0.5">Saved ${escapeHtml(it.discount_saved_formatted || '₹0')}</div>`
                                : '<div class="font-10 text-muted mt-1">No discount</div>'}
                        </td>
                        <td style="width: 24%;" class="ent-num text-right">
                            <div class="font-weight-700 text-dark" style="font-size: 12.5px;">${escapeHtml(it.line_total_formatted || '₹0')}</div>
                            <div class="font-10 text-muted">${escapeHtml(it.line_total_exact || '')}</div>
                        </td>
                    </tr>
                `).join('');
            } else {
                rowsHtml = `
                    <tr>
                        <td colspan="3" class="text-center py-4 text-muted font-12">
                            This quotation does not have any product line items yet.
                            <div class="mt-2">
                                <a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-primary">Add Products in Edit Quote</a>
                            </div>
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar([
                    { label: 'Quotations List', url: copilotAppUrl('quotation-list'), icon: 'ti-receipt' },
                    { label: 'Open Quotation PDF', url: data.print_url, icon: 'ti-printer' }
                ])}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-list-ul"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Products in Quote ${escapeHtml(data.quote_no)}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.company_name)} &middot; ${escapeHtml(data.quote_date || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(detailPrompt)}" onclick="sendPromptFromEl(this)">Full Breakdown</button>
                            <a href="${escapeHtml(data.print_url)}" target="_blank" class="ent-btn-sm is-primary">PDF</a>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Products</div>
                            <div class="ent-kpi-val">${Number(data.item_count || 0)} Lines</div>
                            <div class="ent-kpi-sub">${escapeHtml(String(data.total_qty || 0))} total units</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">List Price</div>
                            <div class="ent-kpi-val">${escapeHtml(data.gross_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Before discount</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Discount Saved</div>
                            <div class="ent-kpi-val">${escapeHtml(data.discount_saved_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">${Number(data.effective_discount_pct || 0) > 0 ? escapeHtml(String(data.effective_discount_pct)) + '% avg off' : 'Net list rate'}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Grand Total</div>
                            <div class="ent-kpi-val">${escapeHtml(data.grand_total_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Incl. ${escapeHtml(data.tax_type || 'GST')} ${escapeHtml(data.tax_rate || '')}</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                      <table class="ent-table ent-table-fixed">
                        <thead>
                            <tr>
                                <th style="width: 52%;">Product, HSN &amp; Rate</th>
                                <th style="width: 24%;">Qty &amp; Disc</th>
                                <th style="width: 24%;" class="text-right">Line Total</th>
                            </tr>
                        </thead>
                        <tbody>${rowsHtml}</tbody>
                      </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Subtotal: <strong>${escapeHtml(data.subtotal_exact || '₹0')}</strong> &middot; GST (${escapeHtml(data.tax_rate || '0%')}): <strong>${escapeHtml(data.tax_exact || '₹0')}</strong> &middot; Final: <strong>${escapeHtml(data.grand_total_exact || '₹0')}</strong></span>
                        <a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">
                            Edit Quote <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderHighDiscountQuotationsCard(data) {
            const kpis = data.kpis || {};
            const quotes = Array.isArray(data.quotations) ? data.quotations : [];
            const cardUid = 'hdcard_' + Math.random().toString(36).slice(2, 8);
            const threshold = Number(data.threshold_pct || 10);

            const filtersHtml = (data.applied_filters || []).map(f =>
                `<span class="ent-filter-tag"><span class="text-muted">${escapeHtml(f.label)}:</span> ${escapeHtml(f.value)}</span>`
            ).join('');

            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            let rowsHtml = '';
            quotes.forEach((q, idx) => {
                const drawerId = cardUid + '_items_' + idx;
                const stageBadge = entGetQuoteStageBadge(q.status);
                const hasItems = Array.isArray(q.line_items) && q.line_items.length > 0;
                const itemCount = Number(q.item_count || (hasItems ? q.line_items.length : 0));
                const maxDisc = Number(q.max_discount || 0);
                const badgeCls = maxDisc >= 25 ? 'ent-badge-danger' : 'ent-badge-warn';
                const inspectPrompt = 'List line items in quotation #' + q.id;

                let itemSubRows = '';
                if (hasItems) {
                    itemSubRows = q.line_items.map(it => `
                        <tr>
                            <td style="width: 54%;">
                                <div class="font-weight-600 text-dark" style="line-height: 1.35;">${escapeHtml(it.name)}</div>
                                <div class="font-10 text-muted mt-0.5">Rate: ${escapeHtml(it.rate_formatted || '₹0')}${it.hsn ? ' &middot; HSN ' + escapeHtml(it.hsn) : ''}</div>
                            </td>
                            <td style="width: 22%;" class="ent-num">
                                <div>${escapeHtml(String(it.qty || '1'))} ${escapeHtml(it.unit || 'Nos')}</div>
                                ${Number(it.discount || 0) > 0 ? `<div class="font-10 text-warning font-weight-600">${escapeHtml(String(it.discount))}% off</div>` : ''}
                            </td>
                            <td style="width: 24%;" class="ent-num text-right font-weight-600 text-dark">${escapeHtml(it.line_total_formatted || '₹0')}</td>
                        </tr>
                    `).join('');
                }

                rowsHtml += `
                    <tr>
                        <td class="ent-q-col-client">
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <a href="${escapeHtml(q.print_url)}" target="_blank" class="font-weight-700 text-dark" style="text-decoration: none; font-size: 12.5px;">
                                        ${escapeHtml(q.quote_no)} <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                    </a>
                                    <span class="font-11 text-muted">&middot; ${escapeHtml(q.quote_date || '')}</span>
                                </div>
                                <div class="font-12 font-weight-600 text-dark mt-0.5" style="line-height: 1.35;">
                                    ${q.customer_360 ? `<a href="${escapeHtml(q.customer_360)}" target="_blank" class="text-dark" style="text-decoration: none;">${escapeHtml(q.company_name)}</a>` : escapeHtml(q.company_name)}
                                </div>
                                <div class="font-11 text-muted" style="line-height: 1.35;">
                                    Rep: ${escapeHtml(q.rep_name || 'Unassigned')}
                                </div>
                                <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                    <span class="ent-badge ${badgeCls}">${escapeHtml(String(maxDisc))}% max off</span>
                                    <span class="font-11 text-muted">Saved ${escapeHtml(q.discount_saved_formatted || '₹0')}</span>
                                    ${stageBadge}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile ent-q-col-meta">
                            <div class="mb-1">
                                <span class="ent-badge ${badgeCls}">${escapeHtml(String(maxDisc))}% max off</span>
                            </div>
                            <div class="font-11 text-dark font-weight-600">Saved ${escapeHtml(q.discount_saved_formatted || '₹0')}</div>
                            <div class="font-10 text-muted mb-1">Avg ${escapeHtml(String(q.effective_discount_pct || 0))}% &middot; ${stageBadge}</div>
                            ${hasItems ? `<button type="button" class="ent-btn-sm is-subtle" data-target="${drawerId}" data-count="${itemCount}" onclick="toggleQuoteLineItems(this)" style="padding: 2px 7px; font-size: 11px;">
                                <i class="fa fa-list-ul font-10"></i> View ${itemCount} items
                            </button>` : ''}
                        </td>
                        <td class="text-right ent-q-col-actions">
                            <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(q.val_formatted || '₹0')}</div>
                            <div class="font-10 text-muted ent-num mb-1">List ${escapeHtml(q.gross_formatted || q.val_formatted || '₹0')}</div>
                            <div class="d-flex align-items-center flex-wrap justify-content-end gap-1">
                                ${hasItems ? `<button type="button" class="ent-btn-sm is-subtle ent-show-mobile" data-target="${drawerId}" data-count="${itemCount}" onclick="toggleQuoteLineItems(this)" style="padding: 2px 6px; font-size: 10.5px;">Items (${itemCount})</button>` : ''}
                                <a href="${escapeHtml(q.print_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">PDF</a>
                                <a href="${escapeHtml(q.edit_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">Edit</a>
                                <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(inspectPrompt)}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;">Pricing</button>
                            </div>
                        </td>
                    </tr>
                    ${hasItems ? `
                    <tr id="${drawerId}" class="ent-quote-items-row" style="display: none;">
                        <td colspan="3">
                            <div class="ent-quote-items-box">
                                <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-1">
                                    <span class="font-11 font-weight-600 text-dark">Item Discounts &mdash; ${escapeHtml(q.quote_no)}</span>
                                    <span class="font-11 text-muted">Concession: ${escapeHtml(q.discount_saved_formatted || '₹0')}</span>
                                </div>
                                <table class="ent-quote-subtable">
                                    <thead>
                                        <tr>
                                            <th style="width: 54%;">Product &amp; Rate</th>
                                            <th style="width: 22%;">Qty &amp; Disc</th>
                                            <th style="width: 24%;" class="text-right">Line Total</th>
                                        </tr>
                                    </thead>
                                    <tbody>${itemSubRows}</tbody>
                                </table>
                            </div>
                        </td>
                    </tr>` : ''}
                `;
            });

            if (!rowsHtml) {
                rowsHtml = `
                    <tr>
                        <td colspan="3" class="text-center py-4 text-muted font-12">
                            No quotations exceed ${escapeHtml(String(threshold))}% discount. Try a lower percentage chip above.
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card" style="border-top: 2px solid #d97706;">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #fffbeb; border-color: #fde68a; color: #b45309;">
                                <i class="fa fa-filter"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'High-Discount Quotations Audit')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || '')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-warn">&gt; ${escapeHtml(String(threshold))}% Threshold</span>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Flagged Quotes</div>
                            <div class="ent-kpi-val">${Number(kpis.flagged_count || quotes.length).toLocaleString('en-IN')}</div>
                            <div class="ent-kpi-sub">Above ${escapeHtml(String(threshold))}% discount</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Highest Discount</div>
                            <div class="ent-kpi-val">${escapeHtml(String(kpis.highest_discount_pct || 0))}%</div>
                            <div class="ent-kpi-sub">Avg max ${escapeHtml(String(kpis.avg_discount_pct || 0))}%</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Margin Given Away</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.total_saved_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Total price concession</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Flagged Value</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.total_value_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">Net quoted total</div>
                        </div>
                    </div>
                    <div class="ent-chip-row">
                        <span class="font-11 font-weight-600 text-muted mr-1">Filter:</span>
                        ${filtersHtml}
                        ${presetsHtml ? `<span class="text-muted mx-1">|</span><span class="font-11 text-muted">Threshold:</span>${presetsHtml}` : ''}
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table ent-table-fixed">
                            <thead>
                                <tr>
                                    <th class="ent-q-col-client">Quote &amp; Client</th>
                                    <th class="ent-hide-mobile ent-q-col-meta">Discount &amp; Impact</th>
                                    <th class="text-right ent-q-col-actions">Value &amp; Actions</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Sorted by highest item discount % first</span>
                        <a href="${escapeHtml(copilotAppUrl('quotation-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open Quotation List <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderAccountQuotationsHistoryCard(data) {
            const kpis = data.kpis || {};
            const quotes = Array.isArray(data.quotations) ? data.quotations : [];
            const cardUid = 'accq_' + Math.random().toString(36).slice(2, 8);
            const createPrompt = 'Create a draft quote for lead #' + data.lead_id;

            let rowsHtml = '';
            quotes.forEach((q, idx) => {
                const drawerId = cardUid + '_items_' + idx;
                const stageBadge = entGetQuoteStageBadge(q.status);
                const hasItems = Array.isArray(q.line_items) && q.line_items.length > 0;
                const itemCount = Number(q.item_count || (hasItems ? q.line_items.length : 0));
                const detailsPrompt = 'Get quotation details for #' + q.id;

                let itemSubRows = '';
                if (hasItems) {
                    itemSubRows = q.line_items.map(it => `
                        <tr>
                            <td style="width: 54%;">
                                <div class="font-weight-600 text-dark" style="line-height: 1.35;">${escapeHtml(it.name)}</div>
                                <div class="font-10 text-muted mt-0.5">Rate: ${escapeHtml(it.rate_formatted || '₹0')}${it.hsn ? ' &middot; HSN ' + escapeHtml(it.hsn) : ''}</div>
                            </td>
                            <td style="width: 22%;" class="ent-num">
                                <div>${escapeHtml(String(it.qty || '1'))} ${escapeHtml(it.unit || 'Nos')}</div>
                                ${Number(it.discount || 0) > 0 ? `<div class="font-10 text-warning font-weight-600">${escapeHtml(String(it.discount))}% off</div>` : ''}
                            </td>
                            <td style="width: 24%;" class="ent-num text-right font-weight-600 text-dark">${escapeHtml(it.line_total_formatted || '₹0')}</td>
                        </tr>
                    `).join('');
                }

                rowsHtml += `
                    <tr>
                        <td class="ent-q-col-client">
                            <div style="min-width: 0;">
                                <div class="d-flex align-items-center flex-wrap gap-1">
                                    <span class="ent-badge ent-badge-neutral" style="font-size: 10px;">${escapeHtml(q.revision_label || 'Quote')}</span>
                                    <a href="${escapeHtml(q.print_url)}" target="_blank" class="font-weight-700 text-dark" style="text-decoration: none; font-size: 12.5px;">
                                        ${escapeHtml(q.quote_no)} <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                    </a>
                                </div>
                                <div class="font-11 text-muted mt-0.5">Dated ${escapeHtml(q.quote_date || '')}${q.rep_name ? ' &middot; ' + escapeHtml(q.rep_name) : ''}</div>
                                <div class="ent-show-mobile mt-1 d-flex flex-wrap align-items-center gap-1">
                                    ${stageBadge}
                                    <span class="ent-badge ent-badge-neutral">${itemCount} ${itemCount === 1 ? 'item' : 'items'}</span>
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile ent-q-col-meta">
                            <div class="mb-1">${stageBadge}</div>
                            <div class="font-11 text-muted mb-1">${itemCount} ${itemCount === 1 ? 'item' : 'items'}${Number(q.max_discount || 0) > 0 ? ' &middot; ' + escapeHtml(String(q.max_discount)) + '% disc' : ''}</div>
                            ${hasItems ? `<button type="button" class="ent-btn-sm is-subtle" data-target="${drawerId}" data-count="${itemCount}" onclick="toggleQuoteLineItems(this)" style="padding: 2px 7px; font-size: 11px;">
                                <i class="fa fa-list-ul font-10"></i> View ${itemCount} items
                            </button>` : ''}
                        </td>
                        <td class="text-right ent-q-col-actions">
                            <div class="font-weight-700 text-dark ent-num" style="font-size: 13px;">${escapeHtml(q.val_formatted || '₹0')}</div>
                            <div class="font-10 text-muted ent-num mb-1">${escapeHtml(q.val_exact || '')}</div>
                            <div class="d-flex align-items-center flex-wrap justify-content-end gap-1">
                                ${hasItems ? `<button type="button" class="ent-btn-sm is-subtle ent-show-mobile" data-target="${drawerId}" data-count="${itemCount}" onclick="toggleQuoteLineItems(this)" style="padding: 2px 6px; font-size: 10.5px;">Items (${itemCount})</button>` : ''}
                                <a href="${escapeHtml(q.print_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">PDF</a>
                                <a href="${escapeHtml(q.edit_url)}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 6px; font-size: 10.5px;">Edit</a>
                                <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(detailsPrompt)}" onclick="sendPromptFromEl(this)" style="padding: 2px 6px; font-size: 10.5px;">Details</button>
                            </div>
                        </td>
                    </tr>
                    ${hasItems ? `
                    <tr id="${drawerId}" class="ent-quote-items-row" style="display: none;">
                        <td colspan="3">
                            <div class="ent-quote-items-box">
                                <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-1">
                                    <span class="font-11 font-weight-600 text-dark">Products in ${escapeHtml(q.quote_no)}</span>
                                    <span class="font-11 text-muted">Valid till ${escapeHtml(q.valid_until || 'N/A')}</span>
                                </div>
                                <table class="ent-quote-subtable">
                                    <thead>
                                        <tr>
                                            <th style="width: 54%;">Product &amp; Rate</th>
                                            <th style="width: 22%;">Qty</th>
                                            <th style="width: 24%;" class="text-right">Line Total</th>
                                        </tr>
                                    </thead>
                                    <tbody>${itemSubRows}</tbody>
                                </table>
                            </div>
                        </td>
                    </tr>` : ''}
                `;
            });

            if (!rowsHtml) {
                rowsHtml = `
                    <tr>
                        <td colspan="3" class="text-center py-4 text-muted font-12">
                            No quotations created for this account yet.
                            <div class="mt-2">
                                <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(createPrompt)}" onclick="sendPromptFromEl(this)">Create First Draft Quote</button>
                            </div>
                        </td>
                    </tr>
                `;
            }

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #eef2ff; border-color: #c7d2fe; color: #4338ca;">
                                <i class="fa fa-building"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Quotation History &middot; ${escapeHtml(data.company_name)}</div>
                                <div class="ent-card-subtitle">Lead #${Number(data.lead_id || 0)} &middot; ${escapeHtml(data.contact_name || '')}${data.city ? ' &middot; ' + escapeHtml(data.city) : ''}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <button type="button" class="ent-btn-sm is-primary is-mobile-full" data-prompt="${escapeHtml(createPrompt)}" onclick="sendPromptFromEl(this)">+ Draft Quote</button>
                        </div>
                    </div>
                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quotation Rounds</div>
                            <div class="ent-kpi-val">${Number(kpis.total_quotes || quotes.length)}</div>
                            <div class="ent-kpi-sub">${escapeHtml(data.lead_status || 'Active')}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Quoted</div>
                            <div class="ent-kpi-val">${escapeHtml(kpis.total_quoted_formatted || '₹0')}</div>
                            <div class="ent-kpi-sub">All revisions</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Order Done</div>
                            <div class="ent-kpi-val">${Number(kpis.won_count || 0)} Won</div>
                            <div class="ent-kpi-sub">${escapeHtml(kpis.won_value_formatted || '₹0')} closed</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Open / Active</div>
                            <div class="ent-kpi-val">${Number(kpis.open_count || 0)}</div>
                            <div class="ent-kpi-sub">Owner: ${escapeHtml(data.rep_name || 'Unassigned')}</div>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table ent-table-fixed">
                            <thead>
                                <tr>
                                    <th class="ent-q-col-client">Revision &amp; Quote #</th>
                                    <th class="ent-hide-mobile ent-q-col-meta">Stage &amp; Items</th>
                                    <th class="text-right ent-q-col-actions">Amount &amp; Actions</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>Showing latest ${quotes.length} quotation(s) for this account</span>
                        <a href="${escapeHtml(data.customer_360 || copilotAppUrl('quotation-list'))}" target="_blank" class="ent-btn-sm is-subtle">
                            Open Customer 360 <i class="fa fa-external-link-alt font-10"></i>
                        </a>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderDiscountSimulationCard(data) {
            const cur = data.current || {};
            const sim = data.simulated || {};
            const items = Array.isArray(data.items) ? data.items : [];
            const presetsHtml = (data.preset_chips || []).map(chip =>
                `<button type="button" class="ent-filter-chip" data-prompt="${escapeHtml(chip.prompt)}" onclick="sendPromptFromEl(this)">${escapeHtml(chip.label)}</button>`
            ).join('');

            const itemRowsHtml = items.length ? items.map(it => `
                <tr>
                    <td style="width: 52%;">
                        <div class="font-weight-600 text-dark" style="line-height: 1.35;">${escapeHtml(it.name)}</div>
                        <div class="font-10 text-muted">${escapeHtml(String(it.qty || 1))} ${escapeHtml(it.unit || 'Nos')}${Number(it.current_disc || 0) > 0 ? ' &middot; Existing ' + escapeHtml(String(it.current_disc)) + '% off' : ''}</div>
                    </td>
                    <td style="width: 24%;" class="ent-num text-muted">${escapeHtml(it.current_formatted || '₹0')}</td>
                    <td style="width: 24%;" class="ent-num text-right">
                        <div class="font-weight-700 text-dark">${escapeHtml(it.sim_formatted || '₹0')}</div>
                        <div class="font-10 text-success">-${escapeHtml(it.drop_formatted || '₹0')}</div>
                    </td>
                </tr>
            `).join('') : `<tr><td colspan="3" class="text-center py-3 text-muted font-12">No line items present on this quotation.</td></tr>`;

            return `
                ${entRenderSourcesBar(data.sources)}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box" style="background: #f0fdf4; border-color: #bbf7d0; color: #15803d;">
                                <i class="fa fa-tachometer-alt"></i>
                            </div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Discount Simulation &middot; Quote ${escapeHtml(data.quote_no)}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.company_name)} &middot; Testing +${escapeHtml(String(data.proposed_pct || 0))}% concession</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-neutral">Read-Only Preview</span>
                        </div>
                    </div>
                    <div class="ent-card-body">
                        ${data.margin_warning ? `
                            <div class="copilot-notice-banner is-warn mb-3">
                                <span><i class="fa fa-exclamation-triangle mr-1"></i> ${escapeHtml(data.margin_warning)}</span>
                            </div>
                        ` : ''}
                        <div class="copilot-compare-grid mb-3">
                            <div class="copilot-compare-box">
                                <div class="d-flex justify-content-between align-items-center mb-1.5">
                                    <span class="ent-badge ent-badge-neutral">Current Quote</span>
                                    <span class="font-11 text-muted">${escapeHtml(data.tax_label || 'GST')}</span>
                                </div>
                                <div class="font-weight-700 text-dark font-15 ent-num">${escapeHtml(cur.grand_formatted || '₹0')}</div>
                                <div class="font-11 text-muted ent-num mt-1">
                                    <div>Exact: ${escapeHtml(cur.grand_exact || '₹0')}</div>
                                    <div>Subtotal: ${escapeHtml(cur.subtotal_formatted || '₹0')} &middot; Tax: ${escapeHtml(cur.tax_formatted || '₹0')}</div>
                                    <div>Existing Avg Disc: ${escapeHtml(String(cur.effective_disc_pct || 0))}%</div>
                                </div>
                            </div>
                            <div class="copilot-compare-box is-primary">
                                <div class="d-flex justify-content-between align-items-center mb-1.5">
                                    <span class="ent-badge ent-badge-success">With Extra ${escapeHtml(String(data.proposed_pct || 0))}% Off</span>
                                    <span class="font-11 font-weight-600 text-success">Save ${escapeHtml(sim.buyer_savings_formatted || '₹0')}</span>
                                </div>
                                <div class="font-weight-700 text-dark font-15 ent-num">${escapeHtml(sim.grand_formatted || '₹0')}</div>
                                <div class="font-11 text-muted ent-num mt-1">
                                    <div>Exact: <strong class="text-dark">${escapeHtml(sim.grand_exact || '₹0')}</strong></div>
                                    <div>Subtotal: ${escapeHtml(sim.subtotal_formatted || '₹0')} &middot; Tax: ${escapeHtml(sim.tax_formatted || '₹0')}</div>
                                    <div>Total List Disc: ${escapeHtml(String(data.cumulative_list_disc_pct || 0))}%</div>
                                </div>
                            </div>
                        </div>
                        <div class="ent-chip-row mb-3" style="border: 1px solid #e2e8f0; border-radius: 6px;">
                            <span class="font-11 font-weight-600 text-muted mr-1">Test scenario:</span>
                            ${presetsHtml}
                        </div>
                        <div class="ent-section-label">Line-Item Price Impact</div>
                        <table class="ent-quote-subtable">
                            <thead>
                                <tr>
                                    <th style="width: 52%;">Product</th>
                                    <th style="width: 24%;">Current</th>
                                    <th style="width: 24%;" class="text-right">Simulated</th>
                                </tr>
                            </thead>
                            <tbody>${itemRowsHtml}</tbody>
                        </table>
                    </div>
                    <div class="ent-card-foot">
                        <span>No quotation changes saved in CRM</span>
                        <div class="d-flex align-items-center flex-wrap gap-1">
                            <a href="${escapeHtml(data.print_url)}" target="_blank" class="ent-btn-sm is-subtle">Open PDF</a>
                            <a href="${escapeHtml(data.edit_url)}" target="_blank" class="ent-btn-sm is-subtle">Edit in Quotation Module <i class="fa fa-external-link-alt font-10"></i></a>
                        </div>
                    </div>
                </div>
                ${entRenderFollowUpBar(data.follow_up_pills)}
            `;
        }

        function renderLeadsTable(data) {
            const leads = data.leads || [];
            let rows = '';
            leads.forEach(lead => {
                const heatBadge = entRenderHeatBadge(lead.ai_score, lead.ai_tier);
                const customer360Url = (lead.links && lead.links.customer_360) ? lead.links.customer_360 : copilotAppUrl('customer-360/' + lead.id);
                const stageDotClass = entGetStageDotClass(lead.status);
                const draftPrompt = 'Draft follow-up for ' + (lead.company_name || ('Lead #' + lead.id));

                rows += `
                    <tr>
                        <td>
                            <div style="min-width: 0;">
                                <a href="${escapeHtml(customer360Url)}" class="font-weight-600 text-dark" target="_blank" title="Open Customer 360 profile" style="display: inline-flex; align-items: center; gap: 4px; max-width: 100%; font-size: 12.5px; text-decoration: none;">
                                    <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 195px; display: inline-block;">${escapeHtml(lead.company_name)}</span>
                                    <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                </a>
                                <div class="font-11 text-muted mt-0.5" style="line-height: 1.35;">
                                    <span>${escapeHtml(lead.contact_name || 'No contact')}</span>
                                    ${lead.city ? `<span> &middot; ${escapeHtml(lead.city)}</span>` : ''}
                                    ${lead.source_name ? `<span class="ent-badge ent-badge-neutral ml-1" style="font-size: 10px; padding: 0 5px;">${escapeHtml(lead.source_name)}</span>` : ''}
                                </div>
                                <div class="ent-show-mobile mt-1">
                                    ${heatBadge}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="white-space: nowrap;">${heatBadge}</td>
                        <td style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark ent-num" style="font-size: 12.5px;">${escapeHtml(lead.val_formatted || '₹0')}</div>
                            <div class="font-11 text-muted d-flex align-items-center gap-1 mt-0.5">
                                <span class="ent-badge-dot ${stageDotClass}"></span>
                                <span>${escapeHtml(lead.status || 'New')}</span>
                            </div>
                        </td>
                        <td style="white-space: nowrap; text-align: right;">
                            <button type="button" class="ent-btn-sm is-subtle" data-prompt="${escapeHtml(draftPrompt)}" onclick="sendPromptFromEl(this)" title="Draft outreach">
                                Draft <i class="fa fa-arrow-right font-10 text-muted"></i>
                            </button>
                        </td>
                    </tr>
                `;
            });

            if (!rows) {
                rows = `
                    <tr>
                        <td colspan="4" class="text-center py-4 text-muted font-12">
                            No lead records found matching the specified criteria.
                        </td>
                    </tr>
                `;
            }

            const sourcesHtml = entRenderSourcesBar(data.sources);
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            return `
                ${sourcesHtml}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-briefcase"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(data.heading || 'Priority Leads')}</div>
                                <div class="ent-card-subtitle">${escapeHtml(data.subtext || 'Ranked by conversion score and deal value.')}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-neutral ent-num">${leads.length} Record${leads.length === 1 ? '' : 's'}</span>
                        </div>
                    </div>
                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Opportunity</th>
                                    <th class="ent-hide-mobile">Score</th>
                                    <th>Value &amp; Stage</th>
                                    <th style="text-align: right;">Action</th>
                                </tr>
                            </thead>
                            <tbody>${rows}</tbody>
                        </table>
                    </div>
                    ${data.summary_note ? `<div class="ent-card-foot"><span class="font-weight-600 text-dark">${escapeHtml(data.summary_note)}</span></div>` : ''}
                </div>
                ${footerActionsHtml}
            `;
        }

        function renderLeadCard(data) {
            return renderLeadsTable(data);
        }

        function renderLeadDossierCard(data) {
            const leadId = data.lead_id || '';
            const companyName = data.company_name || 'Company Profile';
            const contactName = data.contact_name || 'Key Contact';
            const dealVal = data.val_formatted || '₹0';
            const score = data.ai_score || 0;
            const tier = (data.ai_tier || 'COLD').toUpperCase();
            const status = data.status || 'New';
            const rep = data.rep_name || 'Unassigned';
            const source = data.source_name || 'Inbound Direct';
            const location = data.location || '';
            const phone = data.mobile || '';
            const email = data.email || '';
            const gst = data.gst || '';
            const desc = data.description || '';
            const note = data.note || '';
            const quotes = data.quotations || [];
            const activities = data.activities || [];
            const links = data.links || {};

            const heatBadge = entRenderHeatBadge(score, tier);
            const stageDotClass = entGetStageDotClass(status);
            const customer360Url = links.customer_360 || copilotAppUrl('customer-360/' + leadId);
            const addQuoteUrl = links.add_quotation || copilotAppUrl('add-quotation/' + leadId);
            const draftPrompt = 'Draft follow-up for ' + companyName;

            let quotesHtml = '';
            if (quotes && quotes.length > 0) {
                quotesHtml = `
                    <div class="mt-3">
                        <div class="ent-section-label">Quotations (${quotes.length})</div>
                        <div style="display: flex; flex-direction: column; gap: 6px;">
                            ${quotes.map(q => `
                                <div class="dossier-quote-row">
                                    <div class="dossier-quote-meta">
                                        <strong class="text-dark font-12 ent-num">#${escapeHtml(q.quote_no)}</strong>
                                        <span class="ent-badge ent-badge-neutral" style="font-size: 10px;">${escapeHtml(q.date || 'Active')}</span>
                                        <span class="ent-badge ent-badge-warn" style="font-size: 10px;">${escapeHtml(q.status)}</span>
                                    </div>
                                    <div style="display: flex; align-items: center; gap: 8px;">
                                        <strong class="font-12 text-dark ent-num">${escapeHtml(q.amount_formatted || dealVal)}</strong>
                                        <a href="${escapeHtml(q.url || copilotAppUrl('print-quotation/' + q.id))}" target="_blank" class="ent-btn-sm is-subtle" style="padding: 2px 8px; font-size: 11px;">
                                            View <i class="fa fa-external-link-alt font-10"></i>
                                        </a>
                                    </div>
                                </div>
                            `).join('')}
                        </div>
                    </div>
                `;
            }

            let activitiesHtml = '';
            if (activities && activities.length > 0) {
                const sampleActs = activities.slice(0, 3);
                activitiesHtml = `
                    <div class="mt-3">
                        <div class="ent-section-label">Recent Activity (${activities.length})</div>
                        <div class="dossier-activity-list">
                            ${sampleActs.map(a => `
                                <div class="dossier-activity-row">
                                    <div class="dossier-activity-header">
                                        <span>
                                            <i class="fa ${a.type === 'call' ? 'fa-phone' : (a.type === 'email' ? 'fa-envelope' : 'fa-sticky-note')} text-muted font-11 mr-1"></i>
                                            <strong class="text-dark">${escapeHtml(a.title)}</strong>
                                        </span>
                                        <span class="text-muted font-11 ent-num">${escapeHtml(a.date_formatted)}</span>
                                    </div>
                                    ${a.description ? `<div class="dossier-activity-desc">${escapeHtml(a.description.length > 140 ? a.description.substring(0, 140) + '...' : a.description)}</div>` : ''}
                                </div>
                            `).join('')}
                        </div>
                    </div>
                `;
            }

            const sourcesHtml = entRenderSourcesBar(data.sources);
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            return `
                ${sourcesHtml}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-building"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title" title="${escapeHtml(companyName)}">${escapeHtml(companyName)}</div>
                                <div class="ent-card-subtitle">
                                    <span class="ent-num">Lead #${escapeHtml(leadId)}</span> &middot; ${escapeHtml(contactName)}${location ? ` &middot; ${escapeHtml(location)}` : ''}
                                </div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            ${heatBadge}
                            <span class="ent-badge ent-badge-neutral">
                                <span class="ent-badge-dot ${stageDotClass}"></span>${escapeHtml(status)}
                            </span>
                        </div>
                    </div>

                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Deal Value</div>
                            <div class="ent-kpi-val">${escapeHtml(dealVal)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quotations</div>
                            <div class="ent-kpi-val">${quotes.length > 0 ? `${quotes.length} Active` : 'None'}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Owner</div>
                            <div class="ent-kpi-val" style="font-size: 13px; font-weight: 600;" title="${escapeHtml(rep)}">${escapeHtml(rep)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Source</div>
                            <div class="ent-kpi-val" style="font-size: 13px; font-weight: 600; color: #475569;" title="${escapeHtml(source)}">${escapeHtml(source)}</div>
                        </div>
                    </div>

                    <div class="ent-card-body">
                        <div class="dossier-info-grid">
                            <div class="dossier-info-item">
                                <div class="dossier-info-label">Contact Person</div>
                                <div class="dossier-info-val font-weight-600 text-dark">${escapeHtml(contactName)}</div>
                            </div>
                            ${phone ? `
                                <div class="dossier-info-item">
                                    <div class="dossier-info-label">Phone</div>
                                    <div class="dossier-info-val ent-num">
                                        <a href="tel:${escapeHtml(phone)}" class="text-dark"><i class="fa fa-phone mr-1 font-11 text-muted"></i> ${escapeHtml(phone)}</a>
                                    </div>
                                </div>
                            ` : ''}
                            ${email ? `
                                <div class="dossier-info-item">
                                    <div class="dossier-info-label">Email</div>
                                    <div class="dossier-info-val">
                                        <a href="mailto:${escapeHtml(email)}" class="text-dark"><i class="fa fa-envelope mr-1 font-11 text-muted"></i> ${escapeHtml(email)}</a>
                                    </div>
                                </div>
                            ` : ''}
                            ${gst ? `
                                <div class="dossier-info-item">
                                    <div class="dossier-info-label">GSTIN</div>
                                    <div class="dossier-info-val ent-num">
                                        <span class="ent-badge ent-badge-neutral">${escapeHtml(gst)}</span>
                                    </div>
                                </div>
                            ` : ''}
                        </div>

                        ${desc ? `
                            <div class="ent-note-panel mt-3">
                                <div class="ent-section-label mb-1">Requirement</div>
                                <div class="text-dark">${escapeHtml(desc)}</div>
                            </div>
                        ` : ''}

                        ${note ? `
                            <div class="ent-note-panel mt-2">
                                <strong class="text-dark">Internal note:</strong> ${escapeHtml(note)}
                            </div>
                        ` : ''}

                        ${quotesHtml}
                        ${activitiesHtml}
                    </div>

                    <div class="ent-card-foot">
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(draftPrompt)}" onclick="sendPromptFromEl(this)">
                                <i class="fa fa-paper-plane"></i> Draft Follow-up
                            </button>
                            <a href="${escapeHtml(customer360Url)}" target="_blank" class="ent-btn-sm">
                                Open Profile <i class="fa fa-external-link-alt font-10 text-muted"></i>
                            </a>
                            <a href="${escapeHtml(addQuoteUrl)}" target="_blank" class="ent-btn-sm">
                                <i class="fa fa-plus font-10"></i> Create Quote
                            </a>
                        </div>
                        <span class="ent-num">Lead #${escapeHtml(leadId)}</span>
                    </div>
                </div>
                ${footerActionsHtml}
            `;
        }

        function renderStaleLeadsCard(data) {
            const staleDays = data.stale_days || 7;
            const displayedCount = data.displayed_count || (data.leads ? data.leads.length : 0);
            const totalStale = data.total_stale_count || displayedCount;
            const atRiskVal = data.at_risk_value_formatted || '₹0';
            const leads = data.leads || [];

            const sourcesHtml = entRenderSourcesBar(data.sources);
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            let rowsHtml = '';
            leads.forEach(l => {
                const badgeClass = l.urgency === 'Critical'
                    ? 'ent-badge-danger'
                    : (l.urgency === 'High' ? 'ent-badge-warn' : 'ent-badge-neutral');
                const reengagePrompt = 'Draft follow-up for ' + (l.company_name || ('Lead #' + l.id));
                const dossierPrompt = 'Get details for lead #' + l.id;
                const leadUrl = (l.links && l.links.customer_360) ? l.links.customer_360 : copilotAppUrl('customer-360/' + l.id);

                rowsHtml += `
                    <tr>
                        <td>
                            <div style="min-width: 0;">
                                <a href="${escapeHtml(leadUrl)}" target="_blank" class="font-weight-600 text-dark" style="display: inline-flex; align-items: center; gap: 4px; text-decoration: none; font-size: 12.5px;">
                                    <span style="max-width: 185px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: inline-block;">${escapeHtml(l.company_name)}</span>
                                    <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                </a>
                                <div class="text-muted font-11 mt-0.5">
                                    <span class="ent-num">#${l.id}</span> &middot; ${escapeHtml(l.contact_name || 'No contact')}${l.city ? ` &middot; ${escapeHtml(l.city)}` : ''}
                                </div>
                                ${l.last_activity_text ? `<div class="text-muted font-10.5 mt-0.5" style="max-width: 240px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;" title="${escapeHtml(l.last_activity_text)}">${escapeHtml(l.last_activity_text)}</div>` : ''}
                            </div>
                        </td>
                        <td style="white-space: nowrap;">
                            <span class="ent-badge ${badgeClass} ent-num">${l.days_inactive}d inactive</span>
                        </td>
                        <td style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark ent-num">${escapeHtml(l.val_formatted || '₹0')}</div>
                            <div class="text-muted font-11">${escapeHtml(l.status || 'Active')}</div>
                        </td>
                        <td class="ent-hide-mobile" style="white-space: nowrap;">
                            <span class="text-secondary font-12">${escapeHtml(l.rep_name || 'Unassigned')}</span>
                        </td>
                        <td style="white-space: nowrap; text-align: right;">
                            <div class="d-inline-flex align-items-center gap-1">
                                <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(reengagePrompt)}" onclick="sendPromptFromEl(this)">
                                    Re-engage
                                </button>
                                <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(dossierPrompt)}" onclick="sendPromptFromEl(this)">
                                    Details
                                </button>
                            </div>
                        </td>
                    </tr>
                `;
            });

            if (!rowsHtml) {
                rowsHtml = `
                    <tr>
                        <td colspan="5" class="text-center py-4 text-muted font-12">
                            No inactive leads found exceeding the ${staleDays}-day threshold.
                        </td>
                    </tr>
                `;
            }

            return `
                ${sourcesHtml}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-clock"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Inactive Leads &middot; &ge; ${staleDays} Days Without Contact</div>
                                <div class="ent-card-subtitle">Active pipeline accounts with no logged calls, messages, or follow-ups.</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-warn ent-num">${displayedCount} Flagged</span>
                        </div>
                    </div>

                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Pipeline At Risk</div>
                            <div class="ent-kpi-val">${escapeHtml(atRiskVal)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Inactive Accounts</div>
                            <div class="ent-kpi-val">${totalStale}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Inactive For</div>
                            <div class="ent-kpi-val">${staleDays}+ Days</div>
                        </div>
                    </div>

                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Account</th>
                                    <th>Inactivity</th>
                                    <th>Value &amp; Stage</th>
                                    <th class="ent-hide-mobile">Owner</th>
                                    <th style="text-align: right;">Actions</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>

                    <div class="ent-card-foot">
                        <span>Showing ${displayedCount} of ${totalStale} inactive accounts</span>
                        <span>Sorted by deal priority</span>
                    </div>
                </div>
                ${footerActionsHtml}
            `;
        }

        function renderLeadActivityTimelineCard(data) {
            const leadId = data.lead_id || '';
            const companyName = data.company_name || ('Lead #' + leadId);
            const contactName = data.contact_name || 'Key Contact';
            const dealVal = data.val_formatted || '₹0';
            const rep = data.rep_name || 'Unassigned';
            const timeline = data.timeline || [];
            const counts = data.counts || {};
            const totalCount = data.total_count || timeline.length;
            const links = data.links || {};
            const customer360Url = links.customer_360 || copilotAppUrl('customer-360/' + leadId);
            const draftPrompt = 'Draft follow-up for ' + companyName;

            const sourcesHtml = entRenderSourcesBar(data.sources);
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            let itemsHtml = '';
            if (timeline.length === 0) {
                itemsHtml = `
                    <div class="py-4 text-center text-muted font-12">
                        No activity recorded yet for this lead.
                    </div>
                `;
            } else {
                timeline.forEach((item, idx) => {
                    let faIcon = 'fa-sticky-note';
                    let iconColor = '#475569';
                    if (item.category === 'whatsapp') { faIcon = 'fa-whatsapp'; iconColor = '#16a34a'; }
                    else if (item.category === 'call') { faIcon = 'fa-phone'; iconColor = '#d97706'; }
                    else if (item.category === 'email') { faIcon = 'fa-envelope'; iconColor = '#2563eb'; }
                    else if (item.category === 'quotation') { faIcon = 'fa-file-alt'; iconColor = '#4f46e5'; }
                    else if (item.category === 'stage_change') { faIcon = 'fa-exchange-alt'; iconColor = '#475569'; }

                    itemsHtml += `
                        <div class="d-flex ${idx < timeline.length - 1 ? 'mb-3' : ''} position-relative" style="padding-left: 36px;">
                            ${idx < timeline.length - 1 ? `<div style="position: absolute; left: 13px; top: 30px; bottom: -12px; width: 1px; background: #cbd5e1;"></div>` : ''}
                            <div style="position: absolute; left: 0; top: 0; width: 28px; height: 28px; border-radius: 6px; background: #ffffff; color: ${iconColor}; display: flex; align-items: center; justify-content: center; font-size: 12px; border: 1px solid #cbd5e1; z-index: 1;">
                                <i class="fa ${faIcon}"></i>
                            </div>
                            <div class="flex-grow-1 bg-white p-2.5 rounded border" style="border-color: #e2e8f0 !important; min-width: 0;">
                                <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-1">
                                    <strong class="text-dark font-12.5">${escapeHtml(item.title)}</strong>
                                    <span class="text-muted font-11 ent-num">${escapeHtml(item.relative_time || item.date_formatted)}</span>
                                </div>
                                ${item.description ? `<div class="text-secondary font-12 mb-1.5" style="line-height: 1.45; word-break: break-word;">${escapeHtml(item.description)}</div>` : ''}
                                <div class="d-flex align-items-center justify-content-between font-11 text-muted pt-1 border-top" style="border-color: #f1f5f9 !important;">
                                    <span>By <strong class="text-dark">${escapeHtml(item.author || rep)}</strong></span>
                                    <span class="ent-badge ent-badge-neutral" style="font-size: 10px; padding: 0 6px; text-transform: capitalize;">${escapeHtml(String(item.category || 'note').replace(/_/g, ' '))}</span>
                                </div>
                            </div>
                        </div>
                    `;
                });
            }

            return `
                ${sourcesHtml}
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-history"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Activity Timeline &middot; ${escapeHtml(companyName)}</div>
                                <div class="ent-card-subtitle">${escapeHtml(contactName)} &middot; <span class="ent-num font-weight-600 text-dark">${escapeHtml(dealVal)}</span></div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-neutral ent-num">${totalCount} Event${totalCount === 1 ? '' : 's'}</span>
                        </div>
                    </div>

                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">WhatsApp</div>
                            <div class="ent-kpi-val">${counts.whatsapp || 0}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Calls</div>
                            <div class="ent-kpi-val">${counts.call || 0}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quotations</div>
                            <div class="ent-kpi-val">${counts.quotation || 0}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Logged</div>
                            <div class="ent-kpi-val">${totalCount}</div>
                        </div>
                    </div>

                    <div class="ent-card-body" style="background: #f8fafc; max-height: 440px; overflow-y: auto;">
                        ${itemsHtml}
                    </div>

                    <div class="ent-card-foot">
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(draftPrompt)}" onclick="sendPromptFromEl(this)">
                                <i class="fa fa-paper-plane"></i> Draft Follow-up
                            </button>
                            <a href="${escapeHtml(customer360Url)}" target="_blank" class="ent-btn-sm">
                                Open Profile <i class="fa fa-external-link-alt font-10 text-muted"></i>
                            </a>
                        </div>
                        <span class="ent-num">Lead #${escapeHtml(leadId)}</span>
                    </div>
                </div>
                ${footerActionsHtml}
            `;
        }

        function renderUnassignedLeadsCard(data) {
            const displayedCount = data.displayed_count || (data.leads ? data.leads.length : 0);
            const totalUnassigned = data.total_unassigned_count || displayedCount;
            const totalTriageVal = data.total_triage_value_formatted || '₹0';
            const leads = data.leads || [];
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            if (!leads.length) {
                return `
                    <div class="ent-card">
                        <div class="ent-card-body text-center py-4">
                            <i class="fa fa-check-circle text-success font-24 mb-2 d-block"></i>
                            <div class="font-weight-600 text-dark font-14 mb-1">All Inbound Leads Assigned</div>
                            <p class="text-muted font-12 mb-0">No unassigned accounts are currently waiting in the queue.</p>
                        </div>
                    </div>
                    ${footerActionsHtml}
                `;
            }

            const rowsHtml = leads.map(l => {
                const heatBadge = entRenderHeatBadge(l.ai_score, l.ai_tier);
                const queueBadge = (l.days_in_queue > 5)
                    ? `<span class="ent-badge ent-badge-danger ent-num">${l.days_in_queue}d waiting</span>`
                    : `<span class="ent-badge ent-badge-neutral ent-num">${l.days_in_queue}d</span>`;
                const assignPrompt = 'Assign lead #' + l.id + ' to sales rep';
                const dossierPrompt = 'Get details for lead #' + l.id;
                const leadUrl = copilotAppUrl('customer-360/' + l.id);

                return `
                    <tr>
                        <td>
                            <div style="min-width: 0;">
                                <a href="${escapeHtml(leadUrl)}" target="_blank" class="font-weight-600 text-dark" style="display: inline-flex; align-items: center; gap: 4px; text-decoration: none; font-size: 12.5px;">
                                    <span style="max-width: 175px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: inline-block;">${escapeHtml(l.company)}</span>
                                    <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                </a>
                                <div class="text-muted font-11 mt-0.5">
                                    <span class="ent-num">#${l.id}</span> &middot; ${escapeHtml(l.contact_name || 'No contact')}
                                </div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile" style="white-space: nowrap;">
                            <span class="ent-badge ent-badge-neutral">${escapeHtml(l.source || 'Direct')}</span>
                        </td>
                        <td style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark ent-num">${escapeHtml(l.lead_value_formatted || '₹0')}</div>
                            <div class="mt-0.5">${heatBadge}</div>
                        </td>
                        <td style="white-space: nowrap;">${queueBadge}</td>
                        <td style="white-space: nowrap; text-align: right;">
                            <div class="d-inline-flex gap-1 align-items-center">
                                <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(assignPrompt)}" onclick="sendPromptFromEl(this)">
                                    Assign
                                </button>
                                <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(dossierPrompt)}" onclick="sendPromptFromEl(this)">
                                    Details
                                </button>
                            </div>
                        </td>
                    </tr>
                `;
            }).join('');

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-inbox"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Unassigned Inbound Leads</div>
                                <div class="ent-card-subtitle">Incoming accounts awaiting owner assignment across your workspace.</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-info ent-num">${totalUnassigned} Unassigned</span>
                        </div>
                    </div>

                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Queue Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(totalTriageVal)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Awaiting Assignment</div>
                            <div class="ent-kpi-val">${totalUnassigned}</div>
                        </div>
                    </div>

                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Account</th>
                                    <th class="ent-hide-mobile">Source</th>
                                    <th>Value &amp; Score</th>
                                    <th>Queue Age</th>
                                    <th style="text-align: right;">Actions</th>
                                </tr>
                            </thead>
                            <tbody>${rowsHtml}</tbody>
                        </table>
                    </div>

                    <div class="ent-card-foot">
                        <span>Showing ${displayedCount} of ${totalUnassigned} unassigned leads</span>
                        <span>Ordered by age and score</span>
                    </div>
                </div>
                ${footerActionsHtml}
            `;
        }

        function renderLeadsBySourceCard(data) {
            const targetSource = data.target_source || null;
            const targetInfo = data.target_channel_info || null;
            const totalLeads = data.total_leads || 0;
            const totalPipelineFormatted = data.total_pipeline_formatted || '₹0';
            const channels = data.channels || [];
            const leads = data.leads || [];
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            if (targetSource && leads.length > 0) {
                const leadRowsHtml = leads.map(l => {
                    const heatBadge = entRenderHeatBadge(l.ai_score, l.ai_tier);
                    const repBadge = l.assigned_rep && l.assigned_rep !== 'Unassigned'
                        ? `<span class="text-secondary font-11.5">${escapeHtml(l.assigned_rep)}</span>`
                        : `<span class="ent-badge ent-badge-warn">Unassigned</span>`;
                    const dossierPrompt = 'Get details for lead #' + l.id;
                    const leadUrl = copilotAppUrl('customer-360/' + l.id);

                    return `
                        <tr>
                            <td>
                                <a href="${escapeHtml(leadUrl)}" target="_blank" class="font-weight-600 text-dark" style="display: inline-flex; align-items: center; gap: 4px; text-decoration: none; font-size: 12.5px;">
                                    <span style="max-width: 170px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: inline-block;">${escapeHtml(l.company)}</span>
                                    <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                </a>
                                <div class="text-muted font-11 mt-0.5"><span class="ent-num">#${l.id}</span> &middot; ${escapeHtml(l.contact_name || 'Contact')}</div>
                            </td>
                            <td class="ent-hide-mobile">
                                <div class="font-11.5 text-dark ent-num">${escapeHtml(l.mobile || '—')}</div>
                                ${l.email ? `<div class="font-11 text-muted text-truncate" style="max-width: 150px;">${escapeHtml(l.email)}</div>` : ''}
                            </td>
                            <td style="white-space: nowrap;">
                                <div class="font-weight-600 text-dark ent-num">${escapeHtml(l.lead_value_formatted || '₹0')}</div>
                                <div class="mt-0.5">${heatBadge}</div>
                            </td>
                            <td>
                                <div class="font-11.5 text-dark">${escapeHtml(l.status || 'New')}</div>
                                <div class="mt-0.5">${repBadge}</div>
                            </td>
                            <td style="white-space: nowrap; text-align: right;">
                                <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(dossierPrompt)}" onclick="sendPromptFromEl(this)">
                                    Details
                                </button>
                            </td>
                        </tr>
                    `;
                }).join('');

                return `
                    <div class="ent-card">
                        <div class="ent-card-head">
                            <div class="ent-card-head-main">
                                <div class="ent-icon-box"><i class="fa fa-filter"></i></div>
                                <div style="min-width: 0;">
                                    <div class="ent-card-title">${escapeHtml(targetSource)} &middot; Lead Channel</div>
                                    <div class="ent-card-subtitle">Active accounts acquired via ${escapeHtml(targetSource)}.</div>
                                </div>
                            </div>
                            <div class="ent-card-head-actions">
                                <button type="button" class="ent-btn-sm" data-prompt="Breakdown leads by source" onclick="sendPromptFromEl(this)">
                                    &larr; All Channels
                                </button>
                            </div>
                        </div>

                        <div class="ent-kpi-strip">
                            <div class="ent-kpi">
                                <div class="ent-kpi-label">Channel Leads</div>
                                <div class="ent-kpi-val">${targetInfo ? targetInfo.leads_count : leads.length}</div>
                            </div>
                            <div class="ent-kpi">
                                <div class="ent-kpi-label">Quotation Pipeline</div>
                                <div class="ent-kpi-val">${targetInfo ? escapeHtml(targetInfo.quote_val_formatted) : '—'}</div>
                            </div>
                        </div>

                        <div class="ent-table-wrap">
                            <table class="ent-table">
                                <thead>
                                    <tr>
                                        <th>Account</th>
                                        <th class="ent-hide-mobile">Contact</th>
                                        <th>Value &amp; Score</th>
                                        <th>Stage &amp; Owner</th>
                                        <th style="text-align: right;">Action</th>
                                    </tr>
                                </thead>
                                <tbody>${leadRowsHtml}</tbody>
                            </table>
                        </div>

                        <div class="ent-card-foot">
                            <span>Showing top ${leads.length} accounts from ${escapeHtml(targetSource)}</span>
                            <span>Filtered channel report</span>
                        </div>
                    </div>
                    ${footerActionsHtml}
                `;
            }

            const channelRowsHtml = channels.map((c, idx) => {
                const sharePercent = c.share_percentage || 0;
                const wonCell = c.won_count > 0
                    ? `<span class="ent-badge ent-badge-success ent-num">${c.won_count} Won (${c.conversion_rate}%)</span>`
                    : `<span class="text-muted font-11.5">0</span>`;
                const hotCell = c.hot_count > 0
                    ? `<span class="ent-badge ent-badge-danger ent-num">${c.hot_count} Hot</span>`
                    : `<span class="text-muted font-11.5">—</span>`;
                const drillPrompt = 'Show ' + c.name + ' leads';

                return `
                    <tr>
                        <td>
                            <div class="font-weight-600 text-dark font-12.5">${escapeHtml(c.name)}</div>
                            <div class="text-muted font-11">Rank #${idx + 1}${c.unassigned_count > 0 ? ` &middot; <span class="text-danger ent-num">${c.unassigned_count} unassigned</span>` : ''}</div>
                        </td>
                        <td>
                            <div class="font-weight-600 text-dark ent-num font-12.5">${c.leads_count} <span class="text-muted font-11 font-weight-normal">(${sharePercent}%)</span></div>
                            <div class="progress mt-1" style="height: 4px; width: 76px; background: #e2e8f0; border-radius: 2px;">
                                <div class="progress-bar" style="width: ${Math.min(100, Math.max(4, sharePercent))}%; background: #4f46e5; border-radius: 2px;"></div>
                            </div>
                        </td>
                        <td class="ent-hide-mobile">${wonCell}</td>
                        <td class="ent-hide-mobile">${hotCell}</td>
                        <td style="white-space: nowrap;">
                            <div class="font-weight-600 text-dark ent-num">${escapeHtml(c.quote_val_formatted || '₹0')}</div>
                            <div class="text-muted font-11 ent-num">${c.quote_count || 0} quote${Number(c.quote_count) === 1 ? '' : 's'}</div>
                        </td>
                        <td style="white-space: nowrap; text-align: right;">
                            <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(drillPrompt)}" onclick="sendPromptFromEl(this)">
                                View Leads
                            </button>
                        </td>
                    </tr>
                `;
            }).join('');

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-chart-bar"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">Leads by Source</div>
                                <div class="ent-card-subtitle">Lead counts, won deals, and quote value from each source.</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-neutral ent-num">${channels.length} Channel${channels.length === 1 ? '' : 's'}</span>
                        </div>
                    </div>

                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Quotation Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(totalPipelineFormatted)}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Total Leads</div>
                            <div class="ent-kpi-val">${totalLeads}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Active Channels</div>
                            <div class="ent-kpi-val">${channels.length}</div>
                        </div>
                    </div>

                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Source</th>
                                    <th>Volume</th>
                                    <th class="ent-hide-mobile">Won</th>
                                    <th class="ent-hide-mobile">Hot</th>
                                    <th>Pipeline</th>
                                    <th style="text-align: right;">Action</th>
                                </tr>
                            </thead>
                            <tbody>${channelRowsHtml}</tbody>
                        </table>
                    </div>

                    <div class="ent-card-foot">
                        <span>Aggregated across ${channels.length} inbound sources</span>
                        <span>Select View Leads to inspect accounts</span>
                    </div>
                </div>
                ${footerActionsHtml}
            `;
        }

        function renderLeadHeatScoreCard(data) {
            const leadId = data.lead_id || '';
            const company = data.company || ('Lead #' + leadId);
            const contactName = data.contact_name || 'Key Contact';
            const status = data.status || 'Active';
            const leadValFormatted = data.lead_value_formatted || '₹0';
            const aiScore = parseInt(data.ai_score, 10) || 50;
            const aiTier = (data.ai_tier || 'WARM').toUpperCase();
            const winProb = parseInt(data.win_probability, 10) || 50;
            const rep = data.assigned_rep || 'Unassigned';
            const source = data.source || 'Direct';
            const factors = data.factors || [];
            const nextBestAction = data.next_best_action || 'Schedule follow-up touchpoint with the decision maker.';

            const heatBadge = entRenderHeatBadge(aiScore, aiTier);
            const barColor = aiTier === 'HOT' ? '#dc2626' : (aiTier === 'WARM' ? '#d97706' : '#4f46e5');
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            const dossierPrompt = 'Get details for lead #' + leadId;
            const timelinePrompt = 'Show activity history for lead #' + leadId;
            const draftPrompt = 'Draft follow-up for ' + company;

            const factorRowsHtml = factors.map(f => {
                const pts = parseInt(f.points, 10) || 0;
                const badgeClass = pts > 0 ? 'ent-badge-success' : (pts < 0 ? 'ent-badge-danger' : 'ent-badge-neutral');
                const sign = pts > 0 ? `+${pts}` : `${pts}`;

                return `
                    <tr>
                        <td style="white-space: nowrap;">
                            <span class="font-weight-600 text-dark">${escapeHtml(f.category)}</span>
                        </td>
                        <td style="white-space: nowrap;">
                            <span class="ent-badge ${badgeClass} ent-num">${sign} pts</span>
                        </td>
                        <td>
                            <span class="text-secondary font-12">${escapeHtml(f.reason)}</span>
                        </td>
                    </tr>
                `;
            }).join('');

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-tachometer-alt"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${escapeHtml(company)}</div>
                                <div class="ent-card-subtitle">${escapeHtml(contactName)} &middot; ${escapeHtml(source)} &middot; ${escapeHtml(rep)}</div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            ${heatBadge}
                            <span class="ent-badge ent-badge-neutral">${escapeHtml(status)}</span>
                        </div>
                    </div>

                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Lead Score</div>
                            <div class="ent-kpi-val">${aiScore} <span class="font-12 text-muted font-weight-normal">/ 100</span></div>
                            <div class="progress mt-1.5" style="height: 4px; background: #e2e8f0; border-radius: 2px;">
                                <div class="progress-bar" style="width: ${Math.min(100, Math.max(0, aiScore))}%; background: ${barColor}; border-radius: 2px;"></div>
                            </div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Win Likelihood</div>
                            <div class="ent-kpi-val">${winProb}%</div>
                            <div class="ent-kpi-sub">Based on activity &amp; stage</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Deal Value</div>
                            <div class="ent-kpi-val">${escapeHtml(leadValFormatted)}</div>
                            <div class="ent-kpi-sub ent-num">Lead #${escapeHtml(leadId)}</div>
                        </div>
                    </div>

                    <div class="ent-table-wrap">
                        <table class="ent-table">
                            <thead>
                                <tr>
                                    <th>Scoring Signal</th>
                                    <th>Impact</th>
                                    <th>Observation</th>
                                </tr>
                            </thead>
                            <tbody>${factorRowsHtml}</tbody>
                        </table>
                    </div>

                    <div class="ent-card-body">
                        <div class="ent-note-panel">
                            <strong class="text-dark">Recommended action:</strong> ${escapeHtml(nextBestAction)}
                        </div>
                    </div>

                    <div class="ent-card-foot">
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(draftPrompt)}" onclick="sendPromptFromEl(this)">
                                <i class="fa fa-paper-plane"></i> Draft Follow-up
                            </button>
                            <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(dossierPrompt)}" onclick="sendPromptFromEl(this)">
                                View Details
                            </button>
                            <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(timelinePrompt)}" onclick="sendPromptFromEl(this)">
                                Activity Log
                            </button>
                        </div>
                        <span>${factors.length} signals evaluated</span>
                    </div>
                </div>
                ${footerActionsHtml}
            `;
        }

        function renderDuplicateLeadsCard(data) {
            const isTargeted = Boolean(data.is_targeted);
            const targetType = data.target_type || '';
            const targetVal = data.target_value || '';
            const totalClusters = parseInt(data.total_clusters, 10) || 0;
            const totalLeads = parseInt(data.total_conflicting_leads, 10) || 0;
            const totalPipelineFormatted = data.total_at_risk_formatted || '₹0';
            const clusters = data.clusters || [];
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            if (isTargeted && totalClusters === 0) {
                const createPrompt = 'Create a new lead for ' + targetVal;
                return `
                    <div class="ent-card">
                        <div class="ent-card-head">
                            <div class="ent-card-head-main">
                                <div class="ent-icon-box"><i class="fa fa-check text-success"></i></div>
                                <div style="min-width: 0;">
                                    <div class="ent-card-title">No Duplicate Records Found</div>
                                    <div class="ent-card-subtitle">Checked "${escapeHtml(targetVal)}" (${escapeHtml(targetType)}) across workspace accounts.</div>
                                </div>
                            </div>
                            <span class="ent-badge ent-badge-success">Clear</span>
                        </div>
                        <div class="ent-card-body text-center py-4">
                            <p class="text-secondary font-12 mb-3" style="max-width: 460px; margin: 0 auto;">
                                No existing lead in your CRM matches <strong>${escapeHtml(targetVal)}</strong>. You can register this account without creating a duplicate.
                            </p>
                            <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(createPrompt)}" onclick="sendPromptFromEl(this)">
                                <i class="fa fa-plus"></i> Create Lead for ${escapeHtml(targetVal)}
                            </button>
                        </div>
                    </div>
                    ${footerActionsHtml}
                `;
            }

            let clusterCardsHtml = '';
            clusters.forEach((c) => {
                let leadRowsHtml = '';
                (c.leads || []).forEach(lead => {
                    const isCanonical = Boolean(lead.is_canonical);
                    const roleBadge = isCanonical
                        ? '<span class="ent-badge ent-badge-success">Primary</span>'
                        : '<span class="ent-badge ent-badge-warn">Duplicate</span>';
                    const dossierPrompt = 'Get details for lead #' + lead.lead_id;
                    const profileUrl = copilotAppUrl('customer-360/' + lead.lead_id);

                    leadRowsHtml += `
                        <tr>
                            <td style="white-space: nowrap;">
                                <div class="mb-1">${roleBadge}</div>
                                <a href="${escapeHtml(profileUrl)}" target="_blank" class="font-weight-600 text-dark ent-num" style="text-decoration: none;">
                                    #${lead.lead_id} <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                </a>
                            </td>
                            <td>
                                <div class="font-weight-600 text-dark">${escapeHtml(lead.company)}</div>
                                <div class="text-muted font-11">${escapeHtml(lead.contact_name || 'No contact')} &middot; ${escapeHtml(lead.status || 'New')}</div>
                            </td>
                            <td class="ent-hide-mobile" style="white-space: nowrap;">
                                <div class="ent-num font-12">${escapeHtml(lead.mobile || '—')}</div>
                                ${lead.gst && lead.gst !== 'N/A' ? `<div class="text-muted font-11 ent-num">GST: ${escapeHtml(lead.gst)}</div>` : ''}
                            </td>
                            <td style="white-space: nowrap; text-align: right;">
                                <div class="font-weight-600 text-dark ent-num">${escapeHtml(lead.lead_value_formatted || '₹0')}</div>
                                <div class="text-muted font-11 mb-1">${escapeHtml(lead.assigned_rep || 'Unassigned')}</div>
                                <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(dossierPrompt)}" onclick="sendPromptFromEl(this)">
                                    Details
                                </button>
                            </td>
                        </tr>
                    `;
                });

                const canonicalPrompt = 'Get details for lead #' + c.canonical_lead_id;
                const dupCandidate = (c.leads || []).find(l => !l.is_canonical && Number(l.lead_id) !== Number(c.canonical_lead_id));
                const mergePrompt = dupCandidate
                    ? ('Merge duplicate lead #' + dupCandidate.lead_id + ' into lead #' + c.canonical_lead_id)
                    : ('Merge duplicate leads into lead #' + c.canonical_lead_id);

                clusterCardsHtml += `
                    <div class="mb-3 rounded border overflow-hidden" style="border-color: #e2e8f0 !important; background: #ffffff;">
                        <div class="px-3 py-2 bg-light border-bottom d-flex align-items-center justify-content-between flex-wrap gap-2">
                            <div class="d-flex align-items-center flex-wrap gap-2">
                                <span class="ent-badge ent-badge-neutral ent-num">${escapeHtml(c.match_type)}: ${escapeHtml(c.match_value)}</span>
                                <strong class="text-dark font-12.5">${escapeHtml(c.canonical_company)}</strong>
                            </div>
                            <div class="d-flex align-items-center gap-2 font-11.5">
                                <span class="text-muted ent-num">${escapeHtml(c.lead_count)} records</span>
                                <span class="ent-badge ent-badge-warn ent-num">${escapeHtml(c.total_pipeline_formatted)}</span>
                            </div>
                        </div>

                        <div class="ent-table-wrap">
                            <table class="ent-table">
                                <thead>
                                    <tr>
                                        <th>Role &amp; ID</th>
                                        <th>Account &amp; Stage</th>
                                        <th class="ent-hide-mobile">Phone &amp; GSTIN</th>
                                        <th style="text-align: right;">Value &amp; Owner</th>
                                    </tr>
                                </thead>
                                <tbody>${leadRowsHtml}</tbody>
                            </table>
                        </div>

                        <div class="px-3 py-2 bg-light border-top d-flex align-items-center justify-content-between flex-wrap gap-2 font-11.5">
                            <div class="text-secondary flex-grow-1">
                                <strong class="text-dark">Suggested step:</strong> ${escapeHtml(c.recommendation)}
                            </div>
                            <div class="d-flex align-items-center flex-wrap gap-1 flex-shrink-0">
                                <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml(canonicalPrompt)}" onclick="sendPromptFromEl(this)">
                                    View #${c.canonical_lead_id}
                                </button>
                                <button type="button" class="ent-btn-sm is-primary" data-prompt="${escapeHtml(mergePrompt)}" onclick="sendPromptFromEl(this)">
                                    <i class="fa fa-compress font-10"></i> Merge into #${c.canonical_lead_id}
                                </button>
                            </div>
                        </div>
                    </div>
                `;
            });

            return `
                <div class="ent-card">
                    <div class="ent-card-head">
                        <div class="ent-card-head-main">
                            <div class="ent-icon-box"><i class="fa fa-clone"></i></div>
                            <div style="min-width: 0;">
                                <div class="ent-card-title">${isTargeted ? 'Duplicate Check' : 'Duplicate Account Review'}</div>
                                <div class="ent-card-subtitle">
                                    ${isTargeted ? `Matches found for "${escapeHtml(targetVal)}"` : 'Matched across normalized phone numbers, GSTIN, and company names.'}
                                </div>
                            </div>
                        </div>
                        <div class="ent-card-head-actions">
                            <span class="ent-badge ent-badge-warn ent-num">${totalClusters} Group${totalClusters === 1 ? '' : 's'}</span>
                        </div>
                    </div>

                    <div class="ent-kpi-strip">
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Duplicate Groups</div>
                            <div class="ent-kpi-val">${totalClusters}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Matching Records</div>
                            <div class="ent-kpi-val">${totalLeads}</div>
                        </div>
                        <div class="ent-kpi">
                            <div class="ent-kpi-label">Combined Pipeline</div>
                            <div class="ent-kpi-val">${escapeHtml(totalPipelineFormatted)}</div>
                        </div>
                    </div>

                    <div class="ent-card-body">
                        ${clusterCardsHtml || '<div class="text-center py-3 text-muted font-12">No duplicate clusters detected.</div>'}
                    </div>

                    <div class="ent-card-foot">
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            <button type="button" class="ent-btn-sm" data-prompt="Find potential duplicate leads in the system" onclick="sendPromptFromEl(this)">
                                <i class="fa fa-sync-alt"></i> Re-scan All
                            </button>
                            <button type="button" class="ent-btn-sm" data-prompt="Show all unassigned inbound leads" onclick="sendPromptFromEl(this)">
                                View Unassigned Leads
                            </button>
                        </div>
                        <span>Matched on phone, GSTIN &amp; company</span>
                    </div>
                </div>
                ${footerActionsHtml}
            `;
        }

        function formatCopilotINR(num) {
            const val = parseFloat(num) || 0;
            if (val >= 10000000) {
                const cr = val / 10000000;
                return '₹' + (cr === Math.floor(cr) ? Math.floor(cr) : cr.toFixed(2)) + ' Cr';
            }
            if (val >= 100000) {
                const l = val / 100000;
                return '₹' + (l === Math.floor(l) ? Math.floor(l) : l.toFixed(2)) + 'L';
            }
            return '₹' + Math.round(val).toLocaleString('en-IN');
        }

        function renderActionConfirmationCard(data) {
            const cardId = 'actionCard_' + Math.random().toString(36).substr(2, 9);
            const actionName = data.action_name || 'create-lead';
            const entityId = parseInt(data.entity_id, 10) || 0;
            const token = data.token || '';
            const nonce = data.nonce || (data.params ? data.params.nonce : '') || '';
            const paramsJson = JSON.stringify(data.params || {});

            const company = data.company || (data.params ? data.params.company : '') || '';
            const contact = data.contact_name || (data.params ? data.params.name : '') || company;
            const mobile = (data.mobile !== undefined ? data.mobile : (data.params ? data.params.mobile : '')) || '';
            const email = (data.email !== undefined ? data.email : (data.params ? data.params.email : '')) || '';
            const city = (data.city !== undefined ? data.city : (data.params ? data.params.city : '')) || '';
            const gst = (data.gst !== undefined ? data.gst : (data.params ? data.params.gst : '')) || '';
            const leadVal = data.lead_value !== undefined ? data.lead_value : (data.params ? data.params.lead_value : 0);
            const leadValFormatted = data.lead_value_formatted || (data.params ? data.params.lead_value_formatted : '₹0') || '₹0';
            const sourceName = data.source_name || (data.params ? data.params.source_name : 'Direct Inbound') || 'Direct Inbound';
            const note = data.note !== undefined ? data.note : (data.params ? data.params.note : '');

            let title = data.title || 'Confirm Changes';
            let subtitle = 'Review or edit the details below before saving to your CRM.';
            let headerIcon = 'fa-check-square';
            let preflightHtml = '';
            let detailsHtml = '';
            let confirmBtnLabel = 'Save & Confirm';
            let confirmBtnIcon = 'fa-check';
            let tableAuditNote = 'Adds the new lead and updates the activity timeline.';

            if (actionName === 'update-lead-status') {
                const currentStage = data.current_stage || (data.params ? data.params.old_stage : '') || 'Current Stage';
                const proposedStage = data.proposed_stage || (data.params ? data.params.new_stage : '') || 'New Lead';
                const stagesList = Array.isArray(data.allowed_stages) && data.allowed_stages.length
                    ? data.allowed_stages
                    : ['New Lead', 'Contacted', 'Follow-up', 'Meeting', 'Quotation Sent', 'Negotiation', 'Won', 'Lost', 'Disqualified'];
                title = data.title || `Update Stage for #${entityId}`;
                subtitle = 'Select the new pipeline stage and add an optional note.';
                headerIcon = 'fa-exchange-alt';
                confirmBtnLabel = `Move to ${escapeHtml(proposedStage)}`;
                tableAuditNote = 'Updates the lead stage and records this change on the timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Account</span>
                            <div class="font-weight-bold text-dark font-14">${escapeHtml(company || 'Lead #' + entityId)} <span class="badge badge-light border text-muted ml-1 font-10">#${entityId}</span></div>
                            <div class="text-muted font-11 mt-0.5">${escapeHtml(contact || '')} ${leadValFormatted && leadValFormatted !== '₹0' ? ' &bull; ' + escapeHtml(leadValFormatted) : ''}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Current Stage</span>
                            <span class="badge badge-soft-secondary font-12 px-2.5 py-1 border mt-0.5">${escapeHtml(currentStage)}</span>
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_new_stage">New Pipeline Stage</label>
                            <select id="${cardId}_new_stage" class="copilot-inline-select" data-param-key="new_stage" onchange="syncCopilotStageLabel('${cardId}', this.value)">
                                ${stagesList.map(st => `
                                    <option value="${escapeHtml(st)}" ${st === proposedStage ? 'selected' : ''}>${escapeHtml(st)}${st.toLowerCase() === currentStage.toLowerCase() ? ' (Current)' : ''}</option>
                                `).join('')}
                            </select>
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_stage_note">Timeline Note (Optional)</label>
                            <input id="${cardId}_stage_note" type="text" class="copilot-inline-input" data-param-key="note" value="${escapeHtml(note || '')}" placeholder="Reason or quick context...">
                        </div>
                    </div>
                `;

            } else if (actionName === 'update-lead-details') {
                const fieldKey = data.field_key || (data.params ? data.params.field : 'mobile');
                const fieldLabel = data.field_label || (data.params ? data.params.field_label : 'Field');
                const currentVal = data.current_value || (data.params ? data.params.old_value : '(Not set)') || '(Not set)';
                const proposedVal = data.proposed_value !== undefined ? data.proposed_value : (data.params ? data.params.new_value : '');
                const isMultiline = ['note', 'description', 'address'].includes(fieldKey);

                title = data.title || `Update ${fieldLabel}`;
                subtitle = 'Double-check or fine-tune the new value before saving.';
                headerIcon = 'fa-edit';
                confirmBtnLabel = `Save ${escapeHtml(fieldLabel)}`;
                tableAuditNote = 'Updates the lead record and logs the change on the timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Account</span>
                            <div class="font-weight-bold text-dark font-14">${escapeHtml(company || 'Lead #' + entityId)} <span class="badge badge-light border text-muted ml-1 font-10">#${entityId}</span></div>
                            <div class="text-muted font-11 mt-0.5">${escapeHtml(contact || '')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Current ${escapeHtml(fieldLabel)}</span>
                            <div class="copilot-inline-static text-muted">${escapeHtml(currentVal)}</div>
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_new_value">New ${escapeHtml(fieldLabel)}</label>
                            ${isMultiline ? `
                                <textarea id="${cardId}_new_value" rows="2" class="copilot-inline-textarea" data-param-key="new_value" placeholder="Enter updated value...">${escapeHtml(proposedVal)}</textarea>
                            ` : `
                                <input id="${cardId}_new_value" type="text" class="copilot-inline-input" data-param-key="new_value" value="${escapeHtml(proposedVal)}" placeholder="Enter updated value...">
                            `}
                        </div>
                    </div>
                `;

            } else if (actionName === 'assign-lead-to-rep') {
                const currentRep = data.current_rep_name || (data.params ? data.params.old_rep_name : 'Unassigned') || 'Unassigned';
                const proposedRepId = parseInt(data.proposed_rep_id || (data.params ? data.params.rep_id : 0), 10);
                const proposedRep = data.proposed_rep_name || (data.params ? data.params.rep_name : 'Sales Rep') || 'Sales Rep';
                const currentRepId = parseInt(data.current_rep_id || 0, 10);
                const reps = Array.isArray(data.available_reps) && data.available_reps.length
                    ? data.available_reps
                    : [{ id: proposedRepId, fullname: proposedRep }];

                title = data.title || `Assign Lead #${entityId}`;
                subtitle = 'Choose who should own this account moving forward.';
                headerIcon = 'fa-user-plus';
                confirmBtnLabel = `Assign to ${escapeHtml(proposedRep)}`;
                confirmBtnIcon = 'fa-user-plus';
                tableAuditNote = 'Updates account ownership and records the transfer on the timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Account</span>
                            <div class="font-weight-bold text-dark font-14">${escapeHtml(company || 'Lead #' + entityId)} <span class="badge badge-light border text-muted ml-1 font-10">#${entityId}</span></div>
                            <div class="text-muted font-11 mt-0.5">${escapeHtml(contact || '')} ${leadValFormatted && leadValFormatted !== '₹0' ? ' &bull; ' + escapeHtml(leadValFormatted) : ''}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Current Owner</span>
                            <div class="copilot-inline-static text-secondary"><i class="fa fa-user mr-1"></i> ${escapeHtml(currentRep)}</div>
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_rep_id">New Lead Owner</label>
                            <select id="${cardId}_rep_id" class="copilot-inline-select" data-param-key="rep_id" onchange="syncCopilotRepSelect('${cardId}', this)">
                                ${reps.map(r => `
                                    <option value="${r.id}" data-rep-name="${escapeHtml(r.fullname)}" ${parseInt(r.id, 10) === proposedRepId ? 'selected' : ''}>${escapeHtml(r.fullname)}${parseInt(r.id, 10) === currentRepId ? ' (Current)' : ''}</option>
                                `).join('')}
                            </select>
                        </div>
                    </div>
                `;

            } else if (actionName === 'bulk-reassign-stale-leads') {
                const toRep = data.to_rep_name || (data.params ? data.params.to_rep_name : 'Representative');
                const toRepId = parseInt(data.to_rep_id || (data.params ? data.params.to_rep_id : entityId), 10);
                const fromRep = data.from_rep_name || (data.params ? data.params.from_rep_name : 'All Active Queues');
                const staleDays = data.stale_days || (data.params ? data.params.stale_days : 3);
                const totalPipeline = data.total_pipeline_formatted || (data.params ? data.params.total_pipeline_formatted : '₹0');
                const previewLeads = data.preview_leads || [];
                const leadCount = previewLeads.length > 0 ? previewLeads.length : (data.lead_count || (data.params && data.params.lead_ids ? data.params.lead_ids.length : 0));

                title = data.title || `Bulk Reassign ${leadCount} Uncontacted Leads`;
                subtitle = `Uncheck any lead you want to leave untouched before transferring to ${toRep}.`;
                headerIcon = 'fa-users';
                confirmBtnLabel = `Reassign ${leadCount} Leads to ${escapeHtml(toRep)}`;
                confirmBtnIcon = 'fa-users';
                tableAuditNote = `Transfers selected leads to ${escapeHtml(toRep)} and logs an ownership note on each lead.`;

                preflightHtml = `
                    <div class="copilot-notice-banner is-info">
                        <span><i class="fa fa-clock mr-1.5"></i> Leads with no recorded contact for <strong>${staleDays}+ days</strong> (from ${escapeHtml(fromRep)}).</span>
                        <span class="font-weight-bold" id="${cardId}_selectedSummary">${leadCount} selected &bull; ${escapeHtml(totalPipeline)}</span>
                    </div>
                `;

                let rowsHtml = '';
                if (previewLeads.length > 0) {
                    rowsHtml = previewLeads.map(l => `
                        <label class="copilot-bulk-row mb-0">
                            <span class="copilot-bulk-row-main">
                                <input type="checkbox" class="mt-1 copilot-bulk-cb" data-card-id="${escapeHtml(cardId)}" data-to-rep="${escapeHtml(toRep)}" data-lead-id="${escapeHtml(l.id)}" data-lead-val="${parseFloat(l.lead_value) || 0}" checked onchange="syncBulkReassignSelection(this.dataset.cardId, this.dataset.toRep)">
                                <span style="min-width: 0;">
                                    <span class="d-block font-weight-bold text-dark font-12" style="word-break: break-word;">
                                        #${escapeHtml(l.id)} &mdash; ${escapeHtml(l.company || 'Unnamed Account')}
                                    </span>
                                    <span class="d-block text-muted font-11">
                                        Stage: ${escapeHtml(l.status || 'New Lead')} &bull; Owner: ${escapeHtml(l.current_rep || 'Unassigned')}
                                    </span>
                                </span>
                            </span>
                            <span class="copilot-bulk-row-meta">
                                <span class="badge badge-light border font-10 text-muted">${escapeHtml(l.days_inactive)}d quiet</span>
                                <span class="font-weight-bold text-success font-12">${escapeHtml(l.value || '₹0')}</span>
                            </span>
                        </label>
                    `).join('');
                }

                detailsHtml = `
                    <div class="d-flex align-items-center justify-content-between flex-wrap mb-2" style="gap: 8px;">
                        <div class="font-12 font-weight-600 text-dark">
                            Assigning to: <span class="badge badge-soft-primary px-2 py-1 font-11 ml-1">${escapeHtml(toRep)}</span>
                        </div>
                        ${previewLeads.length > 0 ? `
                            <label class="mb-0 font-11 text-primary font-weight-600 d-inline-flex align-items-center" style="cursor: pointer; gap: 5px;">
                                <input type="checkbox" id="${escapeHtml(cardId)}_selectAll" data-card-id="${escapeHtml(cardId)}" data-to-rep="${escapeHtml(toRep)}" checked onchange="toggleAllBulkReassign(this.dataset.cardId, this.checked, this.dataset.toRep)"> Select / Deselect All (${previewLeads.length})
                            </label>
                        ` : ''}
                    </div>
                    ${previewLeads.length > 0 ? `<div class="copilot-bulk-list">${rowsHtml}</div>` : ''}
                `;

            } else if (actionName === 'add-lead-activity') {
                const activityType = data.activity_type || (data.params ? data.params.activity_type : 'note') || 'note';
                const actTitle = data.activity_title || (data.params ? data.params.title : '') || '';
                const actDesc = data.activity_description || (data.params ? data.params.description : '') || actTitle;
                const sentiment = data.detected_sentiment || (data.params ? data.params.detected_sentiment : 'neutral') || 'neutral';
                const nextAction = data.recommended_next_action || (data.params ? data.params.recommended_next_action : 'Maintain standard follow-up cadence.') || '';
                const followUpDays = data.suggested_follow_up_days || (data.params ? data.params.suggested_follow_up_days : 3) || 3;
                const typeCap = activityType.charAt(0).toUpperCase() + activityType.slice(1);

                const channels = [
                    { key: 'call', label: 'Call', icon: 'fa-phone' },
                    { key: 'meeting', label: 'Meeting', icon: 'fa-handshake' },
                    { key: 'email', label: 'Email', icon: 'fa-envelope' },
                    { key: 'whatsapp', label: 'WhatsApp', icon: 'fa-whatsapp' },
                    { key: 'note', label: 'Note', icon: 'fa-sticky-note' }
                ];

                let sentimentBadge = '<span class="badge badge-soft-info font-11 px-2 py-0.5">Neutral Tone</span>';
                if (sentiment === 'positive') {
                    sentimentBadge = '<span class="badge badge-soft-success font-11 px-2 py-0.5" style="background:#ecfdf5;color:#059669;border:1px solid #a7f3d0;">Positive Interest</span>';
                } else if (sentiment === 'hesitant') {
                    sentimentBadge = '<span class="badge badge-soft-warning font-11 px-2 py-0.5" style="background:#fffbeb;color:#d97706;border:1px solid #fde68a;">Needs Follow-up</span>';
                } else if (sentiment === 'negative') {
                    sentimentBadge = '<span class="badge badge-soft-danger font-11 px-2 py-0.5" style="background:#fef2f2;color:#dc2626;border:1px solid #fecaca;">At Risk</span>';
                }

                title = data.title || `Log Activity for #${escapeHtml(entityId)}`;
                subtitle = 'Choose the channel and edit your note before saving to the timeline.';
                headerIcon = 'fa-comment-dots';
                confirmBtnLabel = `Log ${escapeHtml(typeCap)} Activity`;
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Adds this entry to the customer timeline and marks the lead as recently contacted.';

                preflightHtml = `
                    <div class="copilot-notice-banner is-info">
                        <span><i class="fa fa-lightbulb mr-1.5"></i> Suggested next step: <strong>${escapeHtml(nextAction)}</strong></span>
                        <div class="d-flex align-items-center" style="gap: 6px;">
                            ${sentimentBadge}
                            <span class="badge badge-light border text-dark font-10">Follow up in ${followUpDays}d</span>
                        </div>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account</span>
                            <div class="font-weight-bold text-dark font-14">${escapeHtml(company || 'Lead #' + entityId)} <span class="badge badge-light border text-muted ml-1 font-10">#${entityId}</span></div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Primary Contact</span>
                            <div class="copilot-inline-static">${escapeHtml(contact || 'Not set')}</div>
                        </div>
                        <div class="col-12 mb-3">
                            <span class="copilot-action-field-label">Channel</span>
                            <input type="hidden" id="${cardId}_activity_type" data-param-key="activity_type" value="${escapeHtml(activityType)}">
                            <div class="copilot-channel-pills">
                                ${channels.map(ch => `
                                    <button type="button" class="copilot-channel-pill ${ch.key === activityType ? 'active' : ''}" onclick="selectActivityChannel('${cardId}', '${ch.key}', '${ch.label}', this)">
                                        <i class="fa ${ch.icon}"></i> ${ch.label}
                                    </button>
                                `).join('')}
                            </div>
                        </div>
                        <div class="col-12 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_act_title">Headline / Subject</label>
                            <input id="${cardId}_act_title" type="text" class="copilot-inline-input" data-param-key="title" value="${escapeHtml(actTitle)}" placeholder="Brief summary of call or meeting...">
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_act_desc">Detailed Notes</label>
                            <textarea id="${cardId}_act_desc" rows="2" class="copilot-inline-textarea" data-param-key="description" placeholder="Additional discussion points or next steps...">${escapeHtml(actDesc)}</textarea>
                        </div>
                    </div>
                `;

            } else if (actionName === 'archive-cold-lead') {
                const currentStage = data.current_stage || (data.params ? data.params.old_stage : 'Active') || 'Active';
                const currentTier = data.current_tier || 'COLD';
                const targetStatus = data.target_status || (data.params ? data.params.target_status : 'Lost') || 'Lost';
                const reason = data.reason || (data.params ? data.params.reason : 'No response after multiple follow-ups') || '';
                const daysInactive = data.days_inactive !== undefined ? data.days_inactive : null;

                title = data.title || `Move Lead #${entityId} to Cold`;
                subtitle = 'Mark this lead as inactive, pause follow-up reminders, and keep a record in notes.';
                headerIcon = 'fa-archive';
                confirmBtnLabel = 'Move Lead to Cold';
                confirmBtnIcon = 'fa-archive';
                tableAuditNote = 'Updates lead priority to Cold, pauses open reminders, and adds a note to history.';

                preflightHtml = daysInactive !== null ? `
                    <div class="copilot-notice-banner is-warn">
                        <span><i class="fa fa-clock mr-1"></i> No customer contact recorded for <strong>${daysInactive} day${Number(daysInactive) === 1 ? '' : 's'}</strong>.</span>
                        <span class="ent-badge ent-badge-neutral">${escapeHtml(currentStage)} &middot; ${escapeHtml(currentTier)}</span>
                    </div>
                ` : '';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Lead</span>
                            <div class="font-weight-bold text-dark font-14">${escapeHtml(company || 'Lead #' + entityId)} <span class="badge badge-light border text-muted ml-1 font-10 ent-num">#${entityId}</span></div>
                            <div class="text-muted font-11 mt-0.5">${escapeHtml(contact || '')} ${leadValFormatted && leadValFormatted !== '₹0' ? ' &bull; ' + escapeHtml(leadValFormatted) : ''}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-3">
                            <span class="copilot-action-field-label">Outcome Stage</span>
                            <select id="${cardId}_archive_status" class="copilot-inline-select" data-param-key="target_status">
                                <option value="Lost" ${targetStatus === 'Lost' ? 'selected' : ''}>Lost (Inactive / Cold)</option>
                                <option value="Disqualified" ${targetStatus === 'Disqualified' ? 'selected' : ''}>Disqualified (Not a Fit)</option>
                                <option value="KEEP_STAGE" ${targetStatus === 'KEEP_STAGE' ? 'selected' : ''}>Keep Stage (${escapeHtml(currentStage)}), Mark Cold Only</option>
                            </select>
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_archive_reason">Reason (Saved in Lead Notes)</label>
                            <input id="${cardId}_archive_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(reason)}" placeholder="e.g. No reply after 3 quotes / Budget paused">
                        </div>
                    </div>
                `;

            } else if (actionName === 'merge-duplicate-leads') {
                const pLead = data.primary_lead || {};
                const dLead = data.duplicate_lead || {};
                const primaryId = parseInt(data.primary_lead_id || pLead.id || entityId, 10) || 0;
                const duplicateId = parseInt(data.duplicate_lead_id || dLead.id || 0, 10) || 0;
                const counts = data.transfer_counts || {};
                const quoteCount = parseInt(counts.quotations || 0, 10);
                const piCount = parseInt(counts.proformas || 0, 10);
                const actCount = parseInt(counts.activities || 0, 10);

                title = data.title || `Merge Lead #${duplicateId} into #${primaryId}`;
                subtitle = 'All quotes, invoices, and activity notes from the duplicate lead will be moved to the primary lead.';
                headerIcon = 'fa-compress';
                confirmBtnLabel = `Merge #${duplicateId} into #${primaryId}`;
                confirmBtnIcon = 'fa-compress';
                tableAuditNote = 'Combines both leads cleanly inside one transaction and removes the duplicate entry.';

                preflightHtml = `
                    <div class="copilot-notice-banner is-warn">
                        <span><strong>Action Summary:</strong> Lead #${duplicateId} will be merged and deleted after moving ${quoteCount} quote${quoteCount === 1 ? '' : 's'}, ${piCount} invoice${piCount === 1 ? '' : 's'}, and ${actCount} note${actCount === 1 ? '' : 's'}.</span>
                    </div>
                `;

                detailsHtml = `
                    <input type="hidden" id="${cardId}_primary_id" data-param-key="primary_lead_id" value="${primaryId}">
                    <input type="hidden" id="${cardId}_duplicate_id" data-param-key="duplicate_lead_id" value="${duplicateId}">
                    <div class="copilot-compare-grid mb-3">
                        <div class="copilot-compare-box is-primary">
                            <div class="d-flex align-items-center justify-content-between mb-1.5">
                                <span class="ent-badge ent-badge-success">Keep This Lead</span>
                                <span class="ent-num font-weight-600 font-11 text-dark">#${primaryId}</span>
                            </div>
                            <div class="font-weight-600 text-dark font-13">${escapeHtml(pLead.company || ('Lead #' + primaryId))}</div>
                            <div class="text-muted font-11 mt-0.5">${escapeHtml(pLead.contact_name || 'No contact')} &middot; ${escapeHtml(pLead.mobile || 'No phone')}</div>
                            <div class="mt-2 pt-1.5 border-top d-flex align-items-center justify-content-between font-11">
                                <span class="text-muted">${escapeHtml(pLead.status || 'Active')}</span>
                                <strong class="text-dark ent-num">${escapeHtml(pLead.val_formatted || '₹0')}</strong>
                            </div>
                        </div>
                        <div class="copilot-compare-box is-duplicate">
                            <div class="d-flex align-items-center justify-content-between mb-1.5">
                                <span class="ent-badge ent-badge-warn">Merge &amp; Remove</span>
                                <span class="ent-num font-weight-600 font-11 text-dark">#${duplicateId}</span>
                            </div>
                            <div class="font-weight-600 text-dark font-13">${escapeHtml(dLead.company || ('Lead #' + duplicateId))}</div>
                            <div class="text-muted font-11 mt-0.5">${escapeHtml(dLead.contact_name || 'No contact')} &middot; ${escapeHtml(dLead.mobile || 'No phone')}</div>
                            <div class="mt-2 pt-1.5 border-top d-flex align-items-center justify-content-between font-11">
                                <span class="text-muted">${escapeHtml(dLead.status || 'Active')}</span>
                                <strong class="text-dark ent-num">${escapeHtml(dLead.val_formatted || '₹0')}</strong>
                            </div>
                        </div>
                    </div>
                    <div class="row font-12 align-items-center">
                        <div class="col-12 col-sm-6 mb-2 mb-sm-0">
                            <label class="d-inline-flex align-items-center mb-0 font-12 text-dark" style="cursor: pointer; gap: 7px;">
                                <input type="checkbox" id="${cardId}_fill_missing" data-param-key="fill_missing" value="1" checked>
                                <span>Copy missing phone, email, or GSTIN to primary lead</span>
                            </label>
                        </div>
                        <div class="col-12 col-sm-6">
                            <label class="d-inline-flex align-items-center mb-0 font-12 text-dark" style="cursor: pointer; gap: 7px;">
                                <input type="checkbox" id="${cardId}_combine_val" data-param-key="combine_value" value="1">
                                <span>Add both deal values together</span>
                            </label>
                        </div>
                    </div>
                `;

            } else if (actionName === 'create-quotation') {
                const p = data.params || {};
                const prods = Array.isArray(data.available_products) ? data.available_products : [];
                const selProdId = parseInt(p.product_id || 0, 10);
                const qtyVal = p.quantity !== undefined ? p.quantity : 1;
                const rateVal = p.rate !== undefined ? p.rate : 0;
                const discVal = p.discount !== undefined ? p.discount : 0;
                const taxTypeVal = (p.tax_type || 'intra').toLowerCase();
                const taxRateVal = p.tax_rate !== undefined ? p.tax_rate : 18;
                const validUntilVal = p.valid_until || '';

                title = data.title || `Draft Quotation for ${company || ('Lead #' + entityId)}`;
                subtitle = 'Review or adjust the product, quantity, discount, and tax before saving this draft quotation.';
                headerIcon = 'fa-briefcase';
                confirmBtnLabel = 'Create Draft Quotation';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Saves a numbered quotation with product line pricing and logs it on the lead timeline.';

                const estSub = Math.max(0, Number(qtyVal) * Number(rateVal) * (1 - (Number(discVal) / 100)));
                const estTax = taxTypeVal === 'exempt' ? 0 : estSub * (Number(taxRateVal) / 100);
                const estGrand = Math.round(estSub + estTax);

                detailsHtml = `
                    <input type="hidden" id="${cardId}_lead_id" data-param-key="lead_id" value="${entityId}">
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account / Lead</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || ('Lead #' + entityId))} <span class="badge badge-light border text-muted ml-1 font-10">#${entityId}</span></div>
                            <div class="text-muted font-11 mt-0.5">${escapeHtml(contact || '')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Estimated Grand Total</span>
                            <div id="${cardId}_quote_est_total" class="font-weight-bold text-dark font-15 ent-num">₹${estGrand.toLocaleString('en-IN')}</div>
                            <div id="${cardId}_quote_est_sub" class="text-muted font-11 ent-num">Incl. ${taxTypeVal.toUpperCase()} GST (${taxRateVal}%)</div>
                        </div>
                        <div class="col-12 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_product_id">Product</label>
                            <select id="${cardId}_product_id" class="copilot-inline-select" data-param-key="product_id" onchange="syncCreateQuoteProduct('${cardId}', this)">
                                ${prods.length ? prods.map(pr => `
                                    <option value="${pr.id}" data-rate="${pr.rate || 0}" data-hsn="${escapeHtml(pr.hsn || '')}" data-name="${escapeHtml(pr.name || '')}" ${Number(pr.id) === selProdId ? 'selected' : ''}>
                                        ${escapeHtml(pr.name)}${Number(pr.rate || 0) > 0 ? ' (₹' + Number(pr.rate).toLocaleString('en-IN') + ')' : ''}
                                    </option>
                                `).join('') : `<option value="${selProdId}">${escapeHtml(p.description || 'Selected Product')}</option>`}
                            </select>
                            <input type="hidden" id="${cardId}_quote_desc" data-param-key="description" value="${escapeHtml(p.description || '')}">
                            <input type="hidden" id="${cardId}_quote_hsn" data-param-key="hsn" value="${escapeHtml(p.hsn || '')}">
                        </div>
                        <div class="col-6 col-sm-3 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_quote_qty">Qty</label>
                            <input id="${cardId}_quote_qty" type="number" min="1" step="1" class="copilot-inline-input" data-param-key="quantity" value="${escapeHtml(String(qtyVal))}" oninput="syncCreateQuoteTotals('${cardId}')">
                        </div>
                        <div class="col-6 col-sm-3 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_quote_rate">Unit Rate (&#8377;)</label>
                            <input id="${cardId}_quote_rate" type="number" min="1" step="1" class="copilot-inline-input" data-param-key="rate" value="${escapeHtml(String(rateVal))}" oninput="syncCreateQuoteTotals('${cardId}')">
                        </div>
                        <div class="col-6 col-sm-3 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_quote_disc">Discount (%)</label>
                            <input id="${cardId}_quote_disc" type="number" min="0" max="90" step="0.5" class="copilot-inline-input" data-param-key="discount" value="${escapeHtml(String(discVal))}" oninput="syncCreateQuoteTotals('${cardId}')">
                        </div>
                        <div class="col-6 col-sm-3 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_quote_valid">Valid Until</label>
                            <input id="${cardId}_quote_valid" type="date" class="copilot-inline-input" data-param-key="valid_until" value="${escapeHtml(validUntilVal)}">
                        </div>
                        <div class="col-6 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_quote_tax_type">Tax Type</label>
                            <select id="${cardId}_quote_tax_type" class="copilot-inline-select" data-param-key="tax_type" onchange="syncCreateQuoteTotals('${cardId}')">
                                <option value="intra" ${taxTypeVal === 'intra' ? 'selected' : ''}>INTRA (CGST + SGST)</option>
                                <option value="inter" ${taxTypeVal === 'inter' ? 'selected' : ''}>INTER (IGST)</option>
                                <option value="exempt" ${taxTypeVal === 'exempt' ? 'selected' : ''}>Tax Exempt</option>
                            </select>
                        </div>
                        <div class="col-6 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_quote_tax_rate">GST %</label>
                            <select id="${cardId}_quote_tax_rate" class="copilot-inline-select" data-param-key="tax_rate" onchange="syncCreateQuoteTotals('${cardId}')">
                                <option value="18" ${Number(taxRateVal) === 18 ? 'selected' : ''}>18%</option>
                                <option value="12" ${Number(taxRateVal) === 12 ? 'selected' : ''}>12%</option>
                                <option value="5" ${Number(taxRateVal) === 5 ? 'selected' : ''}>5%</option>
                                <option value="28" ${Number(taxRateVal) === 28 ? 'selected' : ''}>28%</option>
                                <option value="0" ${Number(taxRateVal) === 0 ? 'selected' : ''}>0%</option>
                            </select>
                        </div>
                    </div>
                `;

            } else if (actionName === 'update-quotation-status') {
                const p = data.params || {};
                const qNo = data.quote_number || ('#' + entityId);
                const curStage = data.current_status_label || 'Open / Sent';
                const targetStage = p.new_status !== undefined ? String(p.new_status) : 'Positive Response';
                const stages = Array.isArray(data.available_stages) && data.available_stages.length
                    ? data.available_stages
                    : [
                        { value: '', label: 'Open / Sent' },
                        { value: 'On Process', label: 'On Process' },
                        { value: 'Positive Response', label: 'Positive Response' },
                        { value: 'Cold Followup', label: 'Cold Followup' },
                        { value: 'Order Done', label: 'Order Done' },
                        { value: 'Cancel', label: 'Cancelled' }
                    ];

                title = data.title || `Update Quotation #${qNo}`;
                subtitle = 'Confirm the new quotation stage or adjust notes before saving.';
                headerIcon = 'fa-file-alt';
                confirmBtnLabel = 'Update Quotation Status';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Updates quotation status and logs an entry on the linked account timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Quotation</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">Quote #${escapeHtml(qNo)} &middot; ${escapeHtml(data.grand_total_formatted || '')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Current Stage</span>
                            <div class="mt-0.5">
                                <span class="ent-badge ent-badge-neutral">${escapeHtml(curStage)}</span>
                                ${data.valid_until ? `<span class="text-muted font-11 ml-2 ent-num">Valid till ${escapeHtml(data.valid_until)}</span>` : ''}
                            </div>
                        </div>
                        <div class="col-12 col-sm-5 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_quote_status">New Stage</label>
                            <select id="${cardId}_quote_status" class="copilot-inline-select" data-param-key="new_status">
                                ${stages.map(st => `<option value="${escapeHtml(st.value)}" ${String(st.value) === targetStage ? 'selected' : ''}>${escapeHtml(st.label)}</option>`).join('')}
                            </select>
                        </div>
                        <div class="col-12 col-sm-7 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_quote_remark">Remark / Follow-up Note (Optional)</label>
                            <input id="${cardId}_quote_remark" type="text" class="copilot-inline-input" data-param-key="remark" value="${escapeHtml(p.remark || '')}" placeholder="e.g. Client approved final PO terms">
                        </div>
                    </div>
                `;

            } else if (actionName === 'update-quotation-discount') {
                const p = data.params || {};
                const qNo = data.quote_number || ('#' + entityId);
                const discMode = (p.discount_mode || 'set_uniform').toLowerCase();
                const discPct = p.discount_pct !== undefined ? p.discount_pct : 5;
                window._copilotDiscountCards = window._copilotDiscountCards || {};
                window._copilotDiscountCards[cardId] = {
                    items: Array.isArray(data.items_pricing) ? data.items_pricing : [],
                    taxType: (data.tax_type || 'intra').toLowerCase(),
                    taxRate: Number(data.tax_rate !== undefined ? data.tax_rate : 18),
                    currentGrand: Number(data.current_grand_total || 0)
                };

                title = data.title || `Apply Discount · Quotation #${qNo}`;
                subtitle = 'Adjust discount settings below to preview updated GST total before saving.';
                headerIcon = 'fa-percent';
                confirmBtnLabel = 'Apply Approved Discount';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Recalculates line items, GST split, and grand total on this quotation.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-4 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Quote</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">Quote #${escapeHtml(qNo)} &middot; ${Number(data.item_count || 0)} item${Number(data.item_count || 0) === 1 ? '' : 's'}</div>
                        </div>
                        <div class="col-6 col-sm-4 mb-2.5">
                            <span class="copilot-action-field-label">Current Grand Total</span>
                            <div class="font-weight-bold text-muted font-14 ent-num" style="text-decoration: line-through;">${escapeHtml(data.current_grand_formatted || '—')}</div>
                            <div class="text-muted font-11 ent-num">${escapeHtml((data.tax_type || 'INTRA').toUpperCase())} GST ${Number(data.tax_rate || 0)}%</div>
                        </div>
                        <div class="col-6 col-sm-4 mb-2.5">
                            <span class="copilot-action-field-label">Projected Total</span>
                            <div id="${cardId}_proj_total" class="font-weight-bold text-dark font-15 ent-num">${escapeHtml(data.projected_grand_formatted || '—')}</div>
                            <div id="${cardId}_proj_savings" class="${Number(data.projected_grand_total || 0) > Number(data.current_grand_total || 0) ? 'text-warning' : 'text-success'} font-11 ent-num font-weight-600">${Number(data.projected_grand_total || 0) > Number(data.current_grand_total || 0) ? '+' : 'Saves '}${escapeHtml(data.savings_formatted || '₹0')}${Number(data.projected_grand_total || 0) > Number(data.current_grand_total || 0) ? ' vs current' : ''}</div>
                        </div>
                        <div class="col-12 col-sm-5 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_disc_mode">Discount Rule</label>
                            <select id="${cardId}_disc_mode" class="copilot-inline-select" data-param-key="discount_mode" onchange="syncUpdateQuoteDiscountPreview('${cardId}')">
                                <option value="set_uniform" ${discMode === 'set_uniform' ? 'selected' : ''}>Set all items to %</option>
                                <option value="add_extra" ${discMode === 'add_extra' ? 'selected' : ''}>Add extra % on existing</option>
                            </select>
                        </div>
                        <div class="col-12 col-sm-3 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_disc_pct">Discount (%)</label>
                            <input id="${cardId}_disc_pct" type="number" min="0" max="90" step="0.5" class="copilot-inline-input" data-param-key="discount_pct" value="${escapeHtml(String(discPct))}" oninput="syncUpdateQuoteDiscountPreview('${cardId}')">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_disc_reason">Approval Note (Optional)</label>
                            <input id="${cardId}_disc_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(p.reason || '')}" placeholder="e.g. Q4 closing concession">
                        </div>
                    </div>
                `;

            } else if (actionName === 'clone-quotation') {
                const p = data.params || {};
                const qNo = data.quote_number || ('#' + entityId);
                const validUntilVal = p.valid_until || '';
                const resetStatusVal = p.reset_status !== undefined ? String(p.reset_status) : '';
                const overrideDiscVal = p.override_discount !== undefined ? String(p.override_discount) : '';

                title = data.title || `Clone Quotation #${qNo}`;
                subtitle = 'Creates a fresh numbered quotation keeping all line items and terms.';
                headerIcon = 'fa-clone';
                confirmBtnLabel = 'Clone Quotation';
                confirmBtnIcon = 'fa-clone';
                tableAuditNote = 'Saves a new quotation revision linked to the same lead with copied product items.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Source Quotation</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">From #${escapeHtml(qNo)} &middot; ${Number(data.item_count || 0)} item${Number(data.item_count || 0) === 1 ? '' : 's'}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Baseline Value &amp; Tax</span>
                            <div class="font-weight-bold text-dark font-14 ent-num">${escapeHtml(data.grand_total_formatted || '—')}</div>
                            <div class="text-muted font-11 ent-num">${escapeHtml(data.tax_label || 'INTRA 18%')}</div>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_clone_valid">New Valid Until</label>
                            <input id="${cardId}_clone_valid" type="date" class="copilot-inline-input" data-param-key="valid_until" value="${escapeHtml(validUntilVal)}">
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_clone_status">Initial Stage</label>
                            <select id="${cardId}_clone_status" class="copilot-inline-select" data-param-key="reset_status">
                                <option value="" ${resetStatusVal === '' ? 'selected' : ''}>Open / Sent</option>
                                <option value="On Process" ${resetStatusVal === 'On Process' ? 'selected' : ''}>On Process</option>
                            </select>
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_clone_disc">New Discount % (Opt.)</label>
                            <input id="${cardId}_clone_disc" type="number" min="0" max="90" step="0.5" class="copilot-inline-input" data-param-key="override_discount" value="${escapeHtml(overrideDiscVal)}" placeholder="Keep current">
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_clone_notes">Revision Notes</label>
                            <input id="${cardId}_clone_notes" type="text" class="copilot-inline-input" data-param-key="notes" value="${escapeHtml(p.notes || '')}" placeholder="Revision summary or scope change notes">
                        </div>
                    </div>
                `;

            } else if (actionName === 'convert-quote-to-pi') {
                const p = data.params || {};
                const qNo = data.quote_number || ('#' + entityId);
                const markWon = p.mark_quote_won === undefined || p.mark_quote_won === '1' || p.mark_quote_won === true;

                title = data.title || `Convert #${qNo} to Proforma Invoice`;
                subtitle = 'Generates a numbered Proforma Invoice with copied items, pricing, and GST.';
                headerIcon = 'fa-file-alt';
                confirmBtnLabel = 'Create Proforma Invoice';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Creates a numbered Proforma Invoice linked to this quotation and logs account activity.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Source Quotation</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">Quote #${escapeHtml(qNo)} &middot; ${Number(data.item_count || 0)} item${Number(data.item_count || 0) === 1 ? '' : 's'}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Invoice Total &amp; Tax</span>
                            <div class="font-weight-bold text-dark font-14 ent-num">${escapeHtml(data.grand_total_formatted || '—')}</div>
                            <div class="text-muted font-11 ent-num">${escapeHtml(data.tax_label || 'INTRA 18%')} &middot; Stage: ${escapeHtml(data.current_status_label || 'Open')}</div>
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pi_date">PI Date</label>
                            <input id="${cardId}_pi_date" type="date" class="copilot-inline-input" data-param-key="pi_date" value="${escapeHtml(p.pi_date || '')}">
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pi_valid">Valid Until</label>
                            <input id="${cardId}_pi_valid" type="date" class="copilot-inline-input" data-param-key="valid_until" value="${escapeHtml(p.valid_until || '')}">
                        </div>
                        <div class="col-12 col-sm-4 mb-2 d-flex align-items-end">
                            <label class="d-inline-flex align-items-center mb-1 font-12 text-dark" style="cursor: pointer; gap: 7px;">
                                <input type="checkbox" id="${cardId}_pi_won" data-param-key="mark_quote_won" value="1" ${markWon ? 'checked' : ''}>
                                <span>Mark quote <strong>Order Done</strong></span>
                            </label>
                        </div>
                    </div>
                `;

            } else if (actionName === 'send-quotation-email') {
                const p = data.params || {};
                const qNo = data.quote_number || ('#' + entityId);

                title = data.title || `Email Quotation #${qNo} PDF`;
                subtitle = 'Sends branded email with official quotation PDF attached via your connected mail gateway.';
                headerIcon = 'fa-paper-plane';
                confirmBtnLabel = 'Send Quotation PDF';
                confirmBtnIcon = 'fa-paper-plane';
                tableAuditNote = 'Generates fresh quotation PDF, dispatches email, and records it on account timeline.';

                if (data.missing_email_notice) {
                    preflightHtml = `
                        <div class="copilot-notice-banner is-warn">
                            <span><i class="fa fa-exclamation-triangle mr-1.5"></i> No buyer email saved on this account yet &mdash; enter a recipient email below before sending.</span>
                        </div>
                    `;
                }

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Attachment</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num"><i class="fa fa-file-pdf text-danger mr-1"></i> Quote #${escapeHtml(qNo)}.pdf &middot; ${escapeHtml(data.grand_total_formatted || '')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Delivery Gateway</span>
                            <div class="font-12 text-dark font-weight-600">${escapeHtml(data.gateway_label || 'Company Email / SMTP')}</div>
                            <label class="d-inline-flex align-items-center mt-1 mb-0 font-11 text-muted" style="cursor: pointer; gap: 6px;">
                                <input type="checkbox" id="${cardId}_email_cc_self" data-param-key="send_copy" value="1" ${p.send_copy === '1' ? 'checked' : ''}>
                                <span>Send a copy to my email</span>
                            </label>
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_email_to">Recipient Email *</label>
                            <input id="${cardId}_email_to" type="email" class="copilot-inline-input" data-param-key="to_email" value="${escapeHtml(p.to_email || '')}" placeholder="buyer@company.com">
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_email_cc">CC Email(s) (Optional)</label>
                            <input id="${cardId}_email_cc" type="text" class="copilot-inline-input" data-param-key="cc_email" value="${escapeHtml(p.cc_email || '')}" placeholder="comma-separated CC addresses">
                        </div>
                        <div class="col-12 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_email_subj">Subject *</label>
                            <input id="${cardId}_email_subj" type="text" class="copilot-inline-input" data-param-key="subject" value="${escapeHtml(p.subject || '')}" placeholder="Quotation #...">
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_email_msg">Email Message *</label>
                            <textarea id="${cardId}_email_msg" rows="3" class="copilot-inline-input" data-param-key="message" style="resize: vertical;">${escapeHtml(p.message || '')}</textarea>
                        </div>
                    </div>
                `;

            } else if (actionName === 'delete-quotation') {
                const p = data.params || {};
                const qNo = data.quote_number || ('#' + entityId);

                title = data.title || `Delete Quotation #${qNo}`;
                subtitle = 'Permanent removal of an unapproved draft quotation and its product items.';
                headerIcon = 'fa-trash';
                confirmBtnLabel = 'Delete Quotation';
                confirmBtnIcon = 'fa-trash';
                tableAuditNote = 'Permanently deletes quotation record and line items inside one transaction and logs audit history.';

                preflightHtml = `
                    <div class="copilot-notice-banner is-warn">
                        <span><i class="fa fa-exclamation-triangle mr-1.5"></i> <strong>Permanent Action:</strong> Deleting Quotation #${escapeHtml(qNo)} (${Number(data.item_count || 0)} item${Number(data.item_count || 0) === 1 ? '' : 's'}, ${escapeHtml(data.grand_total_formatted || '')}) cannot be undone.</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Quotation</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">Quote #${escapeHtml(qNo)} &middot; ${Number(data.item_count || 0)} line item${Number(data.item_count || 0) === 1 ? '' : 's'}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Stage &amp; Total Value</span>
                            <div class="font-weight-bold text-dark font-14 ent-num">${escapeHtml(data.grand_total_formatted || '—')}</div>
                            <div class="mt-0.5"><span class="ent-badge ent-badge-neutral">${escapeHtml(data.current_status_label || 'Open / Sent')}</span></div>
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_del_reason">Deletion Reason (Optional)</label>
                            <input id="${cardId}_del_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(p.reason || '')}" placeholder="e.g. Duplicate draft replaced by newer revision">
                        </div>
                    </div>
                `;

            } else if (actionName === 'create-proforma-invoice') {
                const p = data.params || {};
                const isQuoteMode = (p.mode || data.mode) === 'from_quote';
                title = data.title || `Issue Proforma Invoice`;
                subtitle = isQuoteMode ? 'Review dates & GST details before generating this numbered PI from the quotation.' : 'Review product, quantity, pricing, and GST before issuing this Proforma Invoice.';
                headerIcon = 'fa-file-alt';
                confirmBtnLabel = 'Issue Proforma Invoice';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Generates a numbered Proforma Invoice record with product line items and logs activity.';

                if (isQuoteMode) {
                    const qNo = data.quote_number || ('#' + entityId);
                    detailsHtml = `
                        <input type="hidden" data-param-key="mode" value="from_quote">
                        <input type="hidden" data-param-key="quote_id" value="${entityId}">
                        <div class="row font-12 align-items-start">
                            <div class="col-12 col-sm-6 mb-2.5">
                                <span class="copilot-action-field-label">Client &amp; Source Quote</span>
                                <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                                <div class="text-muted font-11 mt-0.5 ent-num">Quote #${escapeHtml(qNo)} &middot; ${Number(data.item_count || 0)} item${Number(data.item_count || 0) === 1 ? '' : 's'}</div>
                            </div>
                            <div class="col-12 col-sm-6 mb-2.5">
                                <span class="copilot-action-field-label">PI Total &amp; Tax</span>
                                <div class="font-weight-bold text-dark font-14 ent-num">${escapeHtml(data.grand_total_formatted || '—')}</div>
                                <div class="text-muted font-11 ent-num">${escapeHtml(data.tax_label || 'INTRA 18%')}</div>
                            </div>
                            <div class="col-6 col-sm-4 mb-2">
                                <label class="copilot-action-field-label" for="${cardId}_c_pi_date">PI Date</label>
                                <input id="${cardId}_c_pi_date" type="date" class="copilot-inline-input" data-param-key="pi_date" value="${escapeHtml(p.pi_date || '')}">
                            </div>
                            <div class="col-6 col-sm-4 mb-2">
                                <label class="copilot-action-field-label" for="${cardId}_c_pi_valid">Valid Until</label>
                                <input id="${cardId}_c_pi_valid" type="date" class="copilot-inline-input" data-param-key="valid_until" value="${escapeHtml(p.valid_until || '')}">
                            </div>
                            <div class="col-12 col-sm-4 mb-2 d-flex align-items-end">
                                <label class="d-inline-flex align-items-center mb-1 font-12 text-dark" style="cursor: pointer; gap: 7px;">
                                    <input type="checkbox" id="${cardId}_c_pi_won" data-param-key="mark_quote_won" value="1" ${p.mark_quote_won === '1' ? 'checked' : ''}>
                                    <span>Mark quote <strong>Order Done</strong></span>
                                </label>
                            </div>
                        </div>
                    `;
                } else {
                    const prods = Array.isArray(data.available_products) ? data.available_products : [];
                    const selProdId = parseInt(p.product_id || 0, 10);
                    const qtyVal = p.quantity !== undefined ? p.quantity : 1;
                    const rateVal = p.rate !== undefined ? p.rate : 0;
                    const discVal = p.discount !== undefined ? p.discount : 0;
                    const taxTypeVal = (p.tax_type || 'intra').toLowerCase();
                    const taxRateVal = p.tax_rate !== undefined ? p.tax_rate : 18;
                    detailsHtml = `
                        <input type="hidden" data-param-key="mode" value="direct_lead">
                        <input type="hidden" data-param-key="lead_id" value="${entityId}">
                        <div class="row font-12 align-items-start">
                            <div class="col-12 col-sm-6 mb-2.5">
                                <span class="copilot-action-field-label">Account / Lead</span>
                                <div class="font-weight-bold text-dark font-13">${escapeHtml(company || ('Lead #' + entityId))} <span class="badge badge-light border text-muted ml-1 font-10">#${entityId}</span></div>
                                <div class="text-muted font-11 mt-0.5">${escapeHtml(contact || '')}</div>
                            </div>
                            <div class="col-12 col-sm-6 mb-2.5">
                                <span class="copilot-action-field-label">Estimated PI Total</span>
                                <div id="${cardId}_quote_est_total" class="font-weight-bold text-dark font-15 ent-num">${escapeHtml(data.grand_total_formatted || '—')}</div>
                                <div id="${cardId}_quote_est_sub" class="text-muted font-11 ent-num">Incl. ${taxTypeVal.toUpperCase()} GST (${taxRateVal}%)</div>
                            </div>
                            <div class="col-12 mb-2.5">
                                <label class="copilot-action-field-label" for="${cardId}_product_id">Product</label>
                                <select id="${cardId}_product_id" class="copilot-inline-select" data-param-key="product_id" onchange="syncCreateQuoteProduct('${cardId}', this)">
                                    ${prods.length ? prods.map(pr => `<option value="${pr.id}" data-rate="${pr.rate || 0}" data-hsn="${escapeHtml(pr.hsn || '')}" data-name="${escapeHtml(pr.name || '')}" ${Number(pr.id) === selProdId ? 'selected' : ''}>${escapeHtml(pr.name)} (₹${Number(pr.rate || 0).toLocaleString('en-IN')})</option>`).join('') : `<option value="${selProdId}">${escapeHtml(p.description || 'Product')}</option>`}
                                </select>
                                <input type="hidden" id="${cardId}_quote_desc" data-param-key="description" value="${escapeHtml(p.description || '')}">
                                <input type="hidden" id="${cardId}_quote_hsn" data-param-key="hsn" value="${escapeHtml(p.hsn || '')}">
                            </div>
                            <div class="col-6 col-sm-3 mb-2">
                                <label class="copilot-action-field-label" for="${cardId}_quote_qty">Qty</label>
                                <input id="${cardId}_quote_qty" type="number" min="1" step="1" class="copilot-inline-input" data-param-key="quantity" value="${escapeHtml(String(qtyVal))}" oninput="syncCreateQuoteTotals('${cardId}')">
                            </div>
                            <div class="col-6 col-sm-3 mb-2">
                                <label class="copilot-action-field-label" for="${cardId}_quote_rate">Unit Rate (₹)</label>
                                <input id="${cardId}_quote_rate" type="number" min="1" step="1" class="copilot-inline-input" data-param-key="rate" value="${escapeHtml(String(rateVal))}" oninput="syncCreateQuoteTotals('${cardId}')">
                            </div>
                            <div class="col-6 col-sm-3 mb-2">
                                <label class="copilot-action-field-label" for="${cardId}_quote_disc">Discount (%)</label>
                                <input id="${cardId}_quote_disc" type="number" min="0" max="90" step="0.5" class="copilot-inline-input" data-param-key="discount" value="${escapeHtml(String(discVal))}" oninput="syncCreateQuoteTotals('${cardId}')">
                            </div>
                            <div class="col-6 col-sm-3 mb-2">
                                <label class="copilot-action-field-label" for="${cardId}_c_pi_valid">Valid Until</label>
                                <input id="${cardId}_c_pi_valid" type="date" class="copilot-inline-input" data-param-key="valid_until" value="${escapeHtml(p.valid_until || '')}">
                            </div>
                            <div class="col-6 mb-1">
                                <label class="copilot-action-field-label" for="${cardId}_quote_tax_type">Tax Type</label>
                                <select id="${cardId}_quote_tax_type" class="copilot-inline-select" data-param-key="tax_type" onchange="syncCreateQuoteTotals('${cardId}')">
                                    <option value="intra" ${taxTypeVal === 'intra' ? 'selected' : ''}>INTRA (CGST + SGST)</option>
                                    <option value="inter" ${taxTypeVal === 'inter' ? 'selected' : ''}>INTER (IGST)</option>
                                    <option value="exempt" ${taxTypeVal === 'exempt' ? 'selected' : ''}>Tax Exempt</option>
                                </select>
                            </div>
                            <div class="col-6 mb-1">
                                <label class="copilot-action-field-label" for="${cardId}_quote_tax_rate">GST %</label>
                                <select id="${cardId}_quote_tax_rate" class="copilot-inline-select" data-param-key="tax_rate" onchange="syncCreateQuoteTotals('${cardId}')">
                                    <option value="18" ${Number(taxRateVal) === 18 ? 'selected' : ''}>18%</option>
                                    <option value="12" ${Number(taxRateVal) === 12 ? 'selected' : ''}>12%</option>
                                    <option value="5" ${Number(taxRateVal) === 5 ? 'selected' : ''}>5%</option>
                                    <option value="28" ${Number(taxRateVal) === 28 ? 'selected' : ''}>28%</option>
                                    <option value="0" ${Number(taxRateVal) === 0 ? 'selected' : ''}>0%</option>
                                </select>
                            </div>
                        </div>
                    `;
                }

            } else if (actionName === 'update-pi-status') {
                const p = data.params || {};
                const piNo = data.pi_number || ('#' + entityId);
                const curStage = data.current_status_label || 'Pending';
                const targetStage = p.new_status || 'Advance Received';
                const stages = Array.isArray(data.available_stages) ? data.available_stages : ['Pending', 'Sent', 'Advance Received', 'Booked', 'Cancelled'];

                title = data.title || `Update PI #${piNo} Status`;
                subtitle = 'Confirm the new Proforma Invoice stage and add any payment/follow-up remarks.';
                headerIcon = 'fa-file-alt';
                confirmBtnLabel = 'Update PI Status';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Updates Proforma Invoice status and logs timeline history.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Proforma Invoice</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(piNo)} &middot; ${escapeHtml(data.grand_total_formatted || '')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Current Stage</span>
                            <div class="mt-0.5"><span class="ent-badge ent-badge-neutral">${escapeHtml(curStage)}</span></div>
                        </div>
                        <div class="col-12 col-sm-5 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pi_status">New Stage</label>
                            <select id="${cardId}_pi_status" class="copilot-inline-select" data-param-key="new_status">
                                ${stages.map(st => `<option value="${escapeHtml(st)}" ${String(st) === targetStage ? 'selected' : ''}>${escapeHtml(st)}</option>`).join('')}
                            </select>
                        </div>
                        <div class="col-12 col-sm-7 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pi_remark">Remark / Payment Note (Optional)</label>
                            <input id="${cardId}_pi_remark" type="text" class="copilot-inline-input" data-param-key="remark" value="${escapeHtml(p.remark || '')}" placeholder="e.g. 50% advance NEFT received">
                        </div>
                    </div>
                `;

            } else if (actionName === 'convert-pi-to-order' || actionName === 'create-order') {
                const p = data.params || {};
                const piNo = data.pi_number || ('#' + entityId);

                title = data.title || (actionName === 'create-order' ? `Create Sales Order from ${piNo}` : `Convert ${piNo} to Confirmed Order`);
                subtitle = 'Confirm Purchase Order reference, advance received, and expected delivery date.';
                headerIcon = 'fa-shopping-cart';
                confirmBtnLabel = actionName === 'create-order' ? 'Create Sales Order' : 'Confirm & Book Order';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Creates a numbered Sales Order, marks the Proforma Invoice Booked, and updates the linked quote and customer timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Proforma Invoice</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(piNo)} &middot; ${Number(data.item_count || 0)} item${Number(data.item_count || 0) === 1 ? '' : 's'}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Order Total Value</span>
                            <div class="font-weight-bold text-dark font-14 ent-num">${escapeHtml(data.grand_total_formatted || '—')}</div>
                            <div class="text-muted font-11">Marks PI as Booked</div>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_ord_po">Buyer PO Number</label>
                            <input id="${cardId}_ord_po" type="text" class="copilot-inline-input" data-param-key="pono" value="${escapeHtml(p.pono || '')}" placeholder="e.g. PO-2026-88">
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_ord_adv">Advance Received (₹)</label>
                            <input id="${cardId}_ord_adv" type="number" min="0" step="1" class="copilot-inline-input" data-param-key="advance" value="${escapeHtml(String(p.advance || '0'))}">
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_ord_deliv">Delivery Date</label>
                            <input id="${cardId}_ord_deliv" type="date" class="copilot-inline-input" data-param-key="delivery_date" value="${escapeHtml(p.delivery_date || '')}">
                        </div>
                    </div>
                `;

            } else if (actionName === 'send-pi-email') {
                const p = data.params || {};
                const piNo = data.pi_number || ('#' + entityId);

                title = data.title || `Email Proforma Invoice #${piNo} PDF`;
                subtitle = 'Sends branded email with official PI PDF and bank transfer instructions attached.';
                headerIcon = 'fa-paper-plane';
                confirmBtnLabel = 'Send PI PDF';
                confirmBtnIcon = 'fa-paper-plane';
                tableAuditNote = 'Generates Proforma Invoice PDF, dispatches email, and records activity on account timeline.';

                if (data.missing_email_notice) {
                    preflightHtml = `
                        <div class="copilot-notice-banner is-warn">
                            <span><i class="fa fa-exclamation-triangle mr-1.5"></i> No buyer email saved on this account yet &mdash; enter a recipient email below before sending.</span>
                        </div>
                    `;
                }

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Attachment</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num"><i class="fa fa-file-pdf text-danger mr-1"></i> ${escapeHtml(piNo)}.pdf &middot; ${escapeHtml(data.grand_total_formatted || '')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Delivery Gateway</span>
                            <div class="font-12 text-dark font-weight-600">${escapeHtml(data.gateway_label || 'Company Email / SMTP')}</div>
                            <label class="d-inline-flex align-items-center mt-1 mb-0 font-11 text-muted" style="cursor: pointer; gap: 6px;">
                                <input type="checkbox" id="${cardId}_pi_email_cc_self" data-param-key="send_copy" value="1" ${p.send_copy === '1' ? 'checked' : ''}>
                                <span>Send a copy to my email</span>
                            </label>
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pi_email_to">Recipient Email *</label>
                            <input id="${cardId}_pi_email_to" type="email" class="copilot-inline-input" data-param-key="to_email" value="${escapeHtml(p.to_email || '')}" placeholder="accounts@company.com">
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pi_email_cc">CC Email(s) (Optional)</label>
                            <input id="${cardId}_pi_email_cc" type="text" class="copilot-inline-input" data-param-key="cc_email" value="${escapeHtml(p.cc_email || '')}" placeholder="comma-separated CC addresses">
                        </div>
                        <div class="col-12 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pi_email_subj">Subject *</label>
                            <input id="${cardId}_pi_email_subj" type="text" class="copilot-inline-input" data-param-key="subject" value="${escapeHtml(p.subject || '')}" placeholder="Proforma Invoice #...">
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_pi_email_msg">Email Message *</label>
                            <textarea id="${cardId}_pi_email_msg" rows="3" class="copilot-inline-input" data-param-key="message" style="resize: vertical;">${escapeHtml(p.message || '')}</textarea>
                        </div>
                    </div>
                `;

            } else if (actionName === 'delete-proforma-invoice') {
                const p = data.params || {};
                const piNo = data.pi_number || ('#' + entityId);

                title = data.title || `Delete Proforma Invoice #${piNo}`;
                subtitle = 'Permanent removal of an unpaid, unbooked Proforma Invoice and its line items.';
                headerIcon = 'fa-trash';
                confirmBtnLabel = 'Delete Proforma Invoice';
                confirmBtnIcon = 'fa-trash';
                tableAuditNote = 'Permanently deletes Proforma Invoice and line items inside one transaction and logs audit history.';

                const advNote = data.advance_warning ? ' Note: This PI is currently marked Advance Received — verify refund/adjustment before deleting.' : '';
                preflightHtml = `
                    <div class="copilot-notice-banner is-warn">
                        <span><i class="fa fa-exclamation-triangle mr-1.5"></i> <strong>Permanent Action:</strong> Deleting Proforma Invoice ${escapeHtml(piNo)} (${Number(data.item_count || 0)} item${Number(data.item_count || 0) === 1 ? '' : 's'}, ${escapeHtml(data.grand_total_formatted || '')}) cannot be undone.${escapeHtml(advNote)}</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Proforma Invoice</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(piNo)} &middot; ${Number(data.item_count || 0)} line item${Number(data.item_count || 0) === 1 ? '' : 's'}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Stage &amp; Total Value</span>
                            <div class="font-weight-bold text-dark font-14 ent-num">${escapeHtml(data.grand_total_formatted || '—')}</div>
                            <div class="mt-0.5"><span class="ent-badge ent-badge-neutral">${escapeHtml(data.current_status_label || 'Pending')}</span></div>
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_pi_del_reason">Deletion Reason (Optional)</label>
                            <input id="${cardId}_pi_del_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(p.reason || '')}" placeholder="e.g. Revised PI issued with updated GST billing">
                        </div>
                    </div>
                `;

            } else if (actionName === 'record-order-payment') {
                const p = data.params || {};
                const ordNo = data.order_number || ('#' + entityId);
                const modes = Array.isArray(data.available_modes) && data.available_modes.length
                    ? data.available_modes
                    : ['Bank Transfer / NEFT / RTGS', 'UPI / GPay / PhonePe', 'Cheque / DD', 'Cash'];

                title = data.title || `Record Payment for ${ordNo}`;
                subtitle = 'Verify payment receipt amount, payment mode, transaction reference, and date before saving.';
                headerIcon = 'fa-rupee-sign';
                confirmBtnLabel = 'Record Payment';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Records the payment receipt, marks the order Paid if complete, and logs the update on the customer timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Order</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(ordNo)} &middot; Total ${escapeHtml(data.order_total_formatted || '₹0')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Collected &amp; Balance Due</span>
                            <div class="font-weight-bold text-danger font-14 ent-num">Due: ${escapeHtml(data.balance_due_formatted || '₹0')}</div>
                            <div class="text-success font-11 ent-num">Already Collected: ${escapeHtml(data.collected_formatted || '₹0')}</div>
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pay_amt">Amount (₹) *</label>
                            <input id="${cardId}_pay_amt" type="number" min="1" step="0.01" class="copilot-inline-input" data-param-key="amount" value="${escapeHtml(String(p.amount || ''))}" placeholder="e.g. 150000">
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pay_mode">Payment Mode *</label>
                            <select id="${cardId}_pay_mode" class="copilot-inline-select" data-param-key="payment_mode">
                                ${modes.map(m => `<option value="${escapeHtml(m)}" ${m === (p.payment_mode || modes[0]) ? 'selected' : ''}>${escapeHtml(m)}</option>`).join('')}
                            </select>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_pay_date">Payment Date *</label>
                            <input id="${cardId}_pay_date" type="date" class="copilot-inline-input" data-param-key="payment_date" value="${escapeHtml(p.payment_date || '')}">
                        </div>
                        <div class="col-12 col-sm-6 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_pay_ref">UTR / Cheque / Reference No.</label>
                            <input id="${cardId}_pay_ref" type="text" class="copilot-inline-input text-uppercase" data-param-key="reference_no" value="${escapeHtml(p.reference_no || '')}" placeholder="e.g. UTR8920192">
                        </div>
                        <div class="col-12 col-sm-6 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_pay_rem">Remarks (Optional)</label>
                            <input id="${cardId}_pay_rem" type="text" class="copilot-inline-input" data-param-key="remarks" value="${escapeHtml(p.remarks || '')}" placeholder="e.g. 2nd milestone NEFT">
                        </div>
                    </div>
                `;

            } else if (actionName === 'update-order-status') {
                const p = data.params || {};
                const ordNo = data.order_number || ('#' + entityId);
                const stages = Array.isArray(data.available_stages) && data.available_stages.length
                    ? data.available_stages
                    : ['Pending', 'In Production', 'Dispatched', 'Delivered', 'Completed'];

                title = data.title || `Update ${ordNo} Fulfillment Stage`;
                subtitle = 'Advance order delivery stage and record fulfillment timeline note.';
                headerIcon = 'fa-truck';
                confirmBtnLabel = 'Update Delivery Stage';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Updates delivery progress safely and logs the update on the customer timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Order</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(ordNo)}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Current Status</span>
                            <span class="ent-badge ent-badge-neutral">${escapeHtml(data.current_status_label || 'Pending')}</span>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_ord_stage">New Stage *</label>
                            <select id="${cardId}_ord_stage" class="copilot-inline-select" data-param-key="delivery_status">
                                ${stages.map(st => `<option value="${escapeHtml(st)}" ${st === (p.delivery_status || 'Delivered') ? 'selected' : ''}>${escapeHtml(st)}</option>`).join('')}
                            </select>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_ord_dt">Delivery Date (Optional)</label>
                            <input id="${cardId}_ord_dt" type="date" class="copilot-inline-input" data-param-key="delivery_date" value="${escapeHtml(p.delivery_date || '')}">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_ord_rmk">Fulfillment Note</label>
                            <input id="${cardId}_ord_rmk" type="text" class="copilot-inline-input" data-param-key="remark" value="${escapeHtml(p.remark || '')}" placeholder="e.g. Handed over to buyer">
                        </div>
                    </div>
                `;

            } else if (actionName === 'update-order-dispatch-details') {
                const p = data.params || {};
                const ordNo = data.order_number || ('#' + entityId);

                title = data.title || `Log Courier & LR for ${ordNo}`;
                subtitle = 'Record Lorry Receipt (LR) tracking number, transporter, vehicle, and dispatch date.';
                headerIcon = 'fa-road';
                confirmBtnLabel = 'Save Dispatch Details';
                confirmBtnIcon = 'fa-check';
                tableAuditNote = 'Logs transporter LR, vehicle, and dispatch tracking onto lead activity timeline.';

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Order</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(ordNo)}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Delivery Status</span>
                            <span class="ent-badge ent-badge-neutral">${escapeHtml(data.delivery_status || 'Pending')}</span>
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_lr_no">LR / Docket Number *</label>
                            <input id="${cardId}_lr_no" type="text" class="copilot-inline-input text-uppercase" data-param-key="lr_number" value="${escapeHtml(p.lr_number || '')}" placeholder="e.g. LR-88412">
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_lr_trans">Transporter / Courier</label>
                            <input id="${cardId}_lr_trans" type="text" class="copilot-inline-input" data-param-key="transporter_name" value="${escapeHtml(p.transporter_name || '')}" placeholder="e.g. VRL Logistics">
                        </div>
                        <div class="col-6 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_lr_veh">Vehicle Number</label>
                            <input id="${cardId}_lr_veh" type="text" class="copilot-inline-input text-uppercase" data-param-key="vehicle_number" value="${escapeHtml(p.vehicle_number || '')}" placeholder="e.g. MH12AB1234">
                        </div>
                        <div class="col-6 col-sm-4 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_lr_dt">Dispatch Date *</label>
                            <input id="${cardId}_lr_dt" type="date" class="copilot-inline-input" data-param-key="dispatch_date" value="${escapeHtml(p.dispatch_date || '')}">
                        </div>
                        <div class="col-12 col-sm-8 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_lr_rem">Remarks (Optional)</label>
                            <input id="${cardId}_lr_rem" type="text" class="copilot-inline-input" data-param-key="remarks" value="${escapeHtml(p.remarks || '')}" placeholder="e.g. Wooden crate #2, freight to-pay">
                        </div>
                    </div>
                `;

            } else if (actionName === 'send-payment-reminder') {
                const p = data.params || {};
                const ordNo = data.order_number || ('#' + entityId);
                const ch = String(p.channel || 'email').toLowerCase();

                title = data.title || `Send Payment Reminder · ${ordNo}`;
                subtitle = 'Review delivery channel, buyer contact details, and payment milestone message before sending.';
                headerIcon = 'fa-bell';
                confirmBtnLabel = 'Send Reminder';
                confirmBtnIcon = 'fa-paper-plane';
                tableAuditNote = 'Sends the message via your connected Company Email or WhatsApp channel and saves it on the timeline.';

                if (data.missing_contact_notice) {
                    preflightHtml = `
                        <div class="copilot-notice-banner is-warn">
                            <span><i class="fa fa-exclamation-triangle mr-1.5"></i> Buyer email or phone for the selected channel is missing on this account &mdash; enter it below or switch channel.</span>
                        </div>
                    `;
                }

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Order</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(ordNo)} &middot; Balance Due: <strong class="text-danger">${escapeHtml(data.balance_due_formatted || '₹0')}</strong></div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Channel Gateways</span>
                            <div class="font-11 text-muted">
                                <div>Email: <strong class="${data.email_connected ? 'text-success' : 'text-danger'}">${data.email_connected ? escapeHtml(data.email_gateway_label || 'Connected') : 'Not Connected'}</strong></div>
                                <div>WhatsApp: <strong class="${data.whatsapp_connected ? 'text-success' : 'text-danger'}">${data.whatsapp_connected ? 'Connected (Cloud API)' : 'Not Connected'}</strong></div>
                            </div>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_rem_ch">Channel *</label>
                            <select id="${cardId}_rem_ch" class="copilot-inline-select" data-param-key="channel">
                                <option value="email" ${ch === 'email' ? 'selected' : ''}>Email Only</option>
                                <option value="whatsapp" ${ch === 'whatsapp' ? 'selected' : ''}>WhatsApp Only</option>
                                <option value="both" ${ch === 'both' ? 'selected' : ''}>Both Email &amp; WhatsApp</option>
                            </select>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_rem_email">Recipient Email</label>
                            <input id="${cardId}_rem_email" type="email" class="copilot-inline-input" data-param-key="to_email" value="${escapeHtml(p.to_email || '')}" placeholder="accounts@company.com">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_rem_mob">WhatsApp Number</label>
                            <input id="${cardId}_rem_mob" type="text" class="copilot-inline-input" data-param-key="mobile" value="${escapeHtml(p.mobile || '')}" placeholder="e.g. 9820011223">
                        </div>
                        <div class="col-12 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_rem_subj">Email Subject</label>
                            <input id="${cardId}_rem_subj" type="text" class="copilot-inline-input" data-param-key="subject" value="${escapeHtml(p.subject || '')}" placeholder="Payment Reminder: Order #...">
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_rem_msg">Reminder Message *</label>
                            <textarea id="${cardId}_rem_msg" rows="4" class="copilot-inline-input" data-param-key="message" style="resize: vertical;">${escapeHtml(p.message || '')}</textarea>
                        </div>
                    </div>
                `;

            } else if (actionName === 'cancel-order') {
                const p = data.params || {};
                const ordNo = data.order_number || ('#' + entityId);

                title = data.title || `Cancel Sales Order · ${ordNo}`;
                subtitle = 'Permanently cancels an unfulfilled order, unbooks its linked PI if applicable, and logs reason.';
                headerIcon = 'fa-ban';
                confirmBtnLabel = 'Cancel Sales Order';
                confirmBtnIcon = 'fa-trash';
                tableAuditNote = 'Cancels this unfulfilled order, moves its Proforma Invoice back to Pending, and logs the reason.';

                const advNote = data.advance_warning ? ` Note: Initial advance of ${data.advance_formatted || ''} is recorded — verify refund/credit adjustment before cancelling.` : '';
                preflightHtml = `
                    <div class="copilot-notice-banner is-warn">
                        <span><i class="fa fa-exclamation-triangle mr-1.5"></i> <strong>Permanent Cancellation:</strong> Cancelling Sales Order ${escapeHtml(ordNo)} (${escapeHtml(data.order_total_formatted || '')}) cannot be undone.${escapeHtml(advNote)}</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Account &amp; Order</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(company || 'Client Account')}</div>
                            <div class="text-muted font-11 mt-0.5 ent-num">${escapeHtml(ordNo)} &middot; ${escapeHtml(data.pi_number || '')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <span class="copilot-action-field-label">Value &amp; Stage</span>
                            <div class="font-weight-bold text-dark font-14 ent-num">${escapeHtml(data.order_total_formatted || '—')}</div>
                            <div class="mt-0.5"><span class="ent-badge ent-badge-neutral">${escapeHtml(data.delivery_status || 'Pending')}</span> <span class="ent-badge ent-badge-warn">${escapeHtml(data.payment_status || 'Pending')}</span></div>
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_ord_cancel_reason">Cancellation Reason *</label>
                            <input id="${cardId}_ord_cancel_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(p.reason || '')}" placeholder="e.g. Buyer cancelled PO / Revised commercial specifications">
                        </div>
                    </div>
                `;

            } else if (actionName === 'create-product') {
                const p = data.params || {};
                title = data.title || 'Add New Catalog Product';
                subtitle = 'Assigns the next catalog code and creates a new machine or spare part entry.';
                headerIcon = 'fa-cube';
                confirmBtnLabel = 'Create Product';
                confirmBtnIcon = 'fa-plus-circle';
                tableAuditNote = 'Adds the new item to your product catalog with a unique item code.';

                if (data.duplicate_warning) {
                    preflightHtml = `
                        <div class="copilot-notice-banner is-warn">
                            <span><i class="fa fa-exclamation-triangle mr-1.5"></i> <strong>Duplicate Notice:</strong> ${escapeHtml(data.duplicate_message || 'A product with this title already exists.')}</span>
                        </div>
                    `;
                }

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_prd_code">SKU Code</label>
                            <input id="${cardId}_prd_code" type="text" class="copilot-inline-input ent-num" data-param-key="product_code" value="${escapeHtml(p.product_code || data.next_product_code || '')}" placeholder="PRD-0001">
                        </div>
                        <div class="col-12 col-sm-8 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_prd_name">Product / Model Title *</label>
                            <input id="${cardId}_prd_name" type="text" class="copilot-inline-input" data-param-key="product_name" value="${escapeHtml(p.product_name || '')}" placeholder="e.g. 20HP Variable Speed Screw Compressor">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_prd_hsn">HSN / SAC Code *</label>
                            <input id="${cardId}_prd_hsn" type="text" class="copilot-inline-input ent-num" data-param-key="hsn" value="${escapeHtml(p.hsn || '')}" placeholder="e.g. 84148011">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_prd_price">Base Price (₹) *</label>
                            <input id="${cardId}_prd_price" type="number" min="1" step="0.01" class="copilot-inline-input ent-num" data-param-key="sell_price" value="${escapeHtml(String(p.sell_price || ''))}" placeholder="e.g. 195000">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_prd_qty">Stock / Unit Qty</label>
                            <input id="${cardId}_prd_qty" type="number" min="0" step="1" class="copilot-inline-input ent-num" data-param-key="qnty" value="${escapeHtml(String(p.qnty || '1'))}" placeholder="1">
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_prd_desc">Technical Specifications</label>
                            <textarea id="${cardId}_prd_desc" rows="2" class="copilot-inline-input" data-param-key="item_description" style="resize: vertical;" placeholder="CFM capacity, bar pressure, motor kW, warranty...">${escapeHtml(p.item_description || '')}</textarea>
                        </div>
                    </div>
                `;

            } else if (actionName === 'update-product') {
                const p = data.params || {};
                const pCode = data.product_code || ('PRD-' + entityId);
                const timesQ = Number(data.times_quoted || 0);

                title = data.title || `Update Product · ${pCode}`;
                subtitle = 'Modifies master catalog base price, HSN, stock quantity, or technical description.';
                headerIcon = 'fa-sliders-h';
                confirmBtnLabel = 'Save Product Changes';
                confirmBtnIcon = 'fa-save';
                tableAuditNote = 'Updates your product catalog while keeping past quotations unchanged.';

                if (timesQ > 0) {
                    preflightHtml = `
                        <div class="copilot-notice-banner is-info">
                            <span><i class="fa fa-info-circle mr-1.5"></i> Referenced in <strong>${timesQ} existing quotation(s)</strong>. Updating the master list price applies to future quotes without altering saved proposals.</span>
                        </div>
                    `;
                }

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-4 mb-2">
                            <span class="copilot-action-field-label">SKU &amp; Current Rate</span>
                            <div class="font-weight-bold text-dark font-13 ent-num">${escapeHtml(pCode)}</div>
                            <div class="text-muted font-11 ent-num">Was: ${escapeHtml(data.current_price_formatted || '₹0')}${data.price_change_note ? ' (' + escapeHtml(data.price_change_note) + ')' : ''}</div>
                        </div>
                        <div class="col-12 col-sm-8 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_upd_prd_name">Product / Model Title *</label>
                            <input id="${cardId}_upd_prd_name" type="text" class="copilot-inline-input" data-param-key="product_name" value="${escapeHtml(p.product_name || '')}">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_upd_prd_hsn">HSN / SAC Code *</label>
                            <input id="${cardId}_upd_prd_hsn" type="text" class="copilot-inline-input ent-num" data-param-key="hsn" value="${escapeHtml(p.hsn || '')}">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_upd_prd_price">New Base Price (₹) *</label>
                            <input id="${cardId}_upd_prd_price" type="number" min="1" step="0.01" class="copilot-inline-input ent-num" data-param-key="sell_price" value="${escapeHtml(String(p.sell_price || ''))}">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_upd_prd_qty">Stock / Unit Qty</label>
                            <input id="${cardId}_upd_prd_qty" type="number" min="0" step="1" class="copilot-inline-input ent-num" data-param-key="qnty" value="${escapeHtml(String(p.qnty || '1'))}">
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_upd_prd_desc">Technical Specifications</label>
                            <textarea id="${cardId}_upd_prd_desc" rows="2" class="copilot-inline-input" data-param-key="item_description" style="resize: vertical;">${escapeHtml(p.item_description || '')}</textarea>
                        </div>
                    </div>
                `;

            } else if (actionName === 'delete-unused-product') {
                const p = data.params || {};
                const pCode = data.product_code || ('PRD-' + entityId);
                const pName = data.product_name || p.product_name || ('Product #' + entityId);

                title = data.title || `Remove Unused Product · ${pCode}`;
                subtitle = 'Permanent catalog cleanup after verifying zero quotation & Proforma Invoice links.';
                headerIcon = 'fa-trash-alt';
                confirmBtnLabel = 'Confirm Permanent Removal';
                confirmBtnIcon = 'fa-trash-alt';
                confirmBtnClass = 'ent-btn-danger';
                tableAuditNote = 'Removes this unused item from your product catalog after verifying zero quotations or PIs reference it.';

                preflightHtml = `
                    <div class="copilot-notice-banner is-success">
                        <span><i class="fa fa-check-circle mr-1.5"></i> Dependency check passed: <strong>0 Quotations</strong> and <strong>0 Proforma Invoices</strong> reference <strong>${escapeHtml(pCode)}</strong>.</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2">
                            <span class="copilot-action-field-label">Catalog SKU &amp; Item</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(pName)}</div>
                            <div class="text-muted font-11 ent-num">${escapeHtml(pCode)} &middot; HSN ${escapeHtml(data.hsn || '—')}</div>
                        </div>
                        <div class="col-6 col-sm-3 mb-2">
                            <span class="copilot-action-field-label">List Price</span>
                            <div class="font-weight-bold text-dark font-13 ent-num">${escapeHtml(data.sell_price_formatted || '₹0')}</div>
                        </div>
                        <div class="col-6 col-sm-3 mb-2">
                            <span class="copilot-action-field-label">Stock Qty</span>
                            <div class="font-weight-bold text-dark font-13 ent-num">${escapeHtml(String(data.qnty || '0'))}</div>
                        </div>
                        <div class="col-12 mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_del_prd_reason">Removal Reason (Optional)</label>
                            <input id="${cardId}_del_prd_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(p.reason || '')}" placeholder="e.g. Discontinued model with zero quotes">
                        </div>
                    </div>
                `;

            } else if (actionName === 'snooze-cadence-reminder') {
                const p = data.params || {};
                const qNo = data.quote_no || p.quote_no || ('#' + entityId);
                const compName = data.company_name || p.company_name || 'Customer';
                const snoozeDate = data.snooze_date || p.snooze_date || '';
                const minDate = data.min_snooze_date || '';
                const maxDate = data.max_snooze_date || '';

                title = data.title || `Snooze Reminder · ${compName}`;
                subtitle = `Defers cadence reminder #${entityId} (${qNo}) and logs wake-up note on lead timeline.`;
                headerIcon = 'fa-clock';
                confirmBtnLabel = 'Confirm Snooze';
                confirmBtnIcon = 'fa-clock';
                confirmBtnClass = 'ent-btn-primary';
                tableAuditNote = 'Snoozes the follow-up reminder and adds a note to the customer timeline.';

                preflightHtml = `
                    <div class="copilot-notice-banner is-info">
                        <span><i class="fas fa-clock mr-1.5"></i> Reminder will automatically wake back into your pending queue on <strong>${escapeHtml(snoozeDate)}</strong>.</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2">
                            <span class="copilot-action-field-label">Customer &amp; Quotation</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(compName)}</div>
                            <div class="text-muted font-11 ent-num">Reminder #${entityId} &middot; ${escapeHtml(qNo)} &middot; ${escapeHtml(data.stage_label || 'Touch #1')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <span class="copilot-action-field-label">Deal Value</span>
                            <div class="font-weight-bold text-dark font-13 ent-num">${escapeHtml(data.deal_value_formatted || '₹0')}</div>
                        </div>
                        <div class="col-12 col-sm-5 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_snooze_date">Wake-Up Date</label>
                            <input id="${cardId}_snooze_date" type="date" class="copilot-inline-input ent-num" data-param-key="snooze_date" value="${escapeHtml(snoozeDate)}" ${minDate ? `min="${escapeHtml(minDate)}"` : ''} ${maxDate ? `max="${escapeHtml(maxDate)}"` : ''}>
                        </div>
                        <div class="col-12 col-sm-7 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_snooze_reason">Snooze Reason (Optional)</label>
                            <input id="${cardId}_snooze_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(p.reason || '')}" placeholder="e.g. Client requested callback next week">
                        </div>
                    </div>
                `;

            } else if (actionName === 'approve-cadence-touchpoint') {
                const p = data.params || {};
                const qNo = data.quote_no || p.quote_no || ('#' + entityId);
                const compName = data.company_name || p.company_name || 'Account';
                const selCh = String(data.channel || p.channel || 'whatsapp').toLowerCase();
                const subjVal = String(data.email_subject || p.email_subject || '');
                const bodyVal = String(data.message_text || p.message_text || '');
                const cMobile = String(data.mobile || '');
                const cEmail = String(data.email || '');

                title = data.title || `Approve Touchpoint · ${compName}`;
                subtitle = `Approves cadence #${entityId} (${qNo}), updates draft copy, and logs outreach to lead timeline.`;
                headerIcon = 'fa-paper-plane';
                confirmBtnLabel = 'Approve & Send';
                confirmBtnIcon = 'fa-paper-plane';
                confirmBtnClass = 'ent-btn-primary';
                tableAuditNote = 'Marks the follow-up reminder as approved & sent and logs outreach on the customer timeline.';

                const contactHint = (cMobile || cEmail)
                    ? `${cMobile ? `Mobile: <strong>${escapeHtml(cMobile)}</strong>` : ''}${cMobile && cEmail ? ' &middot; ' : ''}${cEmail ? `Email: <strong>${escapeHtml(cEmail)}</strong>` : ''}`
                    : '<span class="text-danger">No mobile or email saved on lead record — update lead contact details before dispatching.</span>';

                preflightHtml = `
                    <div class="copilot-notice-banner is-info">
                        <span><i class="fas fa-address-card mr-1.5"></i> ${contactHint}</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2">
                            <span class="copilot-action-field-label">Account &amp; Quotation</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(compName)}</div>
                            <div class="text-muted font-11 ent-num">Touchpoint #${entityId} &middot; ${escapeHtml(qNo)} &middot; ${escapeHtml(data.stage_label || 'Touch #1')}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_cad_ch">Outreach Channel</label>
                            <select id="${cardId}_cad_ch" class="copilot-inline-input" data-param-key="channel"
                                onchange="const sw=document.getElementById('${cardId}_subj_wrap');if(sw){sw.style.display=this.value==='email'?'block':'none';}const ta=document.getElementById('${cardId}_cad_msg');if(ta&&!ta.dataset.userEdited){const d=ta.getAttribute('data-draft-'+this.value);if(d){ta.value=d;}}">
                                <option value="whatsapp" ${selCh === 'whatsapp' ? 'selected' : ''}>WhatsApp Touchpoint</option>
                                <option value="email" ${selCh === 'email' ? 'selected' : ''}>Email Follow-up</option>
                                <option value="call" ${selCh === 'call' ? 'selected' : ''}>Phone Call Script Log</option>
                            </select>
                        </div>
                        <div class="col-12 mb-2" id="${cardId}_subj_wrap" style="display:${selCh === 'email' ? 'block' : 'none'};">
                            <label class="copilot-action-field-label" for="${cardId}_cad_subj">Email Subject</label>
                            <input id="${cardId}_cad_subj" type="text" class="copilot-inline-input" data-param-key="email_subject" value="${escapeHtml(subjVal)}">
                        </div>
                        <div class="col-12 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_cad_msg">Message / Call Script Copy</label>
                            <textarea id="${cardId}_cad_msg" rows="4" class="copilot-inline-input" style="min-height:84px; line-height:1.45;" data-param-key="message_text"
                                data-draft-whatsapp="${escapeHtml(data.whatsapp_draft || bodyVal)}"
                                data-draft-email="${escapeHtml(data.email_draft || bodyVal)}"
                                data-draft-call="${escapeHtml(data.call_script || bodyVal)}"
                                oninput="this.dataset.userEdited='1';">${escapeHtml(bodyVal)}</textarea>
                        </div>
                    </div>
                `;

            } else if (actionName === 'move-cadence-quote-to-cold') {
                const p = data.params || {};
                const qNo = data.quote_no || p.quote_no || ('QT-' + entityId);
                const compName = data.company_name || p.company_name || 'Account';
                const openCnt = Number(data.open_cadence_count || 0);
                const curSt = data.current_status || 'Pending';

                title = data.title || `Move to Cold Follow-up · ${compName}`;
                subtitle = `Archives quotation ${qNo} to Cold Followup and pauses pending cadence automation.`;
                headerIcon = 'fa-snowflake';
                confirmBtnLabel = 'Confirm Move to Cold';
                confirmBtnIcon = 'fa-snowflake';
                confirmBtnClass = 'ent-btn-warning';
                tableAuditNote = 'Marks the quotation Cold Follow-up, closes pending reminders, and logs the update.';

                preflightHtml = `
                    <div class="copilot-notice-banner is-warning">
                        <span><i class="fas fa-snowflake mr-1.5"></i> ${openCnt > 0 ? `<strong>${openCnt}</strong> open cadence reminder(s) on this quote will be closed.` : 'Quote will be moved out of active follow-up into Cold Followup.'}</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-6 mb-2">
                            <span class="copilot-action-field-label">Account &amp; Quotation</span>
                            <div class="font-weight-bold text-dark font-13">${escapeHtml(compName)}</div>
                            <div class="text-muted font-11 ent-num">${escapeHtml(qNo)} &middot; Current: ${escapeHtml(curSt)}</div>
                        </div>
                        <div class="col-12 col-sm-6 mb-2">
                            <span class="copilot-action-field-label">Deal Value</span>
                            <div class="font-weight-bold text-dark font-13 ent-num">${escapeHtml(data.deal_value_formatted || '₹0')}</div>
                        </div>
                        <div class="col-12 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_cold_reason">Archival Reason</label>
                            <input id="${cardId}_cold_reason" type="text" class="copilot-inline-input" data-param-key="reason" value="${escapeHtml(data.reason || p.reason || '')}" placeholder="e.g. Budget deferred after 3 unresponsive follow-ups">
                        </div>
                    </div>
                `;

            } else if (actionName === 'run-cadence-due-scan') {
                const p = data.params || {};
                const maxDrafts = Number(data.max_new_drafts || p.max_new_drafts || 12);
                const refCh = Boolean(data.refresh_changed || p.refresh_changed === '1');
                const genMode = String(data.generation_mode || p.generation_mode || 'ai');

                title = data.title || 'Trigger Daily Cadence Follow-Up Scan';
                subtitle = `Scans ${Number(data.eligible_quote_count || 0)} open proposal(s) across ${escapeHtml(data.scope_label || 'workspace')} and queues due Day 2, 4, 8, 14 reminders.`;
                headerIcon = 'fa-sync-alt';
                confirmBtnLabel = 'Run Cadence Scan';
                confirmBtnIcon = 'fa-play';
                confirmBtnClass = 'ent-btn-primary';
                tableAuditNote = 'Adds newly due follow-up drafts (Day 2, 4, 8, and 14) to your pending queue.';

                preflightHtml = `
                    <div class="copilot-notice-banner is-info">
                        <span><i class="fas fa-bullseye mr-1.5"></i> Currently <strong>${Number(data.current_pending_count || 0)} pending</strong> and <strong>${Number(data.current_snoozed_count || 0)} snoozed</strong> reminders in queue. Existing unchanged drafts are preserved automatically.</span>
                    </div>
                `;

                detailsHtml = `
                    <div class="row font-12 align-items-start">
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_scan_max">Max New Drafts (1-25)</label>
                            <input id="${cardId}_scan_max" type="number" min="1" max="25" class="copilot-inline-input ent-num" data-param-key="max_new_drafts" value="${maxDrafts}">
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_scan_mode">Draft Engine</label>
                            <select id="${cardId}_scan_mode" class="copilot-inline-input" data-param-key="generation_mode">
                                <option value="ai" ${genMode === 'ai' ? 'selected' : ''}>AI Personalized Drafts</option>
                                <option value="fast_template" ${genMode === 'fast_template' ? 'selected' : ''}>Fast Template Drafts</option>
                            </select>
                        </div>
                        <div class="col-12 col-sm-4 mb-2">
                            <label class="copilot-action-field-label" for="${cardId}_scan_refresh">Scan Mode</label>
                            <select id="${cardId}_scan_refresh" class="copilot-inline-input" data-param-key="refresh_changed">
                                <option value="0" ${!refCh ? 'selected' : ''}>Queue New &amp; Refresh</option>
                                <option value="1" ${refCh ? 'selected' : ''}>Changed Context Only</option>
                            </select>
                        </div>
                    </div>
                `;

            } else {
                // Default create-lead
                const sourcesList = Array.isArray(data.available_sources) && data.available_sources.length
                    ? data.available_sources
                    : [sourceName];
                const reps = Array.isArray(data.available_reps) ? data.available_reps : [];
                const canAssign = Boolean(data.can_assign) && reps.length > 0;
                const assignedTo = parseInt(data.assigned_to || (data.params ? data.params.assigned_to : 0), 10);

                title = data.title || 'New Inbound Lead';
                subtitle = 'Review or complete any missing lead fields before creating this record.';
                headerIcon = 'fa-user-plus';
                confirmBtnLabel = 'Create Lead';

                const dupWarning = Boolean(data.duplicate_warning);
                const dupMsg = data.duplicate_message || '';
                if (dupWarning) {
                    preflightHtml = `
                        <div class="copilot-notice-banner is-warn">
                            <span><i class="fa fa-exclamation-triangle mr-1.5"></i> <strong>Duplicate Notice:</strong> ${escapeHtml(dupMsg)}</span>
                        </div>
                    `;
                }

                detailsHtml = `
                    <div class="row font-12">
                        <div class="col-12 col-sm-6 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_company">Company Name *</label>
                            <input id="${cardId}_company" type="text" class="copilot-inline-input" data-param-key="company" value="${escapeHtml(company)}" placeholder="Company or account name">
                        </div>
                        <div class="col-12 col-sm-6 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_contact">Contact Person</label>
                            <input id="${cardId}_contact" type="text" class="copilot-inline-input" data-param-key="name" value="${escapeHtml(contact)}" placeholder="Primary contact name">
                        </div>
                        <div class="col-12 col-sm-4 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_mobile">Phone Number</label>
                            <input id="${cardId}_mobile" type="tel" class="copilot-inline-input" data-param-key="mobile" value="${escapeHtml(mobile === 'N/A' ? '' : mobile)}" placeholder="10-digit mobile">
                        </div>
                        <div class="col-12 col-sm-4 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_email">Email</label>
                            <input id="${cardId}_email" type="email" class="copilot-inline-input" data-param-key="email" value="${escapeHtml(email === 'N/A' ? '' : email)}" placeholder="name@company.com">
                        </div>
                        <div class="col-12 col-sm-4 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_city">City</label>
                            <input id="${cardId}_city" type="text" class="copilot-inline-input" data-param-key="city" value="${escapeHtml(city === 'N/A' ? '' : city)}" placeholder="e.g. Mumbai">
                        </div>
                        <div class="col-12 col-sm-4 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_value">Estimated Value (&#8377;)</label>
                            <input id="${cardId}_value" type="text" class="copilot-inline-input" data-param-key="lead_value" value="${escapeHtml(String(leadVal || 0))}" placeholder="e.g. 2500000 or 25L">
                        </div>
                        <div class="col-12 col-sm-4 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_source">Source</label>
                            <select id="${cardId}_source" class="copilot-inline-select" data-param-key="source_name">
                                ${sourcesList.map(src => `<option value="${escapeHtml(src)}" ${src === sourceName ? 'selected' : ''}>${escapeHtml(src)}</option>`).join('')}
                            </select>
                        </div>
                        <div class="col-12 col-sm-4 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_gst">GSTIN (Optional)</label>
                            <input id="${cardId}_gst" type="text" class="copilot-inline-input text-uppercase" data-param-key="gst" value="${escapeHtml(gst)}" placeholder="15-char GSTIN">
                        </div>
                        ${canAssign ? `
                        <div class="col-12 col-sm-4 mb-2.5">
                            <label class="copilot-action-field-label" for="${cardId}_owner">Assign Owner</label>
                            <select id="${cardId}_owner" class="copilot-inline-select" data-param-key="assigned_to">
                                ${reps.map(r => `<option value="${r.id}" ${parseInt(r.id, 10) === assignedTo ? 'selected' : ''}>${escapeHtml(r.fullname)}</option>`).join('')}
                            </select>
                        </div>
                        ` : ''}
                        <div class="col-12 ${canAssign ? 'col-sm-8' : ''} mb-1">
                            <label class="copilot-action-field-label" for="${cardId}_note">Initial Note</label>
                            <input id="${cardId}_note" type="text" class="copilot-inline-input" data-param-key="note" value="${escapeHtml(note)}" placeholder="Requirement or context...">
                        </div>
                    </div>
                `;
            }

            // Follow-up quick prompts
            const footerActionsHtml = entRenderFollowUpBar(data.follow_up_pills);

            return `
                <div id="${cardId}" class="copilot-generative-card copilot-action-card" data-action="${escapeHtml(actionName)}" data-entity="${entityId}" data-token="${escapeHtml(token)}" data-nonce="${escapeHtml(nonce)}" data-params='${escapeHtml(paramsJson)}'>
                    <div class="copilot-action-card-header">
                        <div class="d-flex align-items-center" style="min-width: 0; flex: 1 1 220px; gap: 10px;">
                            <div class="ent-icon-box">
                                <i class="fa ${headerIcon}"></i>
                            </div>
                            <div style="min-width: 0; flex: 1 1 auto;">
                                <div class="font-weight-600 text-dark font-13.5">${escapeHtml(title)}</div>
                                <div class="text-muted font-11.5">${escapeHtml(subtitle)}</div>
                            </div>
                        </div>
                        <span class="ent-badge ent-badge-warn">Review &amp; Confirm</span>
                    </div>

                    <div class="p-3">
                        ${preflightHtml}

                        <div class="copilot-action-surface">
                            ${detailsHtml}
                        </div>

                        <div id="${cardId}_errorSlot"></div>

                        <div class="copilot-action-controls d-flex align-items-center justify-content-between flex-wrap pt-1" style="gap: 10px;">
                            <div class="text-muted font-11" style="flex: 1 1 220px;">
                                ${tableAuditNote}
                            </div>
                            <div class="copilot-action-footer-btns">
                                <button type="button" class="ent-btn-sm" style="padding: 6px 14px; font-size: 12px;" onclick="dismissCopilotCard('${cardId}')">
                                    Cancel
                                </button>
                                <button type="button" class="ent-btn-sm is-primary" style="padding: 6px 14px; font-size: 12px;" id="${cardId}_btnConfirm" onclick="executeCopilotAction('${cardId}')">
                                    <i class="fa ${confirmBtnIcon}"></i> <span class="copilot-confirm-text">${confirmBtnLabel}</span>
                                </button>
                            </div>
                        </div>
                    </div>
                </div>

                ${footerActionsHtml}
            `;
        }

        window.syncCreateQuoteProduct = function (cardId, selectEl) {
            if (!selectEl) return;
            const opt = selectEl.options[selectEl.selectedIndex];
            if (!opt) return;
            const rateEl = document.getElementById(cardId + '_quote_rate');
            const descEl = document.getElementById(cardId + '_quote_desc');
            const hsnEl = document.getElementById(cardId + '_quote_hsn');
            const r = Number(opt.getAttribute('data-rate') || 0);
            if (rateEl && r > 0) rateEl.value = r;
            if (descEl) descEl.value = opt.getAttribute('data-name') || '';
            if (hsnEl) hsnEl.value = opt.getAttribute('data-hsn') || '';
            syncCreateQuoteTotals(cardId);
        };

        window.syncCreateQuoteTotals = function (cardId) {
            const qty = Math.max(0, Number((document.getElementById(cardId + '_quote_qty') || {}).value || 0));
            const rate = Math.max(0, Number((document.getElementById(cardId + '_quote_rate') || {}).value || 0));
            const disc = Math.min(90, Math.max(0, Number((document.getElementById(cardId + '_quote_disc') || {}).value || 0)));
            const taxType = String((document.getElementById(cardId + '_quote_tax_type') || {}).value || 'intra').toLowerCase();
            const taxRate = taxType === 'exempt' ? 0 : Number((document.getElementById(cardId + '_quote_tax_rate') || {}).value || 18);
            const sub = qty * rate * (1 - disc / 100);
            const tax = sub * (taxRate / 100);
            const grand = Math.round(sub + tax);
            const estEl = document.getElementById(cardId + '_quote_est_total');
            const subEl = document.getElementById(cardId + '_quote_est_sub');
            if (estEl) estEl.textContent = '₹' + grand.toLocaleString('en-IN');
            if (subEl) subEl.textContent = taxType === 'exempt' ? 'Tax Exempt' : ('Incl. ' + taxType.toUpperCase() + ' GST (' + taxRate + '%)');
        };

        window.syncUpdateQuoteDiscountPreview = function (cardId) {
            const meta = (window._copilotDiscountCards || {})[cardId];
            if (!meta) return;
            const modeEl = document.getElementById(cardId + '_disc_mode');
            const pctEl = document.getElementById(cardId + '_disc_pct');
            const projEl = document.getElementById(cardId + '_proj_total');
            const savEl = document.getElementById(cardId + '_proj_savings');
            const mode = modeEl ? modeEl.value : 'set_uniform';
            const rawPct = Number(pctEl ? pctEl.value : 0);
            const pct = isNaN(rawPct) ? 0 : Math.min(90, Math.max(0, rawPct));

            let sub = 0;
            (meta.items || []).forEach(it => {
                const effDisc = Math.min(90, Math.max(0, mode === 'add_extra' ? (Number(it.cur_discount || 0) + pct) : pct));
                sub += Number(it.qty || 0) * Number(it.rate || 0) * (1 - effDisc / 100);
            });
            const tax = meta.taxType === 'exempt' ? 0 : (sub * (Number(meta.taxRate || 0) / 100));
            const projGrand = Math.round(sub + tax);
            const diff = Math.round(Number(meta.currentGrand || 0) - projGrand);
            if (projEl) projEl.textContent = '₹' + projGrand.toLocaleString('en-IN');
            if (savEl) {
                if (diff >= 0) {
                    savEl.className = 'text-success font-11 ent-num font-weight-600';
                    savEl.textContent = 'Saves ₹' + diff.toLocaleString('en-IN');
                } else {
                    savEl.className = 'text-warning font-11 ent-num font-weight-600';
                    savEl.textContent = '+₹' + Math.abs(diff).toLocaleString('en-IN') + ' vs current';
                }
            }
        };

        window.syncCopilotStageLabel = function (cardId, newStage) {
            const btn = document.getElementById(cardId + '_btnConfirm');
            if (btn) {
                const txt = btn.querySelector('.copilot-confirm-text');
                if (txt) txt.textContent = 'Move to ' + newStage;
            }
        };

        window.syncCopilotRepSelect = function (cardId, selectEl) {
            const opt = selectEl && selectEl.options[selectEl.selectedIndex];
            const repName = opt ? (opt.getAttribute('data-rep-name') || opt.textContent) : 'Owner';
            const btn = document.getElementById(cardId + '_btnConfirm');
            if (btn) {
                const txt = btn.querySelector('.copilot-confirm-text');
                if (txt) txt.textContent = 'Assign to ' + repName.replace(/\s*\(Current\)$/, '');
            }
        };

        window.selectActivityChannel = function (cardId, channelKey, channelLabel, pillEl) {
            const card = document.getElementById(cardId);
            if (!card) return;
            const hidden = document.getElementById(cardId + '_activity_type');
            if (hidden) hidden.value = channelKey;
            card.querySelectorAll('.copilot-channel-pill').forEach(p => p.classList.remove('active'));
            if (pillEl) pillEl.classList.add('active');
            const btn = document.getElementById(cardId + '_btnConfirm');
            if (btn) {
                const txt = btn.querySelector('.copilot-confirm-text');
                if (txt) txt.textContent = 'Log ' + channelLabel + ' Activity';
            }
        };

        window.syncBulkReassignSelection = function (cardId, toRepName) {
            const card = document.getElementById(cardId);
            if (!card) return;
            const cbs = Array.from(card.querySelectorAll('.copilot-bulk-cb'));
            const checked = cbs.filter(cb => cb.checked);
            const totalVal = checked.reduce((acc, cb) => acc + (parseFloat(cb.getAttribute('data-lead-val')) || 0), 0);

            const selectAll = document.getElementById(cardId + '_selectAll');
            if (selectAll) {
                selectAll.checked = checked.length === cbs.length && cbs.length > 0;
            }
            const summary = document.getElementById(cardId + '_selectedSummary');
            if (summary) {
                summary.textContent = checked.length + ' selected \u2022 ' + formatCopilotINR(totalVal);
            }
            const btn = document.getElementById(cardId + '_btnConfirm');
            if (btn) {
                const txt = btn.querySelector('.copilot-confirm-text');
                if (txt) txt.textContent = 'Reassign ' + checked.length + ' Lead' + (checked.length === 1 ? '' : 's') + ' to ' + toRepName;
            }
        };

        window.toggleAllBulkReassign = function (cardId, isChecked, toRepName) {
            const card = document.getElementById(cardId);
            if (!card) return;
            card.querySelectorAll('.copilot-bulk-cb').forEach(cb => { cb.checked = isChecked; });
            syncBulkReassignSelection(cardId, toRepName);
        };

        window.dismissCopilotCard = function (cardId) {
            const card = document.getElementById(cardId);
            if (!card) return;

            const actionName = card.getAttribute('data-action');
            const entityId = card.getAttribute('data-entity') || 0;
            const token = card.getAttribute('data-token') || '';
            const nonce = card.getAttribute('data-nonce') || '';

            if (token && window.WESAL_COPILOT_BRIDGE && typeof window.WESAL_COPILOT_BRIDGE.confirmAction === 'function') {
                window.WESAL_COPILOT_BRIDGE.confirmAction({
                    action_name: actionName,
                    entity_id: parseInt(entityId, 10) || 0,
                    token: token,
                    nonce: nonce,
                    decision: 'dismiss',
                    params: {}
                }).catch(() => {});
            }

            card.style.opacity = '0.72';
            card.style.borderTopColor = '#94a3b8';
            card.innerHTML = `<div class="p-3 text-muted font-12 text-center"><i class="fa fa-times-circle mr-1"></i> Cancelled &mdash; no changes were saved to CRM.</div>`;
        };

        function showCopilotCardError(cardId, title, message) {
            const slot = document.getElementById(cardId + '_errorSlot');
            if (!slot) return;
            slot.innerHTML = `
                <div class="alert alert-danger mb-3 p-2.5 font-12 d-flex align-items-start rounded border" style="gap: 8px;">
                    <i class="fa fa-exclamation-triangle text-danger mt-0.5 font-14"></i>
                    <div><strong>${escapeHtml(title)}:</strong> ${escapeHtml(message)}</div>
                </div>
            `;
        }

        window.executeCopilotAction = function (cardId) {
            const card = document.getElementById(cardId);
            if (!card) return;

            const btn = document.getElementById(cardId + '_btnConfirm');
            if (btn && btn.disabled) {
                return;
            }

            const slot = document.getElementById(cardId + '_errorSlot');
            if (slot) slot.innerHTML = '';

            const actionName = card.getAttribute('data-action');
            const entityId = card.getAttribute('data-entity') || 0;
            const token = card.getAttribute('data-token');
            const nonce = card.getAttribute('data-nonce') || '';

            let paramsObj = {};
            try {
                paramsObj = JSON.parse(card.getAttribute('data-params') || '{}') || {};
            } catch (e) {
                paramsObj = {};
            }

            // Collect inline edited inputs & selectors
            card.querySelectorAll('[data-param-key]').forEach(el => {
                const key = el.getAttribute('data-param-key');
                if (key) {
                    if (el.type === 'checkbox') {
                        paramsObj[key] = el.checked ? '1' : '0';
                    } else {
                        paramsObj[key] = el.value !== undefined ? String(el.value).trim() : '';
                    }
                }
            });

            if (actionName === 'assign-lead-to-rep') {
                const repSel = document.getElementById(cardId + '_rep_id');
                if (repSel) {
                    const opt = repSel.options[repSel.selectedIndex];
                    paramsObj.rep_id = parseInt(repSel.value, 10) || 0;
                    if (opt) {
                        paramsObj.rep_name = opt.getAttribute('data-rep-name') || opt.textContent.replace(/\s*\(Current\)$/, '').trim();
                    }
                }
            }

            if (actionName === 'bulk-reassign-stale-leads') {
                const cbs = Array.from(card.querySelectorAll('.copilot-bulk-cb'));
                if (cbs.length > 0) {
                    const selectedIds = cbs.filter(cb => cb.checked).map(cb => parseInt(cb.getAttribute('data-lead-id'), 10)).filter(id => id > 0);
                    if (selectedIds.length === 0) {
                        showCopilotCardError(cardId, 'Selection Required', 'Select at least one lead to reassign.');
                        return;
                    }
                    paramsObj.lead_ids = selectedIds;
                    paramsObj.lead_count = selectedIds.length;
                }
            }

            if (actionName === 'create-lead' && !paramsObj.company) {
                showCopilotCardError(cardId, 'Missing Field', 'Company name is required to create a new lead.');
                return;
            }

            if (actionName === 'update-quotation-discount') {
                const dp = Number(paramsObj.discount_pct);
                if (paramsObj.discount_pct === '' || isNaN(dp) || dp < 0 || dp > 90) {
                    showCopilotCardError(cardId, 'Invalid Discount', 'Enter a valid discount percentage between 0% and 90%.');
                    return;
                }
            }

            if (actionName === 'clone-quotation' && paramsObj.override_discount !== '') {
                const od = Number(paramsObj.override_discount);
                if (isNaN(od) || od < 0 || od > 90) {
                    showCopilotCardError(cardId, 'Invalid Discount', 'Optional revision discount must be between 0% and 90%.');
                    return;
                }
            }

            if (actionName === 'send-quotation-email' || actionName === 'send-pi-email') {
                if (!paramsObj.to_email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(paramsObj.to_email)) {
                    showCopilotCardError(cardId, 'Invalid Email', 'Enter a valid recipient email address.');
                    return;
                }
                if (!paramsObj.subject) {
                    showCopilotCardError(cardId, 'Missing Subject', 'Please enter an email subject.');
                    return;
                }
                if (!paramsObj.message) {
                    showCopilotCardError(cardId, 'Missing Message', 'Please enter the email body message.');
                    return;
                }
            }

            if (actionName === 'add-lead-activity') {
                if (!paramsObj.title) {
                    showCopilotCardError(cardId, 'Missing Headline', 'Please enter a brief headline for this activity.');
                    return;
                }
                if (!paramsObj.description) {
                    paramsObj.description = paramsObj.title;
                }
            }

            if (actionName === 'record-order-payment') {
                const amt = Number(paramsObj.amount || 0);
                if (!amt || isNaN(amt) || amt <= 0) {
                    showCopilotCardError(cardId, 'Invalid Amount', 'Enter a valid payment amount greater than ₹0.');
                    return;
                }
            }

            if (actionName === 'update-order-dispatch-details') {
                if (!paramsObj.lr_number || !String(paramsObj.lr_number).trim()) {
                    showCopilotCardError(cardId, 'Missing LR Number', 'Please enter the transporter LR / Docket tracking number.');
                    return;
                }
            }

            if (actionName === 'send-payment-reminder') {
                const remCh = String(paramsObj.channel || '').toLowerCase();
                if (!['email', 'whatsapp', 'both'].includes(remCh)) {
                    showCopilotCardError(cardId, 'Invalid Channel', 'Select Email, WhatsApp, or Both.');
                    return;
                }
                if ((remCh === 'email' || remCh === 'both') && (!paramsObj.to_email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(paramsObj.to_email))) {
                    showCopilotCardError(cardId, 'Invalid Email', 'Enter a valid buyer email address for the Email reminder.');
                    return;
                }
                if ((remCh === 'email' || remCh === 'both') && (!paramsObj.subject || !String(paramsObj.subject).trim())) {
                    showCopilotCardError(cardId, 'Missing Subject', 'Please enter an email subject for the payment reminder.');
                    return;
                }
                if ((remCh === 'whatsapp' || remCh === 'both') && (!paramsObj.mobile || String(paramsObj.mobile).replace(/\D+/g, '').length < 8)) {
                    showCopilotCardError(cardId, 'Invalid Phone', 'Enter a valid WhatsApp phone number (at least 8 digits).');
                    return;
                }
                if (!paramsObj.message || !String(paramsObj.message).trim()) {
                    showCopilotCardError(cardId, 'Missing Message', 'Please enter the payment reminder message.');
                    return;
                }
            }

            if (actionName === 'cancel-order') {
                if (!paramsObj.reason || String(paramsObj.reason).trim().length < 3) {
                    showCopilotCardError(cardId, 'Missing Reason', 'Please provide a cancellation reason (at least 3 characters).');
                    return;
                }
            }

            if (actionName === 'create-product' || actionName === 'update-product') {
                const pName = String(paramsObj.product_name || '').trim();
                const pHsn = String(paramsObj.hsn || '').replace(/\s+/g, '');
                const pPrice = Number(paramsObj.sell_price || 0);
                const pQty = Number(paramsObj.qnty);
                if (!pName) {
                    showCopilotCardError(cardId, 'Missing Title', 'Product model name is required.');
                    return;
                }
                if (!/^[A-Za-z0-9]{4,12}$/.test(pHsn) || !/\d/.test(pHsn)) {
                    showCopilotCardError(cardId, 'Invalid HSN', 'Enter a valid 4–12 character HSN / SAC code (e.g. 84148011).');
                    return;
                }
                if (!pPrice || isNaN(pPrice) || pPrice <= 0) {
                    showCopilotCardError(cardId, 'Invalid Price', 'Standard selling price must be greater than ₹0.');
                    return;
                }
                if (paramsObj.qnty !== '' && (isNaN(pQty) || pQty < 0)) {
                    showCopilotCardError(cardId, 'Invalid Stock', 'Available stock quantity must be 0 or greater.');
                    return;
                }
            }

            if (actionName === 'approve-cadence-touchpoint') {
                if (!paramsObj.message_text || !String(paramsObj.message_text).trim()) {
                    showCopilotCardError(cardId, 'Missing Copy', 'Please enter or keep a follow-up message before sending.');
                    return;
                }
            }

            if (actionName === 'run-cadence-due-scan') {
                const mx = Number(paramsObj.max_new_drafts || 12);
                if (isNaN(mx) || mx < 1 || mx > 25) {
                    showCopilotCardError(cardId, 'Invalid Batch Size', 'Max new drafts must be between 1 and 25.');
                    return;
                }
            }

            const originalBtnHtml = btn ? btn.innerHTML : '';
            if (btn) {
                btn.disabled = true;
                btn.innerHTML = `<i class="fa fa-spinner fa-spin mr-1.5"></i> Saving...`;
            }

            const execPromise = (window.WESAL_COPILOT_BRIDGE && typeof window.WESAL_COPILOT_BRIDGE.confirmAction === 'function')
                ? window.WESAL_COPILOT_BRIDGE.confirmAction({
                    action_name: actionName,
                    entity_id: parseInt(entityId, 10) || 0,
                    token: token,
                    nonce: nonce,
                    decision: 'execute',
                    params: paramsObj
                })
                : Promise.reject(new Error('Copilot confirmation bridge unavailable.'));

            execPromise
            .then(res => {
                if (res.success) {
                    const leadId = escapeHtml(res.data ? res.data.lead_id : entityId);
                    const co = res.data ? res.data.company : '';
                    let successHeading = `Lead #${leadId} Updated`;
                    if (actionName === 'create-lead') {
                        const codeTag = res.data && res.data.lead_code ? ` (${escapeHtml(res.data.lead_code)})` : '';
                        successHeading = `Lead #${leadId}${codeTag} Created: ${escapeHtml(co)}`;
                    } else if (actionName === 'update-lead-status') {
                        const st = res.data ? res.data.new_stage : 'Updated';
                        successHeading = `Lead #${leadId} Moved to ${escapeHtml(st)}`;
                    } else if (actionName === 'update-lead-details') {
                        const fl = res.data ? res.data.field_label : 'Details';
                        successHeading = `Lead #${leadId} ${escapeHtml(fl)} Updated`;
                    } else if (actionName === 'assign-lead-to-rep') {
                        const rep = res.data ? res.data.rep_name : 'Sales Rep';
                        successHeading = `Lead #${leadId} Assigned to ${escapeHtml(rep)}`;
                    } else if (actionName === 'bulk-reassign-stale-leads') {
                        const cnt = escapeHtml(res.data ? res.data.reassigned_count : 'Multiple');
                        const rep = res.data ? res.data.to_rep_name : 'Sales Rep';
                        successHeading = `${cnt} Leads Reassigned to ${escapeHtml(rep)}`;
                    } else if (actionName === 'add-lead-activity') {
                        const at = res.data ? res.data.activity_type : 'activity';
                        const atCap = at.charAt(0).toUpperCase() + at.slice(1);
                        successHeading = `${escapeHtml(atCap)} Logged for Lead #${leadId}`;
                    } else if (actionName === 'archive-cold-lead') {
                        successHeading = `Lead #${leadId} Moved to Cold`;
                    } else if (actionName === 'merge-duplicate-leads') {
                        const pId = escapeHtml(res.data ? res.data.primary_lead_id : leadId);
                        const dId = escapeHtml(res.data ? res.data.duplicate_lead_id : '');
                        successHeading = `Merged Lead #${dId} into #${pId}`;
                    } else if (actionName === 'create-quotation') {
                        const qNo = res.data && res.data.quote_number ? res.data.quote_number : '';
                        const totF = res.data && res.data.grand_total_formatted ? ` (${res.data.grand_total_formatted})` : '';
                        successHeading = `Quotation #${escapeHtml(qNo)} Created${escapeHtml(totF)}`;
                    } else if (actionName === 'update-quotation-status') {
                        const qNo = res.data && res.data.quote_number ? res.data.quote_number : entityId;
                        const stLbl = res.data && res.data.new_status_label ? res.data.new_status_label : 'Updated';
                        successHeading = `Quotation #${escapeHtml(qNo)} Marked ${escapeHtml(stLbl)}`;
                    } else if (actionName === 'update-quotation-discount') {
                        const qNo = res.data && res.data.quote_number ? res.data.quote_number : entityId;
                        const totF = res.data && res.data.new_grand_formatted ? ` (${res.data.new_grand_formatted})` : '';
                        successHeading = `Discount Applied to #${escapeHtml(qNo)}${escapeHtml(totF)}`;
                    } else if (actionName === 'clone-quotation') {
                        const qNo = res.data && res.data.quote_number ? res.data.quote_number : '';
                        const totF = res.data && res.data.grand_total_formatted ? ` (${res.data.grand_total_formatted})` : '';
                        successHeading = `Revision #${escapeHtml(qNo)} Cloned${escapeHtml(totF)}`;
                    } else if (actionName === 'convert-quote-to-pi') {
                        const piNo = res.data && res.data.pi_number ? res.data.pi_number : '';
                        const totF = res.data && res.data.grand_total_formatted ? ` (${res.data.grand_total_formatted})` : '';
                        successHeading = `Proforma Invoice #${escapeHtml(piNo)} Created${escapeHtml(totF)}`;
                    } else if (actionName === 'send-quotation-email') {
                        const qNo = res.data && res.data.quote_number ? res.data.quote_number : entityId;
                        const toAddr = res.data && res.data.to_email ? res.data.to_email : '';
                        successHeading = `Quotation #${escapeHtml(qNo)} Emailed${toAddr ? ' to ' + escapeHtml(toAddr) : ''}`;
                    } else if (actionName === 'delete-quotation') {
                        const qNo = res.data && res.data.quote_number ? res.data.quote_number : entityId;
                        successHeading = `Quotation #${escapeHtml(qNo)} Deleted`;
                    } else if (actionName === 'create-proforma-invoice') {
                        const piNo = res.data && res.data.pi_number ? res.data.pi_number : '';
                        const totF = res.data && res.data.grand_total_formatted ? ` (${res.data.grand_total_formatted})` : '';
                        successHeading = `Proforma Invoice #${escapeHtml(piNo)} Issued${escapeHtml(totF)}`;
                    } else if (actionName === 'update-pi-status') {
                        const piNo = res.data && res.data.pi_number ? res.data.pi_number : entityId;
                        const stLbl = res.data && res.data.new_status_label ? res.data.new_status_label : 'Updated';
                        successHeading = `Proforma Invoice #${escapeHtml(piNo)} Marked ${escapeHtml(stLbl)}`;
                    } else if (actionName === 'convert-pi-to-order' || actionName === 'create-order') {
                        const ordNo = res.data && res.data.order_number ? res.data.order_number : '';
                        successHeading = `Confirmed Sales Order #${escapeHtml(ordNo)} Created`;
                    } else if (actionName === 'send-pi-email') {
                        const piNo = res.data && res.data.pi_number ? res.data.pi_number : entityId;
                        const toAddr = res.data && res.data.to_email ? res.data.to_email : '';
                        successHeading = `Proforma Invoice #${escapeHtml(piNo)} Emailed${toAddr ? ' to ' + escapeHtml(toAddr) : ''}`;
                    } else if (actionName === 'delete-proforma-invoice') {
                        const piNo = res.data && res.data.pi_number ? res.data.pi_number : entityId;
                        successHeading = `Proforma Invoice #${escapeHtml(piNo)} Deleted`;
                    } else if (actionName === 'record-order-payment') {
                        const rcp = res.data && res.data.receipt_number ? res.data.receipt_number : '';
                        const amtF = res.data && res.data.amount_formatted ? res.data.amount_formatted : '';
                        successHeading = `Payment ${escapeHtml(rcp)} Recorded (${escapeHtml(amtF)})`;
                    } else if (actionName === 'update-order-status') {
                        const ordNo = res.data && res.data.order_number ? res.data.order_number : entityId;
                        const stLbl = res.data && res.data.new_stage_label ? res.data.new_stage_label : 'Updated';
                        successHeading = `Order #${escapeHtml(ordNo)} Marked ${escapeHtml(stLbl)}`;
                    } else if (actionName === 'update-order-dispatch-details') {
                        const lrNo = res.data && res.data.lr_number ? res.data.lr_number : '';
                        const ordNo = res.data && res.data.order_number ? res.data.order_number : entityId;
                        successHeading = `Dispatch LR #${escapeHtml(lrNo)} Logged (${escapeHtml(ordNo)})`;
                    } else if (actionName === 'send-payment-reminder') {
                        const ordNo = res.data && res.data.order_number ? res.data.order_number : entityId;
                        const balF = res.data && res.data.balance_due_formatted ? res.data.balance_due_formatted : '';
                        successHeading = `Payment Reminder Sent (${escapeHtml(ordNo)}${balF ? ' · ' + escapeHtml(balF) + ' Due' : ''})`;
                    } else if (actionName === 'cancel-order') {
                        const ordNo = res.data && res.data.order_number ? res.data.order_number : entityId;
                        successHeading = `Sales Order #${escapeHtml(ordNo)} Cancelled`;
                    } else if (actionName === 'create-product') {
                        const pCode = res.data && res.data.product_code ? res.data.product_code : '';
                        const pName = res.data && res.data.product_name ? res.data.product_name : '';
                        successHeading = `Product ${escapeHtml(pCode)} Created${pName ? ': ' + escapeHtml(pName) : ''}`;
                    } else if (actionName === 'update-product') {
                        const pCode = res.data && res.data.product_code ? res.data.product_code : entityId;
                        const newPF = res.data && res.data.sell_price_formatted ? ` (${res.data.sell_price_formatted})` : '';
                        successHeading = `Product ${escapeHtml(pCode)} Updated${escapeHtml(newPF)}`;
                    } else if (actionName === 'delete-unused-product') {
                        const pCode = res.data && res.data.product_code ? res.data.product_code : entityId;
                        const pName = res.data && res.data.product_name ? res.data.product_name : '';
                        successHeading = `Product ${escapeHtml(pCode)} Removed${pName ? ': ' + escapeHtml(pName) : ''}`;
                    } else if (actionName === 'snooze-cadence-reminder') {
                        const compName = res.data && res.data.company_name ? res.data.company_name : ('#' + entityId);
                        const wakeFmt = res.data && res.data.snooze_until_formatted ? ` Until ${res.data.snooze_until_formatted}` : '';
                        successHeading = `Reminder Snoozed · ${escapeHtml(compName)}${escapeHtml(wakeFmt)}`;
                    } else if (actionName === 'approve-cadence-touchpoint') {
                        const compName = res.data && res.data.company_name ? res.data.company_name : ('#' + entityId);
                        const chStr = res.data && res.data.channel ? res.data.channel.toUpperCase() : 'OUTREACH';
                        successHeading = `Touchpoint Approved · ${escapeHtml(compName)} (${escapeHtml(chStr)})`;
                    } else if (actionName === 'move-cadence-quote-to-cold') {
                        const qNo = res.data && res.data.quote_no ? res.data.quote_no : ('QT-' + entityId);
                        successHeading = `Moved ${escapeHtml(qNo)} to Cold Follow-up`;
                    } else if (actionName === 'run-cadence-due-scan') {
                        const newly = res.data && typeof res.data.newly_queued !== 'undefined' ? Number(res.data.newly_queued) : 0;
                        const scanned = res.data && typeof res.data.scanned_quotes !== 'undefined' ? Number(res.data.scanned_quotes) : 0;
                        successHeading = `Cadence Scan Complete · ${newly} Queued (${scanned} Scanned)`;
                    }

                    const isQuoteAction = ['create-quotation', 'update-quotation-status', 'update-quotation-discount', 'clone-quotation', 'send-quotation-email'].includes(actionName);
                    const isPiPrintAction = ['convert-quote-to-pi', 'create-proforma-invoice', 'update-pi-status', 'send-pi-email'].includes(actionName);
                    const isOrderAction = ['convert-pi-to-order', 'create-order', 'record-order-payment', 'update-order-status', 'update-order-dispatch-details', 'send-payment-reminder', 'cancel-order'].includes(actionName);
                    const isProductAction = ['create-product', 'update-product', 'delete-unused-product'].includes(actionName);
                    const isCadenceQuoteAction = ['snooze-cadence-reminder', 'approve-cadence-touchpoint', 'move-cadence-quote-to-cold'].includes(actionName);
                    const isCadenceScanAction = actionName === 'run-cadence-due-scan';
                    const resultQuoteId = (res.data && res.data.quotation_id) ? res.data.quotation_id : entityId;
                    let primaryBtnText = 'Open Lead #' + leadId;
                    if (isPiPrintAction) {
                        primaryBtnText = (actionName === 'send-pi-email') ? 'Open PI PDF' : 'Open PI Print';
                    } else if (isCadenceScanAction) {
                        primaryBtnText = 'Open Dashboard Queue';
                    } else if (isCadenceQuoteAction) {
                        primaryBtnText = 'Open Quotation';
                    } else if (isProductAction) {
                        primaryBtnText = 'Open Product Catalog';
                    } else if (isOrderAction) {
                        primaryBtnText = 'Open Orders List';
                    } else if (actionName === 'delete-proforma-invoice') {
                        primaryBtnText = 'Open PI List';
                    } else if (actionName === 'delete-quotation') {
                        primaryBtnText = 'Open Quotation List';
                    } else if (isQuoteAction) {
                        primaryBtnText = 'Open Quote PDF';
                    } else if (actionName === 'bulk-reassign-stale-leads') {
                        primaryBtnText = 'Open Lead List';
                    }

                    card.classList.add('is-confirmed');
                    card.innerHTML = `
                        <div class="ent-card-head">
                            <div class="ent-card-head-main">
                                <div class="ent-icon-box"><i class="fa fa-check text-success"></i></div>
                                <div style="min-width: 0;">
                                    <div class="ent-card-title">${successHeading}</div>
                                    <div class="ent-card-subtitle">${escapeHtml(res.message)}</div>
                                </div>
                            </div>
                            <div class="ent-card-head-actions">
                                <span class="ent-badge ent-badge-success">Saved</span>
                                <span class="text-muted font-11 ent-num">${escapeHtml(res.executed_at || 'Just now')}</span>
                            </div>
                        </div>
                        <div class="ent-card-foot">
                            <div class="d-flex align-items-center flex-wrap gap-2">
                                ${res.data && res.data.url ? `
                                    <a href="${safeHref(res.data.url)}" target="_blank" rel="noopener noreferrer" class="ent-btn-sm is-primary">
                                        ${escapeHtml(primaryBtnText)} <i class="fa fa-external-link-alt font-10"></i>
                                    </a>
                                ` : ''}
                                ${res.data && res.data.edit_pi_url ? `
                                    <a href="${safeHref(res.data.edit_pi_url)}" target="_blank" rel="noopener noreferrer" class="ent-btn-sm">
                                        Edit PI <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                    </a>
                                ` : ''}
                                ${res.data && res.data.edit_quote_url ? `
                                    <a href="${safeHref(res.data.edit_quote_url)}" target="_blank" rel="noopener noreferrer" class="ent-btn-sm">
                                        Edit Quotation <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                    </a>
                                ` : ''}
                                ${res.data && res.data.customer_360_url ? `
                                    <a href="${safeHref(res.data.customer_360_url)}" target="_blank" rel="noopener noreferrer" class="ent-btn-sm">
                                        Customer 360 <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                    </a>
                                ` : ''}
                                ${res.data && res.data.edit_url ? `
                                    <a href="${safeHref(res.data.edit_url)}" target="_blank" rel="noopener noreferrer" class="ent-btn-sm">
                                        Edit Product <i class="fa fa-external-link-alt font-10 text-muted"></i>
                                    </a>
                                ` : ''}
                                ${actionName === 'bulk-reassign-stale-leads' ? `
                                    <button type="button" class="ent-btn-sm" onclick="sendQuickPrompt('Show stale leads uncontacted for more than 7 days')">
                                        Check Remaining Stale Leads
                                    </button>
                                ` : actionName === 'delete-proforma-invoice' ? `
                                    <button type="button" class="ent-btn-sm" onclick="sendQuickPrompt('Show recent Proforma Invoices')">
                                        Check Recent PIs
                                    </button>
                                ` : isPiPrintAction ? `
                                    <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml('Get details for PI #' + entityId)}" onclick="sendPromptFromEl(this)">
                                        View PI Breakdown
                                    </button>
                                ` : actionName === 'delete-quotation' ? `
                                    <button type="button" class="ent-btn-sm" onclick="sendQuickPrompt('Show all pending quotations')">
                                        Check Pending Quotations
                                    </button>
                                ` : isQuoteAction ? `
                                    <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml('Get quotation details for #' + resultQuoteId)}" onclick="sendPromptFromEl(this)">
                                        View Quote Breakdown
                                    </button>
                                ` : (typeof isCadenceSnoozeAction !== 'undefined' && isCadenceSnoozeAction) ? `
                                    <button type="button" class="ent-btn-sm" onclick="sendQuickPrompt('Show snoozed follow-up reminders')">
                                        View Snoozed Reminders
                                    </button>
                                ` : `
                                    <button type="button" class="ent-btn-sm" data-prompt="${escapeHtml('Get details for lead #' + (res.data ? res.data.lead_id : entityId))}" onclick="sendPromptFromEl(this)">
                                        View Summary in Chat
                                    </button>
                                `}
                            </div>
                            <span class="ent-num">CRM Updated</span>
                        </div>
                    `;
                } else {
                    if (btn) {
                        btn.disabled = false;
                        btn.innerHTML = originalBtnHtml || `<i class="fa fa-sync-alt mr-1.5"></i> Retry &rarr;`;
                    }
                    showCopilotCardError(cardId, 'Could Not Save', res.message || 'Action execution failed.');
                }
            })
            .catch(err => {
                if (btn) {
                    btn.disabled = false;
                    btn.innerHTML = originalBtnHtml || `<i class="fa fa-sync-alt mr-1.5"></i> Retry &rarr;`;
                }
                showCopilotCardError(cardId, 'Network Error', 'Failed to reach server. Please try again.');
            });
        };

    window.WesalCopilotCards = {
        renderAiResponse: renderAiResponse,
        renderAiError: renderAiError,
        escapeHtml: escapeHtml,
        formatMarkdownText: formatMarkdownText
    };
})();
