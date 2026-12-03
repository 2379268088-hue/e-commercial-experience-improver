import assert from 'node:assert/strict';

const [, , moduleUrl, base] = process.argv;
globalThis.localStorage = {
  getItem() { return JSON.stringify({ mode: 'REMOTE', remoteBaseUrl: base }); }
};
const { createStorefrontAudit, submitPatchApproval } = await import(moduleUrl);
const { report, source } = await createStorefrontAudit({ domain: 'store.example', platform: 'SHOPIFY' });
assert.equal(source, 'REMOTE_API');
assert.equal(report.scannedSkuCount, 2);
assert.equal(report.buyerIntents.length, 2);
assert.equal(report.buyerIntents[0].agents.length, 4);
assert.equal(report.comparisonSkus[0].priceUsd.toFixed(2), '99.00');
const receipt = await submitPatchApproval({
  auditId: report.id, domain: report.domain, approvedPatches: [report.patches[0]], operatorNote: '客户端联调'
});
assert.equal(receipt.auditId, report.id);
const archived = await fetch(base + '/audits/' + report.id + '/exports/' + receipt.approvalId + '.json');
assert.equal(archived.status, 200);
assert.deepEqual((await archived.json()).receipt, receipt);
console.log(JSON.stringify({ source, skus: report.scannedSkuCount, intents: report.buyerIntents.length, archived: archived.status, writeBackExecuted: receipt.writeBackExecuted }));
