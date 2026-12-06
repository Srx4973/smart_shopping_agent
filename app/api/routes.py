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
    initial_state = {"user_query": user_query, "retry_count": 0}

    final_report_text = ""  # 暂存最终报告

    for event in graph_app.stream(initial_state, config=config):
        for node_name, node_state in event.items():
            if node_name == "parser":
                yield "data: [SYS] 🧠 正在分析需求...\n\n"
            elif node_name == "retriever":
                yield "data: [SYS] 🔍 正在全网比价搜索...\n\n"
            elif node_name == "filter":
                yield "data: [SYS] ⚖️ 正在评估质量与对齐规格...\n\n"
            elif node_name == "reporter":
                yield "data: [SYS] 📝 正在生成最终报告...\n\n"
            elif node_name == "critic":
                yield "data: [SYS] 🧐 审查官正在进行最后核对...\n\n"

            # 不在中途发报告，只把最新的报告存起来
            if "final_report" in node_state:
                final_report_text = node_state["final_report"]

    # 循环结束（图走到了 END），再统一把最终版报告发给前端
    if final_report_text:
        yield "data: [SYS] ✅ 审查完成，正在渲染最终报告...\n\n"
        # 按 15 个字符切片推送，实现打字机效果
        chunk_size = 15
        for i in range(0, len(final_report_text), chunk_size):
            chunk = final_report_text[i:i + chunk_size]
            # 只把真实换行转成字符串 "\\n"，避免破坏 SSE 协议，前端会还原
            safe_chunk = chunk.replace("\n", "\\n")
            yield f"data: {safe_chunk}\n\n"
            time.sleep(0.03)

    yield "data: [DONE]\n\n"

@router.post("/api/shopping/chat")
async def shopping_chat(req: ShoppingRequest):
    return StreamingResponse(stream_graph_events(req.query, req.session_id), media_type="text/event-stream")