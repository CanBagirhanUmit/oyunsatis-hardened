// Suggestions under the search box in the header. Everything from the server is
// added as text or as an attribute, never as HTML.
const searchForm = document.querySelector('.site-search');
const searchInput = searchForm.querySelector('input');
const suggestions = document.getElementById('search-suggestions');
const typingPause = 200;
let searchTimer;
let searchRequest;
let active = -1;

function closeSuggestions() {
    clearTimeout(searchTimer);
    searchRequest?.abort();
    suggestions.hidden = true;
    searchInput.setAttribute('aria-expanded', 'false');
    setActive(-1);
}

/** Highlights one suggestion; -1 goes back to the text box. */
function setActive(index) {
    active = index;
    searchInput.removeAttribute('aria-activedescendant');
    suggestions.querySelectorAll('.suggestion').forEach((link, i) => {
        link.setAttribute('aria-selected', String(i === index));
        if (i === index) {
            searchInput.setAttribute('aria-activedescendant', link.id);
            link.scrollIntoView({ block: 'nearest' });
        }
    });
}

function textElement(className, text) {
    const element = document.createElement('span');
    element.className = className;
    element.textContent = text;
    return element;
}

function createSuggestion(game, index) {
    const link = document.createElement('a');
    link.className = 'suggestion';
    link.id = `suggestion-${index}`;
    link.href = game.url;
    link.tabIndex = -1;
    link.setAttribute('role', 'option');

    const cover = document.createElement('img');
    cover.src = game.image;
    cover.alt = '';
    cover.width = 42;
    cover.height = 56;

    link.append(cover, textElement('suggestion-name', game.name), textElement('suggestion-price', `₺${game.price}`));
    return link;
}

async function suggest() {
    const query = searchInput.value.trim();
    searchRequest?.abort();
    if (query === '') {
        closeSuggestions();
        return;
    }
    searchRequest = new AbortController();
    const { signal } = searchRequest;
    try {
        const response = await fetch(`search_suggest.php?q=${encodeURIComponent(query)}`, { signal });
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }
        const games = await response.json();
        if (signal.aborted) {
            return;
        }
        suggestions.replaceChildren(...(games.length > 0
            ? games.map(createSuggestion)
            : [textElement('suggestion-empty', suggestions.dataset.empty)]));
        suggestions.hidden = false;
        searchInput.setAttribute('aria-expanded', 'true');
        setActive(-1);
    } catch {
        // Newer text replaced this request, or the server failed. The form itself
        // still searches, so there is nothing to report.
        if (!signal.aborted) {
            closeSuggestions();
        }
    }
}

searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(suggest, typingPause);
});

searchInput.addEventListener('keydown', (event) => {
    if (event.key === 'Tab') {
        closeSuggestions();
    }
    if (suggestions.hidden) {
        return;
    }
    const links = suggestions.querySelectorAll('.suggestion');
    if (event.key === 'Escape') {
        event.preventDefault(); // keep the text; a second Escape clears it
        closeSuggestions();
    } else if (event.key === 'Enter' && active >= 0) {
        event.preventDefault();
        links[active].click();
    } else if (event.key === 'ArrowDown') {
        event.preventDefault();
        setActive(active + 1 < links.length ? active + 1 : -1);
    } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        setActive(active >= 0 ? active - 1 : links.length - 1);
    }
});

searchForm.addEventListener('submit', closeSuggestions);

document.addEventListener('pointerdown', (event) => {
    if (!searchForm.contains(event.target)) {
        closeSuggestions();
    }
});
