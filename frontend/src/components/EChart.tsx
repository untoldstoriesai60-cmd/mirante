import { useEffect, useRef } from "react";
import * as echarts from "echarts";

export const CHART_COLORS = ["#2dd4bf", "#f59e0b", "#60a5fa", "#f472b6", "#a78bfa", "#4ade80", "#fb7185", "#facc15"];

const base: echarts.EChartsCoreOption = {
  backgroundColor: "transparent",
  color: CHART_COLORS,
  textStyle: { color: "#9fb0c8", fontFamily: "Inter, system-ui, sans-serif" },
  grid: { left: 48, right: 18, top: 28, bottom: 36, containLabel: false },
  tooltip: { trigger: "axis", backgroundColor: "#111a2b", borderColor: "#24324a", textStyle: { color: "#e5edf7" } },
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
  axisLine: { lineStyle: { color: "#24324a" } },
  splitLine: { lineStyle: { color: "#1a2538" } },
  axisLabel: { color: "#8193ad" },
};
