// 契约优先全栈 API 客户端：默认连接同源真实 FastAPI 后端 (/api/v1)，同时保留外部联调模式与离线演示沙箱

import { PRESET_STORES, buildDynamicAuditReport } from '../data/mock-audits.js';

const STORAGE_KEY = 'p005_api_config_v2';

export function getApiConfig() {
  try {
    const raw = globalThis.localStorage?.getItem(STORAGE_KEY)
      || globalThis.localStorage?.getItem('p005_api_config_v1');
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed.mode === 'string') {
        return {
          mode: parsed.mode,
          remoteBaseUrl: parsed.remoteBaseUrl || 'http://127.0.0.1:8000/api/v1'
        };
      }
    }
  } catch {
    // ignore storage errors
  }
  return {
    mode: 'LIVE', // 'LIVE' (同源真实后端) | 'REMOTE' (自定义后端地址) | 'SANDBOX' (离线沙箱)
    remoteBaseUrl: 'http://127.0.0.1:8000/api/v1'
  };
}

export function saveApiConfig(nextConfig) {
  try {
    globalThis.localStorage?.setItem(STORAGE_KEY, JSON.stringify(nextConfig));
  } catch {
    // ignore storage errors
  }
}

export function resolveApiBaseUrl(cfg = getApiConfig()) {
  return cfg.mode === 'REMOTE'
    ? (cfg.remoteBaseUrl || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, '')
    : '/api/v1';
}

async function sha256HexText(text) {
  if (globalThis.crypto?.subtle) {
    const encoded = new TextEncoder().encode(text);
    const digest = await globalThis.crypto.subtle.digest('SHA-256', encoded);
    return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
  }
  let fallback = 0;
  for (let i = 0; i < text.length; i += 1) {
    fallback = (fallback * 33 + text.charCodeAt(i)) >>> 0;
  }
  return fallback.toString(16).padStart(32, '0');
}

/**
 * 基于业务意图派生确定性幂等键
 */
export async function deriveIdempotencyKey(intentNamespace, canonicalPayload) {
  const hex = await sha256HexText(`${intentNamespace}:${JSON.stringify(canonicalPayload)}`);
  return `${intentNamespace}:v1:${hex.slice(0, 24)}`;
}

/**
 * 与后端 store.audit_id(key) 算法严格一致，用于提前订阅实时 SSE 阶段流
 */
export async function computeExpectedAuditId(idempotencyKey) {
  const hex = await sha256HexText(`audit:${idempotencyKey}`);
  return `audit_${hex.slice(0, 32)}`;
}

async function parseErrorFromResponse(response, fallbackMsg) {
  const errBody = await response.json().catch(() => ({}));
  const errObj = errBody?.error || {};
  const err = new Error(errObj.message || fallbackMsg || `请求返回 HTTP ${response.status}`);
  err.code = errObj.code || `HTTP_${response.status}`;
  err.details = errObj.details || {};
  err.status = response.status;
  return err;
}

/**
 * 探测真实后端健康状态与规则集版本
 */
export async function checkBackendHealth() {
  const cfg = getApiConfig();
  if (cfg.mode === 'SANDBOX') {
    return { online: false, mode: 'SANDBOX', rulesetVersion: 'offline-sandbox' };
  }
  const baseUrl = resolveApiBaseUrl(cfg);
  try {
    const res = await fetch(`${baseUrl}/health`, { method: 'GET' });
    if (!res.ok) return { online: false, mode: cfg.mode };
    const data = await res.json();
    return {
      online: data?.status === 'ok',
      mode: cfg.mode,
      service: data?.service || '',
      rulesetVersion: data?.rulesetVersion || ''
    };
  } catch {
    return { online: false, mode: cfg.mode };
  }
}

/**
 * 创建站点体检任务：支持真实后端实时抓取 + SSE 四阶段流订阅
 */
export async function createStorefrontAudit({
  domain,
  platform,
  maxSkus = 50,
  runNonce = '',
  onStageEvent = null
}) {
  const cfg = getApiConfig();

  if (cfg.mode === 'SANDBOX') {
    const report = buildDynamicAuditReport(domain, platform);
    report.isSamplePreset = true;
    return { source: 'CLIENT_SANDBOX', report };
  }

  const idempotencyKey = await deriveIdempotencyKey('audit-create', {
    domain: domain.toLowerCase(),
    platform,
    maxSkus,
    bucket: runNonce || new Date().toISOString().slice(0, 16)
  });

  const baseUrl = resolveApiBaseUrl(cfg);
  let sseCleanup = null;

  if (typeof onStageEvent === 'function' && typeof globalThis.EventSource === 'function') {
    const expectedAuditId = await computeExpectedAuditId(idempotencyKey);
    let closed = false;
    let es = null;
    const timer = setTimeout(() => {
      if (closed) return;
      try {
        es = new globalThis.EventSource(`${baseUrl}/audits/${encodeURIComponent(expectedAuditId)}/events`);
        for (const stage of ['WAF_PROBE', 'SCHEMA_EXTRACT', 'AGENT_SIMULATION', 'PATCH_SYNTHESIS']) {
          es.addEventListener(stage, (ev) => {
            onStageEvent(stage, ev.data ? JSON.parse(ev.data) : { stage });
          });
        }
        es.onerror = () => {
          // 审计尚未落库或已完成时静默关闭流
          if (es && es.readyState === 2) es.close();
        };
      } catch {
        // ignore SSE setup errors
      }
    }, 320);

    sseCleanup = () => {
      closed = true;
      clearTimeout(timer);
      if (es) es.close();
    };
  }

  try {
    const response = await fetch(`${baseUrl}/audits`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': idempotencyKey
      },
      body: JSON.stringify({
        domain,
        platform,
        maxSkus,
        sandboxReadOnly: true
      })
    });

    if (!response.ok) {
      throw await parseErrorFromResponse(response, `体检请求失败 (HTTP ${response.status})`);
    }

    const payload = await response.json();
    const report = payload.data || payload;
    report.isSamplePreset = false;
    return {
      source: cfg.mode === 'REMOTE' ? 'REMOTE_API' : 'LIVE_API',
      report
    };
  } finally {
    if (sseCleanup) sseCleanup();
  }
}

/**
 * 分页拉取服务端持久化的真实历史体检记录
 */
export async function listAuditHistory(page = 1, pageSize = 15) {
  const cfg = getApiConfig();
  if (cfg.mode === 'SANDBOX') {
    return { data: [], pagination: { page: 1, pageSize, totalItems: 0, totalPages: 0 } };
  }
  const baseUrl = resolveApiBaseUrl(cfg);
  const res = await fetch(`${baseUrl}/audits?page=${page}&pageSize=${pageSize}`);
  if (!res.ok) {
    throw await parseErrorFromResponse(res, '读取历史体检记录失败');
  }
  return res.json();
}

/**
 * 读取单份服务端持久化体检报告
 */
export async function fetchAuditDetail(auditId) {
  const cfg = getApiConfig();
  const baseUrl = resolveApiBaseUrl(cfg);
  const res = await fetch(`${baseUrl}/audits/${encodeURIComponent(auditId)}`);
  if (!res.ok) {
    throw await parseErrorFromResponse(res, '读取体检详情失败');
  }
  const payload = await res.json();
  const report = payload.data || payload;
  report.isSamplePreset = false;
  return report;
}

/**
 * 持久化单条补丁的在线编辑、回退默认、忽略或勾选状态
 */
export async function updateAuditPatch(auditId, patchId, editBody) {
  const cfg = getApiConfig();
  if (cfg.mode === 'SANDBOX') {
    return null;
  }
  const baseUrl = resolveApiBaseUrl(cfg);
  const res = await fetch(
    `${baseUrl}/audits/${encodeURIComponent(auditId)}/patches/${encodeURIComponent(patchId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(editBody)
    }
  );
  if (!res.ok) {
    throw await parseErrorFromResponse(res, '保存补丁草稿失败');
  }
  const payload = await res.json();
  return payload.data || payload;
}

/**
 * 提交人工确定性审批并生成服务端归档回执（真实后端模式下严格校验，不伪造回执）
 */
export async function submitPatchApproval({ auditId, domain, approvedPatches, operatorNote }) {
  const cfg = getApiConfig();
  const canonical = {
    auditId,
    operatorNote: operatorNote || '',
    patches: approvedPatches.map((p) => ({
      patchId: p.patchId,
      artifactType: p.artifactType,
      targetFileOrLocation: p.targetFileOrLocation,
      content: p.currentContent
    }))
  };
  const idempotencyKey = await deriveIdempotencyKey('patch-approve', canonical);

  if (cfg.mode === 'SANDBOX') {
    return {
      approvalId: `appr_local_${Date.now().toString(36)}`,
      auditId,
      approvedAt: new Date().toISOString(),
      idempotencyKey,
      approvedPatchCount: approvedPatches.length,
      operatorNote: operatorNote || '演示沙箱本地审批签收',
      writeBackExecuted: false,
      exportMode: 'READ_ONLY_LOCAL_BUNDLE'
    };
  }

  const baseUrl = resolveApiBaseUrl(cfg);
  const response = await fetch(`${baseUrl}/audits/${encodeURIComponent(auditId)}/approvals`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Idempotency-Key': idempotencyKey
    },
    body: JSON.stringify({
      domain,
      operatorNote: operatorNote || '运营人工核对通过，导出本地补丁包',
      patches: approvedPatches.map((p) => ({
        patchId: p.patchId,
        artifactType: p.artifactType,
        targetFileOrLocation: p.targetFileOrLocation,
        content: p.currentContent
      }))
    })
  });

  if (!response.ok) {
    throw await parseErrorFromResponse(response, '提交人工审批失败');
  }

  const body = await response.json();
  return body.data || body;
}

export function buildServerExportUrl(auditId, approvalId, ext = 'json') {
  const baseUrl = resolveApiBaseUrl();
  return `${baseUrl}/audits/${encodeURIComponent(auditId)}/exports/${encodeURIComponent(approvalId)}.${ext}`;
}

/**
 * 读写后台静默巡检策略与巡检告警流水
 */
export async function fetchPatrolPolicy() {
  const cfg = getApiConfig();
  if (cfg.mode === 'SANDBOX') return null;
  const baseUrl = resolveApiBaseUrl(cfg);
  const res = await fetch(`${baseUrl}/patrol-policies`);
  if (!res.ok) return null;
  const body = await res.json();
  return body.data || body;
}

export async function updatePatrolPolicy(policyBody) {
  const cfg = getApiConfig();
  if (cfg.mode === 'SANDBOX') return { ...policyBody, updatedAt: new Date().toISOString() };
  const baseUrl = resolveApiBaseUrl(cfg);
  const res = await fetch(`${baseUrl}/patrol-policies`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(policyBody)
  });
  if (!res.ok) {
    throw await parseErrorFromResponse(res, '保存静默巡检策略失败');
  }
  const body = await res.json();
  return body.data || body;
}

export async function fetchPatrolAlerts(limit = 10) {
  const cfg = getApiConfig();
  if (cfg.mode === 'SANDBOX') return [];
  const baseUrl = resolveApiBaseUrl(cfg);
  const res = await fetch(`${baseUrl}/patrol-alerts?limit=${limit}`);
  if (!res.ok) return [];
  const body = await res.json();
  return body.data || [];
}

export function getInitialPresetClone(presetId) {
  const target = PRESET_STORES.find((p) => p.id === presetId) || PRESET_STORES[0];
  const cloned = structuredClone(target);
  cloned.isSamplePreset = true;
  return cloned;
}
