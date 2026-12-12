import { useEffect, useRef } from "react";
import * as echarts from "echarts";

export const CHART_COLORS = ["#215e97", "#b35c1e", "#18716d", "#725791", "#a53546", "#64772f", "#924467", "#586270"];

const base: echarts.EChartsCoreOption = {
  backgroundColor: "transparent",
  color: CHART_COLORS,
  textStyle: { color: "#4a6073", fontFamily: "IBM Plex Sans, system-ui, sans-serif" },
  grid: { left: 48, right: 18, top: 28, bottom: 36, containLabel: false },
  tooltip: { trigger: "axis", backgroundColor: "#fff", borderColor: "#bdc9d5", textStyle: { color: "#152638" } },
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
  axisLine: { lineStyle: { color: "#bdc9d5" } },
  splitLine: { lineStyle: { color: "#e2e9f0" } },
  axisLabel: { color: "#526578" },
};
