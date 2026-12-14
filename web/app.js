import { Chess } from 'chess.js';
import pieces from 'frishfish:pieces';

const byId = id => document.getElementById(id);
const board = byId('board');
const status = byId('status-text');
const promotion = byId('promotion');
const files = 'abcdefgh';
const pieceNames = { p: 'Пешка', n: 'Конь', b: 'Слон', r: 'Ладья', q: 'Ферзь', k: 'Король' };
const levels = {
  starter: { title: 'Новичок', skill: 0, nodes: 1800 },
  casual: { title: 'Любитель', skill: 6, nodes: 7000 },
  club: { title: 'Клубный', skill: 13, nodes: 26000 },
  master: { title: 'Мастер', skill: 20, nodes: 90000 },
};
const opposite = side => side === 'w' ? 'b' : 'w';
const colorName = side => side === 'w' ? 'Белые' : 'Чёрные';
const checked = name => document.querySelector(`input[name="${name}"]:checked`).value;

let game;
let worker;
let workerTimeout;
let ready = false;
let thinking = false;
let failed = false;
let selected = null;
let pendingPromotion = null;
let flipped = false;
let settings;

function piece(code) {
  const img = document.createElement('img');
  img.alt = '';
  img.draggable = false;
  img.src = pieces[code];
  return img;
}

for (const icon of document.querySelectorAll('[data-piece]')) {
  icon.style.backgroundImage = `url("${pieces[icon.dataset.piece]}")`;
}

function showStatus() {
  let label;
  let state;
  if (game.isCheckmate()) {
    label = game.turn() === settings.human ? 'Мат. FrishFish выиграл' : 'Мат. Вы выиграли';
    state = 'ended';
  } else if (game.isDraw()) {
    label = game.isStalemate() ? 'Пат. Ничья' : 'Ничья';
    state = 'ended';
  } else if (failed) {
    label = 'Движок не запустился. Начните новую партию';
    state = 'error';
  } else if (!ready) {
    label = 'Загрузка движка…';
    state = 'loading';
  } else if (game.turn() !== settings.human) {
    label = game.isCheck() ? 'Шах. FrishFish думает…' : 'FrishFish думает…';
    state = 'thinking';
  } else {
    label = game.isCheck() ? 'Вам шах' : 'Ваш ход';
    state = 'ready';
  }
  document.documentElement.dataset.state = state;
  if (status.textContent !== label) status.textContent = label;
}

function renderPlayer(element, color) {
  const you = color === settings.human;
  const avatar = document.createElement('span');
  avatar.className = 'avatar';
  avatar.append(piece(color + 'N'));
  const details = document.createElement('span');
  const label = document.createElement('b');
  label.textContent = you ? 'Вы' : 'FrishFish';
  const subtitle = document.createElement('small');
  subtitle.textContent = you ? colorName(color) : `${colorName(color)} · ${settings.level.title}`;
  details.append(label, subtitle);
  element.replaceChildren(avatar, details);
  if (!game.isGameOver() && game.turn() === color && ready && !failed) {
    const turn = document.createElement('span');
    turn.className = 'turn-pill';
    turn.textContent = 'Ход';
    element.append(turn);
  }
  element.dataset.color = color;
}

function renderBoard() {
  const focus = board.contains(document.activeElement) ? document.activeElement.dataset.square : null;
  const perspective = flipped ? opposite(settings.human) : settings.human;
  const squares = [];
  const moves = game.history({ verbose: true });
  const last = moves.at(-1);
  const legal = new Set(selected ? game.moves({ square: selected, verbose: true }).map(m => m.to) : []);
  for (let row = 0; row < 8; row++) {
    for (let column = 0; column < 8; column++) {
      const file = perspective === 'w' ? column : 7 - column;
      const rank = perspective === 'w' ? 8 - row : row + 1;
      const name = files[file] + rank;
      const occupant = game.get(name);
      const button = document.createElement('button');
      button.type = 'button';
      button.className = (file + rank) % 2 ? 'square dark' : 'square light';
      button.dataset.square = name;
      button.setAttribute('aria-label', occupant ? `${name}, ${pieceNames[occupant.type]}, ${colorName(occupant.color)}` : name);
      button.setAttribute('aria-pressed', String(name === selected));
      if (last && (name === last.to || name === last.from)) button.classList.add('last');
      if (selected === name) button.classList.add('selected');
      if (legal.has(name)) button.classList.add('legal', ...(occupant ? ['capture'] : []));
      if (occupant) {
        if (occupant.type === 'k' && occupant.color === game.turn() && game.isCheck()) button.classList.add('check');
        button.append(piece(occupant.color + occupant.type.toUpperCase()));
        button.draggable = occupant.color === settings.human && canMove();
      }
      if (!column || row === 7) {
        if (!column) appendCoordinate(button, 'rank', rank);
        if (row === 7) appendCoordinate(button, 'file', files[file]);
      }
      squares.push(button);
    }
  }
  board.replaceChildren(...squares);
  if (focus) board.querySelector(`[data-square="${focus}"]`)?.focus({ preventScroll: true });
  renderPlayer(byId('top-player'), opposite(perspective));
  renderPlayer(byId('bottom-player'), perspective);
  byId('flip').setAttribute('aria-pressed', String(flipped));
}

function appendCoordinate(button, type, value) {
  const coordinate = document.createElement('span');
  coordinate.className = `coord ${type}`;
  coordinate.setAttribute('aria-hidden', 'true');
  coordinate.textContent = value;
  button.append(coordinate);
}

function renderHistory() {
  const list = byId('move-list');
  const moves = game.history();
  if (!moves.length) {
    const empty = document.createElement('p');
    empty.textContent = 'Здесь появятся ходы партии';
    list.replaceChildren(empty);
  } else {
    const rows = [];
    for (let index = 0; index < moves.length; index += 2) {
      const row = document.createElement('div');
      row.className = 'move-row';
      for (const text of [`${index / 2 + 1}.`, moves[index], moves[index + 1] ?? '']) {
        const cell = document.createElement('span');
        cell.textContent = text;
        row.append(cell);
      }
      rows.push(row);
    }
    list.replaceChildren(...rows);
    list.scrollTop = list.scrollHeight;
  }
  byId('undo').disabled = moves.length < (settings.human === 'w' ? 1 : 2);
  byId('pgn').disabled = !moves.length;
}

function render() {
  showStatus();
  renderBoard();
  renderHistory();
}

function canMove() {
  return ready && !failed && !thinking && game.turn() === settings.human && !game.isGameOver();
}

function playMove(from, to, promotionPiece) {
  game.move({ from, to, promotion: promotionPiece });
  selected = null;
  render();
  requestMove();
}

function attempt(from, to) {
  const options = game.moves({ square: from, verbose: true }).filter(m => m.to === to);
  if (!options.length) return false;
  if (options.some(m => m.promotion)) {
    pendingPromotion = { from, to };
    const choices = options.map(move => {
      const button = document.createElement('button');
      button.type = 'button';
      button.setAttribute('aria-label', pieceNames[move.promotion]);
      button.append(piece(settings.human + move.promotion.toUpperCase()));
      button.addEventListener('click', () => {
        if (!pendingPromotion) return;
        pendingPromotion = null;
        promotion.close();
        playMove(from, to, move.promotion);
      });
      return button;
    });
    byId('promotion-choices').replaceChildren(...choices);
    promotion.showModal();
  } else {
    playMove(from, to);
  }
  return true;
}

promotion.addEventListener('close', () => { pendingPromotion = null; });
board.addEventListener('click', event => {
  const square = event.target.closest('.square')?.dataset.square;
  if (!square || !canMove()) return;
  if (selected && selected !== square && attempt(selected, square)) return;
  selected = selected !== square && game.get(square)?.color === settings.human ? square : null;
  renderBoard();
});
board.addEventListener('keydown', event => {
  const offsets = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -8, ArrowDown: 8 };
  const offset = offsets[event.key];
  if (!offset) return;
  const cells = [...board.children];
  const index = cells.indexOf(event.target);
  const target = index + offset;
  if (!cells[target] || (Math.abs(offset) === 1 && (index >> 3) !== (target >> 3))) return;
  event.preventDefault();
  cells[target].focus();
});
board.addEventListener('dragstart', event => {
  const tile = event.target.closest('.square');
  if (!tile?.draggable || !canMove()) return event.preventDefault();
  event.dataTransfer.setData('text/plain', tile.dataset.square);
  event.dataTransfer.effectAllowed = 'move';
});
board.addEventListener('dragover', event => {
  if (canMove() && event.target.closest('.square')) event.preventDefault();
});
board.addEventListener('drop', event => {
  event.preventDefault();
  const to = event.target.closest('.square')?.dataset.square;
  const from = event.dataTransfer.getData('text/plain');
  if (canMove() && to && /^[a-h][1-8]$/.test(from)) attempt(from, to);
});

function binaryBlob(id, type) {
  const text = atob(byId(id).textContent.trim());
  return new Blob([Uint8Array.from(text, char => char.charCodeAt(0))], { type });
}

let workerURL;
function makeWorker() {
  if (!workerURL) {
    const script = URL.createObjectURL(binaryBlob('engine-js', 'text/javascript'));
    const wasm = URL.createObjectURL(binaryBlob('engine-wasm', 'application/wasm'));
    workerURL = `${script}#${encodeURIComponent(wasm)}`;
  }
  return new Worker(workerURL);
}

function stopWorker() {
  worker?.terminate();
  worker = null;
  clearTimeout(workerTimeout);
  thinking = false;
  ready = false;
}

function engineError(current) {
  if (worker !== current) return;
  stopWorker();
  failed = true;
  render();
}

function bootWorker() {
  let current;
  try {
    current = makeWorker();
  } catch {
    engineError(worker);
    return;
  }
  worker = current;
  current.addEventListener('error', () => engineError(current));
  current.addEventListener('message', event => {
    if (worker !== current || typeof event.data !== 'string') return;
    const message = event.data.trim();
    if (message === 'uciok') {
      current.postMessage(`setoption name FrishFish Mode value ${settings.mode}`);
      current.postMessage(`setoption name Skill Level value ${settings.level.skill}`);
      current.postMessage('setoption name Hash value 16');
      current.postMessage('ucinewgame');
      current.postMessage('isready');
    } else if (message === 'readyok') {
      clearTimeout(workerTimeout);
      ready = true;
      render();
      requestMove();
    } else if (message.startsWith('bestmove ') && thinking) {
      clearTimeout(workerTimeout);
      thinking = false;
      const move = message.split(/\s+/)[1];
      try {
        game.move({ from: move.slice(0, 2), to: move.slice(2, 4), promotion: move[4] });
      } catch {
        engineError(current);
        return;
      }
      render();
    }
  });
  workerTimeout = setTimeout(() => engineError(current), 30000);
  current.postMessage('uci');
}

function requestMove() {
  if (!ready || thinking || game.turn() === settings.human || game.isGameOver()) return;
  const moves = game.history({ verbose: true }).map(m => m.from + m.to + (m.promotion ?? ''));
  const current = worker;
  thinking = true;
  showStatus();
  current.postMessage(`position startpos${moves.length ? ' moves ' + moves.join(' ') : ''}`);
  current.postMessage(`go nodes ${settings.level.nodes}`);
  workerTimeout = setTimeout(() => engineError(current), 35000);
}

function start() {
  stopWorker();
  if (promotion.open) promotion.close();
  pendingPromotion = null;
  selected = null;
  failed = false;
  const side = checked('color');
  settings = {
    human: side === 'random' ? (Math.random() < 0.5 ? 'w' : 'b') : side,
    level: levels[checked('level')],
    mode: byId('mode').value,
  };
  game = new Chess();
  render();
  bootWorker();
}

byId('mode').addEventListener('change', event => {
  byId('mode-label').textContent = event.target.selectedOptions[0].textContent;
});
byId('start').addEventListener('click', start);
byId('flip').addEventListener('click', () => {
  flipped = !flipped;
  renderBoard();
});
byId('undo').addEventListener('click', () => {
  stopWorker();
  failed = false;
  do game.undo(); while (game.turn() !== settings.human && game.history().length);
  selected = null;
  render();
  bootWorker();
});
byId('pgn').addEventListener('click', () => {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([game.pgn() + '\n'], { type: 'application/x-chess-pgn' }));
  link.download = 'frishfish.pgn';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
});

start();
