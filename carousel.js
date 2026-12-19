// This component only displays server-provided data. It never calls a sports API.
export default function(component) {
  const {parentElement, data, setTriggerValue} = component;
  const root = parentElement.querySelector('.carousel');
  const games = data.games || [];
  if (!games.length) return;
  const signature = games.map(game => game.id).join('|');
  const selectedIndex = Math.max(0, games.findIndex(game => game.id === data.selected));
  const selectionChanged = root.dataset.selected !== data.selected;
  let index = root.dataset.signature === signature && !selectionChanged
    ? Number(root.dataset.focus || selectedIndex) : selectedIndex;
  root.dataset.selected = data.selected;

  function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function logo(source, team) {
    if (!source || !source.startsWith('data:image/')) return element('span', 'monogram', team);
    const image = element('img', 'logo');
    image.src = source;
    image.alt = team + ' logo';
    image.draggable = false;
    return image;
  }

  if (root.dataset.signature !== signature) {
    root.replaceChildren();
    root.dataset.signature = signature;
    const viewport = element('div', 'viewport');
    viewport.tabIndex = 0;
    viewport.setAttribute('aria-label', 'Browse matchups with left and right arrows. Press Enter to view the focused game.');
    games.forEach((game, position) => {
      const card = element('button', 'match-card');
      card.type = 'button';
      card.dataset.index = position;
      card.setAttribute('aria-label', game.label);
      card.style.setProperty('--away', game.away_color);
      card.style.setProperty('--home', game.home_color);
      card.append(element('span', 'status', game.status));
      const logos = element('div', 'logos');
      logos.append(logo(game.away_logo, game.away), element('span', 'at', '@'), logo(game.home_logo, game.home));
      card.append(logos);
      const clubs = element('div', 'clubs');
      [[game.away, game.away_record], [game.home, game.home_record]].forEach(([name, record]) => {
        const club = element('div', 'club', name);
        club.append(element('small', '', record));
        clubs.append(club);
      });
      card.append(clubs, element('span', 'kickoff', game.kickoff));
      viewport.append(card);
    });
    const navigation = element('div', 'navigation');
    const previous = element('button', 'nav-button previous', '‹');
    previous.setAttribute('aria-label', 'Previous matchup');
    const next = element('button', 'nav-button next', '›');
    next.setAttribute('aria-label', 'Next matchup');
    navigation.append(previous, element('span', 'position'), next);
    const selection = element('div', 'selection');
    const view = element('button', 'view-button', 'View matchup');
    view.type = 'button';
    selection.append(element('span', 'focused-game'), view);
    root.append(viewport, navigation, selection,
      element('p', 'browse-hint', 'Scroll or swipe to browse · click a card to view its forecast'),
      element('p', 'sr-only announcement'));
    root.querySelector('.announcement').setAttribute('aria-live', 'polite');
  }

  const cards = [...root.querySelectorAll('.match-card')];
  function paint() {
    root.dataset.focus = index;
    cards.forEach((card, position) => {
      const half = Math.floor(games.length / 2);
      const distance = ((position - index + half + games.length) % games.length) - half;
      const depth = Math.abs(distance);
      const game = games[position];
      card.setAttribute('aria-label', game.label);
      card.querySelector('.status').textContent = game.status;
      card.querySelector('.kickoff').textContent = game.kickoff;
      const records = card.querySelectorAll('.clubs small');
      records[0].textContent = game.away_record;
      records[1].textContent = game.home_record;
      const photoKey = (game.away_logo || '') + '|' + (game.home_logo || '');
      if (card.dataset.photos !== photoKey) {
        card.querySelector('.logos').replaceChildren(logo(game.away_logo, game.away), element('span', 'at', '@'), logo(game.home_logo, game.home));
        card.dataset.photos = photoKey;
      }
      card.style.setProperty('--offset', distance);
      card.style.setProperty('--scale', depth === 0 ? 1.16 : depth === 1 ? 1.02 : .85);
      card.style.setProperty('--opacity', depth === 0 ? 1 : depth === 1 ? .9 : depth === 2 ? .38 : 0);
      card.style.setProperty('--layer', 10 - Math.min(depth, 10));
      card.style.pointerEvents = depth <= 2 ? 'auto' : 'none';
      card.classList.toggle('center', depth === 0);
      card.classList.toggle('selected', game.id === data.selected);
      card.tabIndex = depth <= 2 ? 0 : -1;
      card.setAttribute('aria-hidden', depth > 2 ? 'true' : 'false');
      card.setAttribute('aria-current', game.id === data.selected ? 'true' : 'false');
    });
    root.querySelector('.previous').disabled = games.length === 1;
    root.querySelector('.next').disabled = games.length === 1;
    root.querySelector('.position').textContent = `${index + 1} of ${games.length}`;
    const focused = games[index];
    const isSelected = focused.id === data.selected;
    root.querySelector('.focused-game').textContent = `${focused.away} @ ${focused.home}`;
    const view = root.querySelector('.view-button');
    view.textContent = isSelected ? 'Viewing this game' : 'View matchup';
    view.disabled = isSelected;
    root.querySelector('.announcement').textContent = games[index].label;
  }
  let suppressClickUntil = 0;
  function browse(position) {
    const next = (position + games.length) % games.length;
    if (next === index) return;
    index = next;
    paint();
  }
  function select(position) {
    browse(position);
    if (games[index].id === data.selected) return;
    root.querySelector('.view-button').textContent = 'Opening matchup…';
    // Browsing never signals Python. Only an explicit choice loads a forecast.
    setTriggerValue('selected', games[index].id);
  }
  cards.forEach((card, position) => {
    card.onclick = () => {
      if (Date.now() >= suppressClickUntil) select(position);
    };
  });
  root.querySelector('.previous').onclick = () => browse(index - 1);
  root.querySelector('.next').onclick = () => browse(index + 1);
  root.querySelector('.view-button').onclick = () => select(index);
  const viewport = root.querySelector('.viewport');
  viewport.onkeydown = event => {
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault(); browse(index + (event.key === 'ArrowRight' ? 1 : -1));
    } else if (event.key === 'Enter' && event.target === viewport) {
      event.preventDefault(); select(index);
    }
  };
  let start = null;
  viewport.onpointerdown = event => {start = {x: event.clientX, y: event.clientY};};
  viewport.onpointerup = event => {
    if (start && Math.abs(event.clientX - start.x) > 45 &&
        Math.abs(event.clientX - start.x) > Math.abs(event.clientY - start.y) * 1.2) {
      suppressClickUntil = Date.now() + 400;
      browse(index + (event.clientX < start.x ? 1 : -1));
    }
    start = null;
  };
  viewport.onpointercancel = () => {start = null;};
  let lastWheel = 0;
  let lastStep = 0;
  let wheelDistance = 0;
  viewport.onwheel = event => {
    if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
      event.preventDefault();
      const now = Date.now();
      if (now - lastWheel > 180 || Math.sign(wheelDistance) !== Math.sign(event.deltaX)) wheelDistance = 0;
      const units = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? viewport.clientWidth : 1;
      wheelDistance += event.deltaX * units;
      lastWheel = now;
      if (Math.abs(wheelDistance) >= 35 && now - lastStep >= 180) {
        browse(index + (wheelDistance > 0 ? 1 : -1));
        lastStep = now;
        wheelDistance = 0;
      }
    }
  };
  paint();
}
