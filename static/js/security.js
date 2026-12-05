// Kontosicherheit: Passwort ändern und auf allen Geräten abmelden.
async function securityAction(action, fields = {}) {
  const response = await fetch('/account', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
    body: JSON.stringify({ action, ...fields })
  });
  let data = {};
  try { data = await response.json(); } catch { /* keine JSON-Antwort */ }
  if (!response.ok) throw new Error(data.error || 'Serverfehler (' + response.status + '). Bitte versuche es gleich noch einmal.');
  return data;
}

$('passwordForm').addEventListener('submit', async event => {
  event.preventDefault();
  const oldPassword = $('oldPassword').value;
  const newPassword = $('newPassword').value;
  if (!oldPassword) return setNotice('Bitte gib dein bisheriges Passwort ein.', 'error');
  if (newPassword.length < 8) return setNotice('Das neue Passwort braucht mindestens 8 Zeichen.', 'error');
  const submit = $('passwordSubmit');
  submit.disabled = true;
  try {
    await securityAction('change_password', { old_password: oldPassword, new_password: newPassword });
    $('oldPassword').value = '';
    $('newPassword').value = '';
    $('securityPanel').open = false;
    setNotice('Passwort geändert. Alle anderen Geräte sind abgemeldet.', 'ok');
  } catch (error) {
    setNotice(error instanceof TypeError ? 'Keine Verbindung zum Server. Bitte versuche es noch einmal.' : error.message, 'error');
  } finally {
    submit.disabled = false;
  }
});

$('logoutAll').onclick = async () => {
  if (!confirm('Wirklich auf allen Geräten abmelden, auch auf diesem?')) return;
  try {
    await securityAction('logout_all');
    showAccount({});
    await loadAccount();
    setNotice('Du bist jetzt auf allen Geräten abgemeldet.', 'ok');
  } catch (error) {
    setNotice(error instanceof TypeError ? 'Keine Verbindung zum Server. Bitte versuche es noch einmal.' : error.message, 'error');
  }
};

// E-Mail-Adresse für „Passwort vergessen“ hinterlegen (Bestätigungslink) oder entfernen.
let emailNeedsPassword = false;
function updateEmailForm({ name, hasPassword, email }) {
  $('emailForm').classList.toggle('hidden', !name || (!mailEnabled && !email));
  emailNeedsPassword = Boolean(hasPassword);
  $('emailPasswordField').classList.toggle('hidden', !hasPassword);
  $('emailState').textContent = email ? 'Hinterlegt: ' + email : 'Noch keine E-Mail-Adresse hinterlegt – ohne sie geht „Passwort vergessen“ nicht.';
  $('emailRemove').classList.toggle('hidden', !email);
  $('emailInput').closest('label').classList.toggle('hidden', !mailEnabled);
  $('emailSubmit').classList.toggle('hidden', !mailEnabled);
}

async function emailAction(email) {
  const password = $('emailPassword').value;
  if (emailNeedsPassword && !password) return setNotice('Bitte gib zur Bestätigung dein Passwort ein.', 'error');
  $('emailSubmit').disabled = true;
  try {
    const data = await securityAction('email_set', { email, password });
    $('emailPassword').value = '';
    $('emailInput').value = '';
    setNotice(data.email === 'removed' ? 'E-Mail-Adresse entfernt.' : 'Bestätigungslink verschickt. Öffne ihn, dann gilt die neue Adresse.', 'ok');
    await loadAccount();
  } catch (error) {
    setNotice(error instanceof TypeError ? 'Keine Verbindung zum Server. Bitte versuche es noch einmal.' : error.message, 'error');
  } finally {
    $('emailSubmit').disabled = false;
  }
}

$('emailForm').addEventListener('submit', event => {
  event.preventDefault();
  const email = $('emailInput').value.trim();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email)) return setNotice('Bitte gib eine gültige E-Mail-Adresse ein.', 'error');
  emailAction(email);
});
$('emailRemove').onclick = () => { if (confirm('E-Mail-Adresse entfernen? Dann geht „Passwort vergessen“ nicht mehr.')) emailAction(''); };
