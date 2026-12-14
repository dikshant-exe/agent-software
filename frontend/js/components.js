/* AgentOS Components — reusable UI helpers */

window.renderReceipt = (receipt) => {
  const p = receipt.receipt_payload || receipt;
  return `
    <div class="receipt">
      <div class="receipt-header">
        <div>
          <div style="font-weight: 600;">Receipt ${p.receipt_id || receipt.receipt_id}</div>
          <div style="font-size: var(--text-sm); color: var(--color-text-muted);">${p.action}</div>
        </div>
        <div>${window.renderBadge(p.status)}</div>
      </div>
      <div class="receipt-meta">
        <div class="receipt-item">
          <div class="receipt-item-label">Agent</div>
          <div class="receipt-item-value">${p.agent_id}</div>
        </div>
        <div class="receipt-item">
          <div class="receipt-item-label">Organization</div>
          <div class="receipt-item-value">${p.organization_id}</div>
        </div>
        <div class="receipt-item">
          <div class="receipt-item-label">Capability</div>
          <div class="receipt-item-value">${p.capability_id || "—"}</div>
        </div>
        <div class="receipt-item">
          <div class="receipt-item-label">Correlation ID</div>
          <div class="receipt-item-value">${p.correlation_id}</div>
        </div>
        <div class="receipt-item">
          <div class="receipt-item-label">Started</div>
          <div class="receipt-item-value">${window.formatDate(p.started_at)}</div>
        </div>
        <div class="receipt-item">
          <div class="receipt-item-label">Completed</div>
          <div class="receipt-item-value">${window.formatDate(p.completed_at)}</div>
        </div>
      </div>
      ${p.error_code ? `<div class="alert alert-error">Error: ${p.error_code} — ${p.error_message}</div>` : ""}
      <div style="margin-top: var(--space-4);">
        <div style="font-size: var(--text-xs); color: var(--color-text-muted); text-transform: uppercase;">Output</div>
        <pre style="font-size: var(--text-xs);">${JSON.stringify(p.output_payload, null, 2)}</pre>
      </div>
    </div>
  `;
};
