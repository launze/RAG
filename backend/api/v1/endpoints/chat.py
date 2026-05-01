import json
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse

from backend.config import get_settings
from backend.schemas.chat import ChatModelOption, ChatRequest, ChatResponse
from backend.schemas.retrieval import RetrievalRequest
from backend.services.app_logs import record_app_log
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.llm_service import chat_json, chat_text, chat_text_stream_with_trace
from backend.services.retrieval.multi_path import retriever
from backend.services.system_settings import enabled_model_options, resolve_answer_model_id, resolve_intent_model_id, resolve_tool_model_id
from backend.services.tool_registry import execute_registered_tool, enabled_tool_names, list_tool_templates, tool_prompt_catalog


router = APIRouter()


@router.get("/tools")
async def tools():
    return {"tools": list_tool_templates()}


@router.get("/models", response_model=list[ChatModelOption])
async def models():
    return enabled_model_options()


@router.post("/completions", response_model=ChatResponse)
async def completions(request: ChatRequest):
    started = time.perf_counter()
    try:
        plan = await plan_agent(request)
        tool_results = await execute_agent_tools(request.query, plan)
        knowledge_result = tool_results.get("knowledge_query") or {}
        debug = knowledge_result.get("debug")
        final_segments = debug.final_segments if debug else []
        sources = [item.model_dump() for item in final_segments]
        injected_segments = build_injected_segments(final_segments)
        documents = build_source_documents(final_segments)
        followup_questions = build_followup_questions(request.query, plan, final_segments, tool_results)
        tool_calls = [item["call"] for item in tool_results.values()]
        frontend_actions = collect_frontend_actions(tool_results)
        if should_return_tool_answer(tool_results, final_segments):
            response = ChatResponse(
                answer=build_no_source_answer(plan, tool_results),
                sources=sources,
                injected_segments=injected_segments,
                documents=documents,
                frontend_actions=frontend_actions,
                tool_calls=tool_calls,
                model=None,
                followup_questions=followup_questions,
            )
            await record_chat_log(request, response, plan, tool_results, started, action="chat_completion")
            return response
        answer_model_id = resolve_answer_model_id(request.answer_model_id, request.model_id)
        system_prompt, user_prompt = build_answer_prompts(request.query, final_segments, plan, tool_results, request.history)
        answer, model = await chat_text(system_prompt, user_prompt, model_id=answer_model_id)
        tool_calls.append({"name": "chat_completion", "arguments": {"model_id": model["id"]}})
        response = ChatResponse(
            answer=answer,
            sources=sources,
            injected_segments=injected_segments,
            documents=documents,
            frontend_actions=frontend_actions,
            tool_calls=tool_calls,
            model=model,
            followup_questions=followup_questions,
        )
        await record_chat_log(request, response, plan, tool_results, started, action="chat_completion")
        return response
    except Exception as exc:
        await record_app_log(
            module="chat",
            action="chat_completion",
            level="error",
            status="failed",
            title=f"问答请求失败：{request.query[:80]}",
            message=str(exc),
            query=request.query,
            duration_ms=int((time.perf_counter() - started) * 1000),
            meta={"error_type": exc.__class__.__name__},
        )
        raise


@router.post("/debug-stream")
async def debug_stream(request: ChatRequest):
    return EventSourceResponse(stream_chat_debug(request))


@router.get("/conversations")
async def conversations():
    return {"items": []}


async def stream_chat_debug(request: ChatRequest) -> AsyncIterator[dict]:
    started = time.perf_counter()
    final_payload = None
    plan = {}
    tool_results = {}
    try:
        yield sse_event(
            "step",
            "接收问题",
            {
                "query": request.query,
                "intent_model_id": resolve_intent_model_id(request.intent_model_id, request.fast_model_id),
                "tool_model_id": resolve_tool_model_id(request.tool_model_id),
                "answer_model_id": resolve_answer_model_id(request.answer_model_id, request.model_id),
                "history_count": len(request.history),
            },
            started,
        )

        plan = await plan_agent(request)
        yield sse_event("agent_plan", "完成意图理解与工具规划", plan, started)

        for tool_name in plan.get("tools", []):
            call = agent_tool_call(tool_name, request.query, plan)
            yield sse_event("tool_call", tool_title(tool_name, "call"), call, started)
            result = await execute_agent_tool(tool_name, request.query, plan)
            tool_results[tool_name] = result
            yield sse_event("tool_result", tool_title(tool_name, "result"), result["payload"], started)

        knowledge_result = tool_results.get("knowledge_query") or {}
        debug = knowledge_result.get("debug")
        final_segments = debug.final_segments if debug else []
        sources = [item.model_dump() for item in final_segments]
        injected_segments = build_injected_segments(final_segments)
        documents = build_source_documents(final_segments)
        followup_questions = build_followup_questions(request.query, plan, final_segments, tool_results)
        frontend_actions = collect_frontend_actions(tool_results)

        if tool_results and (not sources or should_return_tool_answer(tool_results, final_segments)):
            answer = build_no_source_answer(plan, tool_results)
            payload = {
                "answer": answer,
                "sources": sources,
                "injected_segments": injected_segments,
                "documents": documents,
                "frontend_actions": frontend_actions,
                "tool_calls": [item["call"] for item in tool_results.values()],
                "model": None,
                "followup_questions": followup_questions,
            }
            final_payload = payload
            yield sse_event("answer", "生成回答", payload, started)
            yield sse_event("done", "完成", payload, started)
            return

        system_prompt, user_prompt = build_answer_prompts(request.query, final_segments, plan, tool_results, request.history)
        answer_model_id = resolve_answer_model_id(request.answer_model_id, request.model_id)
        selected_model = get_settings().resolve_chat_model(answer_model_id)
        chat_tool_call = {
            "name": "chat_completion",
            "arguments": {
                "model_id": selected_model["id"],
                "provider": selected_model["provider"],
                "model": selected_model["model"],
                "temperature": 0.2,
            },
        }
        yield sse_event(
            "tool_call",
            "调用大模型",
            {
                **chat_tool_call,
                "request_preview": {
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "injected_segments": injected_segments,
                },
            },
            started,
        )
        answer = ""
        model = None
        request_payload = None
        raw_response = None
        async for stream_item in chat_text_stream_with_trace(system_prompt, user_prompt, model_id=answer_model_id):
            if stream_item["type"] == "meta":
                model = stream_item["model"]
                request_payload = stream_item["request"]
                yield sse_event(
                    "answer_start",
                    "开始生成回答",
                    {"model": model, "request": request_payload},
                    started,
                )
            elif stream_item["type"] == "delta":
                answer += stream_item["delta"]
                yield sse_event(
                    "answer_delta",
                    "生成回答中",
                    {"delta": stream_item["delta"], "model": stream_item["model"]},
                    started,
                )
            elif stream_item["type"] == "done":
                answer = stream_item["answer"]
                model = stream_item["model"]
                request_payload = stream_item["request"]
                raw_response = stream_item["raw_response"]
        yield sse_event(
            "model_result",
            "大模型返回",
            {
                "model": model,
                "request": request_payload,
                "raw_response": raw_response,
                "answer": answer,
            },
            started,
        )

        payload = {
            "answer": answer,
            "sources": sources,
            "injected_segments": injected_segments,
            "documents": documents,
            "frontend_actions": frontend_actions,
            "tool_calls": [item["call"] for item in tool_results.values()] + [chat_tool_call],
            "model": model,
            "followup_questions": followup_questions,
        }
        final_payload = payload
        yield sse_event("answer", "生成回答", payload, started)
        yield sse_event("done", "完成", payload, started)
    except Exception as exc:
        await record_app_log(
            module="chat",
            action="chat_stream",
            level="error",
            status="failed",
            title=f"问答流式调试失败：{request.query[:80]}",
            message=str(exc),
            query=request.query,
            duration_ms=int((time.perf_counter() - started) * 1000),
            meta={"error_type": exc.__class__.__name__, "plan": plan},
        )
        yield sse_event("error", "执行失败", {"message": str(exc), "type": exc.__class__.__name__}, started)
    finally:
        if final_payload is not None:
            await record_app_log(
                module="chat",
                action="chat_stream",
                status="completed",
                title=f"问答智能体：{request.query[:80]}",
                message=build_chat_summary(final_payload, plan, tool_results),
                query=request.query,
                duration_ms=int((time.perf_counter() - started) * 1000),
                meta={
                    "intent": plan.get("intent"),
                    "route": plan.get("route"),
                    "rewritten_query": plan.get("rewritten_query"),
                    "tools": plan.get("tools", []),
                    "source_count": len(final_payload.get("sources") or []),
                    "document_count": len(final_payload.get("documents") or []),
                    "model": final_payload.get("model"),
                    "tool_calls": final_payload.get("tool_calls", []),
                    "answer_preview": (final_payload.get("answer") or "")[:600],
                },
            )


async def run_knowledge_query(query: str):
    return await retriever.search_debug_async(
        RetrievalRequest(query=query, top_k=3, max_candidates=24, query_understanding_mode="llm")
    )


async def plan_agent(request: ChatRequest) -> dict:
    intent = await classify_request_intent(request)
    if intent.get("route") == "direct_answer":
        return {
            "intent": intent.get("intent") or "general",
            "route": "direct_answer",
            "tools": [],
            "rewritten_query": intent.get("rewritten_query") or fallback_rewritten_query(request),
            "tag_ids": [],
            "must_terms": [],
            "optional_terms": [],
            "validity_preference": "",
            "followup_of": intent.get("followup_of") or "",
            "answer_strategy": intent.get("answer_strategy") or "无需调用知识库或工具，直接由问答模型回答。",
            "intent_model_id": resolve_intent_model_id(request.intent_model_id, request.fast_model_id),
            "tool_model_id": "",
        }

    system_prompt = "你是海关问答智能体的工具规划器。只输出 JSON。"
    history_context = format_chat_history(request.history)
    user_prompt = f"""
最近对话：
{history_context}

用户问题：{request.query}

第一道意图识别：
{json.dumps(intent, ensure_ascii=False, indent=2)}

可用工具：
{tool_prompt_catalog()}

请输出 JSON：
{{
  "intent": "policy_qa/document_fulltext/document_lookup/document_list/knowledge_stats/source_status/declaration_status/commodity_classification/mixed/general",
  "tools": ["knowledge_query"],
  "rewritten_query": "用于政策检索的改写问题",
  "tag_ids": [],
  "must_terms": [],
  "optional_terms": [],
  "validity_preference": "现行有效/历史版本/全部/空",
  "source_status": "pending/completed/failed/all/空",
  "followup_of": "如果是追问，说明承接的上一轮主题；否则为空字符串",
  "answer_strategy": "如何回答用户"
}}

规则：
- 只能从“可用工具”列表中选择工具；未列出的工具视为禁用，不能选择。
- 政策法规问题必须选择 knowledge_query。
- 统计、数量、库内文件数、已入库数量问题选择 knowledge_stats，不要选择 knowledge_query。
- 全文、原文、查看某文件内容问题选择 document_fulltext，不要让模型输出全文。
- “某领域有哪些文件、列出文件、某部门有哪些法规”选择 document_list_by_filter 或 document_lookup。
- “哪些未入库、失败文件、入库状态”选择 source_file_status。
- 如果可用工具中包含报关单或商品归类类工具，才可以选择；否则在 answer_strategy 说明当前未接入或已禁用，不要编造业务结果、税号或外部系统状态。
- mixed 可以多选工具。
- 如果用户问题是“这个/上述/继续/追问/还有哪些/第二条/该文件/这些要求”等承接表达，必须结合最近对话改写 rewritten_query，保留上一轮文件名、条款、业务对象和限定条件。
- rewritten_query 必须是可独立检索的完整问题，不能只输出代词或省略句。
"""
    try:
        plan = await chat_json(system_prompt, user_prompt, temperature=0.1, model_id=resolve_tool_model_id(request.tool_model_id))
    except Exception as exc:
        plan = {
            "intent": "policy_qa",
            "tools": ["knowledge_query"],
            "rewritten_query": fallback_rewritten_query(request),
            "tag_ids": [],
            "must_terms": [],
            "optional_terms": [],
            "answer_strategy": "LLM规划失败，回退到政策知识库检索。",
            "error": str(exc),
        }
    requested_tools = plan.get("tools")
    tools = normalize_tools(requested_tools)
    if not tools and not isinstance(requested_tools, list):
        tools = ["knowledge_query"]
    plan["tools"] = tools
    plan["route"] = intent.get("route") or "tool_or_retrieval"
    plan["intent_route"] = intent
    plan["intent_model_id"] = resolve_intent_model_id(request.intent_model_id, request.fast_model_id)
    plan["tool_model_id"] = resolve_tool_model_id(request.tool_model_id)
    plan["rewritten_query"] = plan.get("rewritten_query") or request.query
    if should_rewrite_as_followup(request.query, request.history) and plan["rewritten_query"].strip() == request.query.strip():
        plan["rewritten_query"] = fallback_rewritten_query(request)
        plan["followup_rewrite_fallback"] = True
    plan["followup_of"] = plan.get("followup_of") or ""
    return plan


async def classify_request_intent(request: ChatRequest) -> dict:
    system_prompt = "你是海关问答智能体的第一道意图识别器。只输出 JSON。"
    history_context = format_chat_history(request.history, limit=4)
    user_prompt = f"""
最近对话：
{history_context}

用户问题：{request.query}

请判断是否需要调用知识库或工具。只做粗分流，不做具体工具参数规划。

输出 JSON：
{{
  "route": "tool_or_retrieval/direct_answer",
  "intent": "policy_qa/metadata_tool/document_view/operations/external_business/general/mixed",
  "rewritten_query": "结合上下文后的完整问题",
  "followup_of": "追问承接对象；否则为空字符串",
  "answer_strategy": "一句话说明为什么这样分流"
}}

分流规则：
- 海关政策法规、文件依据、条款解释、统计知识库文件、查看全文、列文件、入库状态、报关单、商品归类等问题，都输出 tool_or_retrieval。
- 闲聊、解释一般概念、与本地知识库无关且不需要外部业务系统的问题，输出 direct_answer。
- 追问要结合最近对话补全 rewritten_query，不能只保留代词。
"""
    try:
        intent = await chat_json(
            system_prompt,
            user_prompt,
            temperature=0,
            model_id=resolve_intent_model_id(request.intent_model_id, request.fast_model_id),
        )
    except Exception as exc:
        return {
            "route": "tool_or_retrieval",
            "intent": "policy_qa",
            "rewritten_query": fallback_rewritten_query(request),
            "followup_of": "",
            "answer_strategy": "意图识别失败，保守进入工具规划。",
            "error": str(exc),
        }
    route = intent.get("route")
    if route not in {"tool_or_retrieval", "direct_answer"}:
        intent["route"] = "tool_or_retrieval"
    intent["rewritten_query"] = intent.get("rewritten_query") or fallback_rewritten_query(request)
    return intent


def should_rewrite_as_followup(query: str, history: list) -> bool:
    if not history:
        return False
    normalized = query.strip()
    markers = ("这个", "上述", "上面", "继续", "还有", "第二", "第三", "第几", "该", "这些", "它", "其", "处罚", "材料", "依据")
    return len(normalized) <= 18 or any(marker in normalized for marker in markers)


def fallback_rewritten_query(request: ChatRequest) -> str:
    context = latest_followup_context(request.history)
    if not context:
        return request.query
    return f"{context}\n追问：{request.query}"


def latest_followup_context(history: list) -> str:
    for message in reversed(history or []):
        role = getattr(message, "role", None)
        content = getattr(message, "content", None)
        if isinstance(message, dict):
            role = message.get("role", role)
            content = message.get("content", content)
        if not content:
            continue
        text = str(content)
        marker = "上一轮依据片段："
        if marker in text:
            return text.split(marker, 1)[1].strip()[:900]
        if role == "user":
            return f"上一轮问题：{text[:300]}"
        if role == "assistant":
            return f"上一轮回答：{text[:500]}"
    return ""


def normalize_tools(value) -> list[str]:
    available = enabled_tool_names()
    if not isinstance(value, list):
        return []
    tools = []
    for item in value:
        name = str(item)
        if name in available and name not in tools:
            tools.append(name)
    return tools[:4]


async def execute_agent_tools(query: str, plan: dict) -> dict:
    results = {}
    for tool_name in plan.get("tools", []):
        results[tool_name] = await execute_agent_tool(tool_name, query, plan)
    return results


async def execute_agent_tool(tool_name: str, query: str, plan: dict) -> dict:
    call = agent_tool_call(tool_name, query, plan)
    if tool_name == "knowledge_query":
        debug = await retriever.search_debug_async(
            RetrievalRequest(
                query=plan.get("rewritten_query") or query,
                top_k=3,
                max_candidates=24,
                query_understanding_mode="llm",
                query_understanding=plan,
            )
        )
        payload = {
            "tool_name": "knowledge_query",
            "sources": [item.model_dump() for item in debug.final_segments],
            "injected_segments": build_injected_segments(debug.final_segments),
            "documents": build_source_documents(debug.final_segments),
            "path_details": {path: detail.model_dump() for path, detail in debug.path_details.items()},
            "timing": debug.timing,
            "total_candidates": debug.total_candidates,
            "unique_candidates": debug.unique_candidates,
            "candidate_strategy": debug.candidate_strategy,
            "final_segment_ids": [item.segment_id for item in debug.final_segments],
            "debug_trace": debug.debug_trace,
        }
        return {"call": call, "payload": payload, "debug": debug}
    if tool_name == "declaration_query":
        return {
            "call": call,
            "payload": {
                "tool_name": "declaration_query",
                "status": "not_connected",
                "message": "当前未接入报关单业务系统，无法查询真实报关单状态。",
                "required_integration": "需接入报关单状态接口，并提供报关单号、企业权限和状态字段映射。",
            },
        }
    if tool_name == "commodity_classify":
        return {
            "call": call,
            "payload": {
                "tool_name": "commodity_classify",
                "status": "not_connected",
                "message": "当前未接入税则、归类决定或商品知识库，不能给出正式税号。",
                "required_inputs": ["商品名称", "材质/成分", "用途", "加工工艺", "规格型号", "品牌型号"],
            },
        }
    if tool_name in enabled_tool_names():
        payload = await execute_registered_tool(tool_name, agent_tool_arguments(tool_name, query, plan))
        return {"call": call, "payload": payload}
    return {"call": call, "payload": {"status": "unknown_tool"}}


def agent_tool_call(tool_name: str, query: str, plan: dict) -> dict:
    arguments = {"query": query}
    if tool_name == "knowledge_query":
        arguments.update(
            {
                "top_k": 3,
                "max_candidates": 24,
                "query_understanding_mode": "agent_plan",
                "rewritten_query": plan.get("rewritten_query") or query,
            }
        )
    if tool_name in {"document_lookup", "document_fulltext", "document_list_by_filter"}:
        arguments.update({"query": plan.get("rewritten_query") or query, "limit": 20})
    if tool_name == "source_file_status":
        status = plan.get("source_status") if plan.get("source_status") in {"pending", "completed", "failed", "all"} else "all"
        arguments.update({"status": status, "limit": 50})
    return {"name": tool_name, "arguments": arguments}


def agent_tool_arguments(tool_name: str, query: str, plan: dict) -> dict:
    return agent_tool_call(tool_name, query, plan)["arguments"]


def tool_title(tool_name: str, phase: str) -> str:
    labels = {
        "knowledge_query": ("调用知识库检索", "知识库检索完成"),
        "declaration_query": ("调用报关单查询", "报关单查询返回"),
        "commodity_classify": ("调用商品归类辅助", "商品归类辅助返回"),
        "knowledge_stats": ("调用知识库统计", "知识库统计返回"),
        "document_lookup": ("调用文档查找", "文档查找返回"),
        "document_fulltext": ("调用全文预览", "全文预览返回"),
        "document_list_by_filter": ("调用文档列表工具", "文档列表返回"),
        "source_file_status": ("调用源文件状态工具", "源文件状态返回"),
    }
    return labels.get(tool_name, ("调用工具", "工具返回"))[0 if phase == "call" else 1]


def build_answer_prompts(
    query: str,
    final_segments,
    plan: dict | None = None,
    tool_results: dict | None = None,
    history: list | None = None,
) -> tuple[str, str]:
    system_prompt = (
        "你是海关政策问答智能体。根据用户问题、工具规划、工具结果和给定检索片段回答。"
        "政策依据只能来自检索片段；未接入的业务工具必须明确说明能力边界，不能编造报关单状态、税号或外部系统结果。"
        "如果工具规划 route 为 direct_answer 且没有检索片段，可以作为通用问答直接回答，并说明本次未引用本地知识库。"
        "回答应简洁、可操作，并标明主要依据文件。"
    )
    context = "\n\n".join(
        [
            (
                f"[{index}] 文件：{item.title or item.filename}\n"
                f"父段：{item.parent_title or '未标明'}\n"
                f"父段摘要：{item.parent_summary or '无'}\n"
                f"条款：{item.article_no or item.section_path or '未标明'}\n"
                f"摘要：{item.summary}\n"
                f"原文：{item.original_text[:1600]}"
            )
            for index, item in enumerate(final_segments, start=1)
        ]
    )
    tool_context = summarize_tool_results(tool_results or {})
    history_context = format_chat_history(history or [])
    return system_prompt, (
        f"最近对话：\n{history_context}\n\n"
        f"用户问题：{query}\n\n"
        f"工具规划：\n{json.dumps(plan or {}, ensure_ascii=False, indent=2)}\n\n"
        f"工具结果：\n{tool_context}\n\n"
        f"检索片段：\n{context or '无'}"
    )


def format_chat_history(history: list, limit: int = 8) -> str:
    if not history:
        return "无"
    labels = {"user": "用户", "assistant": "助手"}
    rows = []
    for message in history[-limit:]:
        role = getattr(message, "role", None)
        content = getattr(message, "content", None)
        if isinstance(message, dict):
            role = message.get("role", role)
            content = message.get("content", content)
        if not content:
            continue
        rows.append(f"{labels.get(role, role or '未知')}：{str(content)[:800]}")
    return "\n".join(rows) or "无"


def summarize_tool_results(tool_results: dict) -> str:
    rows = []
    for name, result in tool_results.items():
        payload = result.get("payload", {})
        if name == "knowledge_query":
            rows.append(
                json.dumps(
                    {
                        "name": name,
                        "final_segment_ids": payload.get("final_segment_ids", []),
                        "total_candidates": payload.get("total_candidates", 0),
                        "unique_candidates": payload.get("unique_candidates", 0),
                        "timing": payload.get("timing", {}),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            rows.append(json.dumps({"name": name, **payload}, ensure_ascii=False, indent=2))
    return "\n".join(rows) or "无"


def build_followup_questions(query: str, plan: dict, final_segments, tool_results: dict) -> list[str]:
    if any(result.get("payload", {}).get("status") == "not_connected" for result in tool_results.values()):
        return ["需要接入哪些业务系统才能查询？", "我需要准备哪些字段？"]
    document_titles = []
    articles = []
    for item in final_segments[:3]:
        title = item.title or item.filename
        if title and title not in document_titles:
            document_titles.append(title)
        if item.article_no and item.article_no not in articles:
            articles.append(item.article_no)
    topic = plan.get("rewritten_query") or query
    questions = [
        "这些要求对应的处罚责任是什么？",
        "办理时需要提交哪些材料？",
        "现行有效依据有哪些？",
    ]
    if articles:
        questions.insert(0, f"{articles[0]}具体怎么理解？")
    if document_titles:
        questions.insert(1, f"{document_titles[0]}还有哪些相关条款？")
    if "进口" in topic or "进境" in topic:
        questions.append("进口环节的查验流程是什么？")
    if "出口" in topic or "出境" in topic:
        questions.append("出口环节的查验流程是什么？")
    deduped = []
    for item in questions:
        if item not in deduped:
            deduped.append(item)
    return deduped[:4]


def build_no_source_answer(plan: dict, tool_results: dict) -> str:
    hints = [
        result.get("payload", {}).get("answer_hint")
        for result in tool_results.values()
        if result.get("payload", {}).get("answer_hint")
    ]
    if hints:
        return "\n\n".join(hints)
    unavailable = [
        result["payload"]["message"]
        for result in tool_results.values()
        if result.get("payload", {}).get("status") == "not_connected"
    ]
    if unavailable:
        return "；".join(unavailable)
    return "未在当前本地知识库样本中检索到足够相关的政策片段。"


def should_return_tool_answer(tool_results: dict, final_segments) -> bool:
    non_rag = [name for name in tool_results if name != "knowledge_query"]
    if non_rag and not final_segments:
        return True
    return any(result.get("payload", {}).get("frontend_actions") for result in tool_results.values())


def collect_frontend_actions(tool_results: dict) -> list[dict]:
    actions = []
    for result in tool_results.values():
        actions.extend(result.get("payload", {}).get("frontend_actions") or [])
    return actions


def build_injected_segments(final_segments) -> list[dict]:
    injected = []
    for index, item in enumerate(final_segments, start=1):
        injected.append(
            {
                "index": index,
                "segment_id": item.segment_id,
                "document_id": item.document_id,
                "parent_id": item.parent_id,
                "parent_title": item.parent_title,
                "parent_summary": item.parent_summary,
                "filename": item.filename,
                "title": item.title,
                "article_no": item.article_no,
                "section_path": item.section_path,
                "summary": item.summary,
                "original_text": item.original_text[:1600],
                "score": item.score,
                "source_paths": item.source_paths,
                "validity_status": item.validity_status,
            }
        )
    return injected


def build_source_documents(final_segments) -> list[dict]:
    store = get_document_store()
    documents: dict[int, dict] = {}
    for item in final_segments:
        doc = store.get_document(item.document_id)
        if doc is None:
            continue
        document = documents.setdefault(
            item.document_id,
            {
                "document_id": doc.id,
                "filename": doc.filename,
                "relative_path": doc.relative_path,
                "source_batch": doc.source_batch,
                "title": doc.title,
                "issuing_authority": doc.issuing_authority,
                "regulation_number": doc.regulation_number,
                "publish_date": doc.publish_date,
                "effective_date": doc.effective_date,
                "validity_status": doc.validity_status,
                "effect_level": doc.effect_level,
                "source_url": doc.source_url,
                "total_segments": doc.total_segments,
                "matched_segments": [],
            },
        )
        document["matched_segments"].append(
            {
                "segment_id": item.segment_id,
                "parent_id": item.parent_id,
                "parent_title": item.parent_title,
                "article_no": item.article_no,
                "section_path": item.section_path,
                "score": item.score,
                "source_paths": item.source_paths,
            }
        )
    return list(documents.values())


def sse_event(event_type: str, title: str, payload: dict, started: float) -> dict:
    return {
        "event": event_type,
        "data": json.dumps(
            {
                "type": event_type,
                "title": title,
                "elapsed_ms": int((time.perf_counter() - started) * 1000),
                "payload": payload,
            },
            ensure_ascii=False,
        ),
    }


async def record_chat_log(
    request: ChatRequest,
    response: ChatResponse,
    plan: dict,
    tool_results: dict,
    started: float,
    action: str,
) -> None:
    payload = response.model_dump()
    await record_app_log(
        module="chat",
        action=action,
        status="completed",
        title=f"问答智能体：{request.query[:80]}",
        message=build_chat_summary(payload, plan, tool_results),
        query=request.query,
        duration_ms=int((time.perf_counter() - started) * 1000),
        meta={
            "intent": plan.get("intent"),
            "route": plan.get("route"),
            "rewritten_query": plan.get("rewritten_query"),
            "tools": plan.get("tools", []),
            "source_count": len(response.sources),
            "document_count": len(response.documents),
            "model": response.model,
            "tool_calls": response.tool_calls,
            "answer_preview": response.answer[:600],
        },
    )


def build_chat_summary(payload: dict, plan: dict, tool_results: dict) -> str:
    sources = payload.get("sources") or []
    documents = payload.get("documents") or []
    tools = plan.get("tools") or []
    parts = [
        f"意图 {plan.get('intent') or '未识别'}",
        f"工具 {', '.join(tools) if tools else '无'}",
        f"引用片段 {len(sources)} 条",
        f"相关文档 {len(documents)} 个",
    ]
    knowledge = tool_results.get("knowledge_query", {}).get("payload", {}) if tool_results else {}
    if knowledge:
        parts.append(f"候选 {knowledge.get('total_candidates', 0)} 条")
    model = payload.get("model") or {}
    if model.get("label"):
        parts.append(f"模型 {model['label']}")
    return "，".join(parts)
