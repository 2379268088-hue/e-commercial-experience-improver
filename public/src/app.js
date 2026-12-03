import { PRESET_STORES, validateStorefrontTarget } from './data/mock-audits.js?v=4';
import {
  getApiConfig,
  saveApiConfig,
  checkBackendHealth,
  createStorefrontAudit,
  listAuditHistory,
  fetchAuditDetail,
  updateAuditPatch,
  submitPatchApproval,
  buildServerExportUrl,
  fetchPatrolPolicy,
  updatePatrolPolicy,
  fetchPatrolAlerts,
  getInitialPresetClone
} from './api/client.js?v=4';
import {
  exportApprovedBundleJSON,
  exportShopifyMetafieldsCSV
} from './utils/exporters.js?v=4';

const STAGE_ORDER = ['WAF_PROBE', 'SCHEMA_EXTRACT', 'AGENT_SIMULATION', 'PATCH_SYNTHESIS'];
const TAB_KEYS = ['OVERVIEW', 'COMPARISON', 'PATCHES', 'GOVERNANCE'];
const HASH_TO_TAB = {
  '#overview': 'OVERVIEW',
  '#comparison': 'COMPARISON',
  '#patches': 'PATCHES',
  '#governance': 'GOVERNANCE'
};
const TAB_TO_HASH = {
  OVERVIEW: '#overview',
  COMPARISON: '#comparison',
  PATCHES: '#patches',
  GOVERNANCE: '#governance'
};

const state = {
  activeTab: HASH_TO_TAB[window.location.hash] || 'OVERVIEW',
  currentReport: getInitialPresetClone(PRESET_STORES[0].id),
  historyItems: [],
  backendOnline: false,
  selectedIntentId: PRESET_STORES[0].buyerIntents[0].id,
  comparisonMode: 'BEFORE',
  activeDimensionFilter: 'ALL',
  isScanning: false,
  patchSaveStatus: {},
  patrolPolicy: {
    enabled: false,
    cadence: 'WEEKLY_AND_WEBHOOK',
    alertThreshold: 75
  },
  patrolAlerts: []
};

const patchEditTimers = new Map();

const els = {
  mainWorkbench: document.getElementById('main-workbench'),
  backendHealthPill: document.getElementById('backend-health-pill'),
  apiModeSelect: document.getElementById('api-mode-select'),
  reportSwitcherSelect: document.getElementById('report-switcher-select'),
  navPatchCount: document.getElementById('nav-patch-count'),
  tabButtons: [...document.querySelectorAll('.func-tab[role="tab"]')],
  tabPanels: {
    OVERVIEW: document.getElementById('panel-overview'),
    COMPARISON: document.getElementById('panel-comparison'),
    PATCHES: document.getElementById('panel-patches'),
    GOVERNANCE: document.getElementById('panel-governance')
  },
  gotoPatchesBtn: document.getElementById('goto-patches-btn'),
  patrolTopDot: document.getElementById('patrol-top-dot'),
  patrolTopText: document.getElementById('patrol-top-text'),
  scanForm: document.getElementById('scan-form'),
  platformSelect: document.getElementById('platform-select'),
  domainInput: document.getElementById('domain-input'),
  scanSubmitBtn: document.getElementById('scan-submit-btn'),
  scanErrorMsg: document.getElementById('scan-error-msg'),
  scanProgressSection: document.getElementById('scan-progress-section'),
  scanProgressHeading: document.getElementById('scan-progress-heading'),
  scanElapsedBadge: document.getElementById('scan-elapsed-badge'),
  stageStepper: document.getElementById('stage-stepper'),
  reportOriginTag: document.getElementById('report-origin-tag'),
  storeMetaLine: document.getElementById('store-meta-line'),
  riskBadge: document.getElementById('risk-badge'),
  overallScoreNum: document.getElementById('overall-score-num'),
  riskHeadlineText: document.getElementById('risk-headline-text'),
  dimensionList: document.getElementById('dimension-list'),
  buyerIntentSelect: document.getElementById('buyer-intent-select'),
  agentMatrixTbody: document.getElementById('agent-matrix-tbody'),
  viewBeforeBtn: document.getElementById('view-before-btn'),
  viewAfterBtn: document.getElementById('view-after-btn'),
  compSkuPath: document.getElementById('comp-sku-path'),
  compCategoryTag: document.getElementById('comp-category-tag'),
  compSkuTitle: document.getElementById('comp-sku-title'),
  compSkuPrice: document.getElementById('comp-sku-price'),
  humanTrapsList: document.getElementById('human-traps-list'),
  agentConfidencePill: document.getElementById('agent-confidence-pill'),
  agentVerdictCard: document.getElementById('agent-verdict-card'),
  agentDecisionTitle: document.getElementById('agent-decision-title'),
  agentDecisionReason: document.getElementById('agent-decision-reason'),
  agentParsedJson: document.getElementById('agent-parsed-json'),
  patchFilterNav: document.getElementById('patch-filter-nav'),
  patchCardsContainer: document.getElementById('patch-cards-container'),
  patrolEnableToggle: document.getElementById('patrol-enable-toggle'),
  patrolCadenceSelect: document.getElementById('patrol-cadence-select'),
  patrolThresholdInput: document.getElementById('patrol-threshold-input'),
  savePatrolBtn: document.getElementById('save-patrol-btn'),
  patrolAlertsBox: document.getElementById('patrol-alerts-box'),
  approvalBarFooter: document.getElementById('approval-bar-footer'),
  stagedCountBadge: document.getElementById('staged-count-badge'),
  editedCountHint: document.getElementById('edited-count-hint'),
  selectAllPatchesBtn: document.getElementById('select-all-patches-btn'),
  reviewAndApproveBtn: document.getElementById('review-and-approve-btn'),
  auditKvGrid: document.getElementById('audit-kv-grid'),
  auditToolcallsList: document.getElementById('audit-toolcalls-list'),
  auditApprovalsList: document.getElementById('audit-approvals-list'),
  approvalDialog: document.getElementById('approval-dialog'),
  closeApprovalDialogBtn: document.getElementById('close-approval-dialog-btn'),
  approvalDialogList: document.getElementById('approval-dialog-list'),
  approvalOperatorNote: document.getElementById('approval-operator-note'),
  approvalDialogError: document.getElementById('approval-dialog-error'),
  exportCsvOnlyBtn: document.getElementById('export-csv-only-btn'),
  exportFullBundleBtn: document.getElementById('export-full-bundle-btn'),
  toastBanner: document.getElementById('toast-banner')
};

let toastTimer = null;

function showToast(message) {
  els.toastBanner.textContent = message;
  els.toastBanner.hidden = false;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    els.toastBanner.hidden = true;
  }, 3200);
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function isRealServerReport(report = state.currentReport) {
  return !report.isSamplePreset && getApiConfig().mode !== 'SANDBOX';
}

function switchTab(nextTab, { updateHash = true, focusTab = false } = {}) {
  const validTab = TAB_KEYS.includes(nextTab) ? nextTab : 'OVERVIEW';
  state.activeTab = validTab;

  els.tabButtons.forEach((btn) => {
    const selected = btn.dataset.tab === validTab;
    btn.setAttribute('aria-selected', selected ? 'true' : 'false');
    btn.tabIndex = selected ? 0 : -1;
    if (selected && focusTab) btn.focus();
  });

  Object.entries(els.tabPanels).forEach(([key, panel]) => {
    panel.hidden = key !== validTab;
  });

  const showApprovalFooter = validTab === 'PATCHES';
  els.approvalBarFooter.hidden = !showApprovalFooter;
  els.mainWorkbench.classList.toggle('has-approval-bar', showApprovalFooter);

  if (updateHash) {
    const nextHash = TAB_TO_HASH[validTab];
    if (window.location.hash !== nextHash) {
      history.replaceState(null, '', nextHash);
    }
  }
  window.scrollTo({ top: 0, behavior: 'auto' });
}

function formatSyntaxJson(obj, isAfterMode) {
  const raw = JSON.stringify(obj, null, 2);
  return escapeHtml(raw).replace(
    /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g,
    (match) => {
      if (/^"/.test(match)) {
        if (/:$/.test(match)) {
          return `<span class="json-key">${match}</span>`;
        }
        if (match.includes('IPI_DETECTED') || match.includes('403') || match.includes('Ambiguous')) {
          return `<span class="json-null">${match}</span>`;
        }
        return isAfterMode ? `<span class="json-added">${match}</span>` : match;
      }
      if (match === 'null') {
        return `<span class="json-null">null</span>`;
      }
      return match;
    }
  );
}

function renderReportSwitcherAndNavMeta() {
  const r = state.currentReport;
  const patchCount = (r.patches || []).length;
  els.navPatchCount.textContent = String(patchCount);
  els.gotoPatchesBtn.textContent = patchCount > 0
    ? `查看补丁 (${patchCount})`
    : '查看补丁';

  const historyGroupHtml = state.historyItems.length > 0
    ? `<optgroup label="实测记录 (${state.historyItems.length})">
        ${state.historyItems.map((item) => {
          const val = `real:${item.id}`;
          const selected = !r.isSamplePreset && r.id === item.id;
          return `<option value="${escapeHtml(val)}" ${selected ? 'selected' : ''}>
            实测 · ${escapeHtml(item.domain)} (${item.overallScore}分)
          </option>`;
        }).join('')}
      </optgroup>`
    : '';

  const presetGroupHtml = `<optgroup label="内置示例">
    ${PRESET_STORES.map((preset) => {
      const val = `preset:${preset.id}`;
      const selected = Boolean(r.isSamplePreset) && r.id === preset.id;
      return `<option value="${escapeHtml(val)}" ${selected ? 'selected' : ''}>
        示例 · ${escapeHtml(preset.presetLabel)}
      </option>`;
    }).join('')}
  </optgroup>`;

  els.reportSwitcherSelect.innerHTML = historyGroupHtml + presetGroupHtml;
}

function renderPatrolSummaryUI() {
  const p = state.patrolPolicy;
  els.patrolEnableToggle.checked = Boolean(p.enabled);
  if ([...els.patrolCadenceSelect.options].some((o) => o.value === p.cadence)) {
    els.patrolCadenceSelect.value = p.cadence;
  }
  els.patrolThresholdInput.value = String(p.alertThreshold ?? 75);

  els.patrolTopDot.classList.toggle('paused', !p.enabled);
  els.patrolTopText.textContent = p.enabled ? `已启用 (<${p.alertThreshold}分告警)` : '未启用';

  if (!state.patrolAlerts || state.patrolAlerts.length === 0) {
    els.patrolAlertsBox.innerHTML = '暂无异常告警';
  } else {
    els.patrolAlertsBox.innerHTML = `
      <div style="font-weight: 700; color: var(--jd-red-ink); margin-bottom: 4px;">
        异常告警 (${state.patrolAlerts.length})
      </div>
      ${state.patrolAlerts.slice(0, 5).map((al) => `
        <div class="mono" style="font-size: 11px; padding-block: 4px; border-bottom: 1px solid var(--border-subtle);">
          ${escapeHtml(al.domain)} · ${escapeHtml((al.reasons || []).join(', '))}
        </div>
      `).join('')}
    `;
  }
}

function renderOverviewAndMatrix() {
  const r = state.currentReport;
  const platformLabel = r.platform === 'WOOCOMMERCE' ? 'WooCommerce' : 'Shopify';
  els.storeMetaLine.textContent = `${r.domain} · ${platformLabel} · ${r.scannedSkuCount} SKU`;

  if (r.isSamplePreset) {
    els.reportOriginTag.className = 'patch-id-tag';
    els.reportOriginTag.textContent = '示例';
  } else {
    els.reportOriginTag.className = 'risk-summary-pill badge-pass';
    els.reportOriginTag.textContent = '实测';
  }

  els.overallScoreNum.textContent = String(r.overallScore);
  els.overallScoreNum.classList.toggle('pass', r.overallScore >= 80);

  if (r.riskLevel === 'HIGH') {
    els.riskBadge.className = 'risk-summary-pill badge-fail';
    els.riskBadge.textContent = '高风险';
  } else if (r.riskLevel === 'MEDIUM') {
    els.riskBadge.className = 'risk-summary-pill badge-warn';
    els.riskBadge.textContent = '待优化';
  } else {
    els.riskBadge.className = 'risk-summary-pill badge-pass';
    els.riskBadge.textContent = '良好';
  }

  els.riskHeadlineText.textContent = r.riskHeadline;

  els.dimensionList.innerHTML = r.dimensions.map((dim) => {
    const fillClass = dim.score >= 80 ? 'pass' : dim.score >= 60 ? 'warn' : '';
    return `
      <button
        type="button"
        class="dimension-row-btn"
        data-dim-key="${escapeHtml(dim.key)}"
        title="查看该维度补丁"
      >
        <div class="dimension-top">
          <span>${escapeHtml(dim.name)}</span>
          <span class="mono">${dim.score} / 100</span>
        </div>
        <div class="dimension-track" aria-hidden="true">
          <div class="dimension-fill ${fillClass}" style="transform: scaleX(${Math.max(0.04, dim.score / 100)});"></div>
        </div>
        <span class="dimension-caption">${escapeHtml(dim.summary)}</span>
      </button>
    `;
  }).join('');

  if (!r.buyerIntents.some((it) => it.id === state.selectedIntentId)) {
    state.selectedIntentId = r.buyerIntents[0]?.id || '';
  }
  els.buyerIntentSelect.innerHTML = r.buyerIntents.map((intent) => `
    <option value="${escapeHtml(intent.id)}" ${intent.id === state.selectedIntentId ? 'selected' : ''}>
      ${escapeHtml(intent.query)}
    </option>
  `).join('');

  const activeIntent = r.buyerIntents.find((it) => it.id === state.selectedIntentId) || r.buyerIntents[0];
  if (!activeIntent) {
    els.agentMatrixTbody.innerHTML = '<tr><td colspan="4">暂无数据</td></tr>';
    return;
  }

  els.agentMatrixTbody.innerHTML = activeIntent.agents.map((ag) => {
    let badgeClass = 'badge-warn';
    if (ag.outcome === 'BLOCKED' || ag.outcome === 'SKIPPED') badgeClass = 'badge-fail';
    if (ag.outcome === 'PASSED') badgeClass = 'badge-pass';

    let httpHtml;
    if (ag.httpStatus === 0) {
      httpHtml = '<span style="font-weight: 700; color: var(--state-warn-ink);">跳过</span>';
    } else {
      const httpColor = ag.httpStatus >= 400 ? 'var(--jd-red)' : 'var(--state-pass-ink)';
      httpHtml = `<span style="font-weight: 700; color: ${httpColor};">${ag.httpStatus}</span>`;
    }

    return `
      <tr>
        <td style="font-weight: 700; white-space: nowrap;">${escapeHtml(ag.agentName)}</td>
        <td class="mono" style="font-size: 12px; white-space: nowrap;">
          ${httpHtml} <span style="color: var(--ink-muted);">· ${ag.latencyMs}ms</span>
        </td>
        <td class="mono" style="font-size: 12px; font-weight: 600; white-space: nowrap;">
          ${escapeHtml(ag.parsedFields.replace(' 核心字段', ''))}
        </td>
        <td>
          <span class="risk-summary-pill ${badgeClass}">${escapeHtml(ag.outcomeLabel)}</span>
          <div style="font-size: 12px; color: var(--ink-secondary); margin-top: 3px;">${escapeHtml(ag.detail)}</div>
        </td>
      </tr>
    `;
  }).join('');
}

function renderComparisonSection() {
  const sku = state.currentReport.comparisonSkus?.[0];
  if (!sku) return;
  const isAfter = state.comparisonMode === 'AFTER';

  els.viewBeforeBtn.setAttribute('aria-pressed', isAfter ? 'false' : 'true');
  els.viewAfterBtn.setAttribute('aria-pressed', isAfter ? 'true' : 'false');

  els.compSkuPath.textContent = sku.urlPath;
  els.compCategoryTag.textContent = sku.categoryLabel;
  els.compSkuTitle.textContent = sku.title;

  if (!sku.priceUsd || sku.priceUsd <= 0) {
    els.compSkuPrice.textContent = '非美元或未知报价';
    els.compSkuPrice.style.fontSize = '13px';
  } else {
    els.compSkuPrice.textContent = `$${sku.priceUsd.toFixed(2)} USD`;
    els.compSkuPrice.style.fontSize = '';
  }

  els.humanTrapsList.innerHTML = sku.humanHighlights.map((line) => `
    <div class="trap-item ${isAfter ? 'fixed' : ''}">
      ${escapeHtml(line)}
    </div>
  `).join('');

  const sideData = isAfter ? sku.agentAfter : sku.agentBefore;
  const confPercent = Math.round(sideData.confidence * 100);
  const isHighConf = sideData.confidence >= 0.80;

  els.agentConfidencePill.className = `risk-summary-pill mono ${isHighConf ? 'badge-pass' : 'badge-fail'}`;
  els.agentConfidencePill.textContent = `置信度 ${confPercent}%`;

  els.agentVerdictCard.className = `agent-verdict-box ${isHighConf ? 'pass' : ''}`;
  els.agentDecisionTitle.textContent = sideData.decision;
  els.agentDecisionReason.textContent = sideData.reason;
  els.agentParsedJson.innerHTML = formatSyntaxJson(sideData.parsedJson, isAfter);
}

function renderPatchesAndApprovalBar() {
  const patches = state.currentReport.patches || [];
  const dimMeta = [
    { key: 'ALL', label: '全部' },
    { key: 'ACCESSIBILITY', label: '可访问性' },
    { key: 'STRUCTURED_DATA', label: '商品结构化' },
    { key: 'CHECKOUT_PROTOCOL', label: '结账协议' },
    { key: 'RETURN_POLICY', label: '退换政策' }
  ];

  els.patchFilterNav.innerHTML = dimMeta.map((item) => {
    const count = item.key === 'ALL'
      ? patches.length
      : patches.filter((p) => p.dimensionKey === item.key).length;
    const pressed = state.activeDimensionFilter === item.key;
    return `
      <button
        type="button"
        class="chip-btn"
        data-filter-key="${item.key}"
        aria-pressed="${pressed ? 'true' : 'false'}"
      >
        <span>${escapeHtml(item.label)}</span>
        <span class="patch-id-tag">${count}</span>
      </button>
    `;
  }).join('');

  const filtered = state.activeDimensionFilter === 'ALL'
    ? patches
    : patches.filter((p) => p.dimensionKey === state.activeDimensionFilter);

  if (filtered.length === 0) {
    els.patchCardsContainer.innerHTML = `
      <div class="panel empty-state-box">
        <h3 style="font-size: 15px; font-weight: 700;">当前筛选下暂无补丁</h3>
        ${patches.length > 0 ? '<button type="button" class="btn btn-sm" id="reset-filter-empty-btn">显示全部补丁</button>' : ''}
      </div>
    `;
  } else {
    const realReport = isRealServerReport();
    els.patchCardsContainer.innerHTML = filtered.map((patch) => {
      const isEdited = patch.currentContent !== patch.defaultContent;
      const saveTag = state.patchSaveStatus[patch.patchId];
      const sevClass = patch.severity === 'CRITICAL'
        ? 'badge-fail'
        : patch.severity === 'MAJOR'
          ? 'badge-warn'
          : 'badge-pass';

      let syncBadgeHtml = '';
      if (realReport && saveTag === 'SAVING') {
        syncBadgeHtml = '<span class="patch-id-tag">保存中</span>';
      } else if (realReport && saveTag === 'SAVED') {
        syncBadgeHtml = '<span class="risk-summary-pill badge-pass">已保存</span>';
      }

      return `
        <article class="patch-card ${patch.staged && !patch.ignored ? 'staged' : ''} ${patch.ignored ? 'ignored' : ''}" data-patch-id="${escapeHtml(patch.patchId)}">
          <div class="patch-card-top">
            <div style="flex: 1; min-width: 240px;">
              <div class="patch-meta-row">
                <span class="risk-summary-pill ${sevClass}">${escapeHtml(patch.severityLabel)}</span>
                <span class="patch-id-tag">${escapeHtml(patch.artifactType)}</span>
                ${isEdited ? '<span class="risk-summary-pill badge-warn">已编辑</span>' : ''}
                ${syncBadgeHtml}
              </div>
              <h3 style="font-size: 15px; font-weight: 700;">${escapeHtml(patch.title)}</h3>
              <p style="font-size: 12px; color: var(--ink-secondary); margin-top: 3px;">${escapeHtml(patch.impactScope)}</p>
              <p class="mono" style="font-size: 11px; color: var(--ink-muted); margin-top: 2px;">${escapeHtml(patch.targetFileOrLocation)}</p>
            </div>

            <label class="stage-checkbox-label ${patch.staged && !patch.ignored ? 'checked' : ''}">
              <input
                type="checkbox"
                data-action="toggle-stage"
                data-patch-id="${escapeHtml(patch.patchId)}"
                ${patch.staged && !patch.ignored ? 'checked' : ''}
                ${patch.ignored ? 'disabled' : ''}
              />
              <span>纳入导出</span>
            </label>
          </div>

          <textarea
            id="editor-${escapeHtml(patch.patchId)}"
            aria-label="${escapeHtml(patch.title)} 补丁代码"
            class="patch-textarea"
            data-role="patch-editor"
            data-patch-id="${escapeHtml(patch.patchId)}"
            spellcheck="false"
            ${patch.ignored ? 'disabled' : ''}
          >${escapeHtml(patch.currentContent)}</textarea>

          <div class="patch-card-footer">
            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
              <button
                type="button"
                class="btn btn-sm"
                data-action="copy-patch"
                data-patch-id="${escapeHtml(patch.patchId)}"
              >
                复制代码
              </button>
              <button
                type="button"
                class="btn btn-sm"
                data-action="revert-patch"
                data-patch-id="${escapeHtml(patch.patchId)}"
                ${!isEdited ? 'disabled' : ''}
              >
                重置
              </button>
              <button
                type="button"
                class="btn btn-sm"
                data-action="toggle-ignore"
                data-patch-id="${escapeHtml(patch.patchId)}"
              >
                ${patch.ignored ? '恢复' : '忽略'}
              </button>
            </div>
          </div>
        </article>
      `;
    }).join('');
  }

  const activeStaged = patches.filter((p) => p.staged && !p.ignored);
  const editedStagedCount = activeStaged.filter((p) => p.currentContent !== p.defaultContent).length;

  els.stagedCountBadge.textContent = `已选 ${activeStaged.length} / ${patches.length} 项`;
  if (editedStagedCount > 0) {
    els.editedCountHint.hidden = false;
    els.editedCountHint.textContent = `含 ${editedStagedCount} 项编辑`;
  } else {
    els.editedCountHint.hidden = true;
  }

  els.reviewAndApproveBtn.disabled = activeStaged.length === 0;
  els.selectAllPatchesBtn.disabled = patches.length === 0;
}

function renderGovernanceAuditSection() {
  const r = state.currentReport;
  const trail = r.auditTrail;
  const realReport = isRealServerReport(r);

  els.auditKvGrid.innerHTML = `
    <div class="kv-cell">
      <span class="kv-label">audit_id</span>
      <span class="kv-val">${escapeHtml(r.id)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">ruleset</span>
      <span class="kv-val">${escapeHtml(trail.rulesetVersion)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">sandbox</span>
      <span class="kv-val" style="color: var(--state-pass-ink);">${escapeHtml(trail.sandboxMode)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">ipi_guardrail</span>
      <span class="kv-val">${escapeHtml(trail.ipiGuardrailStatus)}</span>
    </div>
  `;

  if (!trail.toolCalls || trail.toolCalls.length === 0) {
    els.auditToolcallsList.innerHTML = '<div class="trace-item">暂无请求日志</div>';
  } else {
    els.auditToolcallsList.innerHTML = trail.toolCalls.map((call) => `
      <div class="trace-item">
        <div style="display: flex; justify-content: space-between; gap: 8px;">
          <span class="mono" style="font-weight: 700;">[${escapeHtml(call.method)}] ${call.status ? `HTTP ${call.status}` : 'SKIPPED'}</span>
          <span class="mono" style="color: var(--ink-muted);">${call.durationMs}ms</span>
        </div>
        <div class="mono" style="color: var(--ink-primary); word-break: break-all;">${escapeHtml(call.target)}</div>
        ${call.note ? `<div style="color: var(--state-warn-ink);">${escapeHtml(call.note)}</div>` : ''}
      </div>
    `).join('');
  }

  if (!trail.approvals || trail.approvals.length === 0) {
    els.auditApprovalsList.innerHTML = `
      <p style="font-size: 13px; color: var(--ink-muted);">尚无补丁导出记录。</p>
    `;
  } else {
    els.auditApprovalsList.innerHTML = trail.approvals.map((ap) => {
      const jsonUrl = buildServerExportUrl(r.id, ap.approvalId, 'json');
      const csvUrl = buildServerExportUrl(r.id, ap.approvalId, 'csv');
      return `
        <div class="trace-item">
          <div class="mono" style="font-weight: 700; color: var(--state-pass-ink);">
            ${escapeHtml(ap.approvalId)} · ${ap.approvedPatchCount} 项补丁
          </div>
          <div style="color: var(--ink-muted);">${escapeHtml((ap.approvedAt || '').slice(0, 19).replace('T', ' '))} · ${escapeHtml(ap.operatorNote || '无备注')}</div>
          ${realReport ? `
            <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-top: 4px;">
              <a href="${escapeHtml(jsonUrl)}" download class="btn btn-sm" style="text-decoration: none;">下载 .json</a>
              <a href="${escapeHtml(csvUrl)}" download class="btn btn-sm" style="text-decoration: none;">下载 .csv</a>
            </div>
          ` : ''}
        </div>
      `;
    }).join('');
  }
}

function renderAll() {
  renderReportSwitcherAndNavMeta();
  renderOverviewAndMatrix();
  renderComparisonSection();
  renderPatchesAndApprovalBar();
  renderGovernanceAuditSection();
  renderPatrolSummaryUI();
  switchTab(state.activeTab, { updateHash: false });
}

async function syncServerSideState() {
  const health = await checkBackendHealth();
  state.backendOnline = health.online;
  const mode = getApiConfig().mode;

  if (mode === 'SANDBOX') {
    els.backendHealthPill.textContent = '离线沙箱';
    els.backendHealthPill.classList.remove('online');
    state.historyItems = [];
    renderReportSwitcherAndNavMeta();
    return;
  }

  if (health.online) {
    els.backendHealthPill.textContent = '在线实测';
    els.backendHealthPill.classList.add('online');

    const [histRes, policyRes, alertsRes] = await Promise.all([
      listAuditHistory(1, 20).catch(() => ({ data: [] })),
      fetchPatrolPolicy().catch(() => null),
      fetchPatrolAlerts(10).catch(() => [])
    ]);

    state.historyItems = histRes.data || [];
    if (policyRes) state.patrolPolicy = policyRes;
    state.patrolAlerts = alertsRes || [];

    if (state.historyItems.length > 0 && state.currentReport.isSamplePreset) {
      const latestReal = structuredClone(state.historyItems[0]);
      latestReal.isSamplePreset = false;
      state.currentReport = latestReal;
      state.selectedIntentId = latestReal.buyerIntents[0]?.id || '';
      els.domainInput.value = latestReal.domain;
      els.platformSelect.value = latestReal.platform;
    }

    renderAll();
  } else {
    els.backendHealthPill.textContent = '未连接后端';
    els.backendHealthPill.classList.remove('online');
  }
}

async function runStorefrontAuditFlow(domain, platform) {
  if (state.isScanning) return;
  state.isScanning = true;
  switchTab('OVERVIEW');
  els.scanSubmitBtn.disabled = true;
  els.scanErrorMsg.hidden = true;
  els.scanProgressSection.hidden = false;
  els.scanProgressHeading.textContent = `正在诊断 ${domain}...`;
  els.tabPanels.OVERVIEW.style.opacity = '0.45';

  const steps = [...els.stageStepper.querySelectorAll('.stage-step')];
  steps.forEach((el, idx) => {
    el.classList.remove('done');
    el.classList.toggle('active', idx === 0);
  });

  const startTs = performance.now();
  const elapsedTimer = setInterval(() => {
    const sec = ((performance.now() - startTs) / 1000).toFixed(1);
    els.scanElapsedBadge.textContent = `${sec}s`;
  }, 150);

  const markStage = (stageCode) => {
    const targetIdx = STAGE_ORDER.indexOf(stageCode);
    if (targetIdx < 0) return;
    steps.forEach((el, idx) => {
      el.classList.toggle('done', idx < targetIdx);
      el.classList.toggle('active', idx === targetIdx);
    });
  };

  try {
    const { source, report } = await createStorefrontAudit({
      domain,
      platform,
      maxSkus: 50,
      runNonce: Date.now().toString(36),
      onStageEvent: (stage) => markStage(stage)
    });

    steps.forEach((el) => {
      el.classList.remove('active');
      el.classList.add('done');
    });

    state.currentReport = report;
    state.patchSaveStatus = {};
    state.selectedIntentId = report.buyerIntents[0]?.id || '';
    state.comparisonMode = 'BEFORE';
    state.activeDimensionFilter = 'ALL';

    if (source !== 'CLIENT_SANDBOX') {
      const histRes = await listAuditHistory(1, 20).catch(() => ({ data: [] }));
      state.historyItems = histRes.data || [];
    }

    renderAll();
    showToast(`${report.domain} 诊断完成（${report.overallScore}分）`);
  } catch (err) {
    let hint = err.message || '请求失败';
    if (err.details?.reason === 'NON_PUBLIC_DNS') {
      hint += '（本机代理返回了保留地址，请使用在线版或在巡检设置中切换离线沙箱）';
    }
    els.scanErrorMsg.textContent = hint;
    els.scanErrorMsg.hidden = false;
  } finally {
    clearInterval(elapsedTimer);
    state.isScanning = false;
    els.scanSubmitBtn.disabled = false;
    els.scanProgressSection.hidden = true;
    els.tabPanels.OVERVIEW.style.opacity = '1';
  }
}

async function flushPendingPatchEdits() {
  if (!isRealServerReport()) return;
  const pendingPromises = [];
  for (const [patchId, timerObj] of patchEditTimers.entries()) {
    clearTimeout(timerObj.timer);
    patchEditTimers.delete(patchId);
    pendingPromises.push(timerObj.saveFn());
  }
  if (pendingPromises.length > 0) {
    await Promise.all(pendingPromises);
  }
}

async function openApprovalDialog() {
  await flushPendingPatchEdits();
  const staged = state.currentReport.patches.filter((p) => p.staged && !p.ignored);
  if (staged.length === 0) return;

  els.approvalDialogError.hidden = true;
  els.approvalDialogList.innerHTML = staged.map((p) => {
    const edited = p.currentContent !== p.defaultContent;
    return `
      <div style="padding: 10px 12px; border: 1px solid var(--border-hairline); border-radius: 8px; background: var(--bg-subtle);">
        <div style="display: flex; justify-content: space-between; gap: 8px; align-items: center;">
          <strong style="font-size: 13px;">${escapeHtml(p.title)}</strong>
          <span class="patch-id-tag">${edited ? '已编辑' : escapeHtml(p.artifactType)}</span>
        </div>
        <div class="mono" style="font-size: 11px; color: var(--ink-muted); margin-top: 2px;">
          ${escapeHtml(p.targetFileOrLocation)}
        </div>
      </div>
    `;
  }).join('');

  if (typeof els.approvalDialog.showModal === 'function') {
    els.approvalDialog.showModal();
  } else {
    els.approvalDialog.setAttribute('open', 'open');
  }
}

function triggerUrlDownload(url, fallbackFilename) {
  const a = document.createElement('a');
  a.href = url;
  if (fallbackFilename) a.download = fallbackFilename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function handleConfirmApprovalAndExport(exportType) {
  const staged = state.currentReport.patches.filter((p) => p.staged && !p.ignored);
  if (staged.length === 0) return;

  els.exportCsvOnlyBtn.disabled = true;
  els.exportFullBundleBtn.disabled = true;
  els.approvalDialogError.hidden = true;

  try {
    let receipt;
    if (isRealServerReport()) {
      receipt = await submitPatchApproval({
        auditId: state.currentReport.id,
        domain: state.currentReport.domain,
        approvedPatches: staged,
        operatorNote: els.approvalOperatorNote.value.trim()
      });
      const refreshed = await fetchAuditDetail(state.currentReport.id).catch(() => null);
      if (refreshed) {
        state.currentReport = refreshed;
      } else {
        state.currentReport.auditTrail.approvals.unshift(receipt);
      }

      if (exportType === 'FULL') {
        triggerUrlDownload(
          buildServerExportUrl(state.currentReport.id, receipt.approvalId, 'json'),
          `${receipt.approvalId}.json`
        );
      }
      exportShopifyMetafieldsCSV(state.currentReport, staged, receipt);
    } else {
      receipt = {
        approvalId: `appr_sample_${Date.now().toString(36)}`,
        auditId: state.currentReport.id,
        approvedAt: new Date().toISOString(),
        idempotencyKey: 'sample-preset-local-export',
        approvedPatchCount: staged.length,
        operatorNote: els.approvalOperatorNote.value.trim(),
        writeBackExecuted: false,
        exportMode: 'READ_ONLY_LOCAL_BUNDLE'
      };
      state.currentReport.auditTrail.approvals.unshift(receipt);
      if (exportType === 'FULL') {
        exportApprovedBundleJSON(state.currentReport, staged, receipt);
      }
      exportShopifyMetafieldsCSV(state.currentReport, staged, receipt);
    }

    renderAll();
    els.approvalDialog.close();
    showToast(`已导出 ${staged.length} 项补丁`);
  } catch (err) {
    els.approvalDialogError.textContent = `导出失败：${err.message || '请检查网络连接'}`;
    els.approvalDialogError.hidden = false;
  } finally {
    els.exportCsvOnlyBtn.disabled = false;
    els.exportFullBundleBtn.disabled = false;
  }
}

function bindEvents() {
  els.tabButtons.forEach((btn, idx) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    btn.addEventListener('keydown', (e) => {
      let targetIdx = null;
      if (e.key === 'ArrowRight') targetIdx = (idx + 1) % els.tabButtons.length;
      if (e.key === 'ArrowLeft') targetIdx = (idx - 1 + els.tabButtons.length) % els.tabButtons.length;
      if (e.key === 'Home') targetIdx = 0;
      if (e.key === 'End') targetIdx = els.tabButtons.length - 1;
      if (targetIdx !== null) {
        e.preventDefault();
        switchTab(els.tabButtons[targetIdx].dataset.tab, { focusTab: true });
      }
    });
  });

  window.addEventListener('hashchange', () => {
    const mapped = HASH_TO_TAB[window.location.hash];
    if (mapped && mapped !== state.activeTab) {
      switchTab(mapped, { updateHash: false });
    }
  });

  els.gotoPatchesBtn.addEventListener('click', () => {
    state.activeDimensionFilter = 'ALL';
    renderPatchesAndApprovalBar();
    switchTab('PATCHES');
  });

  const savedCfg = getApiConfig();
  els.apiModeSelect.value = savedCfg.mode;
  els.apiModeSelect.addEventListener('change', async () => {
    const mode = els.apiModeSelect.value;
    saveApiConfig({ ...getApiConfig(), mode });
    await syncServerSideState();
    showToast(`已切换：${els.apiModeSelect.options[els.apiModeSelect.selectedIndex].text}`);
  });

  els.reportSwitcherSelect.addEventListener('change', async () => {
    const val = els.reportSwitcherSelect.value;
    if (!val) return;
    if (val.startsWith('preset:')) {
      const presetId = val.slice(7);
      const preset = getInitialPresetClone(presetId);
      state.currentReport = preset;
      state.patchSaveStatus = {};
      state.selectedIntentId = preset.buyerIntents[0]?.id || '';
      state.comparisonMode = 'BEFORE';
      state.activeDimensionFilter = 'ALL';
      els.domainInput.value = preset.domain;
      els.platformSelect.value = preset.platform;
      els.scanErrorMsg.hidden = true;
      renderAll();
    } else if (val.startsWith('real:')) {
      const aid = val.slice(5);
      try {
        const detail = await fetchAuditDetail(aid);
        state.currentReport = detail;
        state.patchSaveStatus = {};
        state.selectedIntentId = detail.buyerIntents[0]?.id || '';
        state.comparisonMode = 'BEFORE';
        state.activeDimensionFilter = 'ALL';
        els.domainInput.value = detail.domain;
        els.platformSelect.value = detail.platform;
        els.scanErrorMsg.hidden = true;
        renderAll();
      } catch (err) {
        showToast(`读取失败：${err.message}`);
      }
    }
  });

  document.querySelectorAll('.quick-domain-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const domain = btn.dataset.quickDomain;
      const platform = btn.dataset.quickPlatform || 'SHOPIFY';
      els.domainInput.value = domain;
      els.platformSelect.value = platform;
      els.scanErrorMsg.hidden = true;
      runStorefrontAuditFlow(domain, platform);
    });
  });

  els.scanForm.addEventListener('submit', (e) => {
    e.preventDefault();
    const check = validateStorefrontTarget(els.domainInput.value);
    if (!check.valid) {
      els.scanErrorMsg.textContent = check.error;
      els.scanErrorMsg.hidden = false;
      els.domainInput.focus();
      return;
    }
    els.domainInput.value = check.normalizedDomain;
    runStorefrontAuditFlow(check.normalizedDomain, els.platformSelect.value);
  });

  els.dimensionList.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-dim-key]');
    if (!btn) return;
    state.activeDimensionFilter = btn.dataset.dimKey;
    renderPatchesAndApprovalBar();
    switchTab('PATCHES');
  });

  els.buyerIntentSelect.addEventListener('change', () => {
    state.selectedIntentId = els.buyerIntentSelect.value;
    renderOverviewAndMatrix();
  });

  els.viewBeforeBtn.addEventListener('click', () => {
    state.comparisonMode = 'BEFORE';
    renderComparisonSection();
  });
  els.viewAfterBtn.addEventListener('click', () => {
    state.comparisonMode = 'AFTER';
    renderComparisonSection();
  });

  els.patchFilterNav.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-filter-key]');
    if (!btn) return;
    state.activeDimensionFilter = btn.dataset.filterKey;
    renderPatchesAndApprovalBar();
  });

  els.patchCardsContainer.addEventListener('input', (e) => {
    const editor = e.target.closest('textarea[data-role="patch-editor"]');
    if (!editor) return;
    const patch = state.currentReport.patches.find((p) => p.patchId === editor.dataset.patchId);
    if (!patch) return;
    patch.currentContent = editor.value;

    const card = editor.closest('.patch-card');
    const revertBtn = card?.querySelector('button[data-action="revert-patch"]');
    if (revertBtn) {
      revertBtn.disabled = patch.currentContent === patch.defaultContent;
    }
    const activeStaged = state.currentReport.patches.filter((p) => p.staged && !p.ignored);
    const editedCount = activeStaged.filter((p) => p.currentContent !== p.defaultContent).length;
    els.editedCountHint.hidden = editedCount === 0;
    els.editedCountHint.textContent = `含 ${editedCount} 项编辑`;

    if (isRealServerReport()) {
      const auditId = state.currentReport.id;
      const patchId = patch.patchId;
      if (patchEditTimers.has(patchId)) {
        clearTimeout(patchEditTimers.get(patchId).timer);
      }
      const saveFn = async () => {
        try {
          state.patchSaveStatus[patchId] = 'SAVING';
          const updated = await updateAuditPatch(auditId, patchId, { currentContent: patch.currentContent });
          if (updated) Object.assign(patch, updated);
          state.patchSaveStatus[patchId] = 'SAVED';
        } catch {
          state.patchSaveStatus[patchId] = 'ERROR';
        }
      };
      const timer = setTimeout(() => {
        patchEditTimers.delete(patchId);
        saveFn();
      }, 450);
      patchEditTimers.set(patchId, { timer, saveFn });
    }
  });

  els.patchCardsContainer.addEventListener('click', async (e) => {
    if (e.target.id === 'reset-filter-empty-btn') {
      state.activeDimensionFilter = 'ALL';
      renderPatchesAndApprovalBar();
      return;
    }

    const actionBtn = e.target.closest('button[data-action]');
    if (!actionBtn) return;
    const patch = state.currentReport.patches.find((p) => p.patchId === actionBtn.dataset.patchId);
    if (!patch) return;

    const action = actionBtn.dataset.action;
    if (action === 'copy-patch') {
      try {
        await navigator.clipboard.writeText(patch.currentContent);
        showToast('已复制到剪贴板');
      } catch {
        showToast('请手动全选复制');
      }
    } else if (action === 'revert-patch') {
      if (isRealServerReport()) {
        try {
          const updated = await updateAuditPatch(state.currentReport.id, patch.patchId, { revertToDefault: true });
          if (updated) Object.assign(patch, updated);
          state.patchSaveStatus[patch.patchId] = 'SAVED';
        } catch (err) {
          showToast(`重置失败：${err.message}`);
          return;
        }
      } else {
        patch.currentContent = patch.defaultContent;
      }
      renderPatchesAndApprovalBar();
      showToast('已恢复默认内容');
    } else if (action === 'toggle-ignore') {
      const nextIgnored = !patch.ignored;
      const nextStaged = nextIgnored ? false : patch.staged;
      if (isRealServerReport()) {
        try {
          const updated = await updateAuditPatch(state.currentReport.id, patch.patchId, {
            ignored: nextIgnored,
            staged: nextStaged
          });
          if (updated) Object.assign(patch, updated);
          state.patchSaveStatus[patch.patchId] = 'SAVED';
        } catch (err) {
          showToast(`更新失败：${err.message}`);
          return;
        }
      } else {
        patch.ignored = nextIgnored;
        patch.staged = nextStaged;
      }
      renderPatchesAndApprovalBar();
    }
  });

  els.patchCardsContainer.addEventListener('change', async (e) => {
    const checkbox = e.target.closest('input[data-action="toggle-stage"]');
    if (!checkbox) return;
    const patch = state.currentReport.patches.find((p) => p.patchId === checkbox.dataset.patchId);
    if (!patch) return;
    if (isRealServerReport()) {
      try {
        const updated = await updateAuditPatch(state.currentReport.id, patch.patchId, {
          staged: checkbox.checked
        });
        if (updated) Object.assign(patch, updated);
        state.patchSaveStatus[patch.patchId] = 'SAVED';
      } catch (err) {
        checkbox.checked = !checkbox.checked;
        showToast(`同步失败：${err.message}`);
        return;
      }
    } else {
      patch.staged = checkbox.checked;
    }
    renderPatchesAndApprovalBar();
  });

  els.savePatrolBtn.addEventListener('click', async () => {
    const nextPolicy = {
      enabled: els.patrolEnableToggle.checked,
      cadence: els.patrolCadenceSelect.value,
      alertThreshold: Math.min(100, Math.max(0, Number(els.patrolThresholdInput.value) || 75))
    };
    try {
      const saved = await updatePatrolPolicy(nextPolicy);
      state.patrolPolicy = saved || nextPolicy;
      renderPatrolSummaryUI();
      showToast('巡检设置已保存');
    } catch (err) {
      showToast(`保存失败：${err.message}`);
    }
  });

  els.selectAllPatchesBtn.addEventListener('click', async () => {
    const patches = state.currentReport.patches || [];
    if (isRealServerReport()) {
      await Promise.all(
        patches.map(async (p) => {
          const updated = await updateAuditPatch(state.currentReport.id, p.patchId, {
            ignored: false,
            staged: true
          }).catch(() => null);
          if (updated) Object.assign(p, updated);
        })
      );
    } else {
      patches.forEach((p) => {
        p.ignored = false;
        p.staged = true;
      });
    }
    renderPatchesAndApprovalBar();
    showToast('已全选补丁');
  });

  els.reviewAndApproveBtn.addEventListener('click', openApprovalDialog);
  els.closeApprovalDialogBtn.addEventListener('click', () => els.approvalDialog.close());
  els.exportCsvOnlyBtn.addEventListener('click', () => handleConfirmApprovalAndExport('CSV_ONLY'));
  els.exportFullBundleBtn.addEventListener('click', () => handleConfirmApprovalAndExport('FULL'));
}

bindEvents();
renderAll();
syncServerSideState();
