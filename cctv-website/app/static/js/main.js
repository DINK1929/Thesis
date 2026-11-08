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
});
