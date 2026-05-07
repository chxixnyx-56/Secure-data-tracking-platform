const _emailRe   = /^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$/;
const _usernameRe = /^[a-zA-Z][a-zA-Z0-9_]{2,29}$/;
const _specialRe  = /[!@#$%^&*()\-_=+\[\]{};:'",.\\<>?/|`~]/;

function _validatePassword(pw) {
  const errs = [];
  if (pw.length < 8)             errs.push('at least 8 characters');
  if (!/[A-Z]/.test(pw))        errs.push('one uppercase letter');
  if (!/[a-z]/.test(pw))        errs.push('one lowercase letter');
  if (!/\d/.test(pw))           errs.push('one digit');
  if (!_specialRe.test(pw))     errs.push('one special character (!@#$%^&*...)');
  return errs;
}

async function addUser() {
  const username  = document.getElementById('u-username').value.trim();
  const full_name = document.getElementById('u-fullname').value.trim();
  const email     = document.getElementById('u-email').value.trim();
  const password  = document.getElementById('u-password').value.trim();
  const role      = document.getElementById('u-role').value;

  if (!_usernameRe.test(username)) {
    showToast('Username: 3–30 chars, must start with a letter, letters/digits/underscores only.', 'error');
    return;
  }
  if (!_emailRe.test(email)) {
    showToast('Please enter a valid email address (e.g. user@example.com).', 'error');
    return;
  }
  const pwErrs = _validatePassword(password);
  if (pwErrs.length) {
    showToast('Password must contain ' + pwErrs.join(', ') + '.', 'error');
    return;
  }

  const res = await fetch('/api/users', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ username, password, role, full_name, email })
  });
  const d = await res.json();
  if (d.ok) { showToast(d.msg, 'success'); setTimeout(() => location.reload(), 900); }
  else { showToast(d.msg, 'error'); }
}
