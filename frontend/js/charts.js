/* AgentOS Charts — lightweight chart helpers (no external deps) */

window.drawBarChart = (canvasId, data, options = {}) => {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  const max = Math.max(...data.map(d => d.value), 1);
  const barWidth = width / data.length * 0.6;
  const gap = width / data.length * 0.4;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = options.color || "#38bdf8";
  data.forEach((d, i) => {
    const barHeight = (d.value / max) * (height - 40);
    const x = i * (barWidth + gap) + gap / 2;
    const y = height - barHeight - 20;
    ctx.fillRect(x, y, barWidth, barHeight);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "10px JetBrains Mono, monospace";
    ctx.fillText(d.label, x, height - 5);
    ctx.fillStyle = options.color || "#38bdf8";
  });
};
