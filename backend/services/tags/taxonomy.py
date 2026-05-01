from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TaxonomyNode:
    code: str
    name: str
    description: str = ""
    keywords: tuple[str, ...] = ()
    children: tuple["TaxonomyNode", ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class TaxonomyDimension:
    code: str
    name: str
    description: str
    nodes: tuple[TaxonomyNode, ...]


TAXONOMY: tuple[TaxonomyDimension, ...] = (
    TaxonomyDimension(
        code="business_domain",
        name="业务领域",
        description="政策调整的海关核心业务板块。",
        nodes=(
            TaxonomyNode(
                code="goods_clearance",
                name="货物通关监管",
                description="进出口货物申报、查验、放行、转关、退运、暂时进出境等货管业务。",
                keywords=("进出口货物", "申报", "报关", "查验", "放行", "转关", "退运", "暂时进出境"),
                children=(
                    TaxonomyNode("declaration", "申报与报关", "报关单、随附单证、提前申报、两步申报、集中申报。", ("申报", "报关单", "随附单证", "两步申报", "集中申报")),
                    TaxonomyNode("inspection_release", "查验与放行", "货物查验、径行开验、取样、放行和后续处置。", ("查验", "放行", "取样", "验核")),
                    TaxonomyNode("transit_transfer", "转关过境转运", "转关运输、过境、转运、通运及运输期限。", ("转关", "过境", "转运", "通运")),
                    TaxonomyNode("temporary_return", "暂时进出境与退运", "暂时进口出口、直接退运、退关、原状退运。", ("暂时进出境", "退运", "退关", "复运")),
                ),
            ),
            TaxonomyNode(
                code="tax_origin",
                name="税收征管与原产地",
                description="关税、进口环节税、完税价格、商品归类、优惠原产地和贸易协定适用。",
                keywords=("征税", "关税", "完税价格", "计税价格", "商品归类", "原产地", "协定税率"),
                children=(
                    TaxonomyNode("tax_collection", "征税与税款管理", "税款缴纳、滞纳金、补征追征、退补税。", ("征税", "税款", "滞纳金", "补征", "追征")),
                    TaxonomyNode("valuation_classification", "估价与商品归类", "完税价格、计税价格、价格审定、商品归类。", ("完税价格", "计税价格", "价格审定", "商品归类")),
                    TaxonomyNode("preferential_origin", "优惠原产地", "协定税率、特惠税率、直接运输、原产地证书/声明、核查。", ("优惠原产地", "协定税率", "特惠税率", "直接运输", "原产地证书")),
                    TaxonomyNode("fta_rules", "自贸协定规则", "RCEP、亚太贸易协定、双边自贸协定、CEPA 等协定项下规则。", ("自由贸易协定", "RCEP", "亚太贸易协定", "CEPA", "协定")),
                ),
            ),
            TaxonomyNode(
                code="bonded_special_area",
                name="保税与特殊区域",
                description="加工贸易、保税监管场所、综合保税区和特殊区域进出区管理。",
                keywords=("保税", "加工贸易", "综合保税区", "保税监管场所", "保税物流", "出口加工区"),
                children=(
                    TaxonomyNode("processing_trade", "加工贸易", "加工贸易手册、电子账册、单耗、边角料、外发加工、深加工结转。", ("加工贸易", "单耗", "边角料", "深加工结转", "外发加工")),
                    TaxonomyNode("bonded_places", "保税监管场所", "保税仓库、出口监管仓库、保税物流中心、保税物流园区。", ("保税仓库", "出口监管仓库", "保税物流中心", "保税物流园区")),
                    TaxonomyNode("special_zones", "海关特殊监管区域", "综合保税区、保税区、保税港区、出口加工区等封闭区域。", ("综合保税区", "保税区", "保税港区", "出口加工区")),
                    TaxonomyNode("zone_flow", "进出区与区内流转", "一线二线、区内流转、集中申报、内销征税、免税设备监管。", ("进出区", "一线", "二线", "区内流转", "内销")),
                ),
            ),
            TaxonomyNode(
                code="inspection_quarantine",
                name="检验检疫与安全准入",
                description="国境卫生、动植物检疫、食品安全、商品检验、境外企业注册和口岸安全。",
                keywords=("检验检疫", "卫生检疫", "动植物检疫", "食品安全", "商品检验", "境外生产企业注册"),
                children=(
                    TaxonomyNode("health_quarantine", "国境卫生检疫", "检疫传染病、监测传染病、卫生处理、健康申明。", ("卫生检疫", "检疫传染病", "健康申明", "卫生处理")),
                    TaxonomyNode("animal_plant", "动植物检疫", "动植物及产品、检疫物、有害生物、截留处理。", ("动植物", "检疫物", "有害生物", "截留")),
                    TaxonomyNode("food_safety", "进出口食品安全", "进口食品、境外生产企业注册、食品安全卫生体系。", ("进口食品", "食品安全", "境外生产企业", "注册")),
                    TaxonomyNode("commodity_inspection", "进出口商品检验", "法检目录、商品质量安全、检验监管。", ("商品检验", "法检目录", "质量安全")),
                    TaxonomyNode("risk_warning", "检疫风险预警", "疫情通报、风险预警、暂停进口、应急处置。", ("风险预警", "疫情", "暂停进口", "应急")),
                ),
            ),
            TaxonomyNode(
                code="articles_personal_items",
                name="物品与个人通关",
                description="旅客行李、邮递寄递、快件、免税购物、常驻机构和外交物品。",
                keywords=("行李物品", "旅客", "邮递", "寄递", "快件", "免税", "自用物品"),
                children=(
                    TaxonomyNode("passenger_baggage", "旅客行李物品", "红绿通道、合理自用、分离运输、过境人员行李。", ("行李物品", "旅客", "红绿通道", "合理自用", "分离运输")),
                    TaxonomyNode("mail_express", "邮递寄递快件", "国际邮件、邮递物品、快件监管、寄递安全。", ("邮递", "寄递", "快件", "邮件")),
                    TaxonomyNode("duty_free_personal", "免税与个人税收", "旅客免税、离岛免税、个人物品税款。", ("免税", "离岛", "个人物品", "税款")),
                    TaxonomyNode("special_personnel_items", "特定人员机构物品", "外交人员、常驻机构、非居民长期旅客、留学人才自用物品。", ("外交", "常驻机构", "非居民长期旅客", "留学人才")),
                ),
            ),
            TaxonomyNode(
                code="transport_port",
                name="运输工具与口岸场所",
                description="船舶、车辆、航空器、集装箱、监管场所、口岸查验设施和口岸开放管理。",
                keywords=("运输工具", "船舶", "车辆", "航空器", "集装箱", "口岸", "监管场所"),
                children=(
                    TaxonomyNode("transport_means", "运输工具监管", "国际航行船舶、航空器、车辆、进出境运输工具申报检查。", ("运输工具", "船舶", "航空器", "车辆")),
                    TaxonomyNode("containers_equipment", "集装箱与运输设备", "集装箱、集装箱式货车车厢、运输设备监管。", ("集装箱", "运输设备", "车厢")),
                    TaxonomyNode("ports_sites", "口岸与监管场所", "口岸开放、查验设施、监管区、监管场所设立和验收。", ("口岸", "监管场所", "监管区", "查验设施")),
                    TaxonomyNode("cross_border_transport", "跨境运输企业与人员", "承运企业、车辆、驾驶员、港澳公路货运。", ("承运", "驾驶员", "港澳", "公路货运")),
                ),
            ),
            TaxonomyNode(
                code="enterprise_credit_risk",
                name="企业管理信用与风险",
                description="海关注册备案、AEO 信用管理、风险管理、稽查核查和后续监管。",
                keywords=("注册登记", "备案", "企业信用", "AEO", "风险管理", "稽查", "核查"),
                children=(
                    TaxonomyNode("registration_filing", "注册登记与备案", "报关单位、进出口收发货人、相关企业注册或备案。", ("注册登记", "备案", "报关单位")),
                    TaxonomyNode("credit_aeo", "信用管理与 AEO", "高级认证企业、失信企业、信用修复、AEO 互认。", ("信用", "高级认证企业", "失信企业", "信用修复", "AEO")),
                    TaxonomyNode("risk_management", "风险管理", "风险信息收集、评估、处置、预警、联合防控。", ("风险管理", "风险评估", "风险处置", "风险预警")),
                    TaxonomyNode("audit_verification", "稽查核查", "海关稽查、保税核查、企业核查、后续监管。", ("稽查", "核查", "后续监管")),
                ),
            ),
            TaxonomyNode(
                code="enforcement_relief",
                name="执法办案与救济",
                description="缉私、行政处罚、行政许可、行政复议、行政赔偿、听证和信息公开。",
                keywords=("行政处罚", "行政复议", "行政许可", "行政裁定", "行政赔偿", "听证", "走私", "缉私"),
                children=(
                    TaxonomyNode("anti_smuggling", "缉私与走私处理", "走私行为、缉私侦查、查扣、移送、罚没处置。", ("走私", "缉私", "查扣", "罚没")),
                    TaxonomyNode("administrative_penalty", "行政处罚程序", "立案、调查取证、告知听证、处罚决定、执行。", ("行政处罚", "立案", "调查", "听证", "执行")),
                    TaxonomyNode("licensing_ruling", "行政许可与裁定", "行政许可、预裁定、行政裁定、关务公开。", ("行政许可", "预裁定", "行政裁定", "关务公开")),
                    TaxonomyNode("reconsideration_compensation", "复议诉讼与赔偿", "行政复议、行政诉讼衔接、行政赔偿。", ("行政复议", "行政诉讼", "行政赔偿")),
                ),
            ),
            TaxonomyNode(
                code="ip_trade_controls",
                name="知识产权与贸易管制",
                description="知识产权海关保护、禁限管理、许可证件、反倾销反补贴、战略物项和特殊商品。",
                keywords=("知识产权", "禁限", "许可证", "反倾销", "反补贴", "战略物项", "可制毒"),
                children=(
                    TaxonomyNode("ip_protection", "知识产权海关保护", "备案、申请保护、扣留、担保、侵权货物处置。", ("知识产权", "备案", "侵权货物", "扣留")),
                    TaxonomyNode("prohibited_restricted", "禁止限制进出口", "禁止性管理、限制性管理、许可证件、配额。", ("禁止", "限制", "许可证", "配额")),
                    TaxonomyNode("trade_remedy", "贸易救济措施", "反倾销、反补贴、保障措施、期终复审。", ("反倾销", "反补贴", "保障措施", "复审")),
                    TaxonomyNode("sensitive_goods", "敏感特殊商品", "药品、可制毒化学品、固体废物、濒危物种、金伯利进程。", ("药品", "可制毒", "固体废物", "濒危", "金伯利")),
                ),
            ),
            TaxonomyNode(
                code="new_trade_regional",
                name="新业态与区域政策",
                description="跨境电商、海南自由贸易港、横琴、平潭、珠澳跨境工业区等区域制度。",
                keywords=("跨境电子商务", "跨境电商", "海南自由贸易港", "横琴", "平潭", "珠澳"),
                children=(
                    TaxonomyNode("cross_border_ecommerce", "跨境电子商务", "1210、9610、9710、9810、出口退运、跨境电商保税。", ("跨境电子商务", "跨境电商", "1210", "9610", "9710", "9810")),
                    TaxonomyNode("hainan_free_port", "海南自由贸易港", "零关税、离岛免税、洋浦、海南监管政策。", ("海南", "自由贸易港", "零关税", "离岛免税", "洋浦")),
                    TaxonomyNode("cooperation_zones", "合作区与试验区", "横琴、平潭、珠澳跨境工业区、特定合作区域。", ("横琴", "平潭", "珠澳", "合作区", "试验区")),
                    TaxonomyNode("frontier_border_trade", "边境与小额贸易", "边境贸易、小额贸易、边民互市和特殊通道。", ("边境", "小额贸易", "互市")),
                ),
            ),
        ),
    ),
    TaxonomyDimension(
        code="regulatory_object",
        name="监管对象",
        description="政策直接约束或监管的对象类型。",
        nodes=(
            TaxonomyNode("cargo", "货物", "进出口货物、监管货物、保税货物、特殊货物。", ("货物", "进出口货物", "监管货物", "保税货物")),
            TaxonomyNode("articles", "物品", "行李物品、邮递物品、快件、免税品。", ("物品", "行李", "邮递", "快件")),
            TaxonomyNode("people", "人员", "进出境人员、旅客、企业相关人员、船员。", ("人员", "旅客", "船员")),
            TaxonomyNode("transport", "运输工具与设备", "船舶、航空器、车辆、集装箱和其他运输设备。", ("运输工具", "船舶", "航空器", "车辆", "集装箱")),
            TaxonomyNode("enterprise", "企业与机构", "进出口收发货人、报关企业、区内企业、境外生产企业、常驻机构。", ("企业", "机构", "报关企业", "境外生产企业")),
            TaxonomyNode("documents_data", "单证数据与系统", "报关单、备案清单、原产地证书、许可证件、电子账册、舱单。", ("报关单", "备案清单", "证书", "许可证", "电子账册", "舱单")),
            TaxonomyNode("rights_assets", "权利与财产", "知识产权、担保、税款、罚没货物和违法所得。", ("知识产权", "担保", "税款", "罚没", "违法所得")),
        ),
    ),
    TaxonomyDimension(
        code="regulatory_stage",
        name="监管环节",
        description="政策适用的业务流程阶段。",
        nodes=(
            TaxonomyNode("pre_entry", "事前准入与备案", "注册备案、许可、资质、原产地备案、知识产权备案。", ("备案", "许可", "注册", "资质")),
            TaxonomyNode("declaration_review", "申报与单证审核", "申报、单证提交、系统验核、补充申报。", ("申报", "单证", "验核", "补充申报")),
            TaxonomyNode("inspection_quarantine_stage", "查验检疫与合格评定", "查验、检验、检疫、取样、检测、鉴定。", ("查验", "检疫", "检验", "取样", "鉴定")),
            TaxonomyNode("tax_guarantee", "征税担保与放行", "税款征收、保证金、担保、放行。", ("征税", "担保", "保证金", "放行")),
            TaxonomyNode("movement_storage", "运输仓储与流转", "转关运输、区内流转、仓储、集中申报、分离运输。", ("运输", "仓储", "流转", "集中申报")),
            TaxonomyNode("post_clearance", "后续监管与核销", "稽查、核查、账册核销、复核、信用复核。", ("稽查", "核查", "核销", "复核")),
            TaxonomyNode("disposal_enforcement", "处置处罚与救济", "退运、销毁、变卖、处罚、复议、赔偿。", ("退运", "销毁", "变卖", "处罚", "复议")),
        ),
    ),
    TaxonomyDimension(
        code="legal_form",
        name="法规形态",
        description="政策文件的法律效力层级和文种类型。",
        nodes=(
            TaxonomyNode("law", "法律", "全国人大及其常委会制定的法律。", ("主席令", "全国人大", "法律")),
            TaxonomyNode("administrative_regulation", "行政法规", "国务院令、国务院批准发布的行政法规。", ("国务院令", "行政法规")),
            TaxonomyNode("department_rule", "部门规章", "海关总署令及相关部门规章。", ("海关总署令", "部门规章")),
            TaxonomyNode("normative_document", "规范性文件", "公告、通知、通告、批复、规定等规范性文件。", ("公告", "通知", "通告", "批复")),
            TaxonomyNode("treaty_agreement", "条约协定规则", "自由贸易协定、国际条约、双边安排项下规则。", ("协定", "条约", "安排")),
            TaxonomyNode("technical_catalog", "目录清单标准", "目录、名单、商品编号、监管条件、技术规范。", ("目录", "名单", "商品编号", "标准", "规范")),
        ),
    ),
    TaxonomyDimension(
        code="policy_attribute",
        name="政策属性",
        description="制度工具、管理强度和政策导向。",
        nodes=(
            TaxonomyNode("procedure_rule", "程序规范", "申报、审批、备案、听证、复议、处罚等程序性规则。", ("程序", "申请", "审批", "听证")),
            TaxonomyNode("substantive_obligation", "实体义务", "禁止、限制、如实申报、配合检查、缴税、提交单证等义务。", ("应当", "不得", "禁止", "缴纳")),
            TaxonomyNode("facilitation", "便利化措施", "提前申报、两步申报、AEO 便利、免担保、优先办理。", ("便利", "提前申报", "两步申报", "优先", "免除担保")),
            TaxonomyNode("risk_control", "风险防控", "风险监测、预警、布控、应急处置、暂停进口。", ("风险", "预警", "应急", "布控")),
            TaxonomyNode("tax_preference", "税收优惠", "免征、减征、退税、零关税、协定税率。", ("免征", "减征", "退税", "零关税", "协定税率")),
            TaxonomyNode("penalty_liability", "处罚责任", "行政处罚、刑事责任、罚款、没收、信用惩戒。", ("处罚", "罚款", "没收", "刑事责任", "惩戒")),
        ),
    ),
    TaxonomyDimension(
        code="region_scenario",
        name="区域场景",
        description="政策适用的空间范围、区域制度和口岸场景。",
        nodes=(
            TaxonomyNode("national", "全国通用", "全国口岸和海关监管业务普遍适用。", ("全国", "海关")),
            TaxonomyNode("port", "口岸现场", "港口、机场、陆路口岸、邮件互换局、监管作业现场。", ("口岸", "机场", "港口", "现场")),
            TaxonomyNode("special_customs_area", "特殊监管区域", "综合保税区、保税区、出口加工区、保税物流中心等。", ("综合保税区", "特殊监管区域", "保税")),
            TaxonomyNode("free_trade_port_zone", "自贸港与合作区", "海南自由贸易港、横琴、平潭、珠澳跨境工业区等。", ("海南", "横琴", "平潭", "珠澳")),
            TaxonomyNode("hongkong_macao_taiwan", "港澳台相关", "内地与港澳 CEPA、港澳公路货运、对台小额贸易等。", ("香港", "澳门", "台湾", "CEPA")),
            TaxonomyNode("international_agreement", "国际协定成员", "自贸协定成员国、条约缔约方和境外主管机构。", ("成员国", "协定", "境外")),
        ),
    ),
    TaxonomyDimension(
        code="effect_status",
        name="时效状态",
        description="政策文本当前或历史效力状态。",
        nodes=(
            TaxonomyNode("effective", "现行有效", "当前有效的法律、法规、规章或政策。", ("现行有效",)),
            TaxonomyNode("amended", "已被修改", "仍有历史版本意义但已被后续决定修改。", ("已被修改", "修改")),
            TaxonomyNode("expired_repealed", "失效废止", "被废止、被替代、期限届满或明确失效。", ("失效", "废止", "同时废止")),
            TaxonomyNode("draft_history", "历史沿革", "用于追溯制度演变、修订沿革、旧版规则。", ("修订沿革", "历史")),
        ),
    ),
)


def flatten_taxonomy() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def walk(nodes: tuple[TaxonomyNode, ...], dimension: TaxonomyDimension, parent_code: str | None, level: int) -> None:
        for node in nodes:
            rows.append(
                {
                    "code": node.code,
                    "name": node.name,
                    "dimension": dimension.code,
                    "dimension_name": dimension.name,
                    "parent_code": parent_code,
                    "level": level,
                    "description": node.description,
                    "keywords": list(node.keywords),
                }
            )
            walk(node.children, dimension, node.code, level + 1)

    for dimension in TAXONOMY:
        walk(dimension.nodes, dimension, None, 1)
    return rows


def taxonomy_to_tree() -> dict[str, Any]:
    return {
        "id": "customs-policy-taxonomy",
        "name": "海关政策多维标签体系",
        "dimensions": [
            {
                "code": dimension.code,
                "name": dimension.name,
                "description": dimension.description,
                "count": len(flatten_dimension(dimension)),
                "children": [node_to_dict(node, dimension, None, 1) for node in dimension.nodes],
            }
            for dimension in TAXONOMY
        ],
    }


def flatten_dimension(dimension: TaxonomyDimension) -> list[TaxonomyNode]:
    items: list[TaxonomyNode] = []

    def walk(nodes: tuple[TaxonomyNode, ...]) -> None:
        for node in nodes:
            items.append(node)
            walk(node.children)

    walk(dimension.nodes)
    return items


def node_to_dict(node: TaxonomyNode, dimension: TaxonomyDimension, parent_code: str | None, level: int) -> dict[str, Any]:
    return {
        "id": f"{dimension.code}:{node.code}",
        "code": node.code,
        "name": node.name,
        "dimension": dimension.code,
        "dimension_name": dimension.name,
        "parent_code": parent_code,
        "level": level,
        "description": node.description,
        "keywords": list(node.keywords),
        "children": [node_to_dict(child, dimension, node.code, level + 1) for child in node.children],
    }
