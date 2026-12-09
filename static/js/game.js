let incidentMarkup = '';
let fmeKey = '';
let fmeAcknowledged = false;
let fmeLines = [];
let fmeCloseTimer = 0;
// So lange bleibt das Pop-up nach dem Quittieren mit „✓ Quittiert“ sichtbar (ms).
const FME_CLOSE_DELAY = 1600;

function updateFme(next) {
  const player = next.players.find(player => player.id === me);
  const vehicle = next.vehicles.find(vehicle => vehicle.id === player?.vehicle);
  const incident = vehicle && next.incidents.find(incident =>
    !incident.closed && incident.assigned.includes(vehicle.id) &&
    (vehicle.incident === incident.id || !vehicle.incident)
  );
  const key = incident ? JSON.stringify([vehicle.id, incident.id]) : '';
  if (key === fmeKey) return;
  fmeKey = key;
  fmeAcknowledged = false;
  clearTimeout(fmeCloseTimer);
  // Der Melder ist ein Pop-up: Er erscheint bei jeder neuen Alarmierung über allem anderen.
  $('fmePanel').classList.toggle('hidden', !incident);
  $('fmeAcknowledge').disabled = !incident;
  if (incident) {
    fmeLines = ['Einsatzalarm', vehicle.call, incident.title, incident.address];
    WBFme.alarm(fmeLines);
    $('fmeAcknowledge').focus({preventScroll: true});
  } else {
    fmeLines = [];
    WBFme.clear();
  }
}

$('fmeAcknowledge').onclick = () => {
  if (!fmeKey || fmeAcknowledged) return;
  fmeAcknowledged = true;
  $('fmeAcknowledge').disabled = true;
  WBFme.acknowledge(fmeLines);
  const key = fmeKey;
  fmeCloseTimer = setTimeout(() => {
    if (fmeKey === key) $('fmePanel').classList.add('hidden');
  }, FME_CLOSE_DELAY);
};

// Auswahl im Einsatz: Spielerfahrzeuge immer; unbesetzte (KI-Besatzung) nur, wenn der Server es erlaubt,
// sonst ausgegraut mit Grund (z. B. „Bedarf gedeckt“ oder „erst freie Spielerfahrzeuge alarmieren“).
// Hinter jedem Fahrzeug die voraussichtliche Fahrzeit vom Server (incident.eta), schnellstes zuerst, bei
// Gleichstand die Wache vor Fahrzeugen unterwegs. Alarmierbar sind auch Fahrzeuge in Status 1 auf der
// Rückfahrt und frei an der Einsatzstelle: Der Server schickt für sie eine Fahrzeit (sonst fehlen sie).
function vehicleOptions(incident) {
  const eta = incident.eta || {};
  const free = state.vehicles.filter(v => (v.phase === 'wache' && v.status !== 6 && !v.incident) || v.id in eta)
    .sort((a, b) => (eta[a.id] ?? Infinity) - (eta[b.id] ?? Infinity) || (a.phase !== 'wache') - (b.phase !== 'wache'));
  const option = v => `<option value="${esc(v.id)}">${esc(v.call)}${WBFlotte.isKfz(v) ? '' : ' (mit Zugfahrzeug)'}${eta[v.id] != null ? ` · ca. ${v.phase === 'wache' ? eta[v.id] : Math.max(5, Math.round(eta[v.id] / 5) * 5)} s` : ''}${unterwegsHinweis(v)}</option>`;
  const owned = free.filter(v => v.owner), crewless = free.filter(v => !v.owner);
  if (state.ai_mode) return free.map(option).join('');
  let markup = owned.length ? `<optgroup label="Spielerfahrzeuge">${owned.map(option).join('')}</optgroup>` : '';
  if (crewless.length) {
    const block = incident.ai_crew_block;
    const label = block ? `Mit KI-Besatzung – gesperrt: ${block}`
      : `Mit KI-Besatzung – Einsatz braucht ${incident.need} Fahrzeuge`;
    markup += `<optgroup label="${esc(label)}"${block ? ' disabled' : ''}>${crewless.map(option).join('')}</optgroup>`;
  }
  return markup;
}

// „ · S1 · auf Rückfahrt · Tank 42 %“ bzw. „ · S4 · frei am Einsatzort · vorbelastet“ (ohne Tank, z. B. ELW).
// Ein Gespann unterwegs nennt seinen Anhänger. Fahrzeuge auf der Wache: nichts. Fahrzeit unterwegs in
// 5-s-Schritten, damit die Liste beim Fahren nicht ständig springt.
function unterwegsHinweis(v) {
  if (v.phase === 'wache') return '';
  const where = v.phase === 'rueckfahrt' ? 'auf Rückfahrt' : 'frei am Einsatzort';
  const voll = state.tank_voll?.[v.kind];
  const tank = typeof v.tank === 'number' ? v.tank : voll;  // volle Tanks schickt der Server nicht mit
  const load = voll ? `Tank ${Math.round(tank / voll * 100)} %` : 'vorbelastet';
  const towed = v.towing && state.vehicles.find(x => x.id === v.towing);
  return ` · S${v.status} · ${where} · ${load}${towed ? ` · mit ${towed.call}` : ''}`;
}

function updateIncidents(markup) {
  if (markup === incidentMarkup) return;
  const container = $('incidents');
  const selections = new Map(Array.from(
    container.querySelectorAll('select[data-for]'),
    select => [select.dataset.for, select.value]
  ));
  const openBilanz = new Set(Array.from(container.querySelectorAll('details[data-bilanz][open]'), d => d.dataset.bilanz));
  container.innerHTML = markup;
  for (const details of container.querySelectorAll('details[data-bilanz]')) {
    if (openBilanz.has(details.dataset.bilanz)) details.open = true;
  }
  incidentMarkup = markup;
  for (const select of container.querySelectorAll('select[data-for]')) {
    const vehicle = selections.get(select.dataset.for);
    if (vehicle && Array.from(select.options).some(option => option.value === vehicle)) {
      select.value = vehicle;
    }
  }
}

let me=null,state=null,room='',busy=false,focusIncident='';let pendingActions=0,stateRevision=0;const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const labels={1:'Frei über Funk',2:'Auf Wache',3:'Anfahrt',4:'Einsatzstelle',5:'Sprechwunsch',6:'Nicht einsatzbereit'};function notice(s){$('notice').textContent=s}// Während eines Deploys ist der Server kurz weg (Netzfehler, 502/503/504 von Caddy, keine JSON-Antwort). Dann bleibt das Spiel im Raum und fragt weiter ab; die Räume werden beim Neustart wiederhergestellt (game/persistence.py).
const RESTARTING='Server startet neu … gleich geht es im selben Raum weiter.';let serverDown=false;function restartError(){let err=Error(RESTARTING);err.restarting=true;return err}async function api(action,data={}){let res;try{res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrfToken()},body:JSON.stringify({action,room,id:me,fleet_rev:WBFlotte.rev(),...data})})}catch(e){throw restartError()}let obj;try{obj=await res.json()}catch(e){obj=null}if(!obj||typeof obj!=='object'||[502,503,504].includes(res.status)&&!obj.error)throw restartError();if(!res.ok){let err=Error(obj.error||'Serverfehler');err.kicked=Boolean(obj.kicked);throw err}return obj}async function send(action,data={}){pendingActions++;stateRevision++;try{let x=await api(action,data);if(x.state){setState(x.state);soundsFromState(state);render()}notice('')}catch(e){if(e.kicked)leaveRoom(e.message);else notice(e.message)}finally{pendingActions--}}
// Raum betreten: 'create_room' (Server vergibt den Code) oder 'join' mit eingegebenem Code.
async function enterRoom(action){try{if(action==='join'){room=$('room').value.toUpperCase().trim();if(!room)throw Error('Bitte gib einen Raumcode ein.')}else room='';let x=await api(action);if(x.room)room=x.room;$('room').value=room;me=x.id;setState(x.state);soundsFromState(state);$('login').classList.add('hidden');['rolesPanel','dashboard','mapPanel','incidentsPanel','vehiclesPanel','controlPanel','sectionsPanel','radioPanel','voicePanel'].forEach(id=>$(id).classList.remove('hidden'));notice('');setNotice('');render()}catch(e){notice(e.message)}}
$('join').onclick=()=>enterRoom('join');$('roomList').onclick=e=>{const b=e.target.closest('[data-joinroom]');if(!b)return;$('room').value=b.dataset.joinroom;enterRoom('join')};$('roomListRefresh').onclick=()=>loadRoomList();$('publicRoom').onclick=()=>{$('room').value=publicRoomCode;enterRoom('join')};$('createRoom').onclick=()=>enterRoom('create_room');$('room').onkeydown=e=>{if(e.key==='Enter')$('join').click()};
// Zurück zum Startbildschirm (Sitzung abgelaufen, Raum weg oder von der Raumverwaltung entfernt).
function leaveRoom(message){$('toStart').classList.add('hidden');if(typeof voiceStream!=='undefined'&&voiceStream)voiceLeave();me=null;state=null;WBLayout.apply(null);$('login').classList.remove('hidden');['rolesPanel','dashboard','mapPanel','incidentsPanel','vehiclesPanel','controlPanel','sectionsPanel','radioPanel','voicePanel'].forEach(id=>$(id).classList.add('hidden'));$('fmePanel').classList.add('hidden');fmeKey='';$('connection').textContent='Nicht verbunden';$('connection').dataset.state='off';loadAccount().catch(error=>setNotice(error.message,'error'));notice(message);setNotice(message,'error')}
$('copyCode').onclick=async()=>{try{await navigator.clipboard.writeText(room);notice('Raumcode '+room+' kopiert.')}catch(e){getSelection().selectAllChildren($('roomCode'));notice('Kopieren nicht möglich – der Code ist markiert, kopiere ihn mit Strg+C: '+room)}};
// Zurück zur Startseite: Raum auf dem Server verlassen (Leitstelle/Fahrzeug frei), dann Startseite zeigen.
$('toStart').onclick=async()=>{if(!me)return;const mine=state?.vehicles.find(v=>v.owner===me);const ls=state?.dispatcher===me;
if(!confirm('Raum verlassen und zur Startseite?'+(ls?' Die Leitstelle wird frei.':'')+(mine?' '+mine.call+' wird frei.':'')+' Mit dem Raumcode kommst du wieder hinein.'))return;
try{await api('leave_room')}catch(e){}leaveRoom('')};
function renderRoomAdmin(){$('toStart').classList.remove('hidden');let owner=state.admin===me&&(!state.permanent||state.site_admin);$('roomCode').textContent=state.code||room;$('roomOwner').textContent=state.permanent?(owner?'Öffentlicher Discord-Raum – du verwaltest ihn als Admin.':'Öffentlicher Discord-Raum'):owner?'Du verwaltest diesen Raum.':'Raumverwaltung: '+(state.owner_name||'–')+(state.admin?'':' (gerade offline)');
$('players').innerHTML=state.players.map(p=>`<div class="item">${esc(p.name)}${p.id===state.admin?' (Raumverwaltung)':''} · ${esc(state.vehicles.find(v=>v.id===p.vehicle)?.call||(p.role==='ls'?'Leitstelle':'Keine Rolle'))}${owner&&p.id!==me?`<div class="playerActions"><button data-kick="${esc(p.id)}">Entfernen</button><button class="danger" data-ban="${esc(p.id)}">Entfernen & sperren</button>${state.permanent?'':`<button data-owner="${esc(p.id)}">Besitz übertragen</button>`}</div>`:''}</div>`).join('');
let banned=owner?state.banned||[]:[];$('bannedList').classList.toggle('hidden',!banned.length);$('bannedList').innerHTML=banned.length?'<h3>Gesperrt</h3>'+banned.map(b=>`<div class="item">${esc(b.name)} <button data-unban="${esc(b.account)}">Sperre aufheben</button></div>`).join(''):'';
const nameOf=id=>state.players.find(p=>p.id===id)?.name||'';
$('players').querySelectorAll('[data-kick]').forEach(b=>b.onclick=()=>{if(confirm(nameOf(b.dataset.kick)+' aus dem Raum entfernen?'))send('kick',{target:b.dataset.kick})});
$('players').querySelectorAll('[data-ban]').forEach(b=>b.onclick=()=>{if(confirm(nameOf(b.dataset.ban)+' entfernen und für diesen Raum sperren?'))send('kick',{target:b.dataset.ban,ban:true})});
$('players').querySelectorAll('[data-owner]').forEach(b=>b.onclick=()=>{if(confirm('Raumverwaltung an '+nameOf(b.dataset.owner)+' übertragen? Du verlierst die Verwaltungsrechte.'))send('transfer_owner',{target:b.dataset.owner})});
$('bannedList').querySelectorAll('[data-unban]').forEach(b=>b.onclick=()=>send('unban',{account:b.dataset.unban}));
// Discord-Alarmkanal: nur die Raumverwaltung sieht und ändert ihn; die Adresse selbst kommt nie zurück.
$('discordAlarmBox').classList.toggle('hidden',!owner);$('pauseIncidents').classList.toggle('hidden',!owner);$('pauseIncidents').textContent=state.einsatz_pause?'▶ Einsätze fortsetzen':'⏸ Neue Einsätze pausieren';$('pauseIncidents').setAttribute('aria-pressed',String(!!state.einsatz_pause));$('pauseBanner').classList.toggle('hidden',!state.einsatz_pause);if(typeof WBEinstellungen!=='undefined')WBEinstellungen.sync(owner);if(typeof WBAao!=='undefined')WBAao.sync();if(typeof WBTutorial!=='undefined')WBTutorial.maybeOffer();
$('discordAlarmState').textContent=state.discord_alarm?'✅ Alarmkanal ist eingerichtet. Eine neue Adresse ersetzt die alte.':'Noch kein Alarmkanal eingerichtet.';
$('discordAlarmTest').disabled=!state.discord_alarm;$('discordAlarmRemove').disabled=!state.discord_alarm}
$('discordAlarmSave').onclick=async()=>{const url=$('discordAlarmUrl').value.trim();if(!url){notice('Bitte die Webhook-Adresse aus Discord einfügen.');return}await send('settings',{kind:'discord_alarm',url});if(state?.discord_alarm)$('discordAlarmUrl').value=''};
$('pauseIncidents').onclick=()=>send('settings',{kind:'pause',paused:!state?.einsatz_pause});$('discordAlarmTest').onclick=()=>send('settings',{kind:'discord_test'});
$('discordAlarmRemove').onclick=()=>{if(confirm('Discord-Alarmkanal für diesen Raum entfernen?'))send('settings',{kind:'discord_alarm',url:''})};
$('takeLs').onclick=()=>send('take_ls', {
  replace_dispatcher: developerAccount ? state?.dispatcher : null
});$('leaveLs').onclick=()=>send('leave_ls');$('goGf').onclick=()=>{$('vehiclesPanel').scrollIntoView({behavior:'smooth'})};$('send').onclick=()=>{let msg=$('message').value;if(msg.trim())send('radio',{message:msg});$('message').value=''};$('message').onkeydown=e=>{if(e.key==='Enter')$('send').click()};$('release').onclick=()=>send('release');
// Abstand Server-Uhr minus Browser-Uhr in Sekunden. Fahrzeugpositionen werden in Server-Zeit berechnet,
// damit eine falsch gehende Browser-Uhr die Animation nicht verschiebt.
let clockOffset = 0;

function setState(next) {
  state = WBFlotte.merge(next);
  if (typeof next?.server_time === 'number') clockOffset = next.server_time - Date.now() / 1000;
}

function serverNow() {
  return Date.now() / 1000 + clockOffset;
}

// Seitenverhältnis der Karte (1536 × 1024), damit Strecken wie auf dem Server (game/strassen.py) zählen.
const MAP_ASPECT = 1.5;

function mapDistance(a, b) {
  return Math.hypot((a[0] - b[0]) * MAP_ASPECT, a[1] - b[1]);
}

// Punkt nach dem Anteil share der Gesamtlänge einer Route [[x, y], …].
function routePoint(route, share) {
  const total = route.slice(1).reduce((sum, point, i) => sum + mapDistance(route[i], point), 0);
  let remaining = Math.min(1, Math.max(0, share)) * total;
  for (let i = 1; i < route.length; i++) {
    const a = route[i - 1], b = route[i], step = mapDistance(a, b);
    if (step >= remaining) {
      const t = step ? remaining / step : 1;
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    }
    remaining -= step;
  }
  return route[route.length - 1];
}

// Punkt zur Fahrzeit t (Sekunden ab phase_at); times[i] = Zeitpunkt, an dem route[i] erreicht wird.
// So fährt das Fahrzeug je Abschnitt mit dem Tempo seiner Straße (Feldweg sichtbar langsamer).
function routeAtTime(route, times, t) {
  if (t <= times[0]) return route[0];
  for (let i = 1; i < route.length; i++) {
    if (t < times[i]) {
      const a = route[i - 1], b = route[i], span = times[i] - times[i - 1];
      const share = span > 0 ? (t - times[i - 1]) / span : 1;
      return [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share];
    }
  }
  return route[route.length - 1];
}

// Der Server legt beim Phasenwechsel Weg (phase_route), Zeitplan (phase_times) und Ankunft (phase_until) fest.
// Hier wird nur noch dazwischen interpoliert. Fahrten aus älteren Räumen ohne Zeitplan laufen gleichmäßig
// über die Route, ganz alte ohne Route gerade von phase_from nach phase_to.
function position(v) {
  const route = v.phase_route, times = v.phase_times;
  if (Array.isArray(route) && Array.isArray(times) && route.length > 1 && times.length === route.length) {
    return routeAtTime(route, times, serverNow() - v.phase_at);
  }
  const span = (v.phase_until ?? v.phase_at) - v.phase_at;
  const share = span > 0 ? Math.min(1, Math.max(0, (serverNow() - v.phase_at) / span)) : 1;
  if (Array.isArray(v.phase_route) && v.phase_route.length > 1) return routePoint(v.phase_route, share);
  const from = v.phase_from || v.base;
  const to = v.phase_to || from;
  return [from[0] + (to[0] - from[0]) * share, from[1] + (to[1] - from[1]) * share];
}

// Zwischen zwei Abfragen (1,5 s) nur die Fahrzeug-Pins verschieben, damit die Fahrt flüssig läuft.
function animateVehicles() {
  if (state) {
    for (const pin of document.querySelectorAll('#markers .pin.vehicle[data-vehicle-pin]')) {
      const vehicle = state.vehicles.find(v => v.id === pin.dataset.vehiclePin);
      if (!vehicle || (vehicle.phase !== 'anfahrt' && vehicle.phase !== 'rueckfahrt')) continue;
      const [x, y] = position(vehicle);
      pin.style.left = `${x * 100}%`;
      pin.style.top = `${y * 100}%`;
    }
    WBFahrzeuge.layout($('markers'));
  }
  requestAnimationFrame(animateVehicles);
}
requestAnimationFrame(animateVehicles);

// Karte: Einsatz- und Fahrzeugpunkte. Die Buttons bleiben zwischen den Abfragen (alle 1,5 s) bestehen,
// nur Lage und Beschriftung werden angepasst – so bleiben Tastaturfokus und offene Fahrzeug-Info erhalten.
const phaseLabels = {anfahrt: 'Anfahrt', vorort: 'Vor Ort', rueckfahrt: 'Rückfahrt'};
const mapPins = new Map();
let mapVehicle = '';
let flashVehicle = '';
let flashUntil = 0;

function showIncident(id) {
  focusIncident = id;
  if ($('incidentFilter').value === 'closed') $('incidentFilter').value = 'all';
  render();
  document.getElementById('inc-' + id)?.scrollIntoView({behavior: 'smooth', block: 'center'});
}

function showVehicleInList(id) {
  WBLayout.openList();
  const find = () => $('vehicles').querySelector(`[data-vehicle-item="${CSS.escape(id)}"]`);
  const vehicle = state?.vehicles.find(v => v.id === id);
  if (vehicle) WBFlotte.openGroup(vehicle.unit);
  if (!find()) {
    $('vehicleSearch').value = '';
    $('unitFilter').value = 'all';
  }
  flashVehicle = id;
  flashUntil = Date.now() + 2500;
  render();
  find()?.scrollIntoView({behavior: 'smooth', block: 'center'});
  setTimeout(() => { if (Date.now() >= flashUntil) render(); }, 2600);
}

function mapPin(key, create) {
  let pin = mapPins.get(key);
  if (!pin) {
    pin = document.createElement('button');
    pin.type = 'button';
    create(pin);
    mapPins.set(key, pin);
    $('markers').appendChild(pin);
  }
  return pin;
}

function renderMap() {
  const shown = new Set();
  for (const incident of state.incidents) {
    if (incident.closed) continue;
    const pin = mapPin('i:' + incident.id, pin => {
      pin.dataset.pin = incident.id;
      pin.addEventListener('click', () => showIncident(pin.dataset.pin));
      WBEinsatz.created(pin);
    });
    // Symbol, Name, Lagefarbe, Feuer/Unfall und Fortschritt: WBEinsatz in einsatzkarte.js.
    WBEinsatz.update(pin, incident, state.vehicles, focusIncident === incident.id);
    pin.style.left = `${incident.pos[0] * 100}%`;
    pin.style.top = `${incident.pos[1] * 100}%`;
    shown.add('i:' + incident.id);
  }
  // Fahrzeuge als Mini-Fahrzeug (Aussehen, Drehung und Versatz bei mehreren: WBFahrzeuge in fahrzeuge.js).
  for (const vehicle of state.vehicles) {
    const phase = phaseLabels[vehicle.phase];
    if (!phase || vehicle.towed_by) continue;
    const towed = vehicle.towing ? state.vehicles.find(v => v.id === vehicle.towing) : null;
    const pin = mapPin('v:' + vehicle.id, pin => {
      pin.dataset.vehiclePin = vehicle.id;
      pin.setAttribute('aria-haspopup', 'dialog');
      pin.setAttribute('aria-controls', 'vehicleInfo');
      pin.addEventListener('click', () => toggleVehicleInfo(pin.dataset.vehiclePin));
    });
    // Grafik + Namensschild; neu nur, wenn ein Anhänger an- oder abgekoppelt wurde.
    const tow = towed ? towed.id : '';
    if (pin.dataset.tow !== tow || !pin.firstChild) {
      pin.dataset.tow = tow;
      pin.innerHTML = WBFahrzeuge.inner(vehicle, towed);
    }
    const className = `pin vehicle ${WBFahrzeuge.classes(vehicle)}${mapVehicle === vehicle.id ? ' selected' : ''}`;
    if (pin.className !== className) pin.className = className;
    pin.dataset.dir = WBFahrzeuge.direction(vehicle);
    pin.title = WBFahrzeuge.describe(vehicle, towed);
    pin.setAttribute('aria-label', `${vehicle.call}${towed ? ' mit ' + towed.call : ''}, Status ${vehicle.status} ${labels[vehicle.status] || ''}, ${phase}`);
    pin.setAttribute('aria-expanded', String(mapVehicle === vehicle.id));
    const [x, y] = position(vehicle);
    pin.style.left = `${x * 100}%`;
    pin.style.top = `${y * 100}%`;
    shown.add('v:' + vehicle.id);
  }
  for (const [key, pin] of mapPins) {
    if (!shown.has(key)) {
      pin.remove();
      mapPins.delete(key);
    }
  }
  WBFahrzeuge.layout($('markers'));
  WBEinsatz.drawn();
  const open = WBEinsatz.count(state.incidents);
  $('mapCount').textContent = `${open} offen`;
  $('mapCount').dataset.open = String(open);
  updateVehicleInfo();
}

// Info-Karte zu einem Fahrzeugpunkt. Sie wird beim Neuzeichnen nur aktualisiert, nicht neu aufgebaut.
function toggleVehicleInfo(id) {
  if (mapVehicle === id) {
    closeVehicleInfo(true);
    return;
  }
  mapVehicle = id;
  const card = $('vehicleInfo');
  const pin = mapPins.get('v:' + id);
  const map = $('map').getBoundingClientRect(), at = (pin?.querySelector('.veh-body') || pin)?.getBoundingClientRect();
  // In die Ecke gegenüber dem Punkt, damit die Info-Karte den Punkt nicht verdeckt.
  const left = !at || at.left - map.left > map.width / 2;
  const top = !at || at.top - map.top > map.height / 2;
  card.classList.toggle('at-left', left);
  card.classList.toggle('at-right', !left);
  card.classList.toggle('at-top', top);
  card.classList.toggle('at-bottom', !top);
  card.classList.remove('hidden');
  renderMap();
  card.focus({preventScroll: true});
}

function closeVehicleInfo(returnFocus) {
  const card = $('vehicleInfo');
  const pin = mapPins.get('v:' + mapVehicle);
  const hadFocus = card.contains(document.activeElement);
  mapVehicle = '';
  card.classList.add('hidden');
  if (pin) {
    pin.classList.remove('selected');
    pin.setAttribute('aria-expanded', 'false');
    if (returnFocus || hadFocus) pin.focus({preventScroll: true});
  }
}

function setInfoText(id, text) {
  if ($(id).textContent !== text) $(id).textContent = text;
}

function updateVehicleInfo() {
  if (!mapVehicle) return;
  const vehicle = state.vehicles.find(v => v.id === mapVehicle);
  if (!vehicle || !phaseLabels[vehicle.phase]) {
    closeVehicleInfo(false);
    return;
  }
  const incident = state.incidents.find(i => i.id === vehicle.incident);
  const owner = state.players.find(p => p.id === vehicle.owner);
  const towed = vehicle.towing ? state.vehicles.find(v => v.id === vehicle.towing) : null;
  setInfoText('vehicleInfoTitle', towed ? `${vehicle.call} mit ${towed.call}` : vehicle.call);
  setInfoText('vehicleInfoStatus', `${vehicle.status} · ${labels[vehicle.status] || ''}`);
  $('vehicleInfoStatus').dataset.fms = vehicle.status;
  setInfoText('vehicleInfoPhase', phaseLabels[vehicle.phase]);
  setInfoText('vehicleInfoIncident', incident
    ? `${incident.title} · ${incident.address}${incident.closed ? ' (abgeschlossen)' : ''}`
    : '–');
  setInfoText('vehicleInfoCrew', owner ? owner.name + (owner.id === me ? ' (du)' : '') : 'KI-Besatzung');
  setInfoText('vehicleInfoTank', typeof tankText === 'function' ? tankText(vehicle) : '–');
  $('vehicleInfoIncidentBtn').classList.toggle('hidden', !incident || incident.closed);
  $('vehicleInfoListBtn').classList.toggle('hidden', $('vehiclesPanel').classList.contains('hidden'));
}

$('vehicleInfoClose').addEventListener('click', () => closeVehicleInfo(true));
$('vehicleInfoIncidentBtn').addEventListener('click', () => {
  const vehicle = state?.vehicles.find(v => v.id === mapVehicle);
  if (vehicle?.incident) showIncident(vehicle.incident);
});
$('vehicleInfoListBtn').addEventListener('click', () => {
  if (mapVehicle) showVehicleInList(mapVehicle);
});
document.addEventListener('click', event => {
  if (mapVehicle && !event.target.closest('#vehicleInfo, [data-vehicle-pin]')) closeVehicleInfo(false);
});
document.addEventListener('keydown', event => {
  if (mapVehicle && event.key === 'Escape') closeVehicleInfo(true);
});
// GF-Knöpfe „Maßnahmen abschließen“ und „Zurück zur Wache“. Sie erscheinen nur, wenn die Aktion gerade
// möglich ist; der Server prüft alles noch einmal (game/engine.py: _complete, _return_home).
function gfIncident(vehicle) {
  return vehicle && state.incidents.find(i => i.id === vehicle.incident);
}

// Frei an der Einsatzstelle: Maßnahmen abgeschlossen oder Einsatz beendet (wie engine.released).
function gfReleased(vehicle) {
  if (!vehicle || vehicle.phase !== 'vorort') return false;
  if (vehicle.released_at != null) return true;
  const incident = gfIncident(vehicle);
  return !incident || incident.closed;
}

function gfCanComplete(vehicle, incident) {
  // Katalog-Einsätze (incident.massnahmen) schließt der GF über ihre Maßnahmen ab, nicht hier.
  return Boolean(vehicle && incident && !incident.closed && !incident.massnahmen && incident.working
    && vehicle.phase === 'vorort'
    && vehicle.incident === incident.id && incident.assigned.includes(vehicle.id) && !gfReleased(vehicle)
    && incident.progress >= state.complete_min);
}

function renderGfActions() {
  const player = state.players.find(p => p.id === me);
  const mine = player?.role === 'gf' && state.vehicles.find(v => v.id === player.vehicle);
  const incident = mine && gfIncident(mine);
  const buttons = [];
  let hint = '';
  if (gfCanComplete(mine, incident)) {
    buttons.push(`<button class="gf-complete" data-gf="complete" data-incident="${esc(incident.id)}">Maßnahmen abschließen</button>`);
    // Wie der Server: abgearbeitet ab complete_all % oder wenn kein anderes Spielerfahrzeug mehr arbeitet.
    const othersWorking = incident.assigned.some(id => {
      const other = state.vehicles.find(v => v.id === id);
      return other && other.id !== mine.id && other.owner && other.incident === incident.id
        && ['anfahrt', 'vorort'].includes(other.phase) && !gfReleased(other);
    });
    hint = incident.progress >= state.complete_all || !othersWorking
      ? 'Einsatz ist damit abgearbeitet.'
      : 'Andere GF arbeiten weiter, dein Fahrzeug wird frei.';
  } else if (gfReleased(mine)) {
    buttons.push('<button class="gf-return" data-gf="return_home">Zurück zur Wache</button>');
    const left = Math.max(0, Math.ceil(mine.released_at + state.return_delay - serverNow()));
    hint = mine.released_at != null ? `Einsatzstelle frei. Ohne Meldung Rückfahrt in ${left} s.` : 'Einsatzstelle frei.';
  } else if (mine && incident && incident.working && mine.phase === 'vorort' && !incident.closed
    && !incident.massnahmen) {  // Katalog-Einsätze enden über ihre Maßnahmen (Panel „Meine Einsatzstelle“)
    hint = `Abschließen ab ${state.complete_min} % Fortschritt (jetzt ${Math.floor(incident.progress)} %).`;
  }
  const box = $('gfActions'), row = box.querySelector('.row'), text = box.querySelector('p');
  const markup = buttons.join('');
  if (row.innerHTML !== markup) {
    row.innerHTML = markup;
    row.querySelectorAll('[data-gf]').forEach(b => b.onclick = () =>
      send(b.dataset.gf, b.dataset.incident ? {incident: b.dataset.incident} : {}));
  }
  row.classList.toggle('hidden', !buttons.length);
  if (text.textContent !== hint) text.textContent = hint;
  box.classList.toggle('hidden', !buttons.length && !hint);
}

function render(){if(!state)return;
updateFme(state);
renderGfActions();
$('countOpen').textContent=state.incidents.filter(i=>!i.closed).length;
$('countFree').textContent=state.vehicles.filter(v=>WBFlotte.isKfz(v)&&v.phase==='wache'&&[1,2].includes(v.status)&&!v.incident).length;
$('countDrive').textContent=state.vehicles.filter(v=>v.phase==='anfahrt').length;
$('countSite').textContent=state.vehicles.filter(v=>v.phase==='vorort').length;$('connection').textContent=`${room} · ${state.players.length} Spieler`;$('connection').dataset.state='ok';
let p=state.players.find(p=>p.id===me),isLs=p?.role==='ls',isGf=p?.role==='gf',lsOwner=state.players.find(x=>x.id===state.dispatcher);$('roleInfo').textContent=isLs?'Du besetzt die Leitstelle. Nur du kannst Einsätze erstellen, alarmieren und beenden.':isGf?'Du bist Gruppenführer. Fahrzeugstatus und Einsatzmaßnahmen gehören zu deiner Rolle.':lsOwner?'Leitstelle besetzt durch '+lsOwner.name+'. Du kannst ein Fahrzeug übernehmen.':!dispatchAllowed?'Leitstelle noch frei – besetzen dürfen sie nur Spieler mit der Rolle „Leitstelle“ oder Admins. Du kannst ein Fahrzeug übernehmen.':'Leitstelle noch frei. Du kannst die Leitstelle oder ein Fahrzeug übernehmen.';$('takeLs').disabled=isLs||isGf||!dispatchAllowed||(!developerAccount&&!!lsOwner);$('takeLs').title=dispatchAllowed?'':'Nur mit der Rolle „Leitstelle“ (vergeben von Admins) oder als Admin';
$('takeLs').textContent=developerAccount&&lsOwner&&!isLs
  ? 'Besetzte Leitstelle übernehmen'
  : 'Leitstelle übernehmen';$('leaveLs').disabled=!isLs;$('goGf').disabled=isLs;$('incidentsPanel').classList.remove('hidden');$('aaoForm').classList.toggle('hidden',!isLs);$('vehiclesPanel').classList.toggle('hidden',isLs);$('controlPanel').classList.toggle('hidden',!isGf);$('dashboard').classList.toggle('hidden',!isLs);$('create').disabled=!isLs;let mine=state.vehicles.find(v=>v.id===p?.vehicle);$('myVehicle').innerHTML=mine?`<b>${esc(mine.call)}</b><p><span class="fms" data-fms="${mine.status}">${mine.status}</span> ${esc(labels[mine.status])}${phaseLabel(mine.phase)===labels[mine.status]?'':' · '+esc(phaseLabel(mine.phase))}</p>`:'Noch kein Fahrzeug besetzt';$('statuses').innerHTML=WBFms.buttons(mine,labels);$('fmsHint').textContent=WBFms.hint(mine,serverNow());$('fmsHint').classList.toggle('hidden',!$('fmsHint').textContent);$('speakRequests').innerHTML=isLs?WBFms.requests(state,v=>!WBFms.elwFor(state,v)):'';$('speakRequests').querySelectorAll('[data-speak]').forEach(b=>b.onclick=()=>send('speak',{vehicle:b.dataset.speak}));$('elwSpeak').innerHTML=mine&&String(mine.kind).startsWith('ELW')?WBFms.requests(state,v=>WBFms.elwFor(state,v)?.id===mine.id,'Sprechwünsche an die Einsatzleitung'):'';$('elwSpeak').querySelectorAll('[data-speak]').forEach(b=>b.onclick=()=>send('speak',{vehicle:b.dataset.speak}));WBFms.signals(state,me,isLs);$('statuses').querySelectorAll('button').forEach(b=>b.onclick=()=>send('status',{status:Number(b.dataset.status)}));$('release').disabled=!mine||mine.phase!=='wache'||!!mine.incident;
WBLayout.apply(isGf&&mine?mine:null,labels);
renderVehicleList(p,isLs);renderRoomAdmin();
updateIncidents(state.incidents.filter(i=>$('incidentFilter').value==='all'||($('incidentFilter').value==='closed'?i.closed:!i.closed)).slice().reverse().map(i=>{let assigned=i.assigned.map(id=>state.vehicles.find(v=>v.id===id)).filter(Boolean);let arrived=assigned.some(v=>v.phase==='vorort');return `<div class="incident" id="inc-${esc(i.id)}" data-state="${i.closed?'closed':i.working?'working':'open'}"><b><span class="inc-list-icon" aria-hidden="true">${esc(i.icon||'')}</span> ${esc(i.title)}</b> <span class="pill ${i.closed?'green':''}">${i.closed?'Abgeschlossen':i.working?'In Bearbeitung':'Offen'}</span><div class="small">${esc(i.address)} · <span class="mono">${esc(i.created)}</span></div>${typeof incidentExtra==="function"?incidentExtra(i):""}${(()=>{const elw=state.vehicles.find(v=>v.id===i.leitung&&v.incident===i.id);return elw&&!i.closed?`<div class="small leitung">Einsatzleitung: <b>${esc(elw.call)}</b> · Kommunikation mit der Leitstelle über den ELW</div>`:''})()}${i.recommendation&&!i.closed?`<div class="small recommendation">Empfehlung: <b>${esc(i.recommendation)}</b> (${i.need} Fahrzeug${i.need>1?'e':''})</div>`:''}<div class="small">Alarmiert: ${assigned.map(v=>esc(v.call)+` <span class="fms" data-fms="${v.status}">${v.status}</span>`+((i.done||[]).includes(v.id)?' <span class="done-mark">fertig</span>':'')).join(', ')||'noch keine'}</div><div class="progress"><span style="width:${i.progress}%"></span></div><div class="small">Fortschritt: ${Math.round(i.progress)} % ${i.working?'· Mannschaft arbeitet':''}</div>${i.closed?'':`<div class="row" ${!isLs?'style="display:none"':''}><select data-for="${esc(i.id)}" ${!isLs?'disabled':''}><option value="">Fahrzeug wählen</option>${vehicleOptions(i)}</select><button data-dispatch="${esc(i.id)}" ${!isLs?'disabled':''}>Alarmieren</button></div><div class="row">${isGf&&mine&&String(mine.kind).startsWith('ELW')&&!mine.incident&&mine.phase==='wache'&&!state.vehicles.some(v=>v.id===i.leitung&&v.incident===i.id)?`<button data-elwtake="${esc(i.id)}" class="elwTake">Einsatzleitung übernehmen (ELW)</button>`:''}${i.massnahmen?'':gfCanComplete(mine,i)?`<button class="gf-complete" data-complete="${esc(i.id)}">Maßnahmen abschließen</button>`:`<button data-work="${esc(i.id)}" ${!isGf||!mine||!i.assigned.includes(mine.id)||mine.phase!=='vorort'||i.working?'disabled':''}>${i.working?'Arbeiten laufen':'Maßnahmen starten'}</button>`}${(i.patienten||[]).length||isLs?`<button data-monitor="${esc(i.id)}" title="Patienten und Patientenmonitor">🩺 Patient${(i.patienten||[]).length>1?'en ('+i.patienten.length+')':''}</button>`:''}${isLs||mine&&i.assigned.includes(mine.id)?`<button data-telefon="${esc(i.id)}" title="Rückfragen und Aufträge per Telefon">📞 Telefon</button>`:''}${isLs?`<button data-stufe="${esc(i.id)}">Stichwort ändern</button><button data-close="${esc(i.id)}">Einsatz beenden</button>`:''}</div>`}</div>`}).join(''));$('incidents').querySelectorAll('[data-dispatch]').forEach(b=>b.onclick=()=>{let id=b.dataset.dispatch,v=$('incidents').querySelector(`select[data-for="${id}"]`).value;if(!v){notice('Bitte zuerst ein verfügbares Fahrzeug auswählen.');return}send('dispatch',{incident:id,vehicle:v})});$('incidents').querySelectorAll('[data-work]').forEach(b=>b.onclick=()=>send('work',{incident:b.dataset.work}));$('incidents').querySelectorAll('[data-complete]').forEach(b=>b.onclick=()=>send('complete',{incident:b.dataset.complete}));$('incidents').querySelectorAll('[data-elwtake]').forEach(b=>b.onclick=()=>send('elw_take',{incident:b.dataset.elwtake}));$('incidents').querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>send('close',{incident:b.dataset.close}));let log=$('log'),atBottom=log.scrollTop+log.clientHeight>=log.scrollHeight-35;log.innerHTML=state.radio.filter(x=>{const rf=$('radioFilter').value,talk=x.kind==='funk'||x.kind==='discord';return rf==='all'||(rf==='funk'?talk:!talk)}).map(x=>`<div class="item radio-${esc(x.kind||'auto')}"><span class="small">${esc(x.time)} · ${x.kind==='discord'?'Discord · ':''}${esc(x.author)}${x.call?' · '+esc(x.call):''}</span><div>${esc(x.message)}</div></div>`).join('');if(atBottom)log.scrollTop=log.scrollHeight;if(typeof WBTelefon!=="undefined")WBTelefon.render();if(typeof WBMonitor!=="undefined")WBMonitor.render();if(typeof WBModule!=="undefined")WBModule.apply();renderMap();renderSections();if(typeof renderScene==="function")renderScene()}

const phaseLabel=p=>p==='wache'?'Auf Wache':phaseLabels[p]||p;

// Fahrzeugliste, gruppiert nach Einheit (WBFlotte). Neu geschrieben wird nur, wenn sich etwas geändert hat,
// damit Scrollposition und Tastaturfokus erhalten bleiben.
let vehicleMarkup = '';
function vehicleItem(v, me_, isLs) {
  const owner = state.players.find(p => p.id === v.owner);
  const towing = v.towing ? state.vehicles.find(x => x.id === v.towing) : null;
  const towedBy = v.towed_by ? state.vehicles.find(x => x.id === v.towed_by) : null;
  const flash = flashVehicle === v.id && Date.now() < flashUntil ? ' vehicle-flash' : '';
  const kfz = WBFlotte.isKfz(v);
  const crew = kfz ? (owner ? 'GF: ' + esc(owner.name) : 'GF frei') + ` · ${v.seats} Plätze`
    : (v.kategorie === 'ab' ? 'Abrollbehälter, fährt mit WLF' : 'Anhänger, fährt mit Zugfahrzeug');
  const gespann = towing ? ` · mit ${esc(WBFlotte.short(towing))}` : towedBy ? ` · an ${esc(WBFlotte.short(towedBy))}` : '';
  const button = kfz
    ? `<button data-vehicle="${esc(v.id)}" ${isLs || (owner && owner.id !== me_) || v.phase !== 'wache' ? 'disabled' : ''}>${owner?.id === me_ ? 'Dein Fahrzeug' : 'Übernehmen'}</button>`
    : '<span></span>';
  return `<div class="item${flash}" data-vehicle-item="${esc(v.id)}"><span class="veh-thumb veh-thumb-${WBFahrzeuge.type(v)}" aria-hidden="true"></span><b>${esc(v.call)}</b> <span class="fms" data-fms="${v.status}">${v.status}</span><div class="small">${esc(v.kind || '')} · ${crew} · ${esc(phaseLabel(v.phase))}${gespann}</div>${button}</div>`;
}
function renderVehicleList(p, isLs) {
  WBFlotte.fillFilter($('unitFilter'));
  const markup = WBFlotte.listMarkup(state.vehicles, {
    query: $('vehicleSearch').value, unit: $('unitFilter').value, flash: Date.now() < flashUntil ? flashVehicle : '',
    item: v => vehicleItem(v, p?.id, isLs),
    manned: v => Boolean(v.owner) && state.players.some(x => x.id === v.owner),
  });
  if (markup === vehicleMarkup) return;
  vehicleMarkup = markup;
  $('vehicles').innerHTML = markup;
  $('vehicles').querySelectorAll('[data-vehicle]').forEach(b => b.onclick = () => send('claim', {vehicle: b.dataset.vehicle}));
}
WBFlotte.drawBadges();
WBFlotte.bindList($('vehicles'), () => { vehicleMarkup = ''; render(); });

function renderSections(){
 const own=state.players.find(p=>p.id===me),isLs=own?.role==='ls';
 $('sectionsPanel').classList.remove('hidden'); const overlay=$('weatherOverlay');if(overlay)overlay.className=({Regen:'rain',Nebel:'fog',Windig:'wind'})[state.weather]||'';
 $('aiInfo').textContent=state.ai_dispatcher?'KI-Leitstelle aktiv: Sie erstellt Einsätze und alarmiert Fahrzeuge automatisch, bis jemand die Leitstelle übernimmt.':state.ai_mode?'KI-Gruppenführer aktiv: Unbesetzte Fahrzeuge können alarmiert werden und arbeiten selbstständig.':'Mehrspieler: Die Leitstelle alarmiert nach AAO, auch unbesetzte Fahrzeuge mit KI-Besatzung. Einzeln nachalarmierte unbesetzte Fahrzeuge nur, solange der Bedarf laut AAO offen ist und kein Spielerfahrzeug mehr frei ist.';
 $('aiInfo').textContent += ` · Wetter: ${state.weather} · Fahrtempo ${Math.round(100/(state.drive_slowdown||1))}%${state.weather==='Regen'?' (Feldwege matschig)':''} · Arbeitsfaktor ${Math.round((state.work_factor||1)*100)}%`; $('sectionsList').innerHTML=state.incidents.filter(i=>!i.closed).map(i=>{
 const cmd=isLs||WBFms.leads(state,me,i);
 const sections=i.sections||{'Hauptabschnitt':{leader:'KI-Einsatzleitung',vehicles:[]}};
 const opts=Object.keys(sections).map(n=>`<option value="${esc(n)}">${esc(n)}</option>`).join('');
 const vehicles=i.assigned.map(id=>state.vehicles.find(v=>v.id===id)).filter(Boolean);
 const rows=Object.entries(sections).map(([name,sec])=>`<div class="item"><b>${esc(name)}</b> · Leitung: ${esc(sec.leader)} · ${Math.round(sec.progress||0)} %<div class="progress"><span style="width:${Math.round(sec.progress||0)}%"></span></div><div class="small">Fahrzeuge: ${sec.vehicles.map(id=>esc(state.vehicles.find(v=>v.id===id)?.call||id)).join(', ')||'Keine'}</div>${cmd?`<div class="row"><select data-leader="${esc(i.id)}" data-section="${esc(name)}"><option value="KI-Abschnittsleitung">KI-Abschnittsleitung</option>${state.players.filter(p=>p.role==='gf').map(p=>`<option value="${esc(p.name)}" ${p.name===sec.leader?'selected':''}>${esc(p.name)}</option>`).join('')}</select><button data-setleader="${esc(i.id)}" data-section="${esc(name)}">Leitung zuweisen</button></div>`:''}</div>`).join('');
 return `<div class="incident"><b>${esc(i.title)} – ${esc(i.address)}</b>${rows}${cmd?`<div class="row"><input data-newsection="${esc(i.id)}" placeholder="Neuer Abschnitt, z. B. Brandbekämpfung"><button data-addsection="${esc(i.id)}">Abschnitt erstellen</button></div><div class="row"><select data-secvehicle="${esc(i.id)}"><option value="">Alarmiertes Fahrzeug wählen</option>${vehicles.map(v=>`<option value="${esc(v.id)}">${esc(v.call)}</option>`).join('')}</select><select data-secname="${esc(i.id)}">${opts}</select><button data-assignsection="${esc(i.id)}">Zuweisen</button></div>`:''}</div>`;
 }).join('')||'<p class="small">Noch keine offenen Einsätze.</p>';
 $('sectionsList').querySelectorAll('[data-addsection]').forEach(b=>b.onclick=()=>send('section_add',{incident:b.dataset.addsection,section:$('sectionsList').querySelector(`[data-newsection="${b.dataset.addsection}"]`).value}));
 $('sectionsList').querySelectorAll('[data-assignsection]').forEach(b=>b.onclick=()=>{let id=b.dataset.assignsection;send('section_assign',{incident:id,vehicle:$('sectionsList').querySelector(`[data-secvehicle="${id}"]`).value,section:$('sectionsList').querySelector(`[data-secname="${id}"]`).value})});
 $('sectionsList').querySelectorAll('[data-setleader]').forEach(b=>b.onclick=()=>{let id=b.dataset.setleader,section=b.dataset.section;let sel=Array.from($('sectionsList').querySelectorAll('[data-leader]')).find(e=>e.dataset.leader===id&&e.dataset.section===section);send('section_leader',{incident:id,section,leader:sel.value})});
}

['vehicleSearch','unitFilter','incidentFilter'].forEach(id=>$(id).addEventListener(id==='vehicleSearch'?'input':'change',()=>render()));
$('refreshList').onclick=()=>render();
setInterval(async()=>{if(!me||busy||pendingActions)return;busy=true;const revision=stateRevision;try{let x=await api('state');if(serverDown){serverDown=false;notice('')}if(revision!==stateRevision)return;setState(x.state);soundsFromState(state);render()}catch(e){if(e.restarting){serverDown=true;$('connection').textContent='Server startet neu …';$('connection').dataset.state='error';notice(RESTARTING);return}$('connection').textContent='Verbindung unterbrochen';$('connection').dataset.state='error';if(e.kicked||/Sitzung abgelaufen|Raum nicht gefunden/.test(String(e.message)))leaveRoom(e.message)}finally{busy=false}},1500);
