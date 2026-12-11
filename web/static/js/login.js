"use strict";

const form = document.querySelector("#agent-sign-in");
const identifier = form.querySelector("#identifier");
const password = form.querySelector("#password");
const toggle = form.querySelector(".password-toggle");
const submit = form.querySelector(".sign-in-button");
const buttonText = submit.querySelector(".sign-in-text");
const arrow = submit.querySelector(".sign-in-arrow");
const spinner = submit.querySelector(".sign-in-spinner");
const status = form.querySelector("#sign-in-status");
const error = form.querySelector("#sign-in-error");

toggle.hidden = false;
toggle.addEventListener("click", () => {
    const visible = password.type === "password";
    password.type = visible ? "text" : "password";
    toggle.setAttribute("aria-label", visible ? "Hide password" : "Show password");
    toggle.querySelector(".eye-open").toggleAttribute("hidden", visible);
    toggle.querySelector(".eye-closed").toggleAttribute("hidden", !visible);
});

function setLoading(loading) {
    submit.disabled = loading;
    buttonText.textContent = loading ? "Signing in…" : "Sign in to Dashboard";
    status.textContent = loading ? "Signing in…" : "";
    arrow.toggleAttribute("hidden", loading);
    spinner.hidden = !loading;
}

identifier.addEventListener("input", () => identifier.setCustomValidity(""));
form.addEventListener("submit", (event) => {
    if (!identifier.value.trim()) {
        event.preventDefault();
        identifier.setCustomValidity("Enter your email address or agent ID.");
        identifier.reportValidity();
        return;
    }
    setLoading(true);
});

window.addEventListener("pageshow", () => setLoading(false));
if (!error.hidden) error.focus();
