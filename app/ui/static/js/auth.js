const form = document.querySelector('form');
const error = form.querySelector('[role=alert]');
const confirmPassword = document.querySelector('#confirm-password');

if (!confirmPassword && location.search === '?registered') {
  document.querySelector('.panel p').textContent = 'Account created. Sign in to continue.';
}

for (const toggle of form.querySelectorAll('.field button')) {
  const input = toggle.previousElementSibling;
  toggle.onclick = () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    toggle.firstElementChild.className = show ? 'bx bx-show' : 'bx bx-hide';
    toggle.ariaLabel = (show ? 'Hide ' : 'Show ') + input.labels[0].textContent.toLowerCase();
  };
}

form.onsubmit = async event => {
  event.preventDefault();
  error.textContent = '';
  const data = new FormData(form);
  if (confirmPassword && confirmPassword.value !== data.get('password')) {
    error.textContent = 'Passwords do not match.';
    confirmPassword.focus();
    return;
  }
  data.delete('confirm-password');
  const button = form.querySelector('[type=submit]');
  const label = button.querySelector('span');
  const action = label.textContent;
  button.disabled = true;
  label.textContent = confirmPassword ? 'Creating account…' : 'Signing in…';
  try {
    const response = await fetch(form.action, {method: 'POST', body: data});
    const result = await response.json();
    if (response.ok) {
      location.assign(confirmPassword ? '/login?registered' : '/index');
      return;
    }
    error.textContent = typeof result.detail === 'string' ? result.detail : 'Please check your email address and password.';
  } catch {
    error.textContent = 'Unable to connect. Please try again.';
  }
  button.disabled = false;
  label.textContent = action;
};

const pitchBox = document.querySelector('.pitch > div');
const title = document.querySelector('.pitch h2');
const description = document.querySelector('.pitch p');
const slides = [
  [title.innerHTML, description.textContent],
  ['Search across<br><span>every page.</span>', 'Find matching passages in a PDF and see exactly which pages to read.'],
  ['Pick up where<br><span>you left off.</span>', 'Reopen a document to revisit your questions and continue your research.']
];
const controls = document.querySelectorAll('.slides button');
let activeSlide = 0;

function showSlide(index) {
  activeSlide = index;
  controls.forEach(control => control.ariaPressed = String(control === controls[index]));
  pitchBox.classList.remove('animating');
  void pitchBox.offsetWidth;
  title.innerHTML = slides[index][0];
  description.textContent = slides[index][1];
  pitchBox.classList.add('animating');
}

let slideTimer = setInterval(() => showSlide((activeSlide + 1) % slides.length), 6000);
controls.forEach((button, index) => {
  button.onclick = () => {
    clearInterval(slideTimer);
    showSlide(index);
  };
});
