const find = selector => document.querySelector(selector);
const sid = new URLSearchParams(location.search).get('sid');
const start = find('#start');
const conversation = find('#conversation');
const messages = find('#messages');
const statusLine = find('[role=status]');
const error = find('[role=alert]');
const input = find('textarea');
const browse = find('#browse');
const drop = find('#drop');
const menu = find('#menu');
const choices = find('#choices');
const countBadge = find('#count');
const nav = find('nav');
const names = new Map();
const info = new Map();
const pageCache = new Map();
const MAX_CACHED_PAGES = 20;
let previewId = sid;

function selected() {
  return [...choices.querySelectorAll('input:checked')].map(box => box.value);
}

function updateSelection() {
  const boxes = choices.querySelectorAll('input');
  const ids = [];
  for (const box of boxes) if (box.checked) ids.push(box.value);
  countBadge.textContent = ids.length + ' selected';
  for (const box of boxes) {
    box.disabled = box.value === sid || (!box.checked && ids.length >= 5);
    const index = ids.indexOf(box.value);
    box.nextSibling.textContent = (index < 0 ? '' : 'D' + (index + 1) + ' · ') + names.get(box.value);
  }
}

function showSummary(history) {
  if (!history.summary?.length) return;
  const pageCount = n => n + (n === 1 ? ' page' : ' pages');
  const card = document.createElement('details');
  card.className = 'overview';
  card.open = !history.messages.length;
  const title = document.createElement('summary');
  title.innerHTML = '<i class="bx bx-file-find" aria-hidden="true"></i> <span></span>';
  title.querySelector('span').textContent = 'Document summary · ' + pageCount(history.page_count);
  card.append(title);
  for (const {page, text} of history.summary) {
    const line = document.createElement('p');
    const button = document.createElement('button');
    button.textContent = 'Page ' + page;
    button.onclick = () => openSource(page, sid);
    line.append(button, ' ', text);
    card.append(line);
  }
  if (history.ocr_pages?.length) card.append('English OCR used on ' + pageCount(history.ocr_pages.length) + '. Check the original for accuracy.');
  messages.append(card);
}

function toggleLibrary(open) {
  menu.ariaExpanded = String(open);
  find('.workspace').classList.toggle('open', open);
  if (open) find('aside a').focus();
  else menu.focus();
}
menu.onclick = () => toggleLibrary(true);
find('.shade').onclick = () => toggleLibrary(false);
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && menu.ariaExpanded === 'true') toggleLibrary(false);
});

async function request(url, data) {
  const response = await fetch('/api/' + url, data ? {method:'POST', body:data} : {});
  if (response.status === 401) location.replace('/login');
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Please try again.');
  return result;
}

function showEmptyChat() {
  const empty = document.createElement('div');
  empty.className = 'empty-chat';
  empty.innerHTML = '<i class="bx bx-message-square-dots"></i><p></p>';
  empty.querySelector('p').textContent = find('#prompts')
    ? 'Your PDF is ready. Ask a question below.'
    : 'Your PDF is ready. Enter keywords below to find matching passages.';
  messages.append(empty);
}

function renderLibrary(nav, files) {
  const fragment = document.createDocumentFragment();
  let group;
  files.forEach((file, index) => {
    if (group !== file.file_time_frame) {
      group = file.file_time_frame;
      const heading = document.createElement('h2');
      heading.textContent = group;
      fragment.append(heading);
    }
    const link = document.createElement('a');
    link.href = '/index?sid=' + encodeURIComponent(file.src_id);
    link.style.setProperty('--i', String(Math.min(index, 10)));
    link.innerHTML = '<i class="bx bx-file"></i><span></span>';
    link.lastChild.textContent = link.title = file.file_name;
    fragment.append(link);
    if (file.src_id === sid) {
      link.setAttribute('aria-current', 'page');
      find('#filename').textContent = file.file_name;
    }
  });
  if (files.length) nav.replaceChildren(fragment);
  else nav.textContent = 'Your uploaded PDFs will appear here.';
}

function renderChoices(files) {
  const fragment = document.createDocumentFragment();
  const sorted = [...files].sort((a, b) => Number(b.src_id === sid) - Number(a.src_id === sid));
  for (const file of sorted) {
    names.set(file.src_id, file.file_name);
    const row = document.createElement('label');
    const box = document.createElement('input');
    box.type = 'checkbox';
    box.value = file.src_id;
    box.checked = file.src_id === sid;
    box.onchange = updateSelection;
    row.append(box, document.createElement('span'));
    fragment.append(row);
  }
  find('#choices').append(fragment);
}

async function loadDocument(files) {
  renderChoices(files);
  conversation.hidden = false;
  input.disabled = true;
  statusLine.textContent = 'Loading conversation…';

  const history = await request('chat-handler/get-chat-history/' + encodeURIComponent(sid));
  info.set(sid, history);
  const previous = history.messages.at(-1)?.extra_ids || [];
  for (const box of document.querySelectorAll('#choices input')) {
    if (previous.includes(box.value)) box.checked = true;
  }
  updateSelection();
  showSummary(history);

  if (history.skipped_pages?.length) {
    const warning = document.createElement('p');
    warning.className = 'scanWarning';
    warning.textContent = 'OCR could not read pages ' + history.skipped_pages.join(', ') + '. These pages are excluded from search.';
    find('#selection').after(warning);
  }

  find('#filename').title = names.get(sid) || '';
  find('#panes').hidden = view.hidden = false;
  legacy = textMode = history.text_only;
  total = history.page_count || 1;
  if (matchMedia('(min-width: 1051px)').matches) openSource(1);

  if (history.messages.length) {
    const msgFragment = document.createDocumentFragment();
    history.messages.forEach(msg => msgFragment.append(buildMessage(msg)));
    messages.append(msgFragment);
    messages.scrollTop = messages.scrollHeight;
  } else if (!messages.children.length) {
    showEmptyChat();
  }
  statusLine.textContent = '';
  input.disabled = false;
}

async function loadLibrary() {
  const nav = find('nav');
  if (sid) start.hidden = true;
  try {
    const files = await request('file-handler/get-user-old-files', new FormData());
    renderLibrary(nav, files);
    if (!sid) return;
    if (!nav.querySelector('[aria-current]')) throw new Error('Document not found.');
    await loadDocument(files);
  } catch (err) {
    conversation.hidden = true;
    start.hidden = false;
    if (!nav.children.length) nav.textContent = 'No documents available.';
    error.textContent = err.message;
  }
}


browse.onclick = event => {
  event.stopPropagation();
  find('#file').click();
};
drop.onclick = () => find('#file').click();
find('#file').onchange = event => {
  // Resetting the picker clears its live FileList. Keep the selection for validation.
  const files = Array.from(event.target.files);
  event.target.value = '';
  upload(files);
};
drop.ondragover = event => {
  event.preventDefault();
  drop.classList.add('over');
};
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove('over');
  upload(event.dataTransfer.files);
};

async function upload(files) {
  if (browse.disabled || !files.length) return;
  const file = files[0];
  if (files.length !== 1) {
    error.textContent = 'Upload one PDF at a time.';
    return;
  }
  if (!/\.pdf$/i.test(file.name)) {
    error.textContent = 'Choose a file with a .pdf extension.';
    return;
  }
  if (file.size > 10*1024*1024) {
    error.textContent = 'This PDF exceeds the 10 MB limit.';
    return;
  }
  const data = new FormData();
  data.append('file', file);
  error.textContent = '';
  browse.disabled = true;
  browse.textContent = 'Uploading…';
  drop.classList.add('uploading');
  try {
    const result = await uploadWithProgress(data);
    location.assign('/index?sid=' + encodeURIComponent(result.src_id));
  } catch (err) {
    error.textContent = err.message;
    drop.classList.remove('uploading');
    browse.disabled = false;
    browse.textContent = 'Choose PDF';
  }
}

const _mdRenderer = window.marked ? (() => {
  const renderer = new marked.Renderer();
  // Keep generated links and images inert.
  renderer.link = renderer.image = (token, title, text) => text ?? token.text ?? '';
  return renderer;
})() : null;

const workspace = find('.workspace');
const themeBtn = find('#theme');
function setTheme(dark) {
  workspace.classList.toggle('dark', dark);
  themeBtn.setAttribute('aria-pressed', String(dark));
  themeBtn.innerHTML = dark ? '<i class="bx bx-sun"></i> Light mode' : '<i class="bx bx-moon"></i> Dark mode';
}
setTheme(localStorage.getItem('theme') === 'dark');
themeBtn.onclick = () => {
  setTheme(!workspace.classList.contains('dark'));
  localStorage.setItem('theme', workspace.classList.contains('dark') ? 'dark' : 'light');
};
find('.filter input').oninput = event => {
  const term = event.target.value.trim().toLowerCase();
  let group, visible = 0;
  for (const el of nav.children) {
    if (el.classList.contains('filter-empty')) continue;
    if (el.tagName === 'H2') {
      group = el;
      group.hidden = true;
    } else {
      el.hidden = !el.textContent.toLowerCase().includes(term);
      if (!el.hidden) {
        visible++;
        if (group) group.hidden = false;
      }
    }
  }
  let empty = nav.querySelector('.filter-empty');
  if (!visible && term) {
    if (!empty) {
      empty = document.createElement('p');
      empty.className = 'filter-empty';
      empty.textContent = 'No matching documents';
      nav.append(empty);
    }
    empty.hidden = false;
  } else if (empty) {
    empty.hidden = true;
  }
};

const preview = find('#preview');
const divider = find('#divider');
const panes = find('#panes');
const previewName = find('#previewName');
const sheet = find('#sheet');
const view = find('#view');
const pageInput = find('#page');
const totalEl = find('#total');
const prevBtn = find('#prev');
const nextBtn = find('#next');
const textModeBtn = find('#textMode');
const zoomLevelEl = find('#zoomLevel');
let currentPage = 1, total = 1, zoom = 100, textMode = false, legacy = false;
let pending;

function closePreview() {
  pending?.abort();
  preview.hidden = true;
  divider.hidden = true;
  view.setAttribute('aria-expanded', 'false');
  for (const btn of messages.querySelectorAll('.citation.active')) btn.classList.remove('active');
  view.focus();
}
find('#close').onclick = closePreview;
view.onclick = () => preview.hidden ? openSource(currentPage) : closePreview();
prevBtn.onclick = () => openSource(currentPage - 1);
nextBtn.onclick = () => openSource(currentPage + 1);
pageInput.onchange = event => openSource(Math.max(1, Math.min(total, Math.trunc(+event.target.value))));
textModeBtn.onclick = () => {
  textMode = !textMode;
  openSource(currentPage);
};
function resizePage(amount) {
  zoom = amount === 0 ? 100 : Math.min(250, Math.max(60, zoom + amount));
  sheet.style.setProperty('--zoom', zoom + '%');
  zoomLevelEl.textContent = zoom + '%';
}
find('#larger').onclick = () => resizePage(20);
find('#smaller').onclick = () => resizePage(-20);
zoomLevelEl.onclick = () => resizePage(0);
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !preview.hidden && !workspace.classList.contains('open')) closePreview();
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    if (matchMedia('(max-width: 800px)').matches) toggleLibrary(true);
    find('.filter input').focus();
    return;
  }
  const tag = document.activeElement?.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA') return;
  if (!preview.hidden && event.key === 'ArrowLeft' && !prevBtn.disabled) openSource(currentPage - 1);
  if (!preview.hidden && event.key === 'ArrowRight' && !nextBtn.disabled) openSource(currentPage + 1);
});

divider.onpointerdown = event => {
  event.preventDefault();
  divider.classList.add('dragging');
  divider.setPointerCapture(event.pointerId);
  let raf = 0, lastX = event.clientX;
  const move = e => {
    lastX = e.clientX;
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const rect = panes.getBoundingClientRect();
      const pct = Math.min(70, Math.max(28, ((rect.right - lastX) / rect.width) * 100));
      panes.style.setProperty('--preview-width', pct.toFixed(1) + '%');
    });
  };
  const stop = () => {
    if (raf) cancelAnimationFrame(raf);
    divider.classList.remove('dragging');
    divider.removeEventListener('pointermove', move);
    divider.removeEventListener('pointerup', stop);
    divider.removeEventListener('pointercancel', stop);
  };
  divider.addEventListener('pointermove', move);
  divider.addEventListener('pointerup', stop);
  divider.addEventListener('pointercancel', stop);
};
divider.ondblclick = () => panes.style.removeProperty('--preview-width');

function pageControls() {
  pageInput.value = currentPage;
  pageInput.max = total;
  totalEl.textContent = '/ ' + total;
  prevBtn.disabled = currentPage <= 1;
  nextBtn.disabled = currentPage >= total;
  textModeBtn.hidden = legacy;
  textModeBtn.textContent = textMode ? 'PDF' : 'Text';
}

function cachePage(key, entry) {
  if (pageCache.has(key)) pageCache.delete(key);
  else if (pageCache.size >= MAX_CACHED_PAGES) {
    const oldestKey = pageCache.keys().next().value;
    const oldest = pageCache.get(oldestKey);
    pageCache.delete(oldestKey);
    if (oldest?.url) URL.revokeObjectURL(oldest.url);
  }
  pageCache.set(key, entry);
}

function renderSheet(entry, page) {
  if (textMode) {
    const paper = document.createElement('div');
    paper.textContent = entry.passages.join('\n\n');
    sheet.replaceChildren(paper);
    if (legacy) sheet.prepend('Text only · Re-upload for PDF preview');
  } else {
    total = entry.pageCount;
    pageControls();
    const img = new Image();
    img.alt = 'PDF page ' + page;
    img.src = entry.url;
    sheet.replaceChildren(img);
  }
  sheet.scrollTo(0, 0);
}

window.addEventListener('pagehide', () => {
  for (const entry of pageCache.values()) {
    if (entry.url) URL.revokeObjectURL(entry.url);
  }
  pageCache.clear();
});

async function openSource(page, id = previewId) {
  pending?.abort();
  pending = new AbortController();
  const {signal} = pending;
  currentPage = page;
  preview.hidden = false;
  divider.hidden = false;
  view.setAttribute('aria-expanded', 'true');
  for (const btn of messages.querySelectorAll('.citation')) {
    btn.classList.toggle('active', Number(btn.dataset.page) === page && btn.dataset.srcId === id);
  }
  if (matchMedia('(max-width: 1050px)').matches) find('#close').focus();
  try {
    if (!info.has(id)) info.set(id, await request('chat-handler/overview/' + encodeURIComponent(id)));
    if (signal.aborted) return;
    if (id !== previewId) {
      previewId = id;
      legacy = textMode = info.get(id).text_only;
      total = info.get(id).page_count;
    }
    previewName.textContent = names.get(id);
    pageControls();
    const cacheKey = `${textMode ? 'text' : 'pdf'}:${id}:${page}`;
    const cached = pageCache.get(cacheKey);
    if (cached) {
      cachePage(cacheKey, cached);
      renderSheet(cached, page);
      return;
    }
    sheet.innerHTML = '<span class="sheet-loading"><i class="bx bx-loader-alt bx-spin"></i> Loading page…</span>';
    const route = textMode ? 'chat-handler/source/' : 'file-handler/preview/';
    const response = await fetch('/api/' + route + encodeURIComponent(id) + '/' + page, {signal});
    if (response.status === 401) return location.replace('/login');
    if (!response.ok) throw new Error(textMode && response.status === 404 ? 'No text on this page.' : 'Unable to load this page.');
    const entry = textMode
      ? {passages: (await response.json()).passages}
      : {url: URL.createObjectURL(await response.blob()), pageCount: Number(response.headers.get('X-Page-Count'))};
    if (signal.aborted) {
      if (entry.url) URL.revokeObjectURL(entry.url);
      return;
    }
    cachePage(cacheKey, entry);
    renderSheet(entry, page);
  } catch (err) {
    if (!signal.aborted) sheet.textContent = err.message;
  }
}

function uploadWithProgress(data) {
  const progress = find('progress');
  progress.hidden = false;
  progress.value = 0;
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/file-handler/upload-file');
    xhr.responseType = 'json';
    xhr.upload.onprogress = e => {
      if (e.lengthComputable) progress.value = 100 * e.loaded / e.total;
    };
    xhr.upload.onload = () => {
      progress.removeAttribute('value');
      browse.textContent = 'Processing PDF…';
    };
    xhr.onload = () => {
      if (xhr.status === 401) return location.replace('/login');
      if (xhr.status === 200 && xhr.response?.src_id) resolve(xhr.response);
      else reject(new Error(xhr.response?.detail || 'Upload failed.'));
    };
    xhr.onerror = () => reject(new Error('Upload interrupted. Try again.'));
    xhr.send(data);
  }).finally(() => progress.hidden = true);
}

async function streamAnswer(query, bubble, extras) {
  const data = new URLSearchParams({query, src_id:sid, stream:true});
  for (const id of extras) data.append('extra_ids', id);
  const response = await fetch('/api/chat-handler/chat', {
    method: 'POST', body: data
  });
  if (response.status === 401) return location.replace('/login');
  if (!response.ok) throw new Error((await response.json()).detail || 'Unable to send question.');
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '', content = '', started = false;
  while (true) {
    const {done, value} = await reader.read();
    if (done) throw new Error('Answer interrupted. Please retry.');
    const lines = (buffer + value).split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.error) throw new Error(event.error);
      if (event.answer) return event.answer;
      const follow = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 90;
      content += event.delta;
      if (!started) {
        started = true;
        bubble.removeAttribute('aria-hidden');
        bubble.firstChild.className = '';
        statusLine.textContent = 'Writing answer…';
      }
      bubble.firstChild.textContent = content;
      if (follow) messages.scrollTop = messages.scrollHeight;
    }
  }
}

function setCopyLabel(button, icon, label) {
  button.innerHTML = `<i class="bx ${icon}"></i> ${label}`;
}

function buildMessage({role, content, pages = [], sources, extra_ids = []}) {
  const item = document.createElement('article');
  item.className = role;
  const body = document.createElement('div');
  body.textContent = content;
  item.append(body);
  if (role === 'user' && extra_ids.length) {
    const scope = document.createElement('small');
    scope.textContent = [sid, ...extra_ids].map((id, i) => 'D' + (i + 1) + ' · ' + names.get(id)).join(' / ');
    item.prepend(scope);
  }
  if (role === 'ai') {
    const roleLabel = document.createElement('div');
    roleLabel.className = 'msg-role';
    roleLabel.innerHTML = '<i class="bx bx-sparkles" aria-hidden="true"></i><span>DocuSense AI</span>';
    item.prepend(roleLabel);
    if (_mdRenderer) {
      body.innerHTML = marked.parse(body.innerHTML, {renderer: _mdRenderer, breaks: true});
    }
    const foot = document.createElement('div');
    foot.className = 'msg-foot';
    const citeList = sources || pages.map(page => ({page, src_id: sid}));
    if (citeList.length) {
      const citations = document.createElement('div');
      citations.className = 'citations';
      for (const {page, src_id} of citeList) {
        const button = document.createElement('button');
        button.className = 'citation';
        button.dataset.page = String(page);
        button.dataset.srcId = src_id;
        if (!preview.hidden && currentPage === page && previewId === src_id) button.classList.add('active');
        button.textContent = (sources ? 'D' + ([sid, ...extra_ids].indexOf(src_id) + 1) + ' · ' + names.get(src_id) + ' · ' : '') + 'Page ' + page;
        button.setAttribute('aria-controls', 'preview');
        citations.append(button);
      }
      foot.append(citations);
    }
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'copy-btn';
    setCopyLabel(copy, 'bx-copy', 'Copy');
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(content);
        setCopyLabel(copy, 'bx-check', 'Copied');
        setTimeout(() => setCopyLabel(copy, 'bx-copy', 'Copy'), 1600);
      } catch {
        copy.textContent = 'Select the text to copy';
      }
    };
    foot.append(copy);
    item.append(foot);
  }
  return item;
}

const scrollBtn = find('#scrollBottom');
messages.addEventListener('scroll', () => {
  const nearBottom = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 120;
  scrollBtn.hidden = nearBottom;
}, {passive: true});
messages.addEventListener('click', event => {
  const btn = event.target.closest('.citation');
  if (btn) openSource(Number(btn.dataset.page), btn.dataset.srcId);
});
scrollBtn.onclick = () => messages.scrollTo({top: messages.scrollHeight, behavior: 'smooth'});

function showMessage(msg) {
  messages.append(buildMessage(msg));
  messages.scrollTo({top: messages.scrollHeight, behavior: 'smooth'});
}

const sendBtn = input.form.querySelector('button');
sendBtn.disabled = true;
input.oninput = () => {
  input.style.height = 'auto';
  input.style.height = input.scrollHeight + 'px';
  sendBtn.disabled = input.disabled || !input.value.trim();
};
find('#prompts')?.addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button) return;
  input.value = button.textContent.trim();
  input.oninput();
  input.focus();
});
input.onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    input.form.requestSubmit();
  }
};
function showThinking() {
  const bubble = document.createElement('article');
  bubble.className = 'ai thinking';
  bubble.setAttribute('aria-hidden', 'true');
  bubble.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div>';
  messages.append(bubble);
  messages.scrollTop = messages.scrollHeight;
  return bubble;
}

input.form.onsubmit = async event => {
  event.preventDefault();
  const query = input.value.trim();
  if (!query || input.disabled) return;
  messages.querySelector('.empty-chat')?.remove();
  const extras = selected().slice(1);
  find('#selection').open = false;
  find('#choices').disabled = true;
  showMessage({role:'user', content:query, extra_ids:extras});
  input.value = '';
  input.oninput();
  input.disabled = sendBtn.disabled = true;
  statusLine.textContent = extras.length ? 'Searching selected PDFs…' : 'Searching your PDF…';
  const thinking = showThinking();
  try {
    const answer = await streamAnswer(query, thinking, extras);
    thinking.remove();
    showMessage({role:'ai', ...answer});
    statusLine.textContent = '';
  } catch (err) {
    thinking.remove();
    messages.lastElementChild.remove();
    input.value = query;
    input.oninput();
    statusLine.textContent = err.message;
  }
  input.disabled = false;
  sendBtn.disabled = !input.value.trim();
  find('#choices').disabled = false;
  input.focus();
};

loadLibrary();
