// Input helpers for the card fields. The server repeats every check.
const cardName = document.getElementById('card_name');
const cardNo = document.getElementById('card_no');
const expDate = document.getElementById('exp_date');

cardName?.addEventListener('input', () => {
    cardName.value = cardName.value.replace(/[^\p{L}\s.'-]/gu, '');
});

cardNo?.addEventListener('input', () => {
    cardNo.value = cardNo.value.replace(/\D/g, '').slice(0, 16);
});

expDate?.addEventListener('input', () => {
    // Add the slash after two digits.
    const digits = expDate.value.replace(/\D/g, '');
    expDate.value = digits.length > 2 ? digits.slice(0, 2) + '/' + digits.slice(2) : digits;
    expDate.setCustomValidity('');
});

expDate?.addEventListener('change', () => {
    const [month, year] = expDate.value.split('/').map(Number);
    const now = new Date();
    const expired = 2000 + year < now.getFullYear()
        || (2000 + year === now.getFullYear() && month < now.getMonth() + 1);
    expDate.setCustomValidity(expDate.value !== '' && expired ? expDate.dataset.expired : '');
});

// Checkout, for customers with a saved card: the fields are needed only for another one.
const newCard = document.getElementById('new-card');
const cardSources = document.querySelectorAll('input[name="card_source"]');

function updateCardSource() {
    const useSaved = document.querySelector('input[name="card_source"]:checked').value === 'saved';
    newCard.hidden = useSaved;
    newCard.disabled = useSaved; // skips validation and is not submitted
}

if (cardSources.length > 0) {
    newCard.querySelectorAll('.field input').forEach((input) => {
        input.required = true;
    });
    cardSources.forEach((radio) => radio.addEventListener('change', updateCardSource));
    updateCardSource();
}
