// records.js — SecureTrack v2

let _cachedDb = null;
async function getDb() {
  if (_cachedDb) return _cachedDb;
  const res = await fetch('/api/me');
  const d = await res.json();
  _cachedDb = d.current_db || 'default';
  return _cachedDb;
}

function esc(s) {
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

const EMAIL_RE = /^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$/;

// ── Records ──────────────────────────────────────────────

async function loadRecords(q = '') {
  const db = await getDb();
  const url = q
    ? `/api/records?db=${encodeURIComponent(db)}&q=${encodeURIComponent(q)}`
    : `/api/records?db=${encodeURIComponent(db)}`;
  const res = await fetch(url);
  const d = await res.json();
  renderRecords(d.records || []);
}

function renderRecords(records) {
  const tbody = document.getElementById('records-tbody');
  if (!records.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-row">No records found. Click "+ Add Record" to create one.</td></tr>`;
    return;
  }
  tbody.innerHTML = records.map(r => `
    <tr>
      <td><code>${esc(r.id)}</code></td>
      <td><strong>${esc(r.name)}</strong></td>
      <td>${esc(r.email)}</td>
      <td style="max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(r.data || '')}</td>
      <td>
        <button class="btn btn-ghost btn-sm" onclick="openFiles('${esc(r.id)}','${esc(r.name)}')">📎 Files</button>
      </td>
      <td><span class="badge badge-blue">${esc(r.created_by)}</span></td>
      <td style="display:flex;gap:.4rem;flex-wrap:wrap;">
        <button class="btn btn-ghost btn-sm" onclick="openEdit('${esc(r.id)}')">✏️ Edit</button>
        <button class="btn btn-ghost btn-sm" onclick="viewHistory('${esc(r.id)}')">📜</button>
        <button class="btn btn-danger btn-sm" onclick="deleteRecord('${esc(r.id)}')">🗑</button>
      </td>
    </tr>
  `).join('');
}

let searchTimer;
function searchRecords(q) {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => loadRecords(q), 300);
}

// ── Email validation UI ───────────────────────────────────

function setupEmailValidation(inputId, hintId) {
  const input = document.getElementById(inputId);
  const hint  = document.getElementById(hintId);
  if (!input) return;
  input.addEventListener('input', () => {
    const v = input.value.trim();
    if (!v) {
      input.className = input.className.replace(/input-ok|input-err/g, '').trim();
      hint.textContent = '';
      return;
    }
    if (EMAIL_RE.test(v)) {
      input.classList.add('input-ok'); input.classList.remove('input-err');
      hint.textContent = '✔ Valid email'; hint.style.color = '#22c55e';
    } else {
      input.classList.add('input-err'); input.classList.remove('input-ok');
      hint.textContent = 'Enter a valid email like name@domain.com';
      hint.style.color = 'var(--danger)';
    }
  });
}

// ── Staged files for create modal ────────────────────────

let _stagedFiles = [];

function addCreateFiles(fileList) {
  const MAX = 50 * 1024 * 1024;
  Array.from(fileList).forEach(f => {
    if (f.size > MAX) { showToast(`"${f.name}" exceeds 50 MB and was skipped.`, 'error'); return; }
    if (!_stagedFiles.find(x => x.name === f.name)) _stagedFiles.push(f);
  });
  renderStagedFiles();
  document.getElementById('c-file-input').value = '';
}

function renderStagedFiles() {
  const container = document.getElementById('c-file-list');
  if (!_stagedFiles.length) { container.innerHTML = ''; return; }
  container.innerHTML = _stagedFiles.map((f, i) => `
    <div class="staged-file">
      <span>${fileIcon(f.name.split('.').pop().toLowerCase())}</span>
      <span class="sf-name" title="${esc(f.name)}">${esc(f.name)}</span>
      <span class="sf-size">${formatSize(f.size)}</span>
      <button class="sf-remove" onclick="removeStagedFile(${i})" title="Remove">✕</button>
    </div>
  `).join('');
}

function removeStagedFile(idx) {
  _stagedFiles.splice(idx, 1);
  renderStagedFiles();
}

function handleCreateDrop(event) {
  event.preventDefault();
  document.getElementById('create-upload-zone').classList.remove('drag');
  addCreateFiles(event.dataTransfer.files);
}

function cancelCreate() {
  _stagedFiles = [];
  renderStagedFiles();
  ['c-name','c-email','c-data'].forEach(id => { const el = document.getElementById(id); if (el) el.value = ''; });
  closeModal('create-modal');
}

async function createRecord() {
  const name  = document.getElementById('c-name').value.trim();
  const email = document.getElementById('c-email').value.trim();
  const data  = document.getElementById('c-data').value.trim();

  if (!name || !email) { showToast('Name and email are required', 'error'); return; }
  if (!EMAIL_RE.test(email)) {
    showToast('Please enter a valid email address (e.g. user@example.com)', 'error');
    document.getElementById('c-email').classList.add('input-err');
    document.getElementById('c-email-hint').textContent = 'Enter a valid email like name@domain.com';
    document.getElementById('c-email-hint').style.color = 'var(--danger)';
    return;
  }

  const db = await getDb();
  const res = await fetch('/api/records', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ db, name, email, data })
  });
  const d = await res.json();
  if (!d.ok) { showToast(d.msg, 'error'); return; }

  const recordId = d.record.id;

  if (_stagedFiles.length > 0) {
    showToast(`Record created! Uploading ${_stagedFiles.length} file(s)…`, 'info');
    let uploaded = 0, failed = 0;
    for (const file of _stagedFiles) {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('db', db);
      try {
        const fr = await fetch(`/api/records/${recordId}/files`, { method: 'POST', body: fd });
        const fj = await fr.json();
        if (fj.ok) uploaded++; else failed++;
      } catch (_) { failed++; }
    }
    if (failed === 0) showToast(`Record created with ${uploaded} file(s) attached!`, 'success');
    else showToast(`Record created. ${uploaded} uploaded, ${failed} failed.`, 'warning');
  } else {
    showToast(d.msg, 'success');
  }

  _stagedFiles = [];
  renderStagedFiles();
  ['c-name','c-email','c-data'].forEach(id => { const el = document.getElementById(id); if (el) el.value = ''; });
  closeModal('create-modal');
  loadRecords();
}

// ── Edit modal staged files ───────────────────────────────

let _editStagedFiles = [];

function addEditFiles(fileList) {
  const MAX = 50 * 1024 * 1024;
  Array.from(fileList).forEach(f => {
    if (f.size > MAX) { showToast(`"${f.name}" exceeds 50 MB and was skipped.`, 'error'); return; }
    if (!_editStagedFiles.find(x => x.name === f.name)) _editStagedFiles.push(f);
  });
  renderEditStagedFiles();
  document.getElementById('e-file-input').value = '';
}

function renderEditStagedFiles() {
  const container = document.getElementById('e-file-list');
  if (!_editStagedFiles.length) { container.innerHTML = ''; return; }
  container.innerHTML = _editStagedFiles.map((f, i) => `
    <div class="staged-file">
      <span>${fileIcon(f.name.split('.').pop().toLowerCase())}</span>
      <span class="sf-name" title="${esc(f.name)}">${esc(f.name)}</span>
      <span class="sf-size">${formatSize(f.size)}</span>
      <button class="sf-remove" onclick="removeEditStagedFile(${i})" title="Remove">✕</button>
    </div>
  `).join('');
}

function removeEditStagedFile(idx) {
  _editStagedFiles.splice(idx, 1);
  renderEditStagedFiles();
}

function handleEditDrop(event) {
  event.preventDefault();
  document.getElementById('edit-upload-zone').classList.remove('drag');
  addEditFiles(event.dataTransfer.files);
}

function cancelEdit() {
  _editStagedFiles = [];
  renderEditStagedFiles();
  closeModal('edit-modal');
}

// ── Open edit — pre-fill current record values ────────────

async function openEdit(id) {
  // Fetch current record data to pre-populate fields
  const db = await getDb();
  const res = await fetch(`/api/records?db=${encodeURIComponent(db)}`);
  const d = await res.json();
  const record = (d.records || []).find(r => r.id === id);

  document.getElementById('e-record-id').value = id;
  document.getElementById('e-name').value  = record ? (record.name  || '') : '';
  document.getElementById('e-email').value = record ? (record.email || '') : '';
  document.getElementById('e-data').value  = record ? (record.data  || '') : '';
  document.getElementById('e-upload-status').innerHTML = '';
  _editStagedFiles = [];
  renderEditStagedFiles();
  openModal('edit-modal');
  setupEmailValidation('e-email', 'e-email-hint');
}

async function saveEdit() {
  const id    = document.getElementById('e-record-id').value;
  const name  = document.getElementById('e-name').value.trim();
  const email = document.getElementById('e-email').value.trim();
  const data  = document.getElementById('e-data').value.trim();

  if (!name || !email) { showToast('Name and email are required', 'error'); return; }
  if (!EMAIL_RE.test(email)) {
    showToast('Please enter a valid email address', 'error');
    document.getElementById('e-email').classList.add('input-err');
    return;
  }

  const db = await getDb();
  let anyError = false;

  // Update each changed field individually
  const fields = [['name', name], ['email', email], ['data', data]];
  for (const [field, value] of fields) {
    const res = await fetch(`/api/records/${id}`, {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ db, field, value })
    });
    const d = await res.json();
    if (!d.ok) { showToast(`Failed to update ${field}: ${d.msg}`, 'error'); anyError = true; }
  }

  // Upload staged files (replace/add)
  if (_editStagedFiles.length > 0) {
    const statusEl = document.getElementById('e-upload-status');
    statusEl.innerHTML = `<span style="color:var(--text2)">⏳ Uploading ${_editStagedFiles.length} file(s)…</span>`;
    let uploaded = 0, failed = 0, modified = 0;
    for (const file of _editStagedFiles) {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('db', db);
      try {
        const fr = await fetch(`/api/records/${id}/files`, { method: 'POST', body: fd });
        const fj = await fr.json();
        if (fj.ok) {
          uploaded++;
          if (fj.status === 'modified') modified++;
        } else { failed++; }
      } catch (_) { failed++; }
    }
    let statusMsg = `${uploaded} file(s) uploaded`;
    if (modified) statusMsg += ` (${modified} version update(s))`;
    if (failed)   statusMsg += `, ${failed} failed`;
    statusEl.innerHTML = `<span style="color:${failed ? 'var(--danger)' : 'var(--success)'}">✔ ${statusMsg}</span>`;
  }

  _editStagedFiles = [];
  renderEditStagedFiles();

  if (!anyError) { showToast('Record updated!', 'success'); closeModal('edit-modal'); }
  loadRecords();
}

async function deleteRecord(id) {
  if (!confirm('Delete this record? This cannot be undone.')) return;
  const db = await getDb();
  const res = await fetch(`/api/records/${id}?db=${encodeURIComponent(db)}`, { method: 'DELETE' });
  const d = await res.json();
  if (d.ok) { showToast(d.msg, 'success'); loadRecords(); }
  else { showToast(d.msg, 'error'); }
}

async function undoLast() {
  const db = await getDb();
  const res = await fetch('/api/undo', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ db })
  });
  const d = await res.json();
  showToast(d.msg, d.ok ? 'success' : 'warning');
  if (d.ok) loadRecords();
}

async function viewHistory(id) {
  const db = await getDb();
  const res = await fetch(`/api/history/${id}?db=${encodeURIComponent(db)}`);
  const d = await res.json();
  if (!d.ok) { showToast(d.msg, 'error'); return; }
  if (!d.history.length) { showToast('No modification history yet.', 'info'); return; }
  const text = d.history.map(e =>
    `[${e.timestamp}] ${e.field}: "${e.old_value ?? '—'}" → "${e.new_value ?? '—'}" by ${e.modified_by}`
  ).join('\n');
  alert('Modification History:\n\n' + text);
}

// ── File Upload (Files modal) ─────────────────────────────

async function openFiles(recordId, recordName) {
  document.getElementById('files-record-id').value = recordId;
  document.getElementById('files-record-name').textContent = recordName;
  document.getElementById('upload-status').textContent = '';
  openModal('files-modal');
  await loadFiles(recordId);
}

async function loadFiles(recordId) {
  const db = await getDb();
  const res = await fetch(`/api/records/${recordId}/files?db=${encodeURIComponent(db)}`);
  const d = await res.json();
  renderFiles(d.files || []);
}

function renderFiles(files) {
  const container = document.getElementById('files-list');
  if (!files.length) {
    container.innerHTML = '<div style="color:var(--text2);font-size:.85rem;padding:.5rem 0;">No files uploaded yet.</div>';
    return;
  }

  // Group by filename — latest version first
  const grouped = {};
  files.forEach(f => {
    if (!grouped[f.filename]) grouped[f.filename] = [];
    grouped[f.filename].push(f);
  });

  container.innerHTML = Object.entries(grouped).map(([fname, versions]) => {
    const latest = versions[0];
    const hasVersions = versions.length > 1;
    const versionBadge = hasVersions
      ? `<span class="badge badge-orange">v${latest.version} · ${versions.length} versions</span>`
      : `<span class="badge badge-blue">v${latest.version}</span>`;

    const versionRows = hasVersions ? `
      <div class="version-list">
        ${versions.map(v => `
          <div class="version-item">
            <span>v${v.version}</span>
            <span style="color:var(--text2);font-size:.75rem;">${v.uploaded_at} · ${v.uploaded_by}</span>
            <span style="font-family:monospace;font-size:.7rem;color:var(--text3);">${v.file_hash.substring(0,12)}…</span>
            <button class="btn btn-ghost btn-sm" style="padding:.15rem .5rem;"
              onclick="downloadFile('${v.id}','${esc(v.filename)}')" title="Download ${esc(v.filename)}">⬇ Download</button>
          </div>
        `).join('')}
      </div>` : '';

    return `
      <div class="file-card">
        <div class="file-card-header">
          <span class="file-icon">${fileIcon(latest.file_type)}</span>
          <div class="file-info">
            <div class="file-name">${esc(fname)}</div>
            <div class="file-meta">${formatSize(latest.file_size)} · ${(latest.file_type || 'file').toUpperCase()} · ${latest.uploaded_at}</div>
          </div>
          <div style="display:flex;gap:.4rem;align-items:center;flex-wrap:wrap;">
            ${versionBadge}
            <button class="btn btn-primary btn-sm"
              onclick="downloadFile('${latest.id}','${esc(latest.filename)}')"
              title="Download ${esc(latest.filename)}">
              ⬇ Download
            </button>
          </div>
        </div>
        ${versionRows}
      </div>`;
  }).join('');
}

function fileIcon(type) {
  const m = {
    pdf:'📄', xlsx:'📊', xls:'📊', csv:'📊', ods:'📊',
    docx:'📝', doc:'📝', odt:'📝', rtf:'📝',
    pptx:'📑', ppt:'📑', odp:'📑',
    txt:'📄', md:'📄', log:'📄',
    json:'🔧', xml:'🔧', yaml:'🔧', yml:'🔧',
    png:'🖼', jpg:'🖼', jpeg:'🖼', gif:'🖼', svg:'🎨', webp:'🖼', bmp:'🖼',
    zip:'🗜', rar:'🗜', '7z':'🗜', tar:'🗜', gz:'🗜',
    mp4:'🎬', mov:'🎬', avi:'🎬', mkv:'🎬', webm:'🎬',
    mp3:'🎵', wav:'🎵', ogg:'🎵', flac:'🎵', aac:'🎵',
    psd:'🎨', ai:'🎨',
  };
  return m[(type||'').toLowerCase()] || '📎';
}

function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / 1048576).toFixed(1) + ' MB';
}

// ── Download — triggers browser save with original filename ──
async function downloadFile(attId, filename) {
  const db = await getDb();
  const url = `/api/files/${attId}/download?db=${encodeURIComponent(db)}`;
  // Use <a download> so the browser uses the original filename
  const a = document.createElement('a');
  a.href = url;
  a.download = filename || attId;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

async function uploadFile(file) {
  if (!file) return;
  const recordId = document.getElementById('files-record-id').value;
  const db = await getDb();
  const status = document.getElementById('upload-status');
  status.innerHTML = '<span style="color:var(--text2)">⏳ Uploading…</span>';

  const formData = new FormData();
  formData.append('file', file);
  formData.append('db', db);

  const res = await fetch(`/api/records/${recordId}/files`, { method: 'POST', body: formData });
  const d = await res.json();

  if (d.ok) {
    if (d.status === 'modified') {
      status.innerHTML = `<span style="color:var(--accent)">⚠️ ${esc(d.message)}</span>`;
      showToast('Modified file detected! New version saved.', 'warning');
    } else if (d.status === 'duplicate') {
      status.innerHTML = `<span style="color:var(--text2)">ℹ️ ${esc(d.message)}</span>`;
      showToast('Identical file already exists — no changes.', 'info');
    } else {
      status.innerHTML = `<span style="color:var(--success)">✔ ${esc(d.message)}</span>`;
      showToast('File uploaded!', 'success');
    }
    await loadFiles(recordId);
  } else {
    status.innerHTML = `<span style="color:var(--danger)">✕ ${esc(d.msg)}</span>`;
    showToast(d.msg, 'error');
  }
  document.getElementById('file-input').value = '';
}

function handleDrop(event) {
  event.preventDefault();
  document.getElementById('upload-zone').classList.remove('drag');
  const file = event.dataTransfer.files[0];
  if (file) uploadFile(file);
}

// Init
window.addEventListener('DOMContentLoaded', () => {
  loadRecords();
  setupEmailValidation('c-email', 'c-email-hint');
});
