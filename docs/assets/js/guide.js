const menu = document.querySelector('aside');
const toggle = document.querySelector('#chapters');
const languages = document.querySelector('#locales');
const mobile = matchMedia('(max-width: 800px)');
const links = [...document.querySelectorAll('#contents a')];
const chapters = links.map(link => document.querySelector(link.hash));

function showMenu(open) {
  toggle.setAttribute('aria-expanded', String(open));
}

function resizeMenu() {
  toggle.disabled = !mobile.matches;
  showMenu(!mobile.matches);
}

menu.classList.add('interactive');
resizeMenu();
mobile.addEventListener('change', resizeMenu);
toggle.addEventListener('click', () => showMenu(toggle.getAttribute('aria-expanded') !== 'true'));
document.addEventListener('click', event => {
  if (!languages.contains(event.target)) languages.open = false;
  if (mobile.matches && !toggle.contains(event.target)) showMenu(false);
});
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  if (languages.open) {
    languages.open = false;
    languages.querySelector('summary').focus();
  } else if (mobile.matches && toggle.getAttribute('aria-expanded') === 'true') {
    showMenu(false);
    toggle.focus();
  }
});

// Allow a troubleshooting link to reopen a collapsed answer, even on a repeat click.
function follow(hash) {
  const target = document.getElementById(hash.slice(1));
  if (target instanceof HTMLDetailsElement) target.open = true;
}
document.addEventListener('click', event => {
  const link = event.target.closest('a[href^="#"]');
  if (link) follow(link.hash);
});
follow(location.hash);
window.addEventListener('hashchange', () => follow(location.hash));

let current;
function updateChapter() {
  const offset = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) + 12;
  let index = 0;
  chapters.forEach((section, i) => {
    if (section.getBoundingClientRect().top <= offset) index = i;
  });
  if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2) index = links.length - 1;
  if (current === index) return;
  links[current]?.removeAttribute('aria-current');
  links[index].setAttribute('aria-current', 'location');
  current = index;
}
window.addEventListener('scroll', updateChapter, {passive: true});
window.addEventListener('resize', updateChapter);
updateChapter();

const api = document.querySelector('#api');
const copyButton = document.querySelector('#copy-button').content.firstElementChild;
for (const code of api.querySelectorAll('code[data-copy]')) {
  const button = copyButton.cloneNode(true);
  button.setAttribute('aria-label', code.dataset.copy + ' ' + code.textContent);
  const label = button.querySelector('span');
  const initial = label.textContent;
  let timer;
  code.after(button);
  button.addEventListener('click', async () => {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(code.textContent);
      label.textContent = api.dataset.copied;
    } catch {
      window.getSelection().selectAllChildren(code);
      label.textContent = api.dataset.select;
    }
    timer = setTimeout(() => { label.textContent = initial; }, 2500);
  });
}
