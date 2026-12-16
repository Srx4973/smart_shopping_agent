import time
from fastapi import APIRouter
from pydantic import BaseModel
from fastapi.responses import StreamingResponse
from ..core.graph import app as graph_app

router = APIRouter()


class ShoppingRequest(BaseModel):
    query: str
    session_id: str = "default_user"


def stream_graph_events(user_query: str, session_id: str):
    # 定义会话配置
    config = {"configurable": {"thread_id": session_id}}

    # 如果是新会话，提供初始状态；如果是老会话，LangGraph 会自动把记忆里的状态拉出来
    initial_state = {
        "user_query": user_query,
        "retry_count": 0,
        "error": {},
        "_prev_report": "",
        "convergence_failed": False,
    }

    final_report_text = ""  # 暂存最终报告
    error_msg = ""  # 用来捕获业务报错

    try:  # 防止整个生成器崩溃
        for event in graph_app.stream(initial_state, config=config):
            for node_name, node_state in event.items():
                if node_name == "router":
                    yield "data: [SYS] 🧠 正在分析意图...\n\n"
                elif node_name == "parser":
                    yield "data: [SYS] 🔍 正在解析需求...\n\n"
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

        # 循环结束，判断是正常结束，还是被安检门拦截了
        if error_msg:
            # 如果是被安检门拦截，给前端吐出一个友好的报错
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
            # 既没报错，也没报告（说明没搜到）
            yield "data: [SYS] ⚠️ 没有找到符合要求的商品。\n\n"

    except Exception as e:
        # 物理崩溃兜底
        print(f"❌ 后端执行崩溃: {e}")
        yield f"data: [SYS] ❌ 运行报错：{str(e)}\n\n"
    finally:
        yield "data: [DONE]\n\n"


@router.post("/api/shopping/chat")
async def shopping_chat(req: ShoppingRequest):
    return StreamingResponse(stream_graph_events(req.query, req.session_id), media_type="text/event-stream")