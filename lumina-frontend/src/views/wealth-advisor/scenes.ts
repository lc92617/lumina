export const tabs = [
  { key: 'agent', label: '工作台' },
  { key: 'fund-qa', label: '投顾助手', description: '行情查询与基金问答' },
  { key: 'wealth-kb', label: '财富智库', description: '业务制度与产品资料' },
  { key: 'research', label: '投研分析', description: '行业与主题研究报告' },
  { key: 'wealth-advisor', label: '财富顾问', description: '风险评估与资产配置' },
  { key: 'fear-greed', label: '恐贪指数', description: '情绪分值与五因子明细' },
  { key: 'wealth-pilot', label: 'Wealth Pilot', description: '客户持仓与组合诊断' },
  { key: 'stock-analysis', label: '个股AI分析', description: '数据 / 研报 / 环境多维分析' },
] as const
export type WorkspaceTab = (typeof tabs)[number]
export type Tab = WorkspaceTab['key']
export type Scene = 'agent' | keyof typeof SCENE_GUIDES

const advisorPrompts = [
  '分析一下贵州茅台',
  '贵州茅台近期券商研报观点',
  '新能源车产业链的核心调研观点',
  '今年以来业绩表现好的基金有哪些',
]
export const examplePrompts: Record<Scene, string[]> = {
  agent: advisorPrompts,
  'fund-qa': advisorPrompts,
  research: ['新能源汽车行业投资机会', '人工智能行业分析', '消费行业投资前景'],
  'wealth-advisor': ['如何调整投资组合？', '退休规划建议', '资产配置策略'],
  'wealth-kb': [
    '帮我查一下XX产品的准入条件和购买门槛',
    '适当性管理的最新内部规范要求有哪些',
    'XX策略产品的历史业绩和回撤情况如何',
    'XX基金赎回后资金多久到账，标准话术是什么',
  ],
}

export const trialTools = [
  {
    name: '东财 MCP',
    mention: '@东财MCP',
    source: '东方财富妙想 · 数据工具',
    description: '查询金融数据和市场热点，结合个股和基金信息开展投研分析',
    topics: [
      '智能选股',
      '股票诊断',
      '基金诊断',
      '金融数据',
      '市场搜索',
      '宏观查询',
      '热点发现',
      '可比公司分析',
    ],
    note: '数据查询 / 妙想问答',
  },
  {
    name: '进门财经 MCP',
    mention: '@进门财经MCP',
    source: '进门投研 · 研究工具',
    description: '检索机构研报、路演纪要和上市公司公告，追溯观点来源',
    topics: [
      '路演纪要',
      '内外资研报',
      '基金持仓',
      '智能检索',
      '行情财务公告',
      '会议管理',
      '量化回测选股',
      '云文档管理',
    ],
    note: '机构观点 / 路演资料',
  },
  {
    name: '阿发牛智能体',
    mention: '@阿发牛智能体',
    source: '阿法投研 · 市场智能体',
    description: '结合市场情绪、资金流向和事件，梳理市场主线与产业链',
    topics: [
      '市场情绪',
      '市场主线',
      '龙头挖掘',
      '事件库',
      '市场暗线',
      '舆情库',
      '题材库',
      '产业链库',
      '大涨归因库',
      '研报纪要库',
      '资金数据库',
    ],
    note: '盘前热点 / 题材库',
  },
]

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
}
