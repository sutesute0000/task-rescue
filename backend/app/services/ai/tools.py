# ✅ 3) backend/app/services/ai/tools.py（置き換え：存在しない search_similar_solutions 呼び出しを排除）
import json
from typing import Optional, List, Dict, Any, Tuple

from app.services.ai.agent import GeminiService
from app.services.compute.expert import ExpertFinder
from app.models.schemas import SlackThread, SlackMember


def _cosine(a: List[float], b: List[float]) -> float:
    # a,b are same dim list
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0.0 or nb == 0.0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


async def search_knowledge_base(gemini: GeminiService, query: str) -> dict:
    """
    ✅ デモ用KB検索（GeminiServiceに未定義のメソッドは呼ばない）
    - query と KB(problem+solution) を embed
    - cosine 類似度 top1 を返す
    """
    knowledge_base = [
        {"problem": "Cloud Runのコールドスタートが遅い", "solution": "最小インスタンス数を1以上に設定、CPU always allocatedを有効化"},
        {"problem": "Pythonでメモリ不足エラー", "solution": "分割読み込み(chunksize)やgeneratorでピークメモリ削減"},
        {"problem": "APIレスポンスが遅い", "solution": "キャッシュ導入、非同期化、DBクエリ最適化"},
    ]

    q = (query or "").strip()
    if not q:
        return {"found": False, "confidence": 0.0}

    docs = [f"{x['problem']}\n{x['solution']}" for x in knowledge_base]
    vecs = await gemini.embed([q] + docs)
    qv = vecs[0]
    dvs = vecs[1:]

    scored: List[Tuple[int, float]] = []
    for i, dv in enumerate(dvs):
        scored.append((i, float(_cosine(qv, dv))))
    scored.sort(key=lambda x: x[1], reverse=True)

    best_i, best_s = scored[0]
    # 0..1っぽい値に丸める（cosineをそのまま confidence として扱う）
    confidence = max(0.0, min(1.0, best_s))
    found = confidence >= 0.65

    best = knowledge_base[best_i]
    return {
        "found": found,
        "confidence": round(confidence, 3),
        "solution": best["solution"],
        "source": f"kb[{best_i}]",
    }


async def find_expert_for_topic(
    expert_finder: ExpertFinder,
    topic: str,
    threads_json: str,
    members_json: str,
    exclude_user: Optional[str] = None,
) -> dict:
    threads = [SlackThread(**t) for t in json.loads(threads_json)]
    members = [SlackMember(**m) for m in json.loads(members_json)]
    result = expert_finder.find_expert(topic, threads, members, exclude_user)
    return result or {"error": "専門家が見つかりませんでした"}
