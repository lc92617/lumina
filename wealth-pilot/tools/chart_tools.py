import json
from typing import List, Dict, Any, Optional
from langchain_core.tools import tool


@tool
def create_data_chart(
    chart_type: str,
    title: str,
    categories: List[str],
    series: List[Dict[str, Any]],
    subtitle: Optional[str] = "",
    is_percent: Optional[bool] = False
) -> str:
    """生成并渲染各类专业 ECharts 可视化图表（饼图/环形图 pie、折线趋势图 line、对比柱状图 bar、堆叠/百分位占比图 stacked_bar）。当分析汇报中需要直观对比数据、展示趋势、占比或结构分布时使用。
    - chart_type: 可选 'pie' (饼图/环形图), 'line' (折线图), 'bar' (柱状图), 'stacked_bar' (堆叠/百分比占比图)
    - title: 图表标题（如'宁德时代 vs 比亚迪 净利润对比(亿元)'、'营收主营业务构成'）
    - categories: 维度/分类/X轴列表（如 ['2021', '2022', '2023', '2024'] 或 ['动力电池', '储能系统']）
    - series: 数据系列列表，格式如下:
      - 柱状/折线/堆叠图: [{"name": "宁德时代", "data": [159.3, 307.3, 441.2]}, {"name": "比亚迪", "data": [30.5, 166.2, 300.4]}]
      - 饼图/环形图: [{"name": "业务占比", "data": [{"name": "动力电池", "value": 68.5}, {"name": "储能电池", "value": 20.2}, {"name": "电池材料", "value": 11.3}]}]
    - subtitle: 副标题或数据出处（可选，如'数据来源: VSignals / 财报披露'）
    - is_percent: 数值是否为百分比（默认为 False，若为 True 则数值自动带有 '%' 后缀）
    """
    try:
        chart_type_clean = (chart_type or "bar").strip().lower()
        if chart_type_clean not in ["pie", "line", "bar", "stacked_bar"]:
            chart_type_clean = "bar"

        payload = {
            "type": "echarts_widget",
            "chart_type": chart_type_clean,
            "title": title.strip(),
            "subtitle": (subtitle or "").strip(),
            "categories": categories or [],
            "series": series or [],
            "is_percent": bool(is_percent)
        }
        return json.dumps(payload, ensure_ascii=False)
    except Exception as e:
        return f"创建图表失败: {str(e)}"


CHART_TOOLS = [
    create_data_chart
]
