'use strict';

const byId = id => document.getElementById(id);
const data = JSON.parse(byId('content').textContent);
const modal = byId('modal');
const website = 'https://work-pill.com/shop';
let activePage = 0;
let zoomState = null;
let statusTimer;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(text, className, onClick) {
  const node = element('button', text, className);
  node.type = 'button';
  node.addEventListener('click', onClick);
  return node;
}

function image(item, className) {
  const img = element('img', undefined, className);
  img.src = item.image;
  img.alt = item.label;
  return img;
}

function tile(item, className, onClick) {
  const node = button('', className, onClick);
  const img = image(item);
  img.loading = 'lazy';
  img.alt = ''; // The visible caption labels this button.
  node.append(img, element('span', item.label, className === 'shot' ? 'cap' : ''));
  return node;
}

function showModal(title, content) {
  byId('modal-title').textContent = title;
  byId('modal-content').replaceChildren(content);
  if (!modal.open) modal.showModal();
}

function zoom(items, index) {
  const item = items[index];
  zoomState = {items, index};
  const detail = element('div');
  detail.append(image(item, 'detail-image'));
  const pager = element('div', undefined, 'pager');
  const previous = button('上一页', 'tool', () => zoom(items, index - 1));
  const next = button('下一页', 'tool', () => zoom(items, index + 1));
  previous.disabled = index === 0;
  next.disabled = index === items.length - 1;
  const count = element('span', (index + 1) + ' / ' + items.length, 'counter');
  count.setAttribute('aria-live', 'polite');
  pager.append(previous, count, next);
  detail.append(pager);
  showModal(item.label, detail);
}

function showSamples() {
  const groups = byId('groups');
  groups.hidden = false;
  groups.style.setProperty('--card-rows', String(1 + data.groups[0].pages.length));
  for (const group of data.groups) {
    const card = element('article', undefined, 'card');
    const head = element('div', undefined, 'card-head');
    const title = element('div', undefined, 'sheet-title');
    const parts = /^([ABC])\s*·\s*(.+)$/s.exec(group.title);
    if (parts) title.append(element('span', parts[1], 'letter'));
    title.append(element('h2', parts ? parts[2] : group.title));
    head.append(title, element('p', group.reason, 'reason'));
    card.append(head);
    group.pages.forEach((item, i) => card.append(tile(item, 'shot', () => zoom(group.pages, i))));
    groups.append(card);
  }
  const refs = data.references || [];
  byId('references').hidden = !refs.length;
  refs.forEach((item, i) => byId('reference-list').append(tile(item, 'ref-item', () => zoom(refs, i))));
}

function setPage(index) {
  const pages = data.pages;
  if (index < 0 || index >= pages.length) return;
  const strip = byId('film');
  strip.children[activePage]?.removeAttribute('aria-current');
  activePage = index;
  const item = pages[index];
  byId('hero').src = item.image;
  byId('hero').alt = item.label;
  byId('slide-name').textContent = item.label;
  byId('counter').textContent = (index + 1) + ' / ' + pages.length;
  byId('previous').disabled = index === 0;
  byId('next').disabled = index === pages.length - 1;
  const current = strip.children[index];
  current.setAttribute('aria-current', 'page');
  const stripBounds = strip.getBoundingClientRect();
  const bounds = current.getBoundingClientRect();
  if (bounds.left < stripBounds.left) strip.scrollLeft += bounds.left - stripBounds.left;
  if (bounds.right > stripBounds.right) strip.scrollLeft += bounds.right - stripBounds.right;
}

function showDirectory() {
  const grid = element('div', undefined, 'grid-pages');
  data.pages.forEach((item, i) => {
    const thumb = tile(item, 'thumb', () => { modal.close(); setPage(i); });
    if (i === activePage) thumb.setAttribute('aria-current', 'page');
    grid.append(thumb);
  });
  showModal('页面目录 · 共 ' + data.pages.length + ' 页', grid);
}

function showDeck() {
  byId('deck').hidden = false;
  const files = byId('files');
  files.hidden = false;
  byId('catalog-button').onclick = showDirectory;
  for (const file of data.files) {
    const link = element('a', file.label, 'tool');
    link.href = file.url;
    link.download = file.name;
    if (file.name.toLowerCase().endsWith('.pptx')) link.classList.add('primary');
    files.append(link);
  }
  data.pages.forEach((item, i) => byId('film').append(tile(item, 'thumb', () => setPage(i))));
  byId('expand').onclick = () => zoom(data.pages, activePage);
  byId('previous').onclick = () => setPage(activePage - 1);
  byId('next').onclick = () => setPage(activePage + 1);
  setPage(0);
}

function offerWebsiteAddress() {
  const content = element('div', undefined, 'url-fallback');
  const url = element('input');
  url.readOnly = true;
  url.value = website;
  url.setAttribute('aria-label', '官网地址');
  const copy = button('复制网址', 'tool', async () => {
    try {
      await navigator.clipboard.writeText(website);
      copy.textContent = '已复制';
    } catch {
      url.focus();
      url.select();
      copy.textContent = '已选中，可手动复制';
    }
  });
  content.append(element('p', '请复制网址，在本机默认浏览器中打开。'), url, copy);
  showModal('在本机浏览器打开官网', content);
}

async function openWebsite() {
  const key = document.querySelector('meta[name="workpill-view"]').content;
  if (!key) return offerWebsiteAddress();
  const trigger = byId('website');
  trigger.disabled = true;
  try {
    const result = await fetch('/open-website', {method: 'POST', headers: {'X-Workpill-View': key}});
    if (result.status !== 204) throw new Error('Launcher unavailable');
    byId('status').textContent = '已请求用本机默认浏览器打开官网';
    clearTimeout(statusTimer);
    statusTimer = setTimeout(() => { byId('status').textContent = ''; }, 2600);
  } catch {
    offerWebsiteAddress();
  } finally {
    trigger.disabled = false;
  }
}

document.title = data.title;
const heading = data.groups ? '排版样稿' : '成稿预览';
byId('project').textContent = data.title.replace(/\s*·\s*(?:排版样稿|代表页|成稿预览)\s*$/, '') || data.title;
byId('heading').textContent = heading;
byId('note').textContent = data.note;
byId('website').onclick = openWebsite;
byId('close').onclick = () => modal.close();
modal.addEventListener('close', () => { zoomState = null; });
document.addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.target.tagName === 'INPUT') return;
  const delta = {ArrowLeft: -1, ArrowRight: 1}[event.key];
  if (!delta) return;
  if (modal.open) {
    if (!zoomState) return;
    event.preventDefault();
    const index = zoomState.index + delta;
    if (index >= 0 && index < zoomState.items.length) zoom(zoomState.items, index);
  } else if (data.pages) {
    event.preventDefault();
    setPage(activePage + delta);
  }
});
if (data.groups) showSamples();
else showDeck();
