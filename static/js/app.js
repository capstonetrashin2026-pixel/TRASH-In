document.addEventListener("DOMContentLoaded", () => {
    const shell = document.getElementById("appShell");
    const toggle = document.getElementById("menuToggle");

    if (shell && toggle) {
        const saved = localStorage.getItem("trashInSidebarCollapsed");
        if (saved === "true" && window.innerWidth > 760) {
            shell.classList.add("sidebar-collapsed");
            toggle.setAttribute("aria-expanded", "false");
        }

        toggle.addEventListener("click", () => {
            if (window.innerWidth <= 760) {
                shell.classList.toggle("mobile-nav-open");
                toggle.setAttribute(
                    "aria-expanded",
                    shell.classList.contains("mobile-nav-open") ? "true" : "false"
                );
            } else {
                shell.classList.toggle("sidebar-collapsed");
                const collapsed = shell.classList.contains("sidebar-collapsed");
                localStorage.setItem("trashInSidebarCollapsed", collapsed);
                toggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
            }
        });
    }

    document.querySelectorAll(".modal-backdrop.is-open").forEach(modal => {
        modal.setAttribute("aria-hidden", "false");
        document.body.classList.add("modal-open");
    });

    document.querySelectorAll(".flash-message").forEach(message => {
        window.setTimeout(() => {
            message.classList.add("flash-hide");
            window.setTimeout(() => message.remove(), 350);
        }, 6000);
    });
});

function openModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("modal-open");
}

function closeModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    if (!document.querySelector(".modal-backdrop.is-open")) {
        document.body.classList.remove("modal-open");
    }
}

document.addEventListener("click", event => {
    if (event.target.classList.contains("modal-backdrop")) {
        closeModal(event.target.id);
    }
});

document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
        document.querySelectorAll(".modal-backdrop.is-open").forEach(modal => {
            closeModal(modal.id);
        });
    }
});

function togglePassword(button) {
    const input = button.parentElement.querySelector("input");
    if (!input) return;

    const showing = input.type === "text";
    input.type = showing ? "password" : "text";
    const label = showing ? "Show password" : "Hide password";
    button.setAttribute("aria-label", label);
    button.setAttribute("title", label);
    button.classList.toggle("is-visible", !showing);

    button.innerHTML = showing
        ? `<svg class="eye-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>`
        : `<svg class="eye-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3l18 18"/><path d="M10.6 10.6a2 2 0 0 0 2.8 2.8"/><path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a15 15 0 0 1-3.1 3.9"/><path d="M6.2 6.2C3.5 8 2 12 2 12s3.6 7 10 7c1.3 0 2.5-.3 3.6-.8"/></svg>`;
}
