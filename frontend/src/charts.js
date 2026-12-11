import Chart from "chart.js/auto";

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function dailyChart(canvas, daily) {
  const labels = daily.map((d) => {
    const dt = new Date(d.date + "T00:00:00");
    return dt.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  });
  const ink = css("--ink-soft") || "#6b6258";
  const grid = css("--line") || "#e7e1d8";
  return new Chart(canvas, {
    data: {
      labels,
      datasets: [
        {
          type: "bar",
          label: "Correct",
          data: daily.map((d) => d.correct),
          backgroundColor: css("--good") || "#3f7d5a",
          stack: "reviews",
          borderRadius: 3,
          yAxisID: "y",
        },
        {
          type: "bar",
          label: "Missed",
          data: daily.map((d) => d.reviews - d.correct),
          backgroundColor: css("--accent") || "#c2410c",
          stack: "reviews",
          borderRadius: 3,
          yAxisID: "y",
        },
        {
          type: "line",
          label: "Minutes studied",
          data: daily.map((d) => d.minutes),
          borderColor: css("--ink") || "#2b2620",
          backgroundColor: "transparent",
          pointRadius: 0,
          tension: 0.3,
          borderWidth: 1.5,
          yAxisID: "y1",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { labels: { color: ink, boxWidth: 12 } } },
      scales: {
        x: { stacked: true, ticks: { color: ink, maxRotation: 0, autoSkip: true, maxTicksLimit: 10 }, grid: { display: false } },
        y: { stacked: true, beginAtZero: true, title: { display: true, text: "Reviews", color: ink }, ticks: { color: ink, precision: 0 }, grid: { color: grid } },
        y1: { position: "right", beginAtZero: true, title: { display: true, text: "Minutes", color: ink }, ticks: { color: ink }, grid: { display: false } },
      },
    },
  });
}
