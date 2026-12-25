function updateRatio() {
    const montant = parseFloat(document.getElementById("montant_pret")?.value || "0");
    const revenu = parseFloat(document.getElementById("revenu_annuel")?.value || "0");
    const display = document.getElementById("ratio_display");
    if (!display) return;
    const ratio = revenu > 0 ? montant / revenu : 0;
    display.textContent = `${(ratio * 100).toFixed(2).replace(".", ",")} %`;
}

function updateLiveDateTime() {
    const dateElement = document.getElementById("live-date");
    const timeElement = document.getElementById("live-time");
    if (!dateElement || !timeElement) return;
    const now = new Date();
    dateElement.textContent = new Intl.DateTimeFormat("fr-FR", {
        day: "2-digit", month: "long", year: "numeric"
    }).format(now);
    timeElement.textContent = new Intl.DateTimeFormat("fr-FR", {
        hour: "2-digit", minute: "2-digit", second: "2-digit"
    }).format(now);
}

function renderDashboardCharts() {
    const element = document.getElementById("dashboard-data");
    if (!element || typeof Chart === "undefined") return;
    let data;
    try {
        data = JSON.parse(element.dataset.chart || "{}");
    } catch (_error) {
        return;
    }
    const baseOptions = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: "#071A3A", font: { weight: "bold" } } } }
    };
    const cartesianOptions = {
        ...baseOptions,
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
    };
    const decision = document.getElementById("decisionChart");
    if (decision) {
        new Chart(decision, {
            type: "doughnut",
            data: {
                labels: ["Crédits recommandés", "Crédits risqués"],
                datasets: [{ data: data.decisionData, backgroundColor: ["#28A745", "#DC3545"] }]
            },
            options: baseOptions
        });
    }
    const risk = document.getElementById("riskChart");
    if (risk) {
        new Chart(risk, {
            type: "bar",
            data: {
                labels: data.riskLabels,
                datasets: [{
                    label: "Évaluations",
                    data: data.riskData,
                    backgroundColor: ["#138A36", "#28A745", "#FFC107", "#F28C28", "#DC3545"],
                    borderRadius: 6
                }]
            },
            options: cartesianOptions
        });
    }
    const agents = document.getElementById("agentChart");
    if (agents) {
        new Chart(agents, {
            type: "bar",
            data: {
                labels: data.agentLabels.length ? data.agentLabels : ["Aucune donnée"],
                datasets: [{
                    label: "Évaluations",
                    data: data.agentData.length ? data.agentData : [0],
                    backgroundColor: "#0057D9",
                    borderRadius: 6
                }]
            },
            options: cartesianOptions
        });
    }
}

document.addEventListener("input", (event) => {
    if (event.target.id === "montant_pret" || event.target.id === "revenu_annuel") {
        updateRatio();
    }
});
document.addEventListener("reset", () => setTimeout(updateRatio, 0));
document.addEventListener("DOMContentLoaded", () => {
    updateRatio();
    updateLiveDateTime();
    setInterval(updateLiveDateTime, 1000);
    renderDashboardCharts();
});
