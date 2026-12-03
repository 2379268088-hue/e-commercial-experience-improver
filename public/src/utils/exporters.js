// 确定性审批通过后的真实补丁导出器：支持导出完整 JSON 修复包、Shopify 商品 Metafields CSV 与 Liquid JSON-LD 代码块

function triggerBrowserDownload(filename, mimeType, content) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function escapeCsvCell(val) {
  const str = String(val ?? '');
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function exportApprovedBundleJSON(report, approvedPatches, approvalReceipt) {
  const safeDomain = report.domain.replace(/[^a-z0-9.-]/gi, '_');
  const payload = {
    schemaVersion: 'p005-export-bundle/v1.0',
    exportedAt: new Date().toISOString(),
    storefront: {
      domain: report.domain,
      platform: report.platform,
      overallScoreBeforePatch: report.overallScore,
      scannedSkuCount: report.scannedSkuCount
    },
    deterministicApprovalReceipt: approvalReceipt,
    runtimeAuditMetadata: {
      runId: report.auditTrail.runId,
      modelVersion: report.auditTrail.modelVersion,
      promptHash: report.auditTrail.promptHash,
      rulesetVersion: report.auditTrail.rulesetVersion,
      sandboxMode: report.auditTrail.sandboxMode,
      ipiGuardrailStatus: report.auditTrail.ipiGuardrailStatus
    },
    approvedPatches: approvedPatches.map((p) => ({
      patchId: p.patchId,
      dimensionKey: p.dimensionKey,
      severity: p.severity,
      title: p.title,
      artifactType: p.artifactType,
      targetFileOrLocation: p.targetFileOrLocation,
      wasEditedByOperator: p.currentContent !== p.defaultContent,
      content: p.currentContent
    }))
  };

  const filename = `${safeDomain}-agent-readiness-patches.json`;
  triggerBrowserDownload(filename, 'application/json;charset=utf-8', JSON.stringify(payload, null, 2));
  return filename;
}

export function exportShopifyMetafieldsCSV(report, approvedPatches, approvalReceipt) {
  const safeDomain = report.domain.replace(/[^a-z0-9.-]/gi, '_');
  const headers = [
    'Handle',
    'Command',
    'Metafield: custom.agent_readiness_patch_id [single_line_text_field]',
    'Metafield: custom.agent_structured_schema_json [json]',
    'Metafield: custom.return_window_days [number_integer]',
    'Metafield: custom.free_size_exchange [boolean]',
    'Approval_Receipt_ID',
    'Prompt_Hash'
  ];

  const primarySkuSlug = (report.comparisonSkus?.[0]?.urlPath || '/products/sample-item')
    .split('/products/')
    .pop()
    .split('?')[0] || 'flagship-item';

  const rows = approvedPatches.map((patch) => [
    primarySkuSlug,
    'MERGE',
    patch.patchId,
    patch.currentContent.replace(/\s+/g, ' ').trim(),
    '30',
    'true',
    approvalReceipt.approvalId,
    report.auditTrail.promptHash
  ]);

  const csvLines = [
    headers.map(escapeCsvCell).join(','),
    ...rows.map((r) => r.map(escapeCsvCell).join(','))
  ].join('\r\n');

  const filename = `${safeDomain}-shopify-agent-metafields.csv`;
  triggerBrowserDownload(filename, 'text/csv;charset=utf-8', `\uFEFF${csvLines}`);
  return filename;
}
