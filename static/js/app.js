(function () {
  const toggle = document.getElementById("menuToggle");
  const sidebar = document.getElementById("sidebar");
  if (toggle && sidebar) {
    toggle.addEventListener("click", () => sidebar.classList.toggle("open"));
    document.addEventListener("click", (event) => {
      if (window.innerWidth <= 950 && sidebar.classList.contains("open") && !sidebar.contains(event.target) && event.target !== toggle) {
        sidebar.classList.remove("open");
      }
    });
  }

  const clientSelect = document.getElementById("id_cliente");
  const manualFields = document.getElementById("manualFields");
  if (clientSelect && manualFields) {
    const syncMode = () => manualFields.classList.toggle("hide-manual", Boolean(clientSelect.value));
    clientSelect.addEventListener("change", syncMode);
    syncMode();
  }

  document.querySelectorAll("[data-copy-target]").forEach((button) => {
    button.addEventListener("click", async () => {
      const target = document.getElementById(button.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent.trim());
        const original = button.textContent;
        button.textContent = "Copiado";
        setTimeout(() => { button.textContent = original; }, 1600);
      } catch (_) {
        button.textContent = "Selecciona y copia";
      }
    });
  });

  const trendCanvas = document.getElementById("trendChart");
  const trendDataNode = document.getElementById("dashboard-trend-data");
  if (trendCanvas && trendDataNode) {
    const values = JSON.parse(trendDataNode.textContent || "[]");
    const drawTrend = () => {
      const width = trendCanvas.clientWidth || 700;
      const height = 260;
      const ratio = window.devicePixelRatio || 1;
      trendCanvas.width = width * ratio;
      trendCanvas.height = height * ratio;
      const context = trendCanvas.getContext("2d");
      context.scale(ratio, ratio);
      context.clearRect(0, 0, width, height);
      if (!values.length) return;

      const padding = { left: 42, right: 20, top: 18, bottom: 38 };
      const chartWidth = width - padding.left - padding.right;
      const chartHeight = height - padding.top - padding.bottom;
      const maxTotal = Math.max(1, ...values.map((item) => Number(item.total)));
      const x = (index) => padding.left + (values.length === 1 ? chartWidth / 2 : index * chartWidth / (values.length - 1));
      const totalY = (value) => padding.top + chartHeight - Number(value) * chartHeight / maxTotal;
      const probabilityY = (value) => padding.top + chartHeight - Number(value) * chartHeight / 100;

      context.strokeStyle = "#dfe6ee";
      context.lineWidth = 1;
      context.fillStyle = "#718096";
      context.font = "11px Segoe UI";
      for (let step = 0; step <= 4; step += 1) {
        const y = padding.top + chartHeight * step / 4;
        context.beginPath(); context.moveTo(padding.left, y); context.lineTo(width - padding.right, y); context.stroke();
        context.fillText(String(Math.round(maxTotal * (4 - step) / 4)), 8, y + 4);
      }

      context.strokeStyle = "#1d74f5";
      context.lineWidth = 3;
      context.beginPath();
      values.forEach((item, index) => index ? context.lineTo(x(index), totalY(item.total)) : context.moveTo(x(index), totalY(item.total)));
      context.stroke();

      context.strokeStyle = "#e39b21";
      context.setLineDash([7, 5]);
      context.beginPath();
      values.forEach((item, index) => index ? context.lineTo(x(index), probabilityY(item.probabilidad_promedio)) : context.moveTo(x(index), probabilityY(item.probabilidad_promedio)));
      context.stroke();
      context.setLineDash([]);

      context.fillStyle = "#718096";
      values.forEach((item, index) => {
        if (index === 0 || index === values.length - 1 || values.length <= 7) {
          const label = new Date(`${item.fecha}T00:00:00`).toLocaleDateString("es-PE", { day: "2-digit", month: "2-digit" });
          context.fillText(label, x(index) - 15, height - 12);
        }
      });
    };
    drawTrend();
    window.addEventListener("resize", drawTrend);
  }
})();
