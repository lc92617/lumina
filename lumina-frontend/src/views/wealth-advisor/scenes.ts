export const tabs = [
  { key: 'agent', label: '智能体', icon: '🤖' },
  { key: 'fund-qa', label: '投顾助手', icon: '💼' },
  { key: 'wealth-kb', label: '财富智库', icon: '📚' },
  { key: 'research', label: '投研分析', icon: '🔬' },
  { key: 'wealth-advisor', label: '财富顾问', icon: '💎' },
  { key: 'fear-greed', label: '恐贪指数', icon: '📈' },
  { key: 'wealth-pilot', label: 'Wealth Pilot', icon: '📊' },
  { key: 'stock-analysis', label: '个股AI分析', icon: '🔎' },
] as const
export type Tab = (typeof tabs)[number]['key']
export type Scene = keyof typeof SCENE_GUIDES
export const examplePrompts: Record<string, string[]> = {
  'fund-qa': [
    '分析一下贵州茅台',
    '贵州茅台近期券商研报观点',
    '新能源车产业链的核心调研观点',
    '今年以来业绩表现好的基金有哪些',
  ],
  research: ['新能源汽车行业投资机会', '人工智能行业分析', '消费行业投资前景'],
  'wealth-advisor': ['如何调整投资组合？', '退休规划建议', '资产配置策略'],
  'wealth-kb': [
    '帮我查一下XX产品的准入条件和购买门槛',
    '适当性管理的最新内部规范要求有哪些',
    'XX策略产品的历史业绩和回撤情况如何',
    'XX基金赎回后资金多久到账，标准话术是什么',
  ],
  agent: [
    '分析贵州茅台并给出投资建议',
    '新能源行业最近怎么样？值得投资吗？',
    '什么是量化对冲策略？',
    '查一下上证指数最新行情',
  ],
}

export const SCENE_GUIDES = {
  'fund-qa': {
    title: '智能投顾问答',
    desc: '基于专业的金融数据与投研资讯服务能力，提供数据查询、个股及市场分析等专业支持',
    suits: [
      '行业动态与机构研报核心观点',
      '上市公司调研纪要速递',
      '市场行情与个股数据查询',
      '基金数据与宏观指标分析',
    ],
    notSuits: ['内部业务规则问答', '实时买卖点预测', '具体产品推荐', '超出金融专业范畴的问题'],
  },
  research: {
    title: '智能投研分析',
    desc: '五阶段深度分析：感知→建模→推理→决策→报告，生成专业投研报告',
    suits: ['行业投资机会分析', '主题研究报告', '投资逻辑推演', '多行业对比分析'],
    notSuits: ['快速法规查询', '实时基金净值查询', '客户资产配置建议'],
  },
  'wealth-advisor': {
    title: '财富管理顾问',
    desc: '智能路由：简单查询快速响应，复杂查询深度分析，支持个性化客户画像',
    suits: ['资产配置建议', '风险评估问卷', '客户投资咨询', '持仓分析讨论'],
    notSuits: ['法规条文逐条解释', '市场行情预测', '具体基金产品推荐'],
  },
  'wealth-kb': {
    title: '财富智库问答',
    desc: '基于智眸知识库的智能问答助手，上传内部业务资料、产品信息、合规指引、市场观点，通过自然语言提问快速获取精准答案',
    suits: ['内部业务制度查询', '产品资料问答', '已入库观点的快速检索', '客户高频问题标准应答'],
    notSuits: [
      '实时行情数据查询',
      '联网公开信息搜索',
      '超出上传资料范围的泛化问答',
      '替代合规审核与最终决策',
    ],
  },

  agent: {
    title: '智能体助手',
    desc: '通用 AI 智能体：自动组合基金问答、投研分析、财富顾问、知识库与实时金融数据工具，多轮对话连续追问',
    suits: [
      '组合多工具的复杂问题（查数据+分析+建议）',
      '多轮连续追问与深入探讨',
      '实时行情与数据驱动分析',
      '个性化投资规划咨询',
    ],
    notSuits: ['实时买卖点预测', '承诺收益的投资建议', '超出金融专业范畴的问题'],
  },
}
