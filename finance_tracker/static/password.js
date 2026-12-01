// the Show / Hide button in every password field (see password_field in _forms.html)
function showPassword(button, show) {
    const input = document.getElementById(button.getAttribute("aria-controls"));
    const word = show ? "Hide" : "Show";
    input.type = show ? "text" : "password";
    button.textContent = word;
    // screen readers hear which field it is, e.g. "Show new password"
    button.setAttribute("aria-label", word + " " + button.dataset.label);
}

const passwordToggles = document.querySelectorAll(".password-toggle");

function hideAllPasswords() {
    for (let i = 0; i < passwordToggles.length; i++) {
        showPassword(passwordToggles[i], false);
    }
}

for (let i = 0; i < passwordToggles.length; i++) {
    const button = passwordToggles[i];
    button.hidden = false;
    button.addEventListener("click", function () {
        showPassword(button, button.textContent === "Show");
    });
    // hidden again before it is sent, or the browser could remember it like normal text
    button.form.addEventListener("submit", hideAllPasswords);
}

// and when the page is left, so the back button never shows a password
window.addEventListener("pagehide", hideAllPasswords);
