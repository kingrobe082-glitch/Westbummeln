let accountBusy = false;
let developerAccount = false;
// Leitstelle besetzen: Rolle „Leitstelle“ oder Admin (der Server prüft es beim Besetzen erneut).
let dispatchAllowed = false;
// Rolle des eigenen Kontos (user, moderator, admin); Admins vergeben die Rolle „Leitstelle“.
let siteRole = 'user';
let publicRoomCode = '';
let mailEnabled = false;
let resetCode = '';  // aus dem Link in der E-Mail (?reset=…)
function showAccount({ name, developer, staff, hasPassword, email, dispatch, role }) {
  developerAccount = Boolean(developer);
  dispatchAllowed = Boolean(dispatch);
  siteRole = role || 'user';
  $('openAdmin').classList.toggle('hidden', !developer);
  if (!developer) closeAdmin();
  if (typeof WBEinstellungen !== 'undefined' && WBEinstellungen.isOpen?.()) WBEinstellungen.draw();
  if (typeof state !== 'undefined' && state && typeof render === 'function') render();
  $('moderationLink').classList.toggle('hidden', !staff);
  $('passwordForm').classList.toggle('hidden', !hasPassword);
  if (!name) $('securityPanel').open = false;
  $('accountControls').classList.toggle('hidden', Boolean(name));
  $('accountSession').classList.toggle('hidden', !name);
  $('signedInAs').textContent = name ? 'Angemeldet als ' + name : '';
  // Benutzername immer sichtbar in der Kopfzeile, auch im Spiel
  $('headerUser').textContent = name ? '👤 ' + name : '';
  $('headerUser').title = name ? 'Angemeldet als ' + name : '';
  $('headerUser').classList.toggle('hidden', !name);
  $('roomEntry').classList.toggle('hidden', !name);
  if (name) loadRoomList();
  $('join').disabled = !name;
  $('createRoom').disabled = !name;
  $('publicRoomRow').classList.toggle('hidden', !publicRoomCode);
  $('publicRoom').disabled = !name;
  $('developerPanel').classList.toggle('hidden', !developer);
  if (!developer) {
    $('developerPanel').open = false;
    $('developerStatus').textContent = '';
    $('onlinePlayers').innerHTML = '';
    $('kontenList').innerHTML = '';
    $('kontenStatus').textContent = '';
  }
  if (typeof updatePrivacyPanel === 'function') updatePrivacyPanel({ name, hasPassword });
  if (typeof updateEmailForm === 'function') updateEmailForm({ name, hasPassword, email });
}

let authMode = 'login';
function setNotice(text, kind) {
  const n = $('accountNotice');
  n.textContent = text || '';
  n.className = 'small notice' + (kind ? ' ' + kind : '') + (text ? '' : ' hidden');
}
function setAuthMode(mode) {
  authMode = mode;
  $('tabLogin').classList.toggle('active', mode === 'login');
  $('tabRegister').classList.toggle('active', mode === 'register');
  $('tabReset').classList.toggle('active', mode === 'reset');
  $('registerHint').classList.toggle('hidden', mode !== 'register');
  $('resetHint').classList.toggle('hidden', mode !== 'reset');
  // reset: Link anfordern (nur Name/E-Mail) · newpw: neues Passwort aus dem Link setzen (nur Passwort)
  $('accountName').closest('label').classList.toggle('hidden', mode === 'newpw');
  $('passwordField').classList.toggle('hidden', mode === 'reset');
  $('passwordLabel').textContent = mode === 'newpw' ? 'Neues Passwort (mindestens 8 Zeichen)' : 'Passwort';
  $('nameLabel').textContent = mode === 'register' ? 'Benutzername (3–24 Zeichen)' : 'Benutzername oder E-Mail';
  $('accountPassword').autocomplete = mode === 'register' || mode === 'newpw' ? 'new-password' : 'current-password';
  $('accountSubmit').textContent = {register: 'Konto erstellen', reset: 'Link schicken', newpw: 'Passwort speichern'}[mode] || 'Anmelden';
  setNotice('');
}

async function accountAction(action, fields = {}) {
  if (accountBusy) return;
  accountBusy = true;
  const submit = $('accountSubmit');
  const label = submit.textContent;
  submit.disabled = true;
  if (action === 'login' || action === 'register') {
    submit.textContent = 'Bitte warten …';
    setNotice('Einen Moment, der Server prüft deine Daten. Das kann beim ersten Mal bis zu einer Minute dauern.', 'info');
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch('/account', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
      body: JSON.stringify({ action, ...fields }),
      signal: controller.signal
    });
    let account = {};
    try { account = await response.json(); } catch { /* keine JSON-Antwort */ }
    if (!response.ok) throw new Error(account.error || 'Serverfehler (' + response.status + '). Bitte versuche es gleich noch einmal.');
    $('accountPassword').value = '';
    if (action === 'logout') showAccount({});
    if (action === 'password_reset') {
      setNotice('Wenn zu diesem Konto eine E-Mail-Adresse hinterlegt ist, ist der Link unterwegs. Schau auch im Spam-Ordner nach.', 'ok');
      return;
    }
    if (action === 'password_reset_confirm') { resetCode = ''; setAuthMode('login'); }
    await loadAccount();
    const done = {register: 'Konto erstellt. Du bist angemeldet.', password_reset_confirm: 'Neues Passwort gespeichert. Du bist angemeldet, alle anderen Geräte sind abgemeldet.'}[action];
    setNotice(done || '', done ? 'ok' : '');
  } catch (error) {
    const message = error.name === 'AbortError'
      ? 'Der Server antwortet nicht. Er wacht vielleicht gerade auf. Versuche es in einer Minute noch einmal.'
      : error instanceof TypeError ? 'Keine Verbindung zum Server. Prüfe dein Internet und versuche es noch einmal.' : error.message;
    setNotice(message, 'error');
  } finally {
    clearTimeout(timer);
    accountBusy = false;
    submit.disabled = false;
    submit.textContent = authMode === 'login' && label === 'Passwort speichern' ? 'Anmelden' : label;
  }
}

async function loadAccount() {
  const response = await fetch('/account');
  if (!response.ok) throw new Error('Kontodienst gerade nicht erreichbar.');
  const account = await response.json();
  publicRoomCode = account.publicRoom || '';
  mailEnabled = Boolean(account.mailEnabled);
  $('tabReset').classList.toggle('hidden', !mailEnabled && authMode !== 'newpw');
  $('publicRoomCode').textContent = publicRoomCode;
  showAccount(account);
  if (account.loginNotice) setNotice(account.loginNotice, 'error');
  $('discordLogin').classList.toggle('hidden', !account.discordLogin || Boolean(account.name));
  const voiceLink = $('discordVoice');
  voiceLink.classList.toggle('hidden', !account.discordVoiceUrl);
  if (account.discordVoiceUrl) voiceLink.href = account.discordVoiceUrl;
  if (account.name || !account.googleClientId) return;

  const renderGoogleButton = () => {
    const google = window.google.accounts.id;
    google.initialize({
      client_id: account.googleClientId,
      nonce: account.nonce,
      callback: ({ credential }) => accountAction('google', { credential })
    });
    $('googleButton').replaceChildren();
    google.renderButton($('googleButton'), { theme: 'outline', size: 'large', locale: 'de' });
  };
  if (window.google?.accounts?.id) {
    renderGoogleButton();
  } else {
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.async = true;
    script.onload = renderGoogleButton;
    script.onerror = () => setNotice('Google-Anmeldung konnte nicht geladen werden.', 'error');
    document.head.append(script);
  }
}

$('tabLogin').onclick = () => setAuthMode('login');
$('tabRegister').onclick = () => setAuthMode('register');
$('tabReset').onclick = () => setAuthMode('reset');
$('accountForm').addEventListener('submit', event => {
  event.preventDefault();
  const name = $('accountName').value.trim();
  const password = $('accountPassword').value;
  if (authMode === 'reset') {
    if (!name) return setNotice('Bitte gib deinen Benutzernamen oder deine E-Mail-Adresse ein.', 'error');
    return accountAction('password_reset', { name });
  }
  if (authMode === 'newpw') {
    if (password.length < 8) return setNotice('Das neue Passwort braucht mindestens 8 Zeichen.', 'error');
    return accountAction('password_reset_confirm', { code: resetCode, password });
  }
  if (!name) return setNotice(authMode === 'register' ? 'Bitte gib einen Benutzernamen ein.' : 'Bitte gib Benutzername oder E-Mail ein.', 'error');
  if (authMode === 'register') {
    if (!/^[\p{L}\p{N}_-]{3,24}$/u.test(name)) return setNotice('Benutzername: 3–24 Buchstaben, Zahlen, Unterstriche oder Bindestriche, ohne Leerzeichen.', 'error');
    if (password.length < 8) return setNotice('Das Passwort braucht mindestens 8 Zeichen.', 'error');
  } else if (!password) {
    return setNotice('Bitte gib dein Passwort ein.', 'error');
  }
  accountAction(authMode, authMode === 'register' ? { name, password } : { name, password });
});
$('accountLogout').onclick = () => accountAction('logout');
// Serverübersicht für Moderation und Admins: Zahlen und wer gerade online ist (in welchem Raum, welche Rolle).
// Lädt beim Aufklappen und dann alle 15 s, solange das Feld offen ist.
let developerTimer = null;
function renderOnlinePlayers(players) {
  const box = $('onlinePlayers');
  if (!players.length) {
    box.innerHTML = '<p class="small">Gerade ist niemand online.</p>';
    return;
  }
  box.innerHTML = players.map(p => {
    const tags = (p.owner ? '<span class="pill green">Raumbesitz</span>' : '')
      + (p.admin && !p.owner ? '<span class="pill">verwaltet</span>' : '');
    return `<div class="onlinePlayer"><b>${esc(p.name)}</b> ${tags}`
      + `<span class="small"><span class="mono">${esc(p.room)}</span>${p.public ? ' (öffentlich)' : ''} · ${esc(p.role)}</span></div>`;
  }).join('');
}
async function loadDeveloper() {
  clearTimeout(developerTimer);
  const panel = $('developerPanel');
  if (!panel.open || panel.classList.contains('hidden')) return;
  developerTimer = setTimeout(loadDeveloper, 15000);
  const status = $('developerStatus');
  try {
    const response = await fetch('/developer', { cache: 'no-store' });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Serverstatus gerade nicht verfügbar.');
    status.textContent = data.rooms + ' aktive Räume · ' + data.players + ' Spieler online · '
      + data.rooms_total + ' Räume insgesamt';
    renderOnlinePlayers(data.online || []);
  } catch (error) {
    status.textContent = error.message;
  }
}
$('developerRefresh').onclick = loadDeveloper;
$('developerPanel').addEventListener('toggle', loadDeveloper);

// Statistik „Wie kommt das Spiel an?“ (Moderation und Admins): Kennzahlen und Verläufe der letzten 30 Tage.
// Kontozahlen gibt es rückwirkend, Spielaktivität (aktive Spieler, Einsätze) erst seit Einführung der Zählung.
let statistikLoaded = false;
const statDate = iso => { const [, m, d] = iso.split('-'); return `${d}.${m}.`; };
function statChart(title, days, value, detail) {
  const values = days.map(value);
  const max = Math.max(1, ...values.filter(v => v != null));
  const total = values.reduce((sum, v) => sum + (v || 0), 0);
  const bars = days.map((day, i) => {
    const v = values[i];
    const tip = `${statDate(day.datum)}: ${v == null ? 'noch nicht erfasst' : detail(day)}`;
    return `<div class="statBar${v == null ? ' leer' : ''}" title="${esc(tip)}" aria-label="${esc(tip)}" role="img">`
      + `<i style="height:${v ? Math.max(2, Math.round(100 * v / max)) : 0}%"></i></div>`;
  }).join('');
  return `<div class="statChart"><h4>${esc(title)} <span class="small">(Summe ${total}, höchstens ${values.some(v => v) ? max : 0} am Tag)</span></h4>`
    + `<div class="statBars">${bars}</div>`
    + `<div class="statAxis"><span>${statDate(days[0].datum)}</span><span>heute</span></div></div>`;
}
function renderStatistik(data) {
  const k = data.konten;
  const days = data.verlauf;
  const tile = (value, label) => `<div class="statTile"><strong>${esc(String(value))}</strong><span>${esc(label)}</span></div>`;
  const n = v => v == null ? '–' : v;
  const table = '<details class="statTable"><summary class="small">Als Tabelle</summary><table><thead><tr>'
    + '<th>Tag</th><th>neue Konten</th><th>aktive Spieler</th><th>max. online</th><th>Räume</th><th>Einsätze Spieler</th><th>Einsätze KI</th>'
    + '</tr></thead><tbody>' + days.slice().reverse().map(d => `<tr><td>${statDate(d.datum)}</td><td>${d.neueKonten}</td>`
      + `<td>${n(d.aktiveKonten)}</td><td>${n(d.spitzeOnline)}</td><td>${n(d.raeume)}</td><td>${n(d.einsaetzeSpieler)}</td><td>${n(d.einsaetzeKi)}</td></tr>`).join('')
    + '</tbody></table></details>';
  $('statistik').innerHTML = '<div class="statTiles">'
    + tile(k.gesamt, 'Konten insgesamt')
    + tile(k.neu7, 'neu in 7 Tagen')
    + tile(k.neu30, 'neu in 30 Tagen')
    + tile(k.angemeldet7, 'angemeldet in 7 Tagen')
    + tile(k.wiedergekommenProzent + ' %', 'wiedergekommen')
    + tile(data.jetzt.players, 'gerade online')
    + '</div>'
    + `<p class="small">Anmeldung: ${k.passwort} Passwort · ${k.google} Google · ${k.discord} Discord · ${k.gesperrt} gesperrt. `
    + `„Wiedergekommen“: ${k.wiedergekommen} Konten haben sich mindestens einen Tag nach der Registrierung noch einmal angemeldet.</p>`
    + statChart('Neue Konten je Tag', days, d => d.neueKonten, d => `${d.neueKonten} neue Konten`)
    + statChart('Aktive Spieler je Tag', days, d => d.aktiveKonten, d => `${d.aktiveKonten} aktive Spieler, höchstens ${d.spitzeOnline} gleichzeitig online`)
    + statChart('Einsätze je Tag', days, d => d.einsaetzeSpieler == null ? null : d.einsaetzeSpieler + d.einsaetzeKi,
      d => `${d.einsaetzeSpieler + d.einsaetzeKi} Einsätze (${d.einsaetzeSpieler} von Spielern, ${d.einsaetzeKi} von der KI), ${d.raeume} neue Räume`)
    + `<p class="small">${data.erfasstSeit ? 'Spielaktivität wird erfasst seit ' + statDate(data.erfasstSeit) + ' – leere Tage davor sind noch nicht erfasst.' : 'Spielaktivität wird ab jetzt erfasst.'} `
    + 'Nur Zahlen, keine Namen.</p>' + table;
}
async function loadStatistik() {
  try {
    const response = await fetch('/statistik', { cache: 'no-store' });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'Statistik gerade nicht verfügbar.');
    statistikLoaded = true;
    renderStatistik(data);
  } catch (error) {
    $('statistik').innerHTML = `<p class="small">${esc(error.message)}</p>`;
  }
}
$('developerRefresh').addEventListener('click', loadStatistik);
$('developerPanel').addEventListener('toggle', () => { if ($('developerPanel').open && !statistikLoaded) loadStatistik(); });

// Konten verwalten (Moderation und Admins): suchen, sperren, entsperren, löschen (nur Admins).
// Was erlaubt ist, sagt der Server je Konto (canBan, canUnban, canDelete) und prüft es beim Absenden erneut.
const BAN_DURATIONS = [['1h', '1 Stunde'], ['1d', '1 Tag'], ['7d', '7 Tage'], ['perm', 'dauerhaft']];
let kontenLoaded = false;
function kontenRow(a) {
  const pills = `<span class="pill">${esc(a.role)}</span>`
    + (a.banned ? `<span class="pill red" title="${esc(a.banReason || '')}">gesperrt ${esc(a.banEnd)}</span>` : '')
    + (a.dispatch ? '<span class="pill green">Leitstelle</span>' : '')
    + (a.self ? '<span class="pill green">du</span>' : '');
  const info = `${esc(a.login)} · seit ${esc(a.joined || '–')} · zuletzt angemeldet ${esc(a.lastLogin || '–')}`
    + (a.banned && a.banReason ? ` · Grund: ${esc(a.banReason)}` : '');
  const buttons = (a.canDispatchRole
      ? `<button type="button" data-konto="dispatch" data-on="${a.dispatch ? '' : '1'}">${a.dispatch ? 'Leitstelle-Rolle entziehen' : 'Leitstelle-Rolle geben'}</button>` : '')
    + (a.canBan ? `<button type="button" data-konto="ban">${a.banned ? 'Sperre ändern' : 'Sperren'}</button>` : '')
    + (a.canUnban && a.banned ? '<button type="button" data-konto="unban">Entsperren</button>' : '')
    + (a.canDelete ? '<button type="button" class="danger" data-konto="delete">Löschen</button>' : '');
  return `<div class="onlinePlayer" data-name="${esc(a.name)}"><b>${esc(a.name)}</b> ${pills}`
    + `<span class="small">${info}</span>`
    + (buttons ? `<div class="kontenActions">${buttons}</div>` : '') + '</div>';
}
async function kontenRequest(url, options = {}) {
  const response = await fetch(url, { cache: 'no-store', ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || 'Serverfehler (' + response.status + ').');
  return data;
}
async function loadKonten() {
  const status = $('kontenStatus');
  const query = $('kontenQuery').value.trim();
  try {
    const data = await kontenRequest('/konten?q=' + encodeURIComponent(query));
    kontenLoaded = true;
    $('kontenList').innerHTML = data.accounts.map(kontenRow).join('');
    status.textContent = data.accounts.length
      ? (query ? data.accounts.length + ' Treffer' : 'Zuletzt angelegte Konten') + (data.accounts.length >= 25 ? ' (die ersten 25)' : '')
      : 'Kein Konto gefunden.';
  } catch (error) {
    status.textContent = error.message;
  }
}
async function kontenSend(body) {
  const status = $('kontenStatus');
  try {
    const data = await kontenRequest('/konten', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
      body: JSON.stringify(body)
    });
    await loadKonten();
    status.textContent = data.message;
    loadDeveloper();
  } catch (error) {
    status.textContent = error.message;
  }
}
function kontenForm(row, action) {
  row.querySelector('.kontenForm')?.remove();
  const name = row.dataset.name;
  const form = document.createElement('form');
  form.className = 'kontenForm';
  if (action === 'ban') {
    form.innerHTML = `<select aria-label="Dauer der Sperre">${BAN_DURATIONS.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select>`
      + '<input maxlength="500" placeholder="Grund (Pflicht)" aria-label="Grund der Sperre" required>'
      + '<button type="submit" class="danger">Sperren</button><button type="button" data-cancel>Abbrechen</button>';
    form.onsubmit = event => {
      event.preventDefault();
      kontenSend({ action: 'ban', name, duration: form.querySelector('select').value, reason: form.querySelector('input').value });
    };
  } else {
    form.innerHTML = `<span class="small">Endgültig löschen, nicht rückgängig zu machen. Zur Bestätigung „${esc(name)}“ eingeben:</span>`
      + '<input autocomplete="off" spellcheck="false" aria-label="Benutzername zur Bestätigung">'
      + '<button type="submit" class="danger">Endgültig löschen</button><button type="button" data-cancel>Abbrechen</button>';
    form.onsubmit = event => {
      event.preventDefault();
      kontenSend({ action: 'delete', name, confirm: form.querySelector('input').value });
    };
  }
  form.querySelector('[data-cancel]').onclick = () => form.remove();
  row.append(form);
  form.querySelector('input').focus();
}
$('kontenList').addEventListener('click', event => {
  const button = event.target.closest('[data-konto]');
  if (!button) return;
  const row = button.closest('[data-name]');
  if (button.dataset.konto === 'unban') kontenSend({ action: 'unban', name: row.dataset.name });
  else if (button.dataset.konto === 'dispatch') kontenSend({ action: 'dispatch', name: row.dataset.name, on: button.dataset.on === '1' });
  else kontenForm(row, button.dataset.konto);
});
$('kontenSearch').addEventListener('submit', event => { event.preventDefault(); loadKonten(); });
// Fenster „Verwaltung“ (Kopfzeile, auch im Spiel; Moderation und Admins)
const adminModal = () => $('adminModal');
function openAdmin() {
  adminModal().classList.remove('hidden');
  document.body.classList.add('settingsOpen');
  if (!kontenLoaded) loadKonten();
  $('kontenQuery').focus();
}
function closeAdmin() {
  if (adminModal().classList.contains('hidden')) return;
  adminModal().classList.add('hidden');
  if (!document.querySelector('.settingsModal:not(.hidden)')) document.body.classList.remove('settingsOpen');
  $('openAdmin').focus();
}
$('openAdmin').addEventListener('click', openAdmin);
$('openAdminInline').addEventListener('click', openAdmin);
$('adminClose').addEventListener('click', closeAdmin);
adminModal().addEventListener('click', event => { if (event.target === adminModal()) closeAdmin(); });
document.addEventListener('keydown', event => { if (event.key === 'Escape') closeAdmin(); });
$('radioFilter').onchange = () => { if (state) render(); };
const loginErrors = {
  cancel: 'Discord-Anmeldung abgebrochen.',
  state: 'Die Discord-Anmeldung ist abgelaufen. Bitte versuche es noch einmal.',
  guild: 'Du musst Mitglied auf dem Discord-Server sein, um dich anzumelden.',
  off: 'Die Discord-Anmeldung ist nicht eingerichtet.',
  failed: 'Discord-Anmeldung fehlgeschlagen. Bitte versuche es noch einmal.',
  banned: 'Dein Konto ist gesperrt.'
};
const loginError = new URLSearchParams(location.search).get('login_error');
if (loginError) {
  history.replaceState(null, '', '/');
  setNotice(loginErrors[loginError] || loginErrors.failed, 'error');
}
// Links aus E-Mails: Code sofort aus der Adresszeile nehmen (nicht im Verlauf, nicht im Referer).
const mailParams = new URLSearchParams(location.search);
if (mailParams.get('reset')) {
  resetCode = mailParams.get('reset');
  history.replaceState(null, '', '/');
  setAuthMode('newpw');
  setNotice('Lege jetzt dein neues Passwort fest.', 'info');
} else if (mailParams.get('email')) {
  const code = mailParams.get('email');
  history.replaceState(null, '', '/');
  fetch('/account', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
    body: JSON.stringify({ action: 'email_confirm', code })
  }).then(async response => {
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'Bestätigung fehlgeschlagen.');
    setNotice('E-Mail-Adresse bestätigt. Sie gilt jetzt für „Passwort vergessen“.', 'ok');
    loadAccount().catch(() => {});
  }).catch(error => setNotice(error.message, 'error'));
}
loadAccount().catch(error => setNotice(error.message, 'error'));

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(error => console.warn('App-Registrierung fehlgeschlagen', error));
}

// Offene Räume auf der Startseite: alle 15 s neu laden, solange die Startseite zu sehen ist.
let roomListTimer = null;
async function loadRoomList() {
  clearTimeout(roomListTimer);
  if ($('login').classList.contains('hidden') || $('roomEntry').classList.contains('hidden')) return;
  roomListTimer = setTimeout(loadRoomList, 15000);
  const box = $('roomList');
  try {
    const response = await fetch('/rooms', { cache: 'no-store' });
    if (!response.ok) throw new Error('Raumliste gerade nicht erreichbar.');
    const { rooms } = await response.json();
    if (!rooms.length) {
      box.innerHTML = '<p class="small">Gerade ist kein Raum offen – erstelle einen neuen.</p>';
      return;
    }
    box.innerHTML = rooms.map(r => {
      const full = r.players >= r.max_players && !r.joined;
      const label = r.joined ? 'Zurück in den Raum' : full ? 'Voll' : 'Beitreten';
      const tags = (r.permanent ? '<span class="pill">öffentlich</span>' : '') + (r.mine ? '<span class="pill green">dein Raum</span>' : '');
      return `<div class="roomListItem${r.permanent ? ' public' : ''}"><div><b class="mono">${esc(r.code)}</b> ${tags}` +
        `<div class="small">${esc(r.owner_name)} · ${r.players}/${r.max_players} Spieler online · ` +
        `${r.open_incidents} offene${r.open_incidents === 1 ? 'r Einsatz' : ' Einsätze'}</div></div>` +
        `<button type="button" data-joinroom="${esc(r.code)}" ${full ? 'disabled' : ''}>${label}</button></div>`;
    }).join('');
  } catch (error) {
    box.innerHTML = `<p class="small">${esc(error.message)}</p>`;
  }
}
