import { PRESET_STORES, validateStorefrontTarget } from './data/mock-audits.js';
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
} from './api/client.js';
import {
  exportApprovedBundleJSON,
  exportShopifyMetafieldsCSV
} from './utils/exporters.js';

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
  navStoreSummary: document.getElementById('nav-store-summary'),
  tabButtons: [...document.querySelectorAll('.func-tab[role="tab"]')],
  tabPanels: {
    OVERVIEW: document.getElementById('panel-overview'),
    COMPARISON: document.getElementById('panel-comparison'),
    PATCHES: document.getElementById('panel-patches'),
    GOVERNANCE: document.getElementById('panel-governance')
  },
  gotoComparisonBtn: document.getElementById('goto-comparison-btn'),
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
  riskBenchmarkNote: document.getElementById('risk-benchmark-note'),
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
  }, 3800);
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

  // 底部确定性审批条仅在「修复补丁与审批」功能页显示，让主页与对比页保持干净通透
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
        return `<span class="json-null">null /* 缺失未暴露 */</span>`;
      }
      return match;
    }
  );
}

function renderReportSwitcherAndNavMeta() {
  const r = state.currentReport;
  const patchCount = (r.patches || []).length;
  els.navPatchCount.textContent = String(patchCount);
  els.navStoreSummary.textContent = `当前报告：${r.domain} · ${r.overallScore}/100 分`;
  els.gotoPatchesBtn.textContent = patchCount > 0
    ? `处理 ${patchCount} 项修复补丁`
    : '查看修复补丁清单';

  const historyGroupHtml = state.historyItems.length > 0
    ? `<optgroup label="服务端真实体检记录 (${state.historyItems.length})">
        ${state.historyItems.map((item) => {
          const val = `real:${item.id}`;
          const selected = !r.isSamplePreset && r.id === item.id;
          const tsShort = (item.scannedAt || '').replace('T', ' ').slice(5, 16);
          return `<option value="${escapeHtml(val)}" ${selected ? 'selected' : ''}>
            [实测] ${escapeHtml(item.domain)} · ${item.overallScore}分 (${escapeHtml(tsShort)})
          </option>`;
        }).join('')}
      </optgroup>`
    : '';

  const presetGroupHtml = `<optgroup label="内置典型参考样板">
    ${PRESET_STORES.map((preset) => {
      const val = `preset:${preset.id}`;
      const selected = Boolean(r.isSamplePreset) && r.id === preset.id;
      return `<option value="${escapeHtml(val)}" ${selected ? 'selected' : ''}>
        [样板] ${escapeHtml(preset.presetLabel)}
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

  const cadenceText = els.patrolCadenceSelect.options[els.patrolCadenceSelect.selectedIndex]?.text || p.cadence;
  els.patrolTopDot.classList.toggle('paused', !p.enabled);
  els.patrolTopText.textContent = p.enabled
    ? `当前状态：已启用 · ${cadenceText}（跌破 ${p.alertThreshold} 分告警）`
    : '当前状态：未开启周期巡检';

  if (!state.patrolAlerts || state.patrolAlerts.length === 0) {
    els.patrolAlertsBox.innerHTML = '近期巡检告警：暂无异常跌分或新增 403 记录';
  } else {
    els.patrolAlertsBox.innerHTML = `
      <div style="font-weight: 700; color: var(--jd-red-ink); margin-bottom: 4px;">
        近期巡检异常告警 (${state.patrolAlerts.length})：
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
  const tsText = (r.scannedAt || '').replace('T', ' ').slice(0, 16);
  els.storeMetaLine.textContent = `${r.domain} · ${r.platform} · 采样 ${r.scannedSkuCount} / ${r.maxSkuLimit} SKU · ${tsText}`;

  if (r.isSamplePreset) {
    els.reportOriginTag.className = 'patch-id-tag';
    els.reportOriginTag.textContent = '内置参考样板';
  } else {
    els.reportOriginTag.className = 'risk-summary-pill badge-pass';
    els.reportOriginTag.textContent = '真实实测归档';
  }

  els.overallScoreNum.textContent = String(r.overallScore);
  els.overallScoreNum.classList.toggle('pass', r.overallScore >= 80);

  if (r.riskLevel === 'HIGH') {
    els.riskBadge.className = 'risk-summary-pill badge-fail';
    els.riskBadge.textContent = '高流失风险';
  } else if (r.riskLevel === 'MEDIUM') {
    els.riskBadge.className = 'risk-summary-pill badge-warn';
    els.riskBadge.textContent = '中等风险';
  } else {
    els.riskBadge.className = 'risk-summary-pill badge-pass';
    els.riskBadge.textContent = '接入就绪';
  }

  els.riskHeadlineText.textContent = r.riskHeadline;
  els.riskBenchmarkNote.textContent = r.estimatedRiskNote;

  els.dimensionList.innerHTML = r.dimensions.map((dim) => {
    const fillClass = dim.score >= 80 ? 'pass' : dim.score >= 60 ? 'warn' : '';
    return `
      <button
        type="button"
        class="dimension-row-btn"
        data-dim-key="${escapeHtml(dim.key)}"
        title="点击跳转查看该维度的修复补丁"
      >
        <div class="dimension-top">
          <span>${escapeHtml(dim.name)}（权重 ${dim.weight}%）</span>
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
    els.agentMatrixTbody.innerHTML = '<tr><td colspan="5">暂无采购意图仿真结果</td></tr>';
    return;
  }

  els.agentMatrixTbody.innerHTML = activeIntent.agents.map((ag) => {
    let badgeClass = 'badge-warn';
    if (ag.outcome === 'BLOCKED' || ag.outcome === 'SKIPPED') badgeClass = 'badge-fail';
    if (ag.outcome === 'PASSED') badgeClass = 'badge-pass';

    let httpHtml;
    if (ag.httpStatus === 0) {
      httpHtml = '<span style="font-weight: 700; color: var(--state-warn-ink);">受限跳过</span>';
    } else {
      const httpColor = ag.httpStatus >= 400 ? 'var(--jd-red)' : 'var(--state-pass-ink)';
      httpHtml = `<span style="font-weight: 700; color: ${httpColor};">HTTP ${ag.httpStatus}</span>`;
    }

    const confText = typeof ag.confidence === 'number'
      ? `置信度 ${Math.round(ag.confidence * 100)}%`
      : '';

    return `
      <tr>
        <td>
          <div style="font-weight: 700;">${escapeHtml(ag.agentName)}</div>
          <div style="font-size: 11px; color: var(--ink-muted);">${escapeHtml(ag.channelShareNote)}</div>
        </td>
        <td class="mono" style="font-size: 12px; color: var(--ink-secondary);">${escapeHtml(ag.mode)}</td>
        <td class="mono" style="font-size: 12px;">
          ${httpHtml}
          <div style="color: var(--ink-muted);">${ag.latencyMs} ms</div>
        </td>
        <td class="mono" style="font-size: 12px; font-weight: 600;">
          <div>${escapeHtml(ag.parsedFields)}</div>
          ${confText ? `<div style="font-size: 11px; color: var(--ink-muted);">${escapeHtml(confText)}</div>` : ''}
        </td>
        <td>
          <span class="risk-summary-pill ${badgeClass}" style="margin-bottom: 4px;">${escapeHtml(ag.outcomeLabel)}</span>
          <div style="font-size: 12px; color: var(--ink-secondary);">${escapeHtml(ag.detail)}</div>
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
    els.compSkuPrice.textContent = '美元报价待核实（见右侧原币种字段）';
    els.compSkuPrice.style.fontSize = '14px';
  } else {
    els.compSkuPrice.textContent = `$${sku.priceUsd.toFixed(2)} USD`;
    els.compSkuPrice.style.fontSize = '';
  }

  els.humanTrapsList.innerHTML = sku.humanHighlights.map((line) => `
    <div class="trap-item ${isAfter ? 'fixed' : ''}">
      <span style="font-weight: 700; flex-shrink: 0; color: ${isAfter ? 'var(--state-pass-ink)' : 'var(--jd-red-ink)'};">
        ${isAfter ? '[草稿修补预览]' : '[页面实测观察]'}
      </span>
      <span>${escapeHtml(line)}</span>
    </div>
  `).join('');

  const sideData = isAfter ? sku.agentAfter : sku.agentBefore;
  const confPercent = Math.round(sideData.confidence * 100);
  const isHighConf = sideData.confidence >= 0.80;

  els.agentConfidencePill.className = `risk-summary-pill mono ${isHighConf ? 'badge-pass' : 'badge-fail'}`;
  els.agentConfidencePill.textContent = `召回置信度：${sideData.confidence.toFixed(2)} (${confPercent}%)`;

  els.agentVerdictCard.className = `agent-verdict-box ${isHighConf ? 'pass' : ''}`;
  els.agentDecisionTitle.textContent = `购物 Agent 裁决：${sideData.decision}`;
  els.agentDecisionReason.textContent = sideData.reason;
  els.agentParsedJson.innerHTML = formatSyntaxJson(sideData.parsedJson, isAfter);
}

function renderPatchesAndApprovalBar() {
  const patches = state.currentReport.patches || [];
  const dimMeta = [
    { key: 'ALL', label: '全部修复补丁' },
    { key: 'ACCESSIBILITY', label: '可访问性与防误杀' },
    { key: 'STRUCTURED_DATA', label: '商品结构化与防注入' },
    { key: 'CHECKOUT_PROTOCOL', label: '结账与商业协议' },
    { key: 'RETURN_POLICY', label: '售后与防拒付条款' }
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
        <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="var(--state-pass-ink)" stroke-width="1.8" aria-hidden="true">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
          <polyline points="22 4 12 14.01 9 11.01" />
        </svg>
        <h3 style="font-size: 16px; font-weight: 700;">当前筛选维度下没有待修复补丁</h3>
        <p style="font-size: 14px; color: var(--ink-secondary); max-width: 48ch;">
          ${patches.length === 0 ? '该站点四项维度均无扣分补丁。' : '该维度已满足预检标准，可切换回全部维度查看其余补丁。'}
        </p>
        ${patches.length > 0 ? '<button type="button" class="btn btn-sm" id="reset-filter-empty-btn">查看全部维度补丁</button>' : ''}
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
        syncBadgeHtml = '<span class="patch-id-tag">同步服务端中...</span>';
      } else if (realReport && saveTag === 'SAVED') {
        syncBadgeHtml = '<span class="risk-summary-pill badge-pass">已同步后端库</span>';
      }

      return `
        <article class="patch-card ${patch.staged && !patch.ignored ? 'staged' : ''} ${patch.ignored ? 'ignored' : ''}" data-patch-id="${escapeHtml(patch.patchId)}">
          <div class="patch-card-top">
            <div>
              <div class="patch-meta-row">
                <span class="patch-id-tag">${escapeHtml(patch.patchId)}</span>
                <span class="risk-summary-pill ${sevClass}">${escapeHtml(patch.severityLabel)}</span>
                <span class="patch-id-tag">${escapeHtml(patch.artifactType)}</span>
                ${isEdited ? '<span class="risk-summary-pill badge-warn">已由人工微调</span>' : ''}
                ${patch.ignored ? '<span class="patch-id-tag">已忽略</span>' : ''}
                ${syncBadgeHtml}
              </div>
              <h3 style="font-size: 16px; font-weight: 700;">${escapeHtml(patch.title)}</h3>
              <p style="font-size: 13px; color: var(--ink-secondary); margin-top: 4px;">
                作用范围：${escapeHtml(patch.impactScope)}
              </p>
              <p class="mono" style="font-size: 12px; color: var(--ink-muted); margin-top: 4px;">
                目标位置：${escapeHtml(patch.targetFileOrLocation)}
              </p>
            </div>
          </div>

          <div>
            <div class="patch-editor-label">
              <label for="editor-${escapeHtml(patch.patchId)}">可直接编辑或复制的结构化补丁草稿：</label>
              <span>${realReport ? '修改后自动同步服务端草稿表' : '参考样板支持浏览器内微调导出'}</span>
            </div>
            <textarea
              id="editor-${escapeHtml(patch.patchId)}"
              class="patch-textarea"
              data-role="patch-editor"
              data-patch-id="${escapeHtml(patch.patchId)}"
              spellcheck="false"
              ${patch.ignored ? 'disabled' : ''}
            >${escapeHtml(patch.currentContent)}</textarea>
          </div>

          <div class="patch-card-footer">
            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
              <button
                type="button"
                class="btn btn-sm"
                data-action="copy-patch"
                data-patch-id="${escapeHtml(patch.patchId)}"
              >
                复制单条补丁
              </button>
              <button
                type="button"
                class="btn btn-sm"
                data-action="revert-patch"
                data-patch-id="${escapeHtml(patch.patchId)}"
                ${!isEdited ? 'disabled' : ''}
              >
                回退默认草稿
              </button>
              <button
                type="button"
                class="btn btn-sm"
                data-action="toggle-ignore"
                data-patch-id="${escapeHtml(patch.patchId)}"
              >
                ${patch.ignored ? '取消忽略' : '暂不处理此项'}
              </button>
            </div>

            <label class="stage-checkbox-label ${patch.staged && !patch.ignored ? 'checked' : ''}">
              <input
                type="checkbox"
                data-action="toggle-stage"
                data-patch-id="${escapeHtml(patch.patchId)}"
                ${patch.staged && !patch.ignored ? 'checked' : ''}
                ${patch.ignored ? 'disabled' : ''}
              />
              <span>纳入底部确定性审批导出</span>
            </label>
          </div>
        </article>
      `;
    }).join('');
  }

  const activeStaged = patches.filter((p) => p.staged && !p.ignored);
  const editedStagedCount = activeStaged.filter((p) => p.currentContent !== p.defaultContent).length;

  els.stagedCountBadge.textContent = `已勾选 ${activeStaged.length} / ${patches.length} 项补丁`;
  if (editedStagedCount > 0) {
    els.editedCountHint.hidden = false;
    els.editedCountHint.textContent = `含 ${editedStagedCount} 项人工微调变更`;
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
      <span class="kv-label">报告编号 (audit_id)</span>
      <span class="kv-val">${escapeHtml(r.id)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">运行追踪 ID (run_id)</span>
      <span class="kv-val">${escapeHtml(trail.runId)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">推理/分析引擎版本</span>
      <span class="kv-val">${escapeHtml(trail.modelVersion)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">确定性规则集版本</span>
      <span class="kv-val">${escapeHtml(trail.rulesetVersion)}</span>
    </div>
    <div class="kv-cell" style="grid-column: 1 / -1;">
      <span class="kv-label">系统提示词模板哈希 (prompt_hash)</span>
      <span class="kv-val">${escapeHtml(trail.promptHash)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">执行沙箱权限边界</span>
      <span class="kv-val" style="color: var(--state-pass-ink);">${escapeHtml(trail.sandboxMode)}</span>
    </div>
    <div class="kv-cell">
      <span class="kv-label">IPI 提示词注入门禁状态</span>
      <span class="kv-val">${escapeHtml(trail.ipiGuardrailStatus)}</span>
    </div>
  `;

  if (!trail.toolCalls || trail.toolCalls.length === 0) {
    els.auditToolcallsList.innerHTML = '<div class="trace-item">暂无请求流水</div>';
  } else {
    els.auditToolcallsList.innerHTML = trail.toolCalls.map((call) => `
      <div class="trace-item">
        <div style="display: flex; justify-content: space-between; gap: 8px;">
          <span class="mono" style="font-weight: 700;">[${escapeHtml(call.method)}] ${call.status ? `HTTP ${call.status}` : 'SKIPPED'}</span>
          <span class="mono" style="color: var(--ink-muted);">${escapeHtml((call.ts || '').slice(-12))} · ${call.durationMs} ms</span>
        </div>
        <div class="mono" style="color: var(--ink-primary); word-break: break-all;">${escapeHtml(call.target)}</div>
        <div class="mono" style="color: var(--ink-muted);">UA: ${escapeHtml(call.ua)}</div>
        ${call.note ? `<div style="color: var(--state-warn-ink); font-weight: 600;">备注：${escapeHtml(call.note)}</div>` : ''}
      </div>
    `).join('');
  }

  if (!trail.approvals || trail.approvals.length === 0) {
    els.auditApprovalsList.innerHTML = `
      <p style="font-size: 12px; color: var(--ink-muted);">
        当前报告尚无正式审批记录。在「修复补丁与审批」功能页核对提交后，此处可查看回执并随时重下服务端归档快照。
      </p>
    `;
  } else {
    els.auditApprovalsList.innerHTML = trail.approvals.map((ap) => {
      const jsonUrl = buildServerExportUrl(r.id, ap.approvalId, 'json');
      const csvUrl = buildServerExportUrl(r.id, ap.approvalId, 'csv');
      return `
        <div class="trace-item" style="border-top: 0; border-bottom: 1px solid var(--border-subtle); gap: 6px;">
          <div class="mono" style="font-weight: 700; color: var(--state-pass-ink);">
            回执 ${escapeHtml(ap.approvalId)} · 签收 ${ap.approvedPatchCount} 项补丁
          </div>
          <div class="mono" style="color: var(--ink-secondary);">Idempotency-Key: ${escapeHtml(ap.idempotencyKey)}</div>
          <div style="color: var(--ink-muted);">${escapeHtml(ap.approvedAt)} · 备注：${escapeHtml(ap.operatorNote || '无')}</div>
          ${realReport ? `
            <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-top: 2px;">
              <a href="${escapeHtml(jsonUrl)}" download class="btn btn-sm" style="text-decoration: none; min-height: 32px;">下载归档 .json</a>
              <a href="${escapeHtml(csvUrl)}" download class="btn btn-sm" style="text-decoration: none; min-height: 32px;">下载归档 .csv</a>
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
    els.backendHealthPill.textContent = '只读沙箱探测 · 当前为离线演示模式';
    state.historyItems = [];
    renderReportSwitcherAndNavMeta();
    return;
  }

  if (health.online) {
    els.backendHealthPill.textContent = `只读沙箱探测 · FastAPI 在线 (${health.rulesetVersion || 'v1.4'})`;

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
    els.backendHealthPill.textContent = '后端服务未连接（可在「静默巡检与审计」切换离线沙箱）';
  }
}

async function runStorefrontAuditFlow(domain, platform) {
  if (state.isScanning) return;
  state.isScanning = true;
  switchTab('OVERVIEW');
  els.scanSubmitBtn.disabled = true;
  els.scanErrorMsg.hidden = true;
  els.scanProgressSection.hidden = false;
  els.scanProgressHeading.textContent = `正在只读采样 ${domain} (${platform})...`;
  els.tabPanels.OVERVIEW.style.opacity = '0.42';

  const steps = [...els.stageStepper.querySelectorAll('.stage-step')];
  steps.forEach((el, idx) => {
    el.classList.remove('done');
    el.classList.toggle('active', idx === 0);
  });

  const startTs = performance.now();
  const elapsedTimer = setInterval(() => {
    const sec = ((performance.now() - startTs) / 1000).toFixed(1);
    els.scanElapsedBadge.textContent = `已耗时 ${sec}s`;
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
    showToast(`已完成 ${report.domain} 实测体检（综合得分 ${report.overallScore}/100）`);
  } catch (err) {
    let hint = err.message || '请求失败';
    if (err.details?.reason === 'NON_PUBLIC_DNS') {
      hint += '（当前本机 DNS/代理返回了保留地址；请访问 Render 在线地址直连抓取，或在「静默巡检与审计」切换离线沙箱。）';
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
      <div style="padding: 12px; border: 1px solid var(--border-hairline); border-radius: 8px; background: var(--bg-subtle);">
        <div style="display: flex; justify-content: space-between; gap: 8px; align-items: center;">
          <strong style="font-size: 13px;">[${escapeHtml(p.patchId)}] ${escapeHtml(p.title)}</strong>
          <span class="patch-id-tag">${edited ? '含人工微调' : '默认草稿'}</span>
        </div>
        <div class="mono" style="font-size: 11px; color: var(--ink-muted); margin-top: 4px;">
          目标位置：${escapeHtml(p.targetFileOrLocation)}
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
    showToast(`审批已签收（回执 ${receipt.approvalId}），补丁导出完成`);
  } catch (err) {
    els.approvalDialogError.textContent = `审批提交失败：${err.message || '请检查网络连接'}`;
    els.approvalDialogError.hidden = false;
  } finally {
    els.exportCsvOnlyBtn.disabled = false;
    els.exportFullBundleBtn.disabled = false;
  }
}

function bindEvents() {
  // 顶部功能导航栏点击与方向键无障碍切换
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

  els.gotoComparisonBtn.addEventListener('click', () => switchTab('COMPARISON'));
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
    showToast(`已切换接口模式：${els.apiModeSelect.options[els.apiModeSelect.selectedIndex].text}`);
  });

  // 一体化报告切换器（合并真实历史记录 + 内置参考样板）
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
      showToast(`已切换至参考样板：${preset.domain}`);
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
        showToast(`已载入实测报告：${detail.domain} (${detail.overallScore}分)`);
      } catch (err) {
        showToast(`读取报告失败：${err.message}`);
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

  // 在总览主页点击任意维度，直接跳转到「修复补丁与审批」页并锁定该维度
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
    els.editedCountHint.textContent = `含 ${editedCount} 项人工微调变更`;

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
        showToast(`已复制 ${patch.patchId} 补丁代码到剪贴板`);
      } catch {
        showToast('当前剪贴板受限，可直接全选文本框复制');
      }
    } else if (action === 'revert-patch') {
      if (isRealServerReport()) {
        try {
          const updated = await updateAuditPatch(state.currentReport.id, patch.patchId, { revertToDefault: true });
          if (updated) Object.assign(patch, updated);
          state.patchSaveStatus[patch.patchId] = 'SAVED';
        } catch (err) {
          showToast(`回退失败：${err.message}`);
          return;
        }
      } else {
        patch.currentContent = patch.defaultContent;
      }
      renderPatchesAndApprovalBar();
      showToast(`已将 ${patch.patchId} 恢复为默认草稿`);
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
          showToast(`状态更新失败：${err.message}`);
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
        showToast(`勾选同步失败：${err.message}`);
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
      showToast(state.patrolPolicy.enabled
        ? '已同步保存服务端后台静默巡检策略'
        : '已在服务端关闭后台静默巡检');
    } catch (err) {
      showToast(`巡检策略保存失败：${err.message}`);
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
    showToast('已全选所有修复补丁');
  });

  els.reviewAndApproveBtn.addEventListener('click', openApprovalDialog);
  els.closeApprovalDialogBtn.addEventListener('click', () => els.approvalDialog.close());
  els.exportCsvOnlyBtn.addEventListener('click', () => handleConfirmApprovalAndExport('CSV_ONLY'));
  els.exportFullBundleBtn.addEventListener('click', () => handleConfirmApprovalAndExport('FULL'));
}

bindEvents();
renderAll();
syncServerSideState();
