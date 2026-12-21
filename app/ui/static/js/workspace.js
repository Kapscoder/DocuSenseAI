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

async function loadLibrary() {
  const nav = find('nav');
  if (sid) start.hidden = true;
  try {
    const files = await request('file-handler/get-user-old-files', new FormData());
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
    if (!sid) return;
    if (!nav.querySelector('[aria-current]')) throw new Error('Document not found.');
    conversation.hidden = false;
    input.disabled = true;
    statusLine.textContent = 'Loading conversation…';
    const history = await request('chat-handler/get-chat-history/' + encodeURIComponent(sid));
    find('#panes').hidden = view.hidden = false;
    legacy = textMode = history.text_only;
    total = history.page_count || 1;
    if (matchMedia('(min-width: 1051px)').matches) openSource(1);
    if (history.messages.length) {
      const msgFragment = document.createDocumentFragment();
      history.messages.forEach(msg => msgFragment.append(buildMessage(msg)));
      messages.append(msgFragment);
      messages.scrollTop = messages.scrollHeight;
    } else {
      messages.textContent = find('#prompts') ? 'Your PDF is ready. Ask a question below.' : 'Your PDF is ready. Enter keywords below to find matching passages.';
    }
    statusLine.textContent = '';
    input.disabled = false;
  } catch (err) {
    conversation.hidden = true;
    start.hidden = false;
    if (!nav.children.length) nav.textContent = 'No documents available.';
    error.textContent = err.message;
  }
}


browse.onclick = () => find('#file').click();
find('#file').onchange = event => upload(event.target.files);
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
  const data = new FormData();
  data.append('file', file);
  find('#file').value = '';
  if (files.length !== 1 || !/\.pdf$/i.test(file.name) || file.size > 10*1024*1024) {
    error.textContent = 'Choose one PDF up to 10 MB.';
    return;
  }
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
function setTheme(dark) {
  workspace.classList.toggle('dark', dark);
  find('#theme').innerHTML = dark ? '<i class="bx bx-sun"></i> Light mode' : '<i class="bx bx-moon"></i> Dark mode';
}
setTheme(localStorage.getItem('theme') === 'dark');
find('#theme').onclick = () => {
  setTheme(!workspace.classList.contains('dark'));
  localStorage.setItem('theme', workspace.classList.contains('dark') ? 'dark' : 'light');
};
find('.filter input').oninput = event => {
  const term = event.target.value.trim().toLowerCase();
  let group;
  for (const el of find('nav').children) {
    if (el.tagName === 'H2') {
      group = el;
      group.hidden = true;
    } else {
      el.hidden = !el.textContent.toLowerCase().includes(term);
      if (!el.hidden) group.hidden = false;
    }
  }
};

const preview = find('#preview');
const sheet = find('#sheet');
const view = find('#view');
let currentPage = 1, total = 1, zoom = 100, textMode = false, legacy = false;
let pending, imageUrl;

function closePreview() {
  pending?.abort();
  preview.hidden = true;
  view.setAttribute('aria-expanded', 'false');
  view.focus();
}
find('#close').onclick = closePreview;
view.onclick = () => preview.hidden ? openSource(currentPage) : closePreview();
find('#prev').onclick = () => openSource(currentPage - 1);
find('#next').onclick = () => openSource(currentPage + 1);
find('#page').onchange = event => openSource(Math.max(1, Math.min(total, Math.trunc(+event.target.value))));
find('#textMode').onclick = () => {
  textMode = !textMode;
  openSource(currentPage);
};
function resizePage(amount) {
  zoom = Math.min(250, Math.max(60, zoom + amount));
  sheet.style.setProperty('--zoom', zoom + '%');
}
find('#larger').onclick = () => resizePage(20);
find('#smaller').onclick = () => resizePage(-20);
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !preview.hidden && !workspace.classList.contains('open')) closePreview();
});

function pageControls() {
  find('#page').value = currentPage;
  find('#page').max = total;
  find('#total').textContent = '/ ' + total;
  find('#prev').disabled = currentPage <= 1;
  find('#next').disabled = currentPage >= total;
  find('#textMode').hidden = legacy;
  find('#textMode').textContent = textMode ? 'PDF' : 'Text';
}

async function openSource(page) {
  pending?.abort();
  pending = new AbortController();
  const {signal} = pending;
  currentPage = page;
  preview.hidden = false;
  view.setAttribute('aria-expanded', 'true');
  if (matchMedia('(max-width: 1050px)').matches) find('#close').focus();
  pageControls();
  URL.revokeObjectURL(imageUrl);
  sheet.textContent = 'Loading page…';
  const route = textMode ? 'chat-handler/source/' : 'file-handler/preview/';
  try {
    const response = await fetch('/api/' + route + encodeURIComponent(sid) + '/' + page, {signal});
    if (response.status === 401) return location.replace('/login');
    if (!response.ok) throw new Error(textMode && response.status === 404 ? 'No text on this page.' : 'Unable to load this page.');
    if (textMode) {
      const data = await response.json();
      if (signal.aborted) return;
      const paper = document.createElement('div');
      paper.textContent = data.passages.join('\n\n');
      sheet.replaceChildren(paper);
      if (legacy) sheet.prepend('Text only · Re-upload for PDF preview');
    } else {
      const blob = await response.blob();
      if (signal.aborted) return;
      total = Number(response.headers.get('X-Page-Count'));
      pageControls();
      const img = new Image();
      img.alt = 'PDF page ' + page;
      img.src = imageUrl = URL.createObjectURL(blob);
      sheet.replaceChildren(img);
    }
    sheet.scrollTo(0, 0);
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

async function streamAnswer(query, bubble) {
  const response = await fetch('/api/chat-handler/chat', {
    method: 'POST', body: new URLSearchParams({query, src_id:sid, stream:true})
  });
  if (response.status === 401) return location.replace('/login');
  if (!response.ok) throw new Error((await response.json()).detail || 'Unable to send question.');
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '', content = '';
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
      bubble.removeAttribute('aria-hidden');
      bubble.firstChild.className = '';
      bubble.firstChild.textContent = content;
      statusLine.textContent = 'Writing answer…';
      if (follow) messages.scrollTop = messages.scrollHeight;
    }
  }
}

function buildMessage({role, content, pages = []}) {
  const item = document.createElement('article');
  item.className = role;
  const body = document.createElement('div');
  body.textContent = content;
  item.append(body);
  if (role === 'ai') {
    if (_mdRenderer) {
      body.innerHTML = marked.parse(body.innerHTML, {renderer: _mdRenderer, breaks: true});
    }
    for (const page of pages) {
      const button = document.createElement('button');
      button.className = 'citation';
      button.textContent = 'Page ' + page;
      button.setAttribute('aria-controls', 'preview');
      button.onclick = () => openSource(page);
      item.append(button);
    }
    const copy = document.createElement('button');
    copy.innerHTML = '<i class="bx bx-copy"></i> Copy';
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(content);
        copy.textContent = 'Copied';
      } catch {
        copy.textContent = 'Select the text to copy';
      }
    };
    item.append(copy);
  }
  return item;
}

function showMessage(msg) {
  messages.append(buildMessage(msg));
  messages.scrollTop = messages.scrollHeight;
}

input.oninput = () => {
  input.style.height = 'auto';
  input.style.height = input.scrollHeight + 'px';
};
for (const button of document.querySelectorAll('#prompts button')) {
  button.onclick = () => {
    input.value = button.textContent;
    input.oninput();
    input.focus();
  };
}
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
  if (!messages.children.length) messages.replaceChildren();
  showMessage({role:'user', content:query});
  input.value = '';
  input.oninput();
  input.disabled = input.form.querySelector('button').disabled = true;
  statusLine.textContent = 'Searching your PDF…';
  const thinking = showThinking();
  try {
    const answer = await streamAnswer(query, thinking);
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
  input.disabled = input.form.querySelector('button').disabled = false;
  input.focus();
};

loadLibrary();
