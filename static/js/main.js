/* ============================================================
   main.js — SecureTrack
   Utilities: toast notifications, modal, form validation,
              DOM helpers, API wrapper, loading states
   ============================================================ */

// ── Toast Notification System ──────────────────────────
const Toast = {
  container: null,

  init() {
    this.container = document.getElementById('toast-container');
    if (!this.container) {
      this.container = document.createElement('div');
      this.container.id = 'toast-container';
      document.body.appendChild(this.container);
    }
  },

  show(message, type = 'info', duration = 3500) {
    if (!this.container) this.init();

    const icons = { success: '✓', error: '✕', info: 'ℹ', warning: '⚠' };
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `<span style="font-size:1rem;">${icons[type] || icons.info}</span><span>${message}</span>`;

    this.container.appendChild(toast);

    setTimeout(() => {
      toast.classList.add('hide');
      toast.addEventListener('animationend', () => toast.remove());
    }, duration);
  },

  success(msg) { this.show(msg, 'success'); },
  error(msg)   { this.show(msg, 'error', 4500); },
  info(msg)    { this.show(msg, 'info'); },
  warning(msg) { this.show(msg, 'warning', 4000); }
};

// ── showToast global alias ───────────────────────────────
function showToast(msg, type = 'info') { Toast.show(msg, type); }

// ── API Wrapper ─────────────────────────────────────────
const API = {
  async call(url, method = 'GET', body = null) {
    const opts = {
      method,
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin'
    };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(url, opts);
    const data = await res.json();
    return { ok: res.ok && data.ok, data, status: res.status };
  },
  get(url)         { return this.call(url, 'GET'); },
  post(url, body)  { return this.call(url, 'POST', body); },
  put(url, body)   { return this.call(url, 'PUT', body); },
  delete(url)      { return this.call(url, 'DELETE'); }
};

// ── Modal System ────────────────────────────────────────
const Modal = {
  open(id) {
    const el = document.getElementById(id);
    if (el) {
      el.classList.add('open');
      document.body.style.overflow = 'hidden';
      // focus first input
      setTimeout(() => {
        const inp = el.querySelector('input, select, textarea');
        if (inp) inp.focus();
      }, 250);
    }
  },

  close(id) {
    const el = document.getElementById(id);
    if (el) {
      el.classList.remove('open');
      document.body.style.overflow = '';
    }
  },

  closeAll() {
    document.querySelectorAll('.modal-overlay.open')
      .forEach(m => m.classList.remove('open'));
    document.body.style.overflow = '';
  }
};

// Close modal on overlay click
document.addEventListener('click', e => {
  if (e.target.classList.contains('modal-overlay')) Modal.closeAll();
});

// Close modal on Escape key
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') Modal.closeAll();
});

// ── Form Validation ─────────────────────────────────────
const Validator = {
  rules: {
    required: (v) => v.trim() !== '' || 'This field is required.',
    email:    (v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v) || 'Enter a valid email address.',
    minLen:   (n) => (v) => v.trim().length >= n || `Minimum ${n} characters required.`,
    maxLen:   (n) => (v) => v.trim().length <= n || `Maximum ${n} characters allowed.`,
    noSpace:  (v) => !/\s/.test(v) || 'No spaces allowed.',
    alphaNum: (v) => /^[a-zA-Z0-9_]+$/.test(v) || 'Only letters, numbers and _ allowed.'
  },

  validate(form, schema) {
    let valid = true;
    Object.entries(schema).forEach(([name, fieldRules]) => {
      const input = form.querySelector(`[name="${name}"]`);
      if (!input) return;
      const group = input.closest('.form-group');
      const errEl = group?.querySelector('.form-error');
      let error = null;

      for (const rule of fieldRules) {
        const result = rule(input.value);
        if (result !== true) { error = result; break; }
      }

      if (error) {
        valid = false;
        group?.classList.add('has-error');
        if (errEl) errEl.textContent = error;
      } else {
        group?.classList.remove('has-error');
        if (errEl) errEl.textContent = '';
      }
    });
    return valid;
  },

  clearErrors(form) {
    form.querySelectorAll('.form-group.has-error').forEach(g => g.classList.remove('has-error'));
    form.querySelectorAll('.form-error').forEach(e => e.textContent = '');
  },

  // Real-time validation on input
  attachLive(form, schema) {
    Object.keys(schema).forEach(name => {
      const input = form.querySelector(`[name="${name}"]`);
      if (input) {
        input.addEventListener('blur', () => {
          this.validate(form, { [name]: schema[name] });
        });
        input.addEventListener('input', () => {
          const group = input.closest('.form-group');
          if (group?.classList.contains('has-error')) {
            this.validate(form, { [name]: schema[name] });
          }
        });
      }
    });
  }
};

// ── Button Loading State ────────────────────────────────
function setLoading(btn, loading) {
  if (loading) {
    btn.disabled = true;
    btn.classList.add('loading');
  } else {
    btn.disabled = false;
    btn.classList.remove('loading');
  }
}

// ── Character Counter ───────────────────────────────────
function attachCharCounter(textarea, max = 200) {
  const group = textarea.closest('.form-group');
  if (!group) return;
  let counter = group.querySelector('.char-count');
  if (!counter) {
    counter = document.createElement('div');
    counter.className = 'char-count';
    group.appendChild(counter);
  }
  const update = () => {
    const len = textarea.value.length;
    counter.textContent = `${len} / ${max}`;
    counter.style.color = len > max * .9 ? 'var(--warning)' : 'var(--text3)';
    if (len > max) counter.style.color = 'var(--danger)';
  };
  textarea.addEventListener('input', update);
  update();
}

// ── Confirm Dialog ──────────────────────────────────────
function confirmAction(message) {
  return window.confirm(message);
}

// ── Skeleton loader helper ──────────────────────────────
function showSkeleton(container, rows = 4) {
  container.innerHTML = Array(rows).fill(
    `<div class="skeleton skeleton-row"></div>`
  ).join('');
}

// ── Debounce ────────────────────────────────────────────
function debounce(fn, delay = 300) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), delay); };
}

// ── Highlight nav link for current page ─────────────────
document.addEventListener('DOMContentLoaded', () => {
  Toast.init();
  const path = window.location.pathname;
  document.querySelectorAll('.nav-link').forEach(a => {
    const href = a.getAttribute('href');
    if (href && path.startsWith(href) && href !== '/') {
      a.classList.add('active');
    } else if (href === '/dashboard' && path === '/dashboard') {
      a.classList.add('active');
    }
  });
});
