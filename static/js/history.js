async function loadHistory(recordId, btn) {
  const container = document.getElementById('hist-' + recordId);
  if (container.style.display === 'block') {
    container.style.display = 'none';
    btn.textContent = 'Load History ▾';
    return;
  }
  btn.textContent = 'Loading…';
  const db = window._currentDb || 'default';
  const res = await fetch(`/api/history/${recordId}?db=${encodeURIComponent(db)}`);
  const d = await res.json();
  if (!d.ok) { showToast(d.msg, 'error'); btn.textContent = 'Load History ▾'; return; }

  if (!d.history.length) {
    container.innerHTML = '<div style="color:var(--text2);font-size:.85rem;">No modifications yet.</div>';
  } else {
    const esc = s => String(s ?? '—').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    container.innerHTML = `
      <table class="tbl" style="font-size:.82rem;">
        <thead><tr><th>Timestamp</th><th>Field</th><th>Old Value</th><th>New Value</th><th>By</th></tr></thead>
        <tbody>
          ${d.history.map(h => `
            <tr>
              <td style="color:var(--text2);white-space:nowrap;">${esc(h.timestamp)}</td>
              <td><code>${esc(h.field)}</code></td>
              <td style="color:var(--danger);max-width:160px;overflow:hidden;text-overflow:ellipsis;">${esc(h.old_value)}</td>
              <td style="color:var(--success);max-width:160px;overflow:hidden;text-overflow:ellipsis;">${esc(h.new_value)}</td>
              <td><span class="badge badge-blue">${esc(h.modified_by)}</span></td>
            </tr>
          `).join('')}
        </tbody>
      </table>`;
  }
  container.style.display = 'block';
  btn.textContent = 'Hide History ▴';
}
