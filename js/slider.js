// Home page game slider. Without this script it is still a scrollable row.
const slider = document.querySelector('.slider');
const pause = 4000;
let timer;

/** Moves by whole cards, and wraps around at either end. */
function slide(direction) {
    const card = slider.querySelector('.game');
    if (card === null) {
        return;
    }
    const end = slider.scrollWidth - slider.clientWidth;
    const step = card.offsetWidth + parseFloat(getComputedStyle(slider).columnGap);
    let left = slider.scrollLeft + direction * step;
    if (direction > 0 && slider.scrollLeft >= end - 2) {
        left = 0;
    } else if (direction < 0 && slider.scrollLeft <= 2) {
        left = end;
    }
    slider.scrollTo({ left, behavior: reducedMotion.matches ? 'auto' : 'smooth' });
}

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

function start() {
    stop();
    if (!reducedMotion.matches) {
        timer = setInterval(() => slide(1), pause);
    }
}

function stop() {
    clearInterval(timer);
}

document.querySelectorAll('[data-slide]').forEach((button) => {
    button.addEventListener('click', () => slide(Number(button.dataset.slide)));
});

// Never move while someone is reading, using or tabbing through the row.
const showcase = slider.closest('.showcase');
showcase.addEventListener('mouseenter', stop);
showcase.addEventListener('mouseleave', start);
showcase.addEventListener('focusin', stop);
showcase.addEventListener('focusout', start);
start();
