import { useEffect, useRef } from "react";
import * as echarts from "echarts";

export const CHART_COLORS = ["#e5e5e5", "#f59e0b", "#a78bfa", "#f472b6", "#4ade80", "#fb7185", "#facc15", "#737373"];

const base: echarts.EChartsCoreOption = {
  backgroundColor: "transparent",
  color: CHART_COLORS,
  textStyle: { color: "#a3a3a3", fontFamily: "Inter, system-ui, sans-serif" },
  grid: { left: 48, right: 18, top: 28, bottom: 36, containLabel: false },
  tooltip: { trigger: "axis", backgroundColor: "#0f0f0f", borderColor: "#2e2e2e", textStyle: { color: "#ededed" } },
};

export function EChart({ option, height = 280 }: { option: echarts.EChartsCoreOption; height?: number }) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!el.current) return;
    chart.current = echarts.init(el.current, undefined, { renderer: "canvas" });
    const ro = new ResizeObserver(() => chart.current?.resize());
    ro.observe(el.current);
    return () => {
      ro.disconnect();
      chart.current?.dispose();
    };
  }, []);

  useEffect(() => {
    chart.current?.setOption({ ...base, ...option }, true);
  }, [option]);

  return <div ref={el} style={{ width: "100%", height }} />;
}

export const axisStyle = {
  axisLine: { lineStyle: { color: "#2e2e2e" } },
  splitLine: { lineStyle: { color: "#1c1c1c" } },
  axisLabel: { color: "#8f8f8f" },
};
