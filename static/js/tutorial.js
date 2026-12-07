'use strict';
// Geführtes Tutorial: hebt Schritt für Schritt die echten Bedienelemente hervor und erklärt sie.
// Start über „🎓 Tutorial“ in der Kopfzeile: im Raum Auswahl zwischen Rundgang und Übungen (Leitstelle, GF), in
// denen man die Schritte selbst im Spiel macht. Beim ersten Betreten eines Raums einmal angeboten (localStorage).
// Schritte, deren Element gerade nicht sichtbar ist (andere Rolle, noch nicht im Raum), werden übersprungen.
const WBTutorial = (() => {
  const $ = id => document.getElementById(id);
  const SEEN_KEY = 'wbTutorialGesehen';

  // Auf der Startseite (noch kein Raum)
  const START = [
    {sel: '#login h2', title: 'Willkommen bei Westbummeln',
      text: 'Westbummeln ist ein Feuerwehr-Planspiel für mehrere Spieler: Eine <b>Leitstelle</b> nimmt Notrufe an und alarmiert nach der AAO, <b>Gruppenführer</b> fahren mit ihren Fahrzeugen zum Einsatz. Dieses Tutorial zeigt dir die wichtigsten Stellen.'},
    {sel: '#accountControls', title: 'Anmelden',
      text: 'Zum Spielen brauchst du ein Konto: anmelden, ein neues Konto anlegen oder mit Discord/Google anmelden.'},
    {sel: '#roomListBox', title: 'Deine Räume',
      text: 'Hier stehen Räume, in denen du schon warst. Mit „Zurück in den Raum“ geht es direkt weiter.'},
    {sel: '#createRoom', title: 'Eigenen Raum anlegen',
      text: 'Ein eigener Raum gehört dir: Du bist die Raumverwaltung und kannst AAO, Stichworte, Fahrzeuge und mehr einstellen. Den Raumcode gibst du an Mitspieler weiter.'},
    {sel: '#room', title: 'Raum beitreten',
      text: 'Hast du einen Raumcode bekommen? Hier eingeben und „Beitreten“ drücken.'},
    {sel: '#publicRoomRow', title: 'Öffentlicher Raum',
      text: 'Der öffentliche Raum ist immer offen – ideal, um einfach mitzuspielen.'},
    {sel: '#keysHelp', title: 'Tastenkürzel',
      text: 'Fast alles geht auch per Taste (z. B. Status 1–6) – auf Wunsch sogar mit einem Stream Deck. Im Raum startest du das Tutorial noch einmal: dann zeigt es dir das Spiel selbst.'},
  ];

  // Im Spielraum
  const RAUM = [
    {sel: '#rolesPanel', title: 'Raum und Rolle',
      text: 'Oben siehst du den Raumcode (zum Weitergeben) und wer den Raum verwaltet. Hier wählst du deine Rolle.'},
    {sel: '#takeLs', title: 'Leitstelle',
      text: 'Die <b>Leitstelle</b> gibt es einmal je Raum. Sie legt Einsätze an, alarmiert Fahrzeuge und führt den Funk. Besetzen dürfen sie Spieler mit der Rolle „Leitstelle“ und Admins. Ist sie frei, übernimmt eine KI-Leitstelle.'},
    {sel: '#goGf', title: 'Gruppenführer',
      text: 'Als <b>Gruppenführer (GF)</b> übernimmst du ein Fahrzeug aus der Fahrzeugliste, fährst zu Einsätzen und meldest deinen Status.'},
    {sel: '#openSettings', title: 'Raumeinstellungen',
      text: 'Als Raumverwaltung stellst du hier KI, AAO, eigene Stichworte, Fahrzeuge, Funkkanäle, Wetter und Discord ein.'},
    {sel: '#dashboard', title: 'Lage',
      text: 'Die Lage auf einen Blick: offene Einsätze, freie Fahrzeuge, Fahrzeuge auf Anfahrt und am Einsatzort.'},
    {sel: '#mapPanel', title: 'Einsatzkarte',
      text: 'Die Karte zeigt Einsätze und Fahrzeuge live. Zoomen mit Mausrad oder zwei Fingern, ein Klick auf ein Fahrzeug zeigt Details.'},
    {sel: '#aaoForm', title: 'Neuer Einsatz nach AAO', rolle: 'Leitstelle',
      text: 'Nur für die Leitstelle: <b>Stichwort</b> wählen (z. B. B 2 · Mittelbrand), <b>Einsatzort</b> und Meldebild eintragen. Der Vorschlag zeigt die Fahrzeuge laut AAO – mit einem Klick alarmieren.'},
    {sel: '#incidents', title: 'Einsätze',
      text: 'Alle laufenden Einsätze mit Fortschritt und alarmierten Fahrzeugen. Die Leitstelle kann hier nachalarmieren und das Stichwort hoch- oder herabstufen.'},
    {sel: '#vehiclesPanel', title: 'Fahrzeuge', rolle: 'Leitstelle oder Gruppenführer',
      text: 'Alle Fahrzeuge der Löschzüge mit Status. Als GF übernimmst du hier dein Fahrzeug, die Leitstelle sieht, wer frei ist.'},
    {sel: '#controlPanel', title: 'Mein Fahrzeug', rolle: 'Gruppenführer',
      text: 'Als GF meldest du hier deinen Status: <b>3</b> = Einsatz übernommen (losfahren), <b>4</b> = am Einsatzort, <b>1</b> = frei über Funk, <b>2</b> = auf der Wache, <b>5</b> = Sprechwunsch, <b>6</b> = nicht einsatzbereit.'},
    {sel: '#sectionsPanel', title: 'Einsatzabschnitte',
      text: 'Bei großen Lagen teilt die Einsatzleitung die Fahrzeuge in Abschnitte auf.'},
    {sel: '#radioPanel', title: 'Funkverkehr',
      text: 'Alle Meldungen und Funksprüche. Hier kannst du selbst einen Funkspruch schreiben.'},
    {sel: '#voicePanel', title: 'Sprachfunk',
      text: 'Freiwillig: echter Sprechfunk über das Mikrofon, mit Kanälen und Sprechtaste.'},
    {sel: '#keysHelp', title: 'Fertig!',
      text: 'Das war die Runde. Tastenkürzel findest du unter „⌨ Tasten“, das Tutorial jederzeit wieder unter „🎓 Tutorial“. Viel Spaß im Einsatz!'},
  ];


  // ---------------------------------------------------------------- Übungen (interaktiv)
  // Jede Aufgabe hat eine Prüfung (done) auf den Spielzustand oder die Eingabefelder. Erst wenn sie erfüllt ist,
  // geht es weiter. skip: Aufgabe entfällt (z. B. „Leitstelle verlassen“, wenn man sie gar nicht besetzt hat).
  const ich = () => state?.players?.find(p => p.id === me);
  const meinFahrzeug = () => state?.vehicles?.find(v => v.id === ich()?.vehicle);
  const ziel = {};  // Merker während einer Übung (Einsatz, Funksprüche)

  const UEBUNG_LS = [
    {sel: '#takeLs', title: 'Leitstelle besetzen',
      text: 'Klicke auf <b>„Leitstelle übernehmen“</b>. Als Leitstelle nimmst du Notrufe an und alarmierst die Fahrzeuge.',
      skip: () => state.dispatcher === me, done: () => state.dispatcher === me},
    {sel: '#stichwort', title: 'Stichwort wählen',
      text: 'Ein Notruf geht ein: Mülltonne brennt. Wähle das Stichwort <b>B 1 – Kleinbrand</b>.',
      done: () => Boolean($('stichwort').value)},
    {sel: '#address', title: 'Einsatzort',
      text: 'Wähle den <b>Einsatzort</b>, z. B. Hauptstraße. Optional kannst du daneben das Meldebild eintragen.',
      done: () => Boolean($('address').value)},
    {sel: '#aaoVorschlag', title: 'Vorschlag nach AAO',
      text: 'Die AAO schlägt passende Fahrzeuge vor – zuerst aus dem zuständigen Löschzug. Du kannst Häkchen setzen oder entfernen und unten weitere Fahrzeuge ergänzen. Klicke dann auf <b>„Einsatz anlegen und … alarmieren“</b>.',
      start: () => { ziel.einsaetze = new Set((state.incidents || []).map(i => i.id)); },
      done: () => {
        const neu = (state.incidents || []).find(i => !ziel.einsaetze.has(i.id) && i.assigned?.length);
        if (neu) ziel.einsatz = neu.id;
        return Boolean(neu);
      }},
    {sel: '#incidents', title: 'Einsatz verfolgen', ziel: () => ziel.einsatz && `#inc-${CSS.escape(ziel.einsatz)}`,
      text: 'Die Fahrzeuge sind alarmiert: Sie melden <b>Status 3</b> (Anfahrt) und fahren los – auf der Karte siehst du sie. Warte, bis das erste Fahrzeug <b>Status 4</b> (am Einsatzort) meldet.',
      done: () => {
        const inc = (state.incidents || []).find(i => i.id === ziel.einsatz);
        if (!inc || inc.closed) return true;
        return (inc.assigned || []).some(id => state.vehicles.find(v => v.id === id)?.status === 4);
      }},
    {sel: '#message', title: 'Funkspruch',
      text: 'Schreib einen Funkspruch, z. B. <i>„Leitstelle an alle: Mülltonnenbrand Hauptstraße, Lage unter Kontrolle?“</i> und drücke <b>Senden</b>.',
      start: () => { ziel.funk = funkVonMir(); },
      done: () => funkVonMir() > ziel.funk},
    {sel: '#radioPanel', title: 'Geschafft!', ende: true,
      text: 'Du hast einen Einsatz nach AAO angelegt, alarmiert und verfolgt. Der Einsatz läuft weiter; im Einsatz kannst du mit „Stichwort ändern“ hoch- oder herabstufen und nachalarmieren. Mit „Leitstelle verlassen“ gibst du die Leitstelle wieder frei.'},
  ];

  const UEBUNG_GF = [
    {sel: '#leaveLs', title: 'Leitstelle freigeben',
      text: 'Du besetzt gerade die Leitstelle. Klicke auf <b>„Leitstelle verlassen“</b>, um Gruppenführer zu werden.',
      skip: () => state.dispatcher !== me, done: () => state.dispatcher !== me},
    {sel: '#vehiclesPanel', title: 'Fahrzeug übernehmen',
      text: 'Klappe in der Fahrzeugliste einen Löschzug auf (z. B. <b>LZ 3</b>) und klicke bei einem freien Fahrzeug (Status 2, auf der Wache), am besten einem <b>HLF 20</b>, auf <b>„Übernehmen“</b>.',
      done: () => Boolean(meinFahrzeug())},
    {sel: '#controlPanel', title: 'Auf den Alarm warten',
      text: 'Du stehst mit Status 2 auf der Wache. Sobald die Leitstelle – oder die KI-Leitstelle – dich alarmiert, piept der Melder und dein Fahrzeug bekommt einen Einsatz. Ohne Spieler-Leitstelle kannst du dir auch gleich einen Übungseinsatz geben lassen.',
      knopf: {label: '🔥 Übungseinsatz anfordern', zeigen: () => !state.dispatcher,
        run: async () => setState((await api('uebungseinsatz')).state)},
      done: () => Boolean(meinFahrzeug()?.incident)},
    {sel: '#fmeAcknowledge', title: 'Alarm quittieren',
      text: 'Dein <b>Funkmeldeempfänger</b> (Melder) zeigt Stichwort und Einsatzort. Drücke <b>„Quittieren“</b>, damit der Alarm verstummt.',
      done: () => $('fmePanel')?.classList.contains('hidden') || !['alarm', 'text'].includes($('fmeDevice')?.dataset.state)},
    {sel: '#statuses', title: 'Status 3: ausrücken',
      text: 'Alarm! Drücke <b>Status 3</b> (Einsatz übernommen) – oder die Taste <kbd>3</kbd>. Dann fährst du los.',
      done: () => { const v = meinFahrzeug(); return Boolean(v && (v.status === 3 || v.status === 4 || v.phase === 'vorort')); }},
    {sel: '#mapPanel', title: 'Anfahrt',
      text: 'Du bist unterwegs – auf der Karte siehst du dein Fahrzeug. An der Einsatzstelle meldet der Funk „Einsatzstelle erreicht – bitte Status 4 geben“.',
      done: () => { const v = meinFahrzeug(); return Boolean(v && (v.phase === 'vorort' || v.status === 4)); }},
    {sel: '#statuses', title: 'Status 4: am Einsatzort',
      text: 'Du bist da! Drücke <b>Status 4</b> (am Einsatzort) – oder die Taste <kbd>4</kbd>.',
      done: () => meinFahrzeug()?.status === 4 || !meinFahrzeug()?.incident},
    {sel: '#controlPanel', title: 'Einsatz abarbeiten',
      text: 'Unter „Mein Fahrzeug“ erkundest du die Lage und wählst Maßnahmen. Ist der Einsatz erledigt, meldest du <b>Status 1</b> (frei über Funk) und fährst zurück zur Wache.',
      done: () => { const v = meinFahrzeug(); return Boolean(v && !v.incident && [1, 2].includes(v.status)); }},
    {sel: '#controlPanel', title: 'Geschafft!', ende: true,
      text: 'Du bist deinen ersten Einsatz als Gruppenführer gefahren. Mit „Fahrzeug verlassen“ gibst du das Fahrzeug wieder frei (nur auf der Wache).'},
  ];

  function funkVonMir() {
    const name = ich()?.name;
    return (state.radio || []).filter(m => m.kind === 'funk' && m.author === name).length;
  }

  let steps = [], index = 0, box = null, spot = null, uebung = false, timer = null, geschafft = false;

  const inRoom = () => typeof state !== 'undefined' && state && !$('rolesPanel')?.classList.contains('hidden');

  function visible(el) {
    if (!el || el.closest('.hidden')) return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function build() {
    spot = document.createElement('div');
    spot.className = 'tutorialSpot';
    box = document.createElement('div');
    box.className = 'tutorialBox';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-labelledby', 'tutorialTitle');
    document.body.append(spot, box);
    box.addEventListener('click', e => {
      const action = e.target.closest('[data-tut]')?.dataset.tut;
      if (action === 'next') go(1);
      else if (action === 'back') go(-1);
      else if (action === 'close') close();
      else if (action === 'tour') startTour();
      else if (action === 'knopf') knopf(e.target.closest('button'));
      else if (action === 'ls') startUebung(UEBUNG_LS);
      else if (action === 'gf') startUebung(UEBUNG_GF);
    });
  }

  // Element eines Schritts: ziel() (z. B. die Karte des eigenen Einsatzes), sonst sel
  function element(step) {
    const genau = step?.ziel?.();
    return (genau && document.querySelector(genau)) || (step && document.querySelector(step.sel));
  }

  function center(w) {
    spot.classList.add('leer');
    Object.assign(spot.style, {top: '50%', left: '50%', width: '0px', height: '0px'});
    Object.assign(box.style, {top: `${Math.max(12, (innerHeight - box.offsetHeight) / 2)}px`,
      left: `${(innerWidth - w) / 2}px`, width: `${w}px`});
  }

  function place() {
    const step = steps[index];
    const el = element(step);
    const w = Math.min(380, innerWidth - 24);
    if (!step || !visible(el)) {
      // Auswahl oder Teil einer anderen Rolle: in der Bildmitte; der Lichtkegel schrumpft auf null (nur abdunkeln)
      center(w);
      return;
    }
    spot.classList.remove('leer');
    const r = el.getBoundingClientRect();
    const pad = 6;
    Object.assign(spot.style, {top: `${r.top - pad}px`, left: `${r.left - pad}px`,
      width: `${r.width + 2 * pad}px`, height: `${Math.min(r.height, innerHeight - 20) + 2 * pad}px`});
    // Erklärfeld unter dem Element, sonst darüber, sonst unten im Bild
    const h = box.offsetHeight;
    let top = r.bottom + 14;
    if (top + h > innerHeight - 8) top = r.top - h - 14;
    if (top < 8) top = innerHeight - h - 12;
    const left = Math.max(12, Math.min(r.left, innerWidth - w - 12));
    Object.assign(box.style, {top: `${top}px`, left: `${left}px`, width: `${w}px`});
  }

  function show() {
    const step = steps[index];
    const el = element(step);
    if (visible(el)) el.scrollIntoView({block: 'center', behavior: 'instant'});
    const last = index === steps.length - 1;
    const kopf = `<div class="tutorialHead"><span class="small">${uebung ? 'Übung · ' : ''}${index + 1} / ${steps.length}</span>
        <button type="button" data-tut="close" aria-label="Tutorial beenden">×</button></div>
      <h3 id="tutorialTitle">${step.title}</h3><p>${step.text}</p>`;
    if (uebung) {
      geschafft = false;
      step.start?.();
      box.innerHTML = kopf + (step.ende
        ? '<div class="row"><button type="button" data-tut="close" class="primary">Fertig</button></div>'
        : `<p class="small tutorialWarte" aria-live="polite">⏳ Mach es im Spiel – es geht automatisch weiter.</p>
          <div class="row">${step.knopf?.zeigen() ? `<button type="button" data-tut="knopf" class="primary">${step.knopf.label}</button>` : ''}
            <button type="button" data-tut="next">Überspringen</button></div>`);
    } else {
      const andereRolle = !visible(el) && step.rolle
        ? `<p class="small tutorialRolle">Das siehst du als ${step.rolle}.</p>` : '';
      box.innerHTML = kopf + `${andereRolle}
        <div class="row"><button type="button" data-tut="back" ${index ? '' : 'disabled'}>Zurück</button>
          <button type="button" data-tut="next" class="primary">${last ? 'Fertig' : 'Weiter'}</button></div>`;
    }
    place();
    if (!uebung) box.querySelector('[data-tut="next"]').focus();
  }

  function go(delta) {  // delta: +1 oder -1 (nie 0, sonst liefe die Schleife über skip endlos)
    let next = index + delta;
    while (uebung && steps[next]?.skip?.()) next += delta;
    if (next >= steps.length) return close();
    if (next < 0) return;
    index = next;
    show();
  }

  async function knopf(button) {
    const step = steps[index];
    button.disabled = true;
    try {
      await step.knopf.run();
      if (typeof render === 'function') render();
    } catch (error) {
      const warte = box.querySelector('.tutorialWarte');
      if (warte) warte.textContent = error.message;
      button.disabled = false;
    }
  }

  // Übung: alle 0,5 s prüfen, ob die Aufgabe erledigt ist; dann kurz „Geschafft“ zeigen und weiter.
  function pruefen() {
    if (!isOpen() || !uebung) return;
    if (!inRoom()) return close();
    place();
    const step = steps[index];
    if (geschafft || step.ende || !step.done) return;
    let ok = false;
    try { ok = step.done(); } catch { ok = false; }
    if (!ok) return;
    geschafft = true;
    const warte = box.querySelector('.tutorialWarte');
    if (warte) { warte.textContent = '✓ Geschafft!'; warte.classList.add('ok'); }
    setTimeout(() => { if (isOpen() && steps[index] === step) go(1); }, 1200);
  }

  function open(liste, istUebung) {
    steps = liste;
    if (!steps.length) return;
    closeOffer();
    if (!box) build();
    uebung = istUebung;
    index = uebung ? -1 : 0;
    document.body.classList.toggle('tutorialOpen', !uebung);  // In Übungen bleiben die Tastenkürzel an
    spot.classList.toggle('aufgabe', uebung);
    spot.hidden = box.hidden = false;
    box.setAttribute('aria-modal', String(!uebung));
    clearInterval(timer);
    if (uebung) {
      timer = setInterval(pruefen, 500);
      go(1);  // erster Schritt, der nicht entfällt
    } else {
      show();
    }
    if (inRoom()) markSeen();
  }

  function startTour() {
    // Schritte, deren Element gerade zu sehen ist; Rollen-Schritte (rolle) auch sonst, dann in der Bildmitte
    open((inRoom() ? RAUM : START).filter(s => document.querySelector(s.sel)
      && (visible(document.querySelector(s.sel)) || s.rolle)), false);
  }

  function startUebung(liste) {
    Object.keys(ziel).forEach(k => delete ziel[k]);
    open(liste, true);
  }

  // Start-Knopf: im Raum Auswahl zwischen Rundgang und den Übungen, sonst gleich der Rundgang.
  function start() {
    if (!inRoom()) return startTour();
    closeOffer();
    if (!box) build();
    clearInterval(timer);
    uebung = false;
    steps = [];
    document.body.classList.add('tutorialOpen');
    spot.classList.remove('aufgabe');
    spot.hidden = box.hidden = false;
    box.setAttribute('aria-modal', 'true');
    const lsErlaubt = typeof dispatchAllowed === 'undefined' || dispatchAllowed;
    const lsFrei = !state.dispatcher || state.dispatcher === me;
    const lsHinweis = !lsErlaubt ? 'Dafür brauchst du die Rolle „Leitstelle“ (vergibt ein Admin).'
      : !lsFrei ? 'Die Leitstelle ist gerade von jemand anderem besetzt.' : '';
    box.innerHTML = `<div class="tutorialHead"><span class="small">Tutorial</span>
        <button type="button" data-tut="close" aria-label="Tutorial beenden">×</button></div>
      <h3 id="tutorialTitle">Was möchtest du lernen?</h3>
      <div class="tutorialWahl">
        <button type="button" data-tut="tour"><b>👀 Rundgang</b><span class="small">Alle Bereiche kurz erklärt (2 Minuten)</span></button>
        <button type="button" data-tut="gf"><b>🚒 Übung: Gruppenführer</b><span class="small">Fahrzeug übernehmen, alarmiert werden, ausrücken, Status geben</span></button>
        <button type="button" data-tut="ls" ${lsHinweis ? 'disabled' : ''}><b>🎧 Übung: Leitstelle</b><span class="small">${lsHinweis || 'Notruf annehmen, nach AAO alarmieren, Einsatz verfolgen, funken'}</span></button>
      </div>`;
    place();
    box.querySelector('[data-tut="tour"]').focus();
    markSeen();
  }

  function close() {
    if (!box || box.hidden) return;
    clearInterval(timer);
    spot.hidden = box.hidden = true;
    document.body.classList.remove('tutorialOpen');
    $('tutorialStart')?.focus();
  }

  const isOpen = () => Boolean(box && !box.hidden);

  function markSeen() {
    try { localStorage.setItem(SEEN_KEY, '1'); } catch { /* Speicher gesperrt */ }
  }
  function seen() {
    try { return localStorage.getItem(SEEN_KEY) === '1'; } catch { return true; }
  }

  // Beim ersten Betreten eines Raums: kleines Angebot statt sofort loszulegen.
  let offered = false;
  function maybeOffer() {
    if (offered || seen() || !inRoom()) return;
    offered = true;
    const offer = document.createElement('div');
    offer.id = 'tutorialOffer';
    offer.className = 'tutorialOffer';
    offer.setAttribute('role', 'dialog');
    offer.setAttribute('aria-label', 'Tutorial anbieten');
    offer.innerHTML = '<b>Neu hier?</b> <span>Lerne das Spiel im Rundgang kennen oder übe gleich deinen ersten Einsatz.</span>'
      + '<div class="row"><button type="button" class="primary" data-offer="go">🎓 Tutorial starten</button>'
      + '<button type="button" data-offer="no">Nein, danke</button></div>';
    offer.addEventListener('click', e => {
      const what = e.target.closest('[data-offer]')?.dataset.offer;
      if (what === 'go') start();
      else if (what === 'no') { markSeen(); closeOffer(); }
    });
    document.body.append(offer);
  }
  function closeOffer() { $('tutorialOffer')?.remove(); }

  $('tutorialStart')?.addEventListener('click', start);
  document.addEventListener('keydown', e => {
    if (!isOpen()) return;
    if (e.key === 'Escape') close();
    else if (uebung || !steps.length) return;  // in Übungen gehören die Pfeil- und Zifferntasten dem Spiel
    else if (e.key === 'ArrowRight') { e.preventDefault(); go(1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); go(-1); }
  });
  addEventListener('resize', () => { if (isOpen()) place(); });
  addEventListener('scroll', () => { if (isOpen()) place(); }, true);

  return {start, startTour, close, isOpen, maybeOffer, uebungen: {leitstelle: UEBUNG_LS, gf: UEBUNG_GF}};
})();
