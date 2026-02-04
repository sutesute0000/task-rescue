import json
from datetime import datetime

from fastapi import APIRouter, HTTPException
from app.models.schemas import RescueRequest
from app.services.ai.agent import get_gemini
from app.services.ai.tools import search_knowledge_base, find_expert_for_topic
from app.services.compute.expert import ExpertFinder
from app.utils.time import now_iso

router = APIRouter(prefix="/api", tags=["run"])

expert_finder = ExpertFinder()


@router.post("/rescue")
async def rescue_thread(req: RescueRequest):
    """
    1) 対象threadを抽出
    2) RAG(簡易)で confidence が高ければ AI回答
    3) 低ければ expert を探して SBAR を生成
    4) traces を返す（デモ用トレース）
    """
    try:
        gemini = get_gemini()

        traces = []
        start_time = datetime.now()

        def add_trace(step: int, action: str, agent: str, tool: str = None, duration_ms: int = None):
            traces.append(
                {
                    "step": step,
                    "action": action,
                    "agent": agent,
                    "tool": tool,
                    "duration_ms": duration_ms,
                    "timestamp": now_iso(),
                }
            )

        add_trace(1, "Received rescue request", "TaskRescueCoordinator")

        thread = next((t for t in req.log_data.threads if t.id == req.thread_id), None)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")

        conversation = "\n".join([f"{m.user}: {m.text}" for m in thread.messages])
        query = thread.messages[0].text if thread.messages else ""

        # Step 2: RAG検索（デモ）
        add_trace(2, "Calling RAG search", "RAGSearchAgent")
        t0 = datetime.now()
        rag_result = await search_knowledge_base(gemini, query)
        rag_ms = int((datetime.now() - t0).total_seconds() * 1000)
        add_trace(3, "RAG search completed", "RAGSearchAgent", "Gemini(flash)", rag_ms)

        confidence = float(rag_result.get("confidence", 0.0) or 0.0)
        found = bool(rag_result.get("found", False))

        result = {"thread_id": req.thread_id, "confidence": confidence}

        if found and confidence >= 0.8:
            add_trace(4, "Confidence sufficient -> generate answer", "AnswerGeneratorAgent")
            t1 = datetime.now()
            answer = await gemini.generate_answer(query, str(rag_result.get("solution", "")))
            ans_ms = int((datetime.now() - t1).total_seconds() * 1000)
            add_trace(5, "Answer generated", "AnswerGeneratorAgent", "Gemini(pro)", ans_ms)

            result.update(
                {
                    "action": "ai_answer",
                    "answer": answer,
                    "source": rag_result.get("source"),
                }
            )
        else:
            add_trace(4, "Confidence insufficient -> find expert", "ExpertFinderAgent")

            threads_json = json.dumps([t.model_dump() for t in req.log_data.threads], ensure_ascii=False)
            members_json = json.dumps([m.model_dump() for m in req.log_data.members], ensure_ascii=False)

            questioner = thread.messages[0].user if thread.messages else None
            t2 = datetime.now()
            expert = await find_expert_for_topic(
                expert_finder=expert_finder,
                topic=(thread.topic or thread.channel),
                threads_json=threads_json,
                members_json=members_json,
                exclude_user=questioner,
            )
            exp_ms = int((datetime.now() - t2).total_seconds() * 1000)
            add_trace(5, "Expert selected", "ExpertFinderAgent", "pagerank(dict)", exp_ms)

            add_trace(6, "Generate SBAR", "SBARGeneratorAgent")
            t3 = datetime.now()
            thread_info = {
                "topic": thread.topic or thread.channel,
                "questioner": questioner,
                "stagnation_minutes": 0,
                "conversation": conversation,
            }
            sbar = await gemini.generate_sbar(thread_info, expert if isinstance(expert, dict) else {})
            sbar_ms = int((datetime.now() - t3).total_seconds() * 1000)
            add_trace(7, "SBAR generated", "SBARGeneratorAgent", "Gemini(pro)", sbar_ms)

            result.update({"action": "expert_escalation", "expert": expert, "sbar": sbar})

        total_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        result["traces"] = traces
        result["total_duration_ms"] = total_ms
        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
