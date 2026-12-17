import time
from fastapi import APIRouter
from pydantic import BaseModel
from fastapi.responses import StreamingResponse
from ..core.graph import app as graph_app
from ..core.session_store import append_session_event

router = APIRouter()


class ShoppingRequest(BaseModel):
    query: str
    session_id: str = "default_user"


def stream_graph_events(user_query: str, session_id: str):
    """执行 LangGraph 流式事件，收集最终报告并在成功结束时写入会话时间线。"""
    # 定义会话配置
    config = {"configurable": {"thread_id": session_id}}

    # 初始状态：重置本轮临时字段，保留 checkpointer 里的历史
    initial_state = {
        "session_id": session_id,
        "user_query": user_query,
        "retry_count": 0,
        "error": {},
        "_prev_report": "",
        "convergence_failed": False,
        "current_report_id": "",
    }

    final_report_text = ""
    error_msg = ""
    final_intent = ""
    final_turn_summary = None

    try:
        for event in graph_app.stream(initial_state, config=config):
            for node_name, node_state in event.items():
                if node_name == "router":
                    yield "data: [SYS] 🧠 正在分析意图并解析需求...\n\n"
                    if node_state.get("intent"):
                        final_intent = node_state["intent"]
                    if node_state.get("error"):
                        error_msg = node_state["error"].get("message", "需求解析失败，请稍后重试。")
                elif node_name == "retriever":
                    yield "data: [SYS] 🛒 正在全网比价搜索...\n\n"
                    if node_state.get("error"):
                        error_msg = node_state["error"].get("message", "暂时无法获取商品数据，请稍后重试。")
                elif node_name == "filter":
                    yield "data: [SYS] ⚖️ 正在评估质量与对齐规格...\n\n"
                elif node_name == "reporter":
                    yield "data: [SYS] 📝 正在生成最终报告...\n\n"
                elif node_name == "critic":
                    yield "data: [SYS] 🧐 审查官正在进行最后核对...\n\n"

                # 正常流程下，获取最终报告
                if "final_report" in node_state:
                    final_report_text = node_state["final_report"]

                # critic 终止时返回更新后的 turn_history；取最后一条作为本轮结构化摘要
                if node_state.get("turn_history"):
                    th = node_state["turn_history"]
                    if th:
                        final_turn_summary = th[-1]

        # 写入统一会话时间线（购买轮/追问轮都记录，错误轮不记录）
        if not error_msg and final_report_text:
            try:
                append_session_event(
                    session_id=session_id,
                    intent=final_intent or "购买",
                    user_query=user_query,
                    assistant_content=final_report_text,
                    turn_summary=final_turn_summary,
                )
            except Exception as e:
                print(f"⚠️ 写入会话时间线失败: {e}")

        # 循环结束，判断是正常结束，还是被安检门拦截了
        if error_msg:
            yield f"data: [SYS] ⚠️ 抱歉，{error_msg}\n\n"
        elif final_report_text:
            yield "data: [SYS] ✅ 审查完成，正在渲染最终报告...\n\n"
            chunk_size = 15
            for i in range(0, len(final_report_text), chunk_size):
                chunk = final_report_text[i:i + chunk_size]
                safe_chunk = chunk.replace("\n", "\\n")
                yield f"data: {safe_chunk}\n\n"
                time.sleep(0.02)
        else:
            yield "data: [SYS] ⚠️ 没有找到符合要求的商品。\n\n"

    except Exception as e:
        print(f"❌ 后端执行崩溃: {e}")
        yield f"data: [SYS] ❌ 运行报错：{str(e)}\n\n"
    finally:
        yield "data: [DONE]\n\n"


@router.post("/api/shopping/chat")
async def shopping_chat(req: ShoppingRequest):
    return StreamingResponse(
        stream_graph_events(req.query, req.session_id),
        media_type="text/event-stream"
    )