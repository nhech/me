// sticky header — transparent over the hero, blurred plate once the page moves.
// The open mobile sheet forces the plate on too: at scrollY 0 the header is see-through,
// and a sheet expanding into that would sit over bare page content.
const header = document.querySelector('.site-header');
const toggle = document.querySelector('.nav__toggle');
const sheet = document.getElementById('menu');

const syncHeader = () => {
  if (!header) return;
  const open = sheet && sheet.dataset.open === 'true';
  header.dataset.scrolled = String(open || window.scrollY > 8);
};

syncHeader();
window.addEventListener('scroll', syncHeader, { passive: true });

// mobile nav
if (toggle && sheet) {
  const setOpen = (open) => {
    toggle.setAttribute('aria-expanded', String(open));
    sheet.dataset.open = String(open);
    syncHeader();
  };

  toggle.addEventListener('click', () => {
    setOpen(toggle.getAttribute('aria-expanded') !== 'true');
  });

  sheet.addEventListener('click', (e) => {
    if (e.target.tagName !== 'A') return;
    setOpen(false);
  });

  // reset when we cross into desktop so the sheet never sticks open
  const desktop = window.matchMedia('(min-width: 768px)');
  desktop.addEventListener('change', (e) => {
    if (e.matches) setOpen(false);
  });
}

// reveal on scroll. CSS owns the hidden start state and gates it on prefers-reduced-motion;
// this only flips the class, so a reduced-motion visitor sees the finished layout either way.
const reveals = document.querySelectorAll('.reveal');

if (reveals.length && 'IntersectionObserver' in window) {
  // stagger is scoped to the work rows — the hero lands as one block
  document.querySelectorAll('.work__item').forEach((item, i) => {
    item.style.setProperty('--reveal-delay', `${i * 90}ms`);
  });

  const io = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add('is-in');
      io.unobserve(entry.target);
    }
  }, { rootMargin: '0px 0px -10% 0px' });

  reveals.forEach((el) => io.observe(el));
} else {
  reveals.forEach((el) => el.classList.add('is-in'));
}
