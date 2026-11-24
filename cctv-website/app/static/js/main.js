// CCTV Website Client-side Script

document.addEventListener("DOMContentLoaded", () => {
    // 1. Live Timestamp Updater for CCTV feeds and navbar
    function updateTimestamps() {
        const now = new Date();
        const formatted = now.toISOString().replace("T", " ").substring(0, 19);
        
        document.querySelectorAll(".live-timestamp").forEach(el => {
            el.textContent = formatted;
        });

        const clockEl = document.getElementById("system-clock");
        if (clockEl) {
            clockEl.textContent = now.toLocaleTimeString();
        }
    }

    updateTimestamps();
    setInterval(updateTimestamps, 1000);

    // 2. FastAPI Backend Status Check
    const backendStatusBadge = document.getElementById("backend-status-badge");
    const backendStatusText = document.getElementById("backend-status-text");

    if (backendStatusBadge && backendStatusText) {
        fetch("/api/backend-status")
            .then(res => res.json())
            .then(data => {
                if (data.connected) {
                    backendStatusBadge.className = "w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse";
                    backendStatusText.textContent = "Backend: Online";
                    backendStatusText.classList.add("text-emerald-400");
                } else {
                    backendStatusBadge.className = "w-2.5 h-2.5 rounded-full bg-amber-500";
                    backendStatusText.textContent = "Backend: Standby / Port 8000";
                    backendStatusText.classList.add("text-amber-400");
                }
            })
            .catch(() => {
                backendStatusBadge.className = "w-2.5 h-2.5 rounded-full bg-zinc-600";
                backendStatusText.textContent = "Backend: Unreachable";
                backendStatusText.classList.add("text-zinc-500");
            });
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
