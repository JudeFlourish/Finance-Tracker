// charts on the expenses page and the dashboard
// chartData is created in the page template from the python data

// default colors so the text is visible on dark background
Chart.defaults.color = "#cbd5e1";
Chart.defaults.borderColor = "#1e293b";

const pieCanvas = document.getElementById("pieChart");
const barCanvas = document.getElementById("barChart");

// canvas is not on the page when there are no expenses
if (pieCanvas) {
    new Chart(pieCanvas, {
        type: "pie",
        data: {
            labels: chartData.pie_labels,
            datasets: [{
                data: chartData.pie_values,
                backgroundColor: chartData.pie_colors,
                borderColor: "#ffffff",
                borderWidth: 1
            }]
        },
        options: {
            maintainAspectRatio: false
        }
    });
}

if (barCanvas) {
    new Chart(barCanvas, {
        type: "bar",
        data: {
            labels: chartData.bar_labels,
            datasets: [{
                label: "Total",
                data: chartData.bar_values,
                backgroundColor: "rgba(56, 152, 214, 0.55)",
                borderColor: "#3898d6",
                borderWidth: 1
            }]
        },
        options: {
            maintainAspectRatio: false,
            scales: {
                y: { beginAtZero: true }
            }
        }
    });
}

// ---------- forecast (dashboard, current month only) ----------

const SPENDING = "#f87171";
const INCOME = "#4ade80";
const MODEL = "#fbbf24";

const forecastLine = document.getElementById("forecastLineChart");
const forecastCategories = document.getElementById("forecastCategoryChart");

function money(value) {
    return "$" + Number(value).toFixed(2);
}

const moneyTooltip = {
    callbacks: {
        label: (item) => item.dataset.label + ": " + money(item.raw)
    }
};

if (forecastLine) {
    // solid lines: what really happened; dashed: the forecast for this month
    const datasets = [
        { label: "Spending", data: forecastChart.spending, borderColor: SPENDING, backgroundColor: SPENDING },
        { label: "Spending forecast", data: forecastChart.spending_forecast, borderColor: SPENDING,
          backgroundColor: SPENDING, borderDash: [6, 4], pointStyle: "rectRot", pointRadius: 6 },
        { label: "Income", data: forecastChart.income, borderColor: INCOME, backgroundColor: INCOME },
        { label: "Income forecast", data: forecastChart.income_forecast, borderColor: INCOME,
          backgroundColor: INCOME, borderDash: [6, 4], pointStyle: "rectRot", pointRadius: 6 }
    ];
    if (forecastChart.model_on_past_months.length) {
        // how close the model was on months it had not seen
        datasets.push({ label: "Model's forecast of past months", data: forecastChart.model_on_past_months,
                        borderColor: MODEL, backgroundColor: MODEL, borderDash: [2, 3], pointRadius: 2 });
    }
    new Chart(forecastLine, {
        type: "line",
        data: { labels: forecastChart.months, datasets: datasets },
        options: {
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: { tooltip: moneyTooltip, legend: { labels: { usePointStyle: true } } },
            scales: { y: { beginAtZero: true, ticks: { callback: (value) => "$" + value } } }
        }
    });
}

if (forecastCategories) {
    new Chart(forecastCategories, {
        data: {
            labels: forecastChart.categories,
            datasets: [
                { type: "bar", label: "So far", data: forecastChart.so_far, backgroundColor: "rgba(56, 152, 214, 0.8)" },
                { type: "bar", label: "Expected", data: forecastChart.expected,
                  backgroundColor: "rgba(56, 152, 214, 0.3)", borderColor: "#3898d6", borderWidth: 1 },
                // a mark at the budget; categories without one have none
                { type: "line", label: "Budget", data: forecastChart.budgets, borderColor: SPENDING,
                  backgroundColor: SPENDING, showLine: false, pointStyle: "line", pointRadius: 14,
                  pointBorderWidth: 3 }
            ]
        },
        options: {
            maintainAspectRatio: false,
            plugins: { tooltip: moneyTooltip, legend: { labels: { usePointStyle: true } } },
            scales: { y: { beginAtZero: true, ticks: { callback: (value) => "$" + value } } }
        }
    });
}
