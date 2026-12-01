/**
 * LibriX Data Visualization Wrappers (Apache ECharts)
 */

function getChartThemeColors() {
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  return {
    text: isLight ? "#475569" : "#94A3B8",
    grid: isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(148, 163, 184, 0.14)",
    primary: isLight ? "#4F46E5" : "#6366F1",
    live: isLight ? "#0891B2" : "#06B6D4",
    secondary: isLight ? "#7C3AED" : "#A855F7",
    success: isLight ? "#059669" : "#10B981",
  };
}

function getOrCreateChart(el) {
  if (!el || typeof echarts === "undefined") return null;
  const existing = echarts.getInstanceByDom(el);
  if (existing) {
    existing.dispose();
  }
  el.innerHTML = "";
  const chart = echarts.init(el);
  if (!el._lxResizeBound) {
    window.addEventListener("resize", () => {
      const inst = echarts.getInstanceByDom(el);
      if (inst) inst.resize();
    });
    el._lxResizeBound = true;
  }
  return chart;
}

export function renderEmptyChartState(el, message = "No processed data available yet for this filter.") {
  if (!el) return;
  if (typeof echarts !== "undefined") {
    const existing = echarts.getInstanceByDom(el);
    if (existing) existing.dispose();
  }
  el.innerHTML = `<div class="lx-empty-state">${message}</div>`;
}

export function renderTrendChart(el, points, title = "Circulation Trend") {
  if (!el || typeof echarts === "undefined") return;
  if (!points || !points.length) {
    renderEmptyChartState(el);
    return;
  }
  // Aggregate across material types per period if raw multi-series points are passed
  const periodMap = {};
  for (const p of points) {
    if (!p || !p.period) continue;
    periodMap[p.period] = (periodMap[p.period] || 0) + (Number(p.total_quantity) || 0);
  }
  const aggregated = Object.keys(periodMap)
    .sort((a, b) => a.localeCompare(b))
    .map((period) => ({ period, total_quantity: periodMap[period] }));

  if (!aggregated.length) {
    renderEmptyChartState(el);
    return;
  }

  const c = getChartThemeColors();
  const chart = getOrCreateChart(el);
  chart.setOption({
    tooltip: { trigger: "axis" },
    grid: { left: 60, right: 20, top: 36, bottom: 42 },
    xAxis: {
      type: "category",
      data: aggregated.map((p) => p.period),
      axisLabel: { color: c.text },
    },
    yAxis: {
      type: "value",
      axisLabel: { color: c.text },
      splitLine: { lineStyle: { color: c.grid } },
    },
    series: [
      {
        name: title,
        type: "line",
        smooth: true,
        data: aggregated.map((p) => p.total_quantity),
        lineStyle: { color: c.primary, width: 3 },
        itemStyle: { color: c.live },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: "rgba(99, 102, 241, 0.35)" },
            { offset: 1, color: "rgba(99, 102, 241, 0.02)" },
          ]),
        },
      },
    ],
  });
}

export function renderCategoryChart(el, rows) {
  if (!el || typeof echarts === "undefined") return;
  if (!rows || !rows.length) {
    renderEmptyChartState(el);
    return;
  }
  const c = getChartThemeColors();
  const chart = getOrCreateChart(el);
  const top = rows.slice(0, 10);
  chart.setOption({
    tooltip: { trigger: "axis" },
    grid: { left: 140, right: 24, top: 20, bottom: 32 },
    xAxis: { type: "value", axisLabel: { color: c.text }, splitLine: { lineStyle: { color: c.grid } } },
    yAxis: {
      type: "category",
      data: top.map((r) => r.category).reverse(),
      axisLabel: { color: c.text, width: 120, overflow: "truncate" },
    },
    series: [
      {
        name: "Checkouts",
        type: "bar",
        data: top.map((r) => r.total_quantity).reverse(),
        itemStyle: { color: c.live, borderRadius: [0, 6, 6, 0] },
      },
    ],
  });
}

export function renderForecastChart(el, report) {
  if (!el || typeof echarts === "undefined") return;
  if (!report || !report.available) {
    renderEmptyChartState(el, "Train ML models locally (`python -m machine_learning.train --test-size 0.25`) to view 75:25 evaluation.");
    return;
  }
  const c = getChartThemeColors();
  const testDates = report.test_series.map((p) => p.date);
  const futureDates = report.future_forecasts.map((p) => p.forecast_date);
  const allDates = [...testDates, ...futureDates];

  const actualSeries = [...report.test_series.map((p) => p.actual), ...futureDates.map(() => null)];
  const testPredSeries = [...report.test_series.map((p) => p.predicted), ...futureDates.map(() => null)];
  const futurePredSeries = [
    ...testDates.slice(0, -1).map(() => null),
    report.test_series.length ? report.test_series[report.test_series.length - 1].predicted : null,
    ...report.future_forecasts.map((p) => p.predicted_value),
  ];

  const chart = getOrCreateChart(el);
  chart.setOption({
    tooltip: { trigger: "axis" },
    legend: { data: ["Actual (25% Test)", "Predicted (25% Test)", "Future Forecast (1-6 mo)"], textStyle: { color: c.text } },
    grid: { left: 65, right: 24, top: 42, bottom: 42 },
    xAxis: { type: "category", data: allDates, axisLabel: { color: c.text } },
    yAxis: { type: "value", axisLabel: { color: c.text }, splitLine: { lineStyle: { color: c.grid } } },
    series: [
      { name: "Actual (25% Test)", type: "line", data: actualSeries, lineStyle: { color: c.success, width: 2.5 }, itemStyle: { color: c.success } },
      { name: "Predicted (25% Test)", type: "line", data: testPredSeries, lineStyle: { color: c.live, width: 2, type: "dashed" }, itemStyle: { color: c.live } },
      { name: "Future Forecast (1-6 mo)", type: "line", data: futurePredSeries, lineStyle: { color: c.secondary, width: 2.5 }, itemStyle: { color: c.secondary } },
    ],
  });
}

export function renderIndiaStateChart(el, rows) {
  if (!el || typeof echarts === "undefined") return;
  const valid = (rows || []).filter((r) => r.library_count !== null).slice(0, 15);
  if (!valid.length) {
    renderEmptyChartState(el, "Ingest India RRRLF statistics in Dataset Management to view state-wise distribution.");
    return;
  }
  const c = getChartThemeColors();
  const chart = getOrCreateChart(el);
  chart.setOption({
    tooltip: { trigger: "axis" },
    grid: { left: 150, right: 24, top: 24, bottom: 32 },
    xAxis: { type: "value", axisLabel: { color: c.text }, splitLine: { lineStyle: { color: c.grid } } },
    yAxis: {
      type: "category",
      data: valid.map((r) => r.region_or_state).reverse(),
      axisLabel: { color: c.text },
    },
    series: [
      {
        name: "Public Libraries (RRRLF 2018-19)",
        type: "bar",
        data: valid.map((r) => r.library_count).reverse(),
        itemStyle: { color: c.primary, borderRadius: [0, 6, 6, 0] },
      },
    ],
  });
}
