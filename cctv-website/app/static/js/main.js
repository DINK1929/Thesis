// SmartClass OS Client-Side Controller

function toggleMobileNav() {
    const nav = document.getElementById("mobile-nav");
    if (nav) nav.classList.toggle("hidden");
}

function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const colors = {
        success: "bg-emerald-950/95 border-emerald-500/40 text-emerald-200",
        warning: "bg-amber-950/95 border-amber-500/40 text-amber-200",
        danger: "bg-rose-950/95 border-rose-500/40 text-rose-200",
        info: "bg-slate-900/95 border-blue-500/40 text-slate-100",
    };

    const toast = document.createElement("div");
    toast.className = `pointer-events-auto px-4 py-3 rounded-xl border backdrop-blur-lg shadow-2xl text-xs font-medium flex items-center gap-2.5 transform transition-all duration-300 translate-y-2 opacity-0 ${colors[type] || colors.info}`;
    toast.innerHTML = `<span class="w-2 h-2 rounded-full bg-current shrink-0"></span><span>${message}</span>`;
    container.appendChild(toast);

    requestAnimationFrame(() => {
        toast.classList.remove("translate-y-2", "opacity-0");
    });

    setTimeout(() => {
        toast.classList.add("opacity-0", "translate-y-2");
        setTimeout(() => toast.remove(), 300);
    }, 3200);
}

// Unified API actions shared across Overview, Controls, and Cameras pages
async function apiToggleLights(explicitState = null) {
    const body = explicitState === null ? {} : { is_active: explicitState };
    const res = await fetch("/api/devices/groups/lights", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
    return res.json();
}

async function apiToggleFans(explicitState = null) {
    const body = explicitState === null ? {} : { is_active: explicitState };
    const res = await fetch("/api/devices/groups/fans", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
    return res.json();
}

const DETECTION_TARGET_LABELS = {
    vaping: "Vaping",
    phone_use: "Unauthorized Phone Use",
    both: "Both (Vaping & Phone Use)",
};

const DETECTION_TARGET_SHORT = {
    vaping: "Vaping",
    phone_use: "Phone Use",
    both: "Both",
};

async function apiToggleDetection(explicitState = null, target = null) {
    const body = {};
    if (explicitState !== null) body.active = explicitState;
    if (target !== null) body.target = target;
    const res = await fetch("/api/devices/cctv/detection", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
    return res.json();
}

async function apiUpdateSchedule(payload) {
    const res = await fetch("/api/devices/schedule", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    return res.json();
}

async function apiTriggerAutoShutoffTest() {
    const res = await fetch("/api/devices/schedule/trigger-test", { method: "POST" });
    return res.json();
}

document.addEventListener("DOMContentLoaded", () => {
    function updateTimestamps() {
        const now = new Date();
        const pad = (n) => String(n).padStart(2, "0");
        const formatted = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;

        document.querySelectorAll(".live-timestamp").forEach((el) => {
            el.textContent = formatted;
        });

        const clockEl = document.getElementById("system-clock");
        if (clockEl) {
            clockEl.textContent = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
        }
    }

    updateTimestamps();
    setInterval(updateTimestamps, 1000);

    // Backend Health Indicator
    const badge = document.getElementById("backend-status-badge");
    const text = document.getElementById("backend-status-text");

    if (badge && text) {
        const checkHealth = () => {
            fetch("/api/backend-status")
                .then((res) => res.json())
                .then((data) => {
                    if (data.connected) {
                        badge.className = "w-2 h-2 rounded-full bg-emerald-400";
                        text.textContent = "API Connected";
                        text.className = "text-emerald-400";
                    } else {
                        badge.className = "w-2 h-2 rounded-full bg-amber-400";
                        text.textContent = "Local Fallback";
                        text.className = "text-amber-400";
                    }
                })
                .catch(() => {
                    badge.className = "w-2 h-2 rounded-full bg-rose-500";
                    text.textContent = "Offline";
                    text.className = "text-rose-400";
                });
        };
        checkHealth();
        setInterval(checkHealth, 15000);
    }

    // 3. AI Incidents Pending Badge Updater
    const navPendingBadge = document.getElementById("nav-pending-badge");
    function updatePendingIncidentsBadge() {
        if (!navPendingBadge) return;
        fetch("/api/incidents/stats")
            .then(res => res.json())
            .then(data => {
                const pending = data.pending || 0;
                navPendingBadge.textContent = pending;
                if (pending > 0) {
                    navPendingBadge.className = "ml-1.5 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-red-500/20 text-red-400 border border-red-500/30 animate-pulse";
                } else {
                    navPendingBadge.className = "ml-1.5 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-slate-800 text-slate-400 border border-slate-700";
                }
            })
            .catch(() => {});
    }
    updatePendingIncidentsBadge();
    setInterval(updatePendingIncidentsBadge, 10000);
});
