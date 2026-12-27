// Shared by all pages. Inline scripts are blocked by the Content-Security-Policy.
const navToggle = document.querySelector('.nav-toggle');

// Small screens only: opens and closes the menu under the logo.
navToggle?.addEventListener('click', () => {
    const open = document.getElementById('site-menu').classList.toggle('is-open');
    navToggle.setAttribute('aria-expanded', String(open));
});

document.querySelectorAll('form[data-confirm]').forEach((form) => {
    form.addEventListener('submit', (event) => {
        if (!window.confirm(form.dataset.confirm)) {
            event.preventDefault();
        }
    });
});
