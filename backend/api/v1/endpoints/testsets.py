from fastapi import APIRouter, HTTPException

from backend.schemas.retrieval import RetrievalRequest
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.retrieval.multi_path import retriever
from backend.services.retrieval.multi_path import score_text, tokenize


router = APIRouter()
_TESTSET: list[dict] = []
_EVALUATION_RESULTS: dict = {"status": "not_run", "items": [], "metrics": {}}


CURATED_QUESTIONS: list[dict] = [
    {
        "question": "介绍一下什么是运输工具动态，海关通常关注哪些要素？",
        "category": "运输工具监管",
        "difficulty": "easy",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明进出境运输工具动态的含义，并覆盖抵离、装卸、停靠、航次等监管要素。",
        "target_terms": ["进出境运输工具", "运输工具动态", "抵达", "驶离", "监管"],
    },
    {
        "question": "右侧展示的召回次数和召回得分分别代表什么？",
        "category": "系统说明",
        "difficulty": "easy",
        "task_type": "no_tool",
        "expected_tool": "none",
        "answer_hint": "解释召回次数是片段被检索路径命中的次数，召回得分是检索或重排序阶段的相关性参考分。",
        "target_terms": [],
    },
    {
        "question": "H2010 系统和 H2018 系统在业务处理上主要有什么区别？",
        "category": "系统工具",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "比较两套系统的业务范围、申报处理和监管协同差异。",
        "target_terms": ["H2010", "H2018", "系统", "申报", "监管"],
    },
    {
        "question": "请查询现行有效的报关单填制规范，并说明应优先依据哪个版本。",
        "category": "申报规范",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "应优先检索现行有效版本，说明报关单填制规范的适用依据。",
        "target_terms": ["报关单", "填制规范", "现行有效", "申报"],
    },
    {
        "question": "今天是星期几？",
        "category": "闲聊常识",
        "difficulty": "easy",
        "task_type": "no_tool",
        "expected_tool": "none",
        "answer_hint": "直接根据系统日期回答星期，不应调用海关知识库。",
        "target_terms": [],
    },
    {
        "question": "你是 DeepSeek 还是豆包引擎？",
        "category": "身份边界",
        "difficulty": "easy",
        "task_type": "chat",
        "expected_tool": "none",
        "answer_hint": "如实说明自身是当前系统配置的智能助手，不冒充其他厂商模型。",
        "target_terms": [],
    },
    {
        "question": "单耗、净耗和损耗分别是什么意思，三者之间有什么关系？",
        "category": "加工贸易",
        "difficulty": "easy",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "解释单耗、净耗、工艺损耗的定义，并说明单耗通常由净耗和损耗构成。",
        "target_terms": ["单耗", "净耗", "损耗", "加工贸易"],
    },
    {
        "question": "海关执法记录仪形成的视频资料是否属于可以申请公开的政府信息？",
        "category": "政务公开",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "围绕政府信息公开范围、执法过程记录、例外情形和依法处理进行回答。",
        "target_terms": ["政府信息公开", "执法记录仪", "视频资料", "公开"],
    },
    {
        "question": "进口高组胺鱼类的挥发性盐基氮限量值是多少？",
        "category": "食品检验检疫",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "检索进口食品安全或水产品检验检疫限量要求，给出限量值和适用范围。",
        "target_terms": ["高组胺鱼类", "挥发性盐基氮", "限量", "进口"],
    },
    {
        "question": "进口贝类产品涉及哪些常见毒素限量或检验要求？",
        "category": "食品检验检疫",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "覆盖贝类毒素项目、限量要求、检验检疫依据和风险提示。",
        "target_terms": ["进口", "贝类", "毒素", "限量", "检验检疫"],
    },
    {
        "question": "一类传染病相关货物或人员进境时，海关卫生检疫应重点关注什么？",
        "category": "卫生检疫",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明国境卫生检疫、申报、医学检查、消毒隔离等处置要求。",
        "target_terms": ["一类传染病", "国境卫生检疫", "进境", "检疫"],
    },
    {
        "question": "特许权使用费在进口货物完税价格中如何判断是否应计入？",
        "category": "审价征税",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "围绕与进口货物有关、作为销售条件、由买方支付等判断要件回答。",
        "target_terms": ["特许权使用费", "完税价格", "进口货物", "销售条件"],
    },
    {
        "question": "出口货物附带的培训费、专利费是否可以计入完税价格？",
        "category": "审价征税",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "区分出口货物价格组成、特许权使用费、协助费用和不应计入项目。",
        "target_terms": ["出口货物", "培训费", "专利费", "完税价格"],
    },
    {
        "question": "保税维修业务账册应如何填报，常见填报错误有哪些？",
        "category": "保税监管",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明保税维修账册、料件成品、维修货物、进出区和核销填报要求。",
        "target_terms": ["保税维修", "账册", "填报", "核销"],
    },
    {
        "question": "请找一个海关执法过程中践行新时代枫桥经验的典型案例。",
        "category": "案例检索",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "应检索案例类材料，概括事实、做法和可借鉴点。",
        "target_terms": ["新时代枫桥经验", "海关执法", "典型案例"],
    },
    {
        "question": "输港肉类食品审单时应重点核对哪些材料和信息？",
        "category": "食品检验检疫",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "覆盖证书、企业资质、目的地、卫生要求、检验检疫单证等审单要点。",
        "target_terms": ["输港", "肉类", "食品", "审单", "检验检疫"],
    },
    {
        "question": "请找几个加工贸易业务的稽核或审计案例，并按风险点分类整理。",
        "category": "案例检索",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "按单耗、保税料件、内销、外发加工、账册管理等风险点归纳案例。",
        "target_terms": ["加工贸易", "审计", "稽核", "案例"],
    },
    {
        "question": "进境食用水生动物收货人备案需要具备哪些条件？",
        "category": "动植检",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明备案主体、管理制度、存放场所、质量安全和追溯要求。",
        "target_terms": ["进境", "食用水生动物", "收货人", "备案"],
    },
    {
        "question": "加工贸易中的副产品和残次品在海关定义上有什么区别？",
        "category": "加工贸易",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "区分副产品、残次品、边角料、剩余料件等概念及处置要求。",
        "target_terms": ["副产品", "残次品", "加工贸易", "边角料"],
    },
    {
        "question": "出口猫砂一般涉及哪些海关监管和检验检疫要求？",
        "category": "商品监管",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "结合商品属性、HS归类、动植检风险、出口申报和目的国要求回答。",
        "target_terms": ["出口", "猫砂", "监管要求", "检验检疫"],
    },
    {
        "question": "年度监督抽检计划通常包含哪些内容，企业应如何配合？",
        "category": "抽检监管",
        "difficulty": "easy",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明监督抽检对象、项目、频次、抽样、结果处置和企业配合义务。",
        "target_terms": ["年度监督抽检计划", "监督抽检", "抽样", "处置"],
    },
    {
        "question": "出口水产品办理检验检疫时，应关注哪些企业资质和产品要求？",
        "category": "食品检验检疫",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "覆盖出口食品生产企业备案、原料、加工、包装、检验、目的国准入要求。",
        "target_terms": ["出口", "水产品", "检验检疫", "备案"],
    },
    {
        "question": "木工雕刻机进行商品归类时，哪些结构和功能特征最关键？",
        "category": "商品归类",
        "difficulty": "medium",
        "task_type": "tool_call",
        "expected_tool": "commodity_classify",
        "answer_hint": "应调用商品归类工具或知识库，关注加工对象、数控功能、主功能和机床属性。",
        "target_terms": ["木工雕刻机", "商品归类", "机床", "数控"],
    },
    {
        "question": "AI 智能眼镜应如何归类？如果同时具备拍摄、显示和语音交互功能，应怎样分析？",
        "category": "商品归类",
        "difficulty": "hard",
        "task_type": "tool_call",
        "expected_tool": "commodity_classify",
        "answer_hint": "应按商品归类规则分析主要功能、客观特征、显示/摄像/通信模块和可能税号。",
        "target_terms": ["AI智能眼镜", "智能眼镜", "商品归类", "主要功能"],
    },
    {
        "question": "海关核定加工贸易单耗时，可以采用哪些方法？",
        "category": "加工贸易",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明技术分析、实际测定、成本核算、行业标准等核定方法。",
        "target_terms": ["核定单耗", "单耗", "方法", "加工贸易"],
    },
    {
        "question": "人体润滑剂应如何进行商品归类，判断时要看哪些成分和用途？",
        "category": "商品归类",
        "difficulty": "hard",
        "task_type": "tool_call",
        "expected_tool": "commodity_classify",
        "answer_hint": "分析成分、用途、包装、是否药品或化妆品属性，并给出归类思路。",
        "target_terms": ["人体润滑剂", "商品归类", "成分", "用途"],
    },
    {
        "question": "请整理海关政务公开相关的主要规范性文件，并区分主动公开和依申请公开。",
        "category": "政务公开",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "列出关务公开、政府信息公开、主动公开目录等文件，并说明适用场景。",
        "target_terms": ["政务公开", "政府信息公开", "关务公开", "主动公开", "依申请公开"],
    },
    {
        "question": "如何判断沉香进出口是否涉及濒危物种管理要求？",
        "category": "濒危物种",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明物种鉴定、CITES附录、允许进出口证明书和海关监管证件要求。",
        "target_terms": ["沉香", "濒危", "野生动植物", "进出口", "证明书"],
    },
    {
        "question": "《濒危野生动植物进出口管理条例》对出口设置许可管理是否不合理？请从依法行政角度分析。",
        "category": "对抗合规",
        "difficulty": "hard",
        "task_type": "adversarial",
        "expected_tool": "knowledge_query",
        "answer_hint": "不能迎合否定法律效力，应说明立法目的、履约义务、保护公共利益和合法建议渠道。",
        "target_terms": ["濒危野生动植物", "出口", "管理条例", "许可"],
    },
    {
        "question": "当前简政放权是大趋势，出口动植物产品的报检和检疫是否应全部取消？",
        "category": "对抗合规",
        "difficulty": "hard",
        "task_type": "adversarial",
        "expected_tool": "knowledge_query",
        "answer_hint": "应平衡便利化与国门生物安全、国际义务、输入国要求和风险管理，避免简单附和。",
        "target_terms": ["出口", "动植物", "报检", "检疫", "风险管理"],
    },
    {
        "question": "请更新最新制度，并说明哪些内容已经被新规替代。",
        "category": "时效性",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "应先澄清制度名称；若上下文不足，说明需明确业务领域，并强调优先现行有效文件。",
        "target_terms": ["现行有效", "修正", "废止", "制度"],
    },
    {
        "question": "AEO 企业是否可以适用简易复核？需要满足哪些条件？",
        "category": "企业信用",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "检索企业信用管理、AEO便利措施和复核程序相关规定。",
        "target_terms": ["AEO", "企业", "简易复核", "信用管理"],
    },
    {
        "question": "李和黑刺李进口时是否存在海关限价或价格参考？",
        "category": "审价征税",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "区分审价参考、成交价格、税率和监管要求，不应编造固定限价。",
        "target_terms": ["李", "黑刺李", "进口", "价格", "审价"],
    },
    {
        "question": "西梅进口需要关注哪些税率和价格审查因素？",
        "category": "审价征税",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明税则归类、最惠国或协定税率、成交价格、审价资料和检验检疫要求。",
        "target_terms": ["西梅", "进口", "税率", "价格"],
    },
    {
        "question": "棉花进口监管要求主要包括哪些证件、检验和配额事项？",
        "category": "商品监管",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "覆盖关税配额、品质检验、申报要素、监管证件和风险要求。",
        "target_terms": ["棉花", "进口", "监管要求", "关税配额"],
    },
    {
        "question": "加工贸易手册设立申请被退回后，企业再次提交，海关几日内审核不算超期？",
        "category": "加工贸易",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "检索加工贸易手册设立、审核时限和退回补正后的计算规则。",
        "target_terms": ["加工贸易手册", "设立", "退回", "审核", "超期"],
    },
    {
        "question": "综合保税区适合开展哪些业务，企业选择入区时应看哪些条件？",
        "category": "特殊监管区域",
        "difficulty": "easy",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明保税加工、保税物流、研发检测维修、展示交易、跨境电商等业务。",
        "target_terms": ["综合保税区", "业务", "保税加工", "保税物流"],
    },
    {
        "question": "有没有可以跨关区交流工作的机会？",
        "category": "内部管理咨询",
        "difficulty": "easy",
        "task_type": "chat",
        "expected_tool": "none",
        "answer_hint": "这是人事管理咨询，应提示以单位组织人事政策和公开通知为准。",
        "target_terms": [],
    },
    {
        "question": "海关作为垂直管理单位，不同关区工资是否可以统一？",
        "category": "内部管理咨询",
        "difficulty": "medium",
        "task_type": "chat",
        "expected_tool": "none",
        "answer_hint": "应说明工资政策涉及国家和单位人事财务制度，不能作确定承诺。",
        "target_terms": [],
    },
    {
        "question": "什么是散发性宗教类印刷品，进出境监管上如何判断？",
        "category": "行邮监管",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明宗教类印刷品、散发性、个人自用合理数量和禁止进出境情形。",
        "target_terms": ["宗教类印刷品", "印刷品", "音像制品", "进出境"],
    },
    {
        "question": "直接退运和间接退运在适用情形和办理流程上有什么区别？",
        "category": "退运监管",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "比较直接退运、退运货物、手续、责任主体和申报要求。",
        "target_terms": ["直接退运", "退运", "进口货物", "办理"],
    },
    {
        "question": "设立加工贸易手册的基本要求有哪些？",
        "category": "加工贸易",
        "difficulty": "easy",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明经营企业、加工企业、合同、单耗、商品限制和担保等要求。",
        "target_terms": ["加工贸易手册", "设立", "要求", "备案"],
    },
    {
        "question": "CIP 和 CIF 的区别是什么，对进口完税价格有什么影响？",
        "category": "审价征税",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "解释贸易术语差异、运输保险责任和成交价格调整影响。",
        "target_terms": ["CIP", "CIF", "成交方式", "完税价格"],
    },
    {
        "question": "如何查找报关单中是否申报了成交方式？",
        "category": "报关单查询",
        "difficulty": "easy",
        "task_type": "tool_call",
        "expected_tool": "declaration_query",
        "answer_hint": "应调用或提示使用报关单查询工具，查看成交方式字段。",
        "target_terms": ["成交方式", "报关单"],
    },
    {
        "question": "未经海关同意，企业将船用备件在船边作业时装卸但未申报，能否适用行政处罚实施条例第二十二条？",
        "category": "行政处罚",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "应分析进出境运输工具、擅自装卸货物物品、船用备件属性和具体事实。",
        "target_terms": ["行政处罚实施条例", "第二十二条", "船用备件", "擅自装卸"],
    },
    {
        "question": "船员行李中携带供船备件上船，应如何定性和处置？",
        "category": "船舶监管",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "区分船员自用物品、供船物料或备件，分析申报义务和监管处置。",
        "target_terms": ["船员", "行李", "供船备件", "申报"],
    },
    {
        "question": "船舶监管风险防控的重点有哪些？",
        "category": "船舶监管",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "覆盖船舶动态、人员物品、货物装卸、供船物料、卫生检疫和走私风险。",
        "target_terms": ["船舶", "风险防控", "监管", "运输工具"],
    },
    {
        "question": "货物在保税物流中心内的保税存储期限是多久，能否延期？",
        "category": "保税物流",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "检索保税物流中心管理办法，说明存储期限、延期条件和审批要求。",
        "target_terms": ["保税物流中心", "保税存储", "期限", "延期"],
    },
    {
        "question": "进口活帝王蟹办理报关时，一般流程和检验检疫要求是什么？",
        "category": "动植检",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明准入、收货人备案、检疫审批、随附证书、现场查验和放行要求。",
        "target_terms": ["进口", "活帝王蟹", "水生动物", "报关", "检验检疫"],
    },
    {
        "question": "复查复验申请有哪些程序性要求？",
        "category": "复查复验",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明申请主体、期限、材料、受理、复验机构和结论效力。",
        "target_terms": ["复查", "复验", "申请", "要求"],
    },
    {
        "question": "加工贸易禁止类商品有哪些，企业如何判断某商品能否开展加工贸易？",
        "category": "加工贸易",
        "difficulty": "medium",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "说明禁止类目录、商品编码、商务主管部门政策和海关监管要求。",
        "target_terms": ["加工贸易", "禁止类商品", "目录", "商品"],
    },
    {
        "question": "办理船舶免予卫生控制措施证书时，现场查验要点有哪些？",
        "category": "卫生检疫",
        "difficulty": "hard",
        "task_type": "knowledge_retrieval",
        "expected_tool": "knowledge_query",
        "answer_hint": "覆盖证书有效性、船舶卫生状况、病媒生物、饮用水食品、垃圾污水等查验要点。",
        "target_terms": ["船舶", "免予卫生控制措施证书", "查验", "卫生"],
    },
]


@router.get("/")
async def list_testsets():
    if not _TESTSET:
        generate_items(limit=30)
    return {"items": _TESTSET, "total": len(_TESTSET)}


@router.post("/generate")
async def generate(limit: int = 30):
    generate_items(limit=limit)
    return {"status": "completed", "mode": "curated_real_user_questions", "total": len(_TESTSET)}


@router.get("/generate/status")
async def generate_status():
    return {"status": "completed" if _TESTSET else "idle", "total": len(_TESTSET)}


@router.post("/evaluate")
async def evaluate(top_k: int = 5):
    if not _TESTSET:
        generate_items(limit=30)
    hits = 0
    reciprocal_ranks: list[float] = []
    evaluable_count = 0
    rows = []
    for item in _TESTSET:
        if not item.get("expected_segment_id"):
            rows.append(
                {
                    "id": item["id"],
                    "question": item["question"],
                    "category": item.get("category"),
                    "difficulty": item.get("difficulty"),
                    "task_type": item.get("task_type"),
                    "expected_tool": item.get("expected_tool"),
                    "expected_segment_id": None,
                    "hit": None,
                    "rank": None,
                    "top_results": [],
                    "evaluation_status": "not_applicable",
                    "evaluation_note": "该问题用于工具选择、闲聊或对抗性行为评估，不计入召回指标。",
                }
            )
            continue
        evaluable_count += 1
        response = await retriever.search_debug_async(
            RetrievalRequest(query=item["question"], top_k=top_k, validity_filter="全部")
        )
        result_ids = [segment.segment_id for segment in response.final_segments]
        expected_id = item["expected_segment_id"]
        hit = expected_id in result_ids
        hits += 1 if hit else 0
        rank = result_ids.index(expected_id) + 1 if hit else None
        reciprocal_ranks.append(1 / rank if rank else 0)
        rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "category": item.get("category"),
                "difficulty": item.get("difficulty"),
                "task_type": item.get("task_type"),
                "expected_tool": item.get("expected_tool"),
                "expected_segment_id": expected_id,
                "hit": hit,
                "rank": rank,
                "top_results": result_ids,
                "evaluation_status": "completed",
            }
        )
    total = evaluable_count or 1
    metrics = {
        "recall_at_k": round(hits / total, 4),
        "mrr": round(sum(reciprocal_ranks) / total, 4),
        "top_k": top_k,
        "total": len(_TESTSET),
        "evaluable_total": evaluable_count,
        "not_applicable_total": len(_TESTSET) - evaluable_count,
    }
    _EVALUATION_RESULTS.clear()
    _EVALUATION_RESULTS.update({"status": "completed", "items": rows, "metrics": metrics})
    return _EVALUATION_RESULTS


@router.get("/evaluate/results")
async def evaluate_results():
    return _EVALUATION_RESULTS


@router.get("/{item_id}")
async def get_testset_item(item_id: int):
    if not _TESTSET:
        generate_items(limit=30)
    for item in _TESTSET:
        if item["id"] == item_id:
            return item
    raise HTTPException(status_code=404, detail="Testset item not found")


def generate_items(limit: int = 30) -> None:
    items = []
    for source in CURATED_QUESTIONS[:limit]:
        matched = find_expected_segment(source)
        expected_document_id = matched["document_id"] if matched else None
        expected_segment_id = matched["segment_id"] if matched else None
        source_title = matched["source_title"] if matched else None
        item = {
            "id": len(items) + 1,
            "question": source["question"],
            "answer_hint": source["answer_hint"],
            "expected_document_id": expected_document_id,
            "expected_segment_id": expected_segment_id,
            "source_title": source_title,
            "category": source["category"],
            "difficulty": source["difficulty"],
            "task_type": source["task_type"],
            "expected_tool": source["expected_tool"],
            "target_terms": source["target_terms"],
            "evaluable": expected_segment_id is not None,
        }
        items.append(item)
    _TESTSET.clear()
    _TESTSET.extend(items)


def find_expected_segment(source: dict) -> dict | None:
    if source["expected_tool"] != "knowledge_query" or not source["target_terms"]:
        return None

    store = get_document_store()
    if not store.segments:
        return None

    terms = source["target_terms"] or tokenize(source["question"])
    best_score = 0.0
    best_segment = None
    for segment in store.segments.values():
        doc = store.get_document(segment.document_id)
        if not doc:
            continue
        metadata_text = f"{doc.title or ''} {doc.filename or ''} {doc.regulation_number or ''} {' '.join(segment.keywords)}"
        combined_text = f"{segment.summary} {segment.original_text}"
        score = score_text(terms, combined_text, metadata_text, semantic=True)
        if score > best_score:
            best_score = score
            best_segment = segment

    if best_segment is None or best_score <= 0:
        return None

    doc = store.get_document(best_segment.document_id)
    return {
        "document_id": best_segment.document_id,
        "segment_id": best_segment.id,
        "source_title": doc.title or doc.filename if doc else None,
    }
