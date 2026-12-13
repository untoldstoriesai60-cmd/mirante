import { useEffect, useRef } from "react";
import * as echarts from "echarts";

export const CHART_COLORS = ["#000000", "#b35c1e", "#18716d", "#725791", "#a53546", "#64772f", "#924467", "#616161"];

const base: echarts.EChartsCoreOption = {
  backgroundColor: "transparent",
  color: CHART_COLORS,
  textStyle: { color: "#565656", fontFamily: "IBM Plex Sans, system-ui, sans-serif" },
  grid: { left: 48, right: 18, top: 28, bottom: 36, containLabel: false },
  tooltip: { trigger: "axis", backgroundColor: "#fff", borderColor: "#c7c7c7", textStyle: { color: "#171717" } },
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
  axisLine: { lineStyle: { color: "#c7c7c7" } },
  splitLine: { lineStyle: { color: "#eaeaea" } },
  axisLabel: { color: "#565656" },
};
