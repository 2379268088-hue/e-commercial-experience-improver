// P005 独立站 Agent 可读性与接入体检官 — 零外部依赖本地服务器 & 契约镜像 Mock API (Node v22+)
// 用法：/Users/zhangzerui/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node server.mjs

import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import {
  PRESET_STORES,
  validateStorefrontTarget,
  buildDynamicAuditReport
} from './public/src/data/mock-audits.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_DIR = path.join(__dirname, 'public');
const PORT = Number(process.env.PORT || 4173);
const HOST = process.env.HOST || '127.0.0.1';

// 内存态存储：严格镜像真实后端的原子幂等键锁表与体检归档表
const idempotencyStore = new Map(); // key -> { state, requestHash, statusCode, responseBody }
const auditsStore = new Map(PRESET_STORES.map((item) => [item.id, structuredClone(item)]));
let patrolPolicyState = {
  enabled: true,
  cadence: 'WEEKLY_AND_WEBHOOK',
  alertThreshold: 75,
  updatedAt: new Date().toISOString()
};

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon'
};

function sendJson(res, statusCode, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(statusCode, {
    'Content-Type': 'application/json; charset=utf-8',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, PUT, PATCH, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Idempotency-Key'
  });
  res.end(body);
}

function sendApiError(res, statusCode, code, message, details = undefined) {
  sendJson(res, statusCode, {
    error: { code, message, ...(details !== undefined ? { details } : {}) }
  });
}

async function readJsonBody(req) {
  const chunks = [];
  let total = 0;
  for await (const chunk of req) {
    total += chunk.length;
    if (total > 1024 * 1024) {
      throw new Error('PAYLOAD_TOO_LARGE');
    }
    chunks.push(chunk);
  }
  const raw = Buffer.concat(chunks).toString('utf8');
  return raw ? JSON.parse(raw) : {};
}

function sha256Hex(input) {
  return crypto.createHash('sha256').update(JSON.stringify(input)).digest('hex');
}

const server = http.createServer(async (req, res) => {
  const reqUrl = new URL(req.url || '/', `http://${req.headers.host || `${HOST}:${PORT}`}`);
  const pathname = reqUrl.pathname;

  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, POST, PUT, PATCH, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Idempotency-Key'
    });
    res.end();
    return;
  }

  // ==================== /api/v1 契约镜像接口 ====================
  if (pathname === '/api/v1/health' && req.method === 'GET') {
    sendJson(res, 200, {
      status: 'ok',
      service: 'p005-agent-storefront-auditor-mock',
      rulesetVersion: 'p005-det-rules-v1.4.0'
    });
    return;
  }

  if (pathname === '/api/v1/presets' && req.method === 'GET') {
    sendJson(res, 200, { data: [...auditsStore.values()] });
    return;
  }

  if (pathname === '/api/v1/audits' && req.method === 'POST') {
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      sendApiError(res, 400, 'INVALID_JSON', '请求体不是合法的 JSON 格式');
      return;
    }

    const idempKey = req.headers['idempotency-key'];
    if (!idempKey || typeof idempKey !== 'string') {
      sendApiError(res, 400, 'MISSING_IDEMPOTENCY_KEY', 'POST /api/v1/audits 必须携带 Idempotency-Key 请求头');
      return;
    }

    const reqHash = sha256Hex(body);
    const existingKey = idempotencyStore.get(idempKey);
    if (existingKey) {
      if (existingKey.requestHash !== reqHash) {
        sendApiError(res, 422, 'IDEMPOTENCY_KEY_REUSED', '同一 Idempotency-Key 不得绑定不同请求参数');
        return;
      }
      if (existingKey.state === 'IN_PROGRESS') {
        sendApiError(res, 409, 'AUDIT_IN_FLIGHT', '相同幂等键的体检请求正在执行中，请稍后重试');
        return;
      }
      sendJson(res, existingKey.statusCode, existingKey.responseBody);
      return;
    }

    const targetCheck = validateStorefrontTarget(body.domain);
    if (!targetCheck.valid) {
      sendApiError(res, 422, 'INVALID_TARGET_DOMAIN', targetCheck.error);
      return;
    }

    idempotencyStore.set(idempKey, { state: 'IN_PROGRESS', requestHash: reqHash });
    const report = buildDynamicAuditReport(targetCheck.normalizedDomain, body.platform || 'SHOPIFY');
    auditsStore.set(report.id, report);

    const responseBody = { data: report };
    idempotencyStore.set(idempKey, {
      state: 'SUCCEEDED',
      requestHash: reqHash,
      statusCode: 201,
      responseBody
    });

    sendJson(res, 201, responseBody);
    return;
  }

  const auditDetailMatch = pathname.match(/^\/api\/v1\/audits\/([^/]+)$/);
  if (auditDetailMatch && req.method === 'GET') {
    const auditId = decodeURIComponent(auditDetailMatch[1]);
    const item = auditsStore.get(auditId);
    if (!item) {
      sendApiError(res, 404, 'AUDIT_NOT_FOUND', `未找到 ID 为 ${auditId} 的体检报告`);
      return;
    }
    sendJson(res, 200, { data: item });
    return;
  }

  const approvalMatch = pathname.match(/^\/api\/v1\/audits\/([^/]+)\/approvals$/);
  if (approvalMatch && req.method === 'POST') {
    const auditId = decodeURIComponent(approvalMatch[1]);
    let body;
    try {
      body = await readJsonBody(req);
    } catch {
      sendApiError(res, 400, 'INVALID_JSON', '审批请求体 JSON 格式错误');
      return;
    }

    const idempKey = req.headers['idempotency-key'];
    if (!idempKey || typeof idempKey !== 'string') {
      sendApiError(res, 400, 'MISSING_IDEMPOTENCY_KEY', '提交人工审批必须提供 Idempotency-Key 请求头');
      return;
    }

    const reqHash = sha256Hex({ auditId, body });
    const existing = idempotencyStore.get(idempKey);
    if (existing) {
      if (existing.requestHash !== reqHash) {
        sendApiError(res, 422, 'IDEMPOTENCY_KEY_REUSED', '审批幂等键被不同补丁负载重复使用');
        return;
      }
      sendJson(res, existing.statusCode, existing.responseBody);
      return;
    }

    const patches = Array.isArray(body.patches) ? body.patches : [];
    if (patches.length === 0) {
      sendApiError(res, 422, 'EMPTY_APPROVAL_SET', '至少需要勾选 1 项修复补丁才能提交审批');
      return;
    }

    const receipt = {
      approvalId: `appr_${crypto.randomBytes(4).toString('hex')}`,
      auditId,
      approvedAt: new Date().toISOString(),
      idempotencyKey: idempKey,
      approvedPatchCount: patches.length,
      operatorNote: body.operatorNote || '',
      writeBackExecuted: false,
      exportMode: 'READ_ONLY_LOCAL_BUNDLE'
    };

    const storedAudit = auditsStore.get(auditId);
    if (storedAudit) {
      storedAudit.auditTrail.approvals.unshift(receipt);
    }

    const responseBody = { data: receipt };
    idempotencyStore.set(idempKey, {
      state: 'SUCCEEDED',
      requestHash: reqHash,
      statusCode: 201,
      responseBody
    });
    sendJson(res, 201, responseBody);
    return;
  }

  if (pathname === '/api/v1/patrol-policies' && req.method === 'GET') {
    sendJson(res, 200, { data: patrolPolicyState });
    return;
  }

  if (pathname === '/api/v1/patrol-policies' && req.method === 'PUT') {
    const body = await readJsonBody(req).catch(() => ({}));
    patrolPolicyState = {
      ...patrolPolicyState,
      ...body,
      updatedAt: new Date().toISOString()
    };
    sendJson(res, 200, { data: patrolPolicyState });
    return;
  }

  // ==================== 静态资源托管 ====================
  const relativePath = pathname === '/' ? 'index.html' : pathname.replace(/^\/+/, '');
  const resolvedPath = path.resolve(PUBLIC_DIR, relativePath);
  if (!resolvedPath.startsWith(PUBLIC_DIR)) {
    sendApiError(res, 403, 'FORBIDDEN', '禁止访问目录外路径');
    return;
  }

  try {
    const stat = await fs.stat(resolvedPath);
    const finalFile = stat.isDirectory() ? path.join(resolvedPath, 'index.html') : resolvedPath;
    const content = await fs.readFile(finalFile);
    const ext = path.extname(finalFile).toLowerCase();
    res.writeHead(200, { 'Content-Type': MIME_TYPES[ext] || 'application/octet-stream' });
    res.end(content);
  } catch {
    sendApiError(res, 404, 'NOT_FOUND', `未找到资源 ${pathname}`);
  }
});

server.listen(PORT, HOST, () => {
  console.log(`[P005 MVP Workbench] Listening on http://${HOST}:${PORT}`);
});
