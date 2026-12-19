// This component only displays server-provided data. It never calls a sports API.
export default function(component) {
  const {parentElement, data, setTriggerValue} = component;
  const root = parentElement.querySelector('.carousel');
  const games = data.games || [];
  if (!games.length) return;
  const signature = games.map(game => game.id).join('|');
  let index = Math.max(0, games.findIndex(game => game.id === data.selected));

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
    viewport.setAttribute('aria-label', 'Choose a matchup. Use left and right arrow keys.');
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
    root.append(viewport, navigation, element('p', 'sr-only announcement'));
    root.querySelector('.announcement').setAttribute('aria-live', 'polite');
  }

  const cards = [...root.querySelectorAll('.match-card')];
  function paint() {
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
      card.tabIndex = depth <= 2 ? 0 : -1;
      card.setAttribute('aria-hidden', depth > 2 ? 'true' : 'false');
      card.setAttribute('aria-current', depth === 0 ? 'true' : 'false');
    });
    root.querySelector('.previous').disabled = games.length === 1;
    root.querySelector('.next').disabled = games.length === 1;
    root.querySelector('.position').textContent = `${index + 1} of ${games.length}`;
    root.querySelector('.announcement').textContent = games[index].label;
  }
  let timer;
  let suppressClickUntil = 0;
  function choose(position) {
    const next = (position + games.length) % games.length;
    if (next === index) return;
    index = next;
    paint();
    clearTimeout(timer);
    // Coalesce fast swipes into one server update, after the focus animation starts.
    timer = setTimeout(() => setTriggerValue('selected', games[index].id), 180);
  }
  cards.forEach((card, position) => {
    card.onclick = () => {
      if (Date.now() >= suppressClickUntil) choose(position);
    };
  });
  root.querySelector('.previous').onclick = () => choose(index - 1);
  root.querySelector('.next').onclick = () => choose(index + 1);
  const viewport = root.querySelector('.viewport');
  viewport.onkeydown = event => {
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault(); choose(index + (event.key === 'ArrowRight' ? 1 : -1));
    }
  };
  let startX = null;
  viewport.onpointerdown = event => {startX = event.clientX;};
  viewport.onpointerup = event => {
    if (startX !== null && Math.abs(event.clientX - startX) > 45) {
      suppressClickUntil = Date.now() + 400;
      choose(index + (event.clientX < startX ? 1 : -1));
    }
    startX = null;
  };
  viewport.onpointercancel = () => {startX = null;};
  let lastWheel = 0;
  viewport.onwheel = event => {
    if (Math.abs(event.deltaX) > Math.abs(event.deltaY) && Math.abs(event.deltaX) > 12) {
      event.preventDefault();
      if (Date.now() - lastWheel > 300) {
        choose(index + (event.deltaX > 0 ? 1 : -1)); lastWheel = Date.now();
      }
    }
  };
  paint();
  return () => {clearTimeout(timer);};
}
