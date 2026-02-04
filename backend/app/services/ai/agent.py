import asyncio
import json
import re
from typing import Any, List, Dict, Optional

from app.core.config import settings

# vertexai import は環境差で失敗し得るので try
try:
    import vertexai
    from vertexai.generative_models import GenerativeModel
except Exception:  # noqa
    vertexai = None  # type: ignore
    GenerativeModel = None  # type: ignore

try:
    # aiplatform version dependent
    from vertexai.language_models import TextEmbeddingModel
except Exception:
    TextEmbeddingModel = None  # type: ignore


_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
_JSON_OBJECT_RE = re.compile(r"(\{.*\})", re.DOTALL)


def init_vertex_ai() -> None:
    """
    ✅ vertexai が無い / ADC 未設定 / project不正 などで例外になり得る。
    ここでは例外を上げる（呼び出し元で握る or 再試行する設計）
    """
    if vertexai is None:
        raise RuntimeError("vertexai module is not available (google-cloud-aiplatform/vertexai not installed)")
    vertexai.init(project=settings.GOOGLE_CLOUD_PROJECT, location=settings.GOOGLE_CLOUD_LOCATION)


def _extract_json_object(text: str) -> str:
    if not text:
        return ""
    m = _JSON_BLOCK_RE.search(text)
    if m:
        return m.group(1).strip()
    m = _JSON_OBJECT_RE.search(text)
    if m:
        return m.group(1).strip()
    return ""


def _safe_dict(text: str, fallback: dict) -> dict:
    try:
        jt = _extract_json_object(text)
        if jt:
            obj = json.loads(jt)
            if isinstance(obj, dict):
                return obj
    except Exception:
        pass
    return fallback


class GeminiService:
    """
    ✅ 正常系（Vertex AI が使える時）
    """
    def __init__(self):
        if GenerativeModel is None:
            raise RuntimeError("GenerativeModel is not available (vertexai.generative_models import failed)")

        # ここで vertexai.init が未実行でも動く環境はあるが、
        # 基本は init_vertex_ai() を先に呼ぶ想定。
        self.model_fast = GenerativeModel(getattr(settings, "GEMINI_FAST_MODEL", "gemini-2.5-flash"))
        self.model_pro = GenerativeModel(getattr(settings, "GEMINI_PRO_MODEL", "gemini-2.5-pro"))

        self.embedder = None
        if TextEmbeddingModel is not None:
            try:
                self.embedder = TextEmbeddingModel.from_pretrained(settings.EMBEDDING_MODEL)
            except Exception:
                self.embedder = None

    async def classify_topic_and_intents(self, thread_text: str, allowed_topics: List[str]) -> dict:
        allowed = allowed_topics[:100]
        prompt = f"""あなたはSlackスレッド分類器です。
次のスレッド全体に対して、(1)固定トピックから1つ選び、(2)各発言のIntentを付与してください。

固定トピック候補（この中から必ず選ぶ。該当なしなら "NEW:<短い新規トピック名>" とする）:
{allowed}

Intent候補（各発言ごとに1つ）:
#question / #answer / #chat / #status / #handoff / #other

スレッド:
{thread_text}

【厳守】次のJSONだけを返す:
{{
  "topic": "Backend",
  "intents": [
    {{"i": 0, "intent": "#question"}},
    {{"i": 1, "intent": "#answer"}}
  ]
}}
"""
        resp = await asyncio.to_thread(self.model_fast.generate_content, prompt)
        raw = (resp.text or "").strip()
        return _safe_dict(raw, {"topic": "NEW:General", "intents": []})

    async def infer_stuck_and_query(self, last2d_text: str) -> dict:
        prompt = f"""あなたはタスク詰まり診断AIです。
次の2日間ログから、ユーザが何で詰まっているか推定し、RAG検索のための検索クエリを1本作ってください。

ログ:
{last2d_text}

【厳守】次のJSONだけを返す:
{{
  "topic_hint": "Backend",
  "problem_summary": "要約",
  "search_query": "ベクトル検索に使う短めの検索クエリ"
}}
"""
        resp = await asyncio.to_thread(self.model_fast.generate_content, prompt)
        raw = (resp.text or "").strip()
        return _safe_dict(raw, {"topic_hint": "General", "problem_summary": "", "search_query": ""})

    async def judge_solve_confidence(self, problem_summary: str, context: str) -> dict:
        prompt = f"""あなたは解決確度評価AIです。
問題要約と参考情報が与えられます。この情報だけで確実に解決できる確度を0〜1で評価してください。

問題要約:
{problem_summary}

参考情報:
{context}

【厳守】次のJSONだけを返す:
{{
  "confidence": 0.0,
  "reason": "簡潔な理由"
}}
"""
        resp = await asyncio.to_thread(self.model_fast.generate_content, prompt)
        raw = (resp.text or "").strip()
        return _safe_dict(raw, {"confidence": 0.0, "reason": "failed"})

    async def generate_answer(self, query: str, context: str) -> str:
        prompt = f"""以下の情報をもとに、質問への回答を生成してください。

質問:
{query}

参考情報:
{context}

日本語で、具体的な手順・判断基準がある実用的な回答にしてください。
"""
        resp = await asyncio.to_thread(self.model_pro.generate_content, prompt)
        return (resp.text or "").strip()

    async def generate_sbar(self, thread_info: dict, expert_info: dict) -> dict:
        prompt = f"""以下の情報をもとに、専門家への支援依頼をSBAR形式で作成してください。
状況はビジネスフレームワークで整理して簡潔に。

スレッド情報:
- トピック: {thread_info.get('topic', '不明')}
- 対象ユーザ: {thread_info.get('target_user', '不明')}
- Zスコア: {thread_info.get('zscore', 0)}
- 滞留(勤務時間内): {thread_info.get('stagnation_minutes', 0)}分
- 会話要約: {thread_info.get('summary', '')}
- 会話抜粋:
{thread_info.get('conversation', '')}

依頼先専門家:
- 名前: {expert_info.get('name', expert_info.get('display_name', '不明'))}
- topic_helps: {expert_info.get('topic_helps', 0)}
- helper_score: {expert_info.get('helper_score', 0)}

【厳守】次のJSONだけを返してください:
{{
  "situation": "...",
  "background": "...",
  "assessment": "...",
  "recommendation": "..."
}}
"""
        resp = await asyncio.to_thread(self.model_pro.generate_content, prompt)
        raw = (resp.text or "").strip()
        obj = _safe_dict(raw, {"situation": "", "background": "", "assessment": "", "recommendation": ""})
        return {
            "situation": str(obj.get("situation", "")).strip(),
            "background": str(obj.get("background", "")).strip(),
            "assessment": str(obj.get("assessment", "")).strip(),
            "recommendation": str(obj.get("recommendation", "")).strip(),
        }

    async def embed(self, texts: List[str]) -> List[List[float]]:
        if not self.embedder:
            return [[0.0] * 8 for _ in texts]

        def _run():
            embs = self.embedder.get_embeddings(texts)
            return [e.values for e in embs]

        return await asyncio.to_thread(_run)


class DummyGeminiService:
    """
    ✅ Vertexが使えない環境でもデモを止めないためのフォールバック。
    - 返り値の形だけ合わせる（APIを落とさない）
    """
    async def classify_topic_and_intents(self, thread_text: str, allowed_topics: List[str]) -> dict:
        topic = allowed_topics[0] if allowed_topics else "General"
        # 発言数の推定（[i] の行数で雑に）
        n = 0
        for line in (thread_text or "").splitlines():
            if line.strip().startswith("[") and "]" in line:
                n += 1
        intents = [{"i": i, "intent": "#other"} for i in range(max(n, 0))]
        return {"topic": topic, "intents": intents}

    async def infer_stuck_and_query(self, last2d_text: str) -> dict:
        return {"topic_hint": "General", "problem_summary": "", "search_query": ""}

    async def judge_solve_confidence(self, problem_summary: str, context: str) -> dict:
        return {"confidence": 0.0, "reason": "vertex disabled"}

    async def generate_answer(self, query: str, context: str) -> str:
        return "（Vertex AI 未初期化のため回答生成をスキップしました）"

    async def generate_sbar(self, thread_info: dict, expert_info: dict) -> dict:
        return {
            "situation": "（Vertex AI 未初期化）",
            "background": "",
            "assessment": "",
            "recommendation": "認証/権限/プロジェクト設定を確認してください。",
        }

    async def embed(self, texts: List[str]) -> List[List[float]]:
        return [[0.0] * 8 for _ in texts]


_gemini_singleton: Any = None


def ensure_gemini_initialized() -> None:
    """
    ✅ ここで例外が出てもプロセスを殺さないため、
    - まず init_vertex_ai を試す
    - ダメなら Dummy に落とす
    """
    global _gemini_singleton
    if _gemini_singleton is not None:
        return

    try:
        init_vertex_ai()
        _gemini_singleton = GeminiService()
    except Exception as e:
        # 起動継続のためフォールバック
        print(f"[gemini][warn] GeminiService init failed -> fallback DummyGeminiService: {type(e).__name__}: {e}", flush=True)
        _gemini_singleton = DummyGeminiService()


def get_gemini() -> Any:
    ensure_gemini_initialized()
    return _gemini_singleton

def gemini() -> Any:
    return get_gemini()