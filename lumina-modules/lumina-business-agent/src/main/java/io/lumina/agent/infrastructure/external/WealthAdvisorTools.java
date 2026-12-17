package io.lumina.agent.infrastructure.external;

/** 供 Lumina Agent 表单展示的工作台 HTTP 工具目录。 */
public enum WealthAdvisorTools {
    FINANCE_DATA("finance_data", "金融数据", "查询金融行情、财务和资讯数据"),
    FUND_QA("fund_qa", "基金规则问答", "查询私募基金规则与合规要求"),
    RESEARCH("research", "投研分析", "生成行业和投资主题研究报告"),
    WEALTH_ADVISOR("wealth_advisor", "财富顾问", "分析财富管理问题"),
    WEALTH_KB("wealth_kb", "财富知识库", "检索金融概念及产品资料");

    private final String toolName;
    private final String label;
    private final String description;

    WealthAdvisorTools(String toolName, String label, String description) {
        this.toolName = toolName;
        this.label = label;
        this.description = description;
    }

    public String toolName() {
        return toolName;
    }

    public String label() {
        return label;
    }

    public String description() {
        return description;
    }
}
