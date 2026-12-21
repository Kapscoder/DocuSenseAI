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
loadLibrary();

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
  browse.textContent = 'Processing PDF…';
  drop.classList.add('uploading');
  try {
    const result = await request('file-handler/upload-file', data);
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

async function openSource(page) {
  const dialog = find('#source');
  const body = dialog.querySelector('section');
  find('#source-title').textContent = 'Page ' + page + ' · Extracted text';
  body.textContent = 'Loading…';
  dialog.showModal();
  const current = Symbol();
  dialog.current = current;
  try {
    const result = await request('chat-handler/source/' + encodeURIComponent(sid) + '/' + page);
    if (dialog.current === current) body.textContent = result.passages.join('\n\n');
  } catch (err) {
    if (dialog.current === current) body.textContent = err.message;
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
      button.setAttribute('aria-haspopup', 'dialog');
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
    const answer = await request('chat-handler/chat', new URLSearchParams({query, src_id:sid}));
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
