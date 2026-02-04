from typing import Optional
from app.models.schemas import SlackThread, SlackMember


class ExpertFinder:
    """
    networkxを使わず、dictのみで PageRank 近似
    """

    DAMPING_FACTOR = 0.85
    MAX_ITERATIONS = 100
    CONVERGENCE_THRESHOLD = 1e-4

    @classmethod
    def build_interaction_graph(cls, threads: list[SlackThread]) -> dict:
        graph = {}  # {helper: {questioner: count}}
        topic_expertise = {}  # {helper: {topic: help_count}}

        for thread in threads:
            topic = thread.topic or thread.channel
            if not thread.messages:
                continue
            questioner = thread.messages[0].user

            for msg in thread.messages[1:]:
                helper = msg.user
                if not helper or helper == questioner:
                    continue

                graph.setdefault(helper, {})
                graph[helper][questioner] = graph[helper].get(questioner, 0) + 1

                topic_expertise.setdefault(helper, {})
                topic_expertise[helper][topic] = topic_expertise[helper].get(topic, 0) + 1

        return {"graph": graph, "topic_expertise": topic_expertise}

    @classmethod
    def calculate_pagerank(cls, graph: dict) -> dict:
        if not graph:
            return {}

        all_users = set(graph.keys())
        for helper, targets in graph.items():
            all_users.update(targets.keys())

        n = len(all_users)
        if n == 0:
            return {}

        scores = {u: 1.0 / n for u in all_users}

        for _ in range(cls.MAX_ITERATIONS):
            new_scores = {}
            max_diff = 0.0

            for user in all_users:
                incoming = 0.0
                for helper, targets in graph.items():
                    if user in targets:
                        out_w = sum(targets.values())
                        if out_w > 0:
                            incoming += scores[helper] * (targets[user] / out_w)

                new_score = (1 - cls.DAMPING_FACTOR) / n + cls.DAMPING_FACTOR * incoming
                new_scores[user] = new_score
                max_diff = max(max_diff, abs(new_score - scores[user]))

            scores = new_scores
            if max_diff < cls.CONVERGENCE_THRESHOLD:
                break

        return scores

    @classmethod
    def find_expert(
        cls,
        topic: str,
        threads: list[SlackThread],
        members: list[SlackMember],
        exclude_user: Optional[str] = None,
    ) -> Optional[dict]:
        data = cls.build_interaction_graph(threads)
        pr = cls.calculate_pagerank(data["graph"])
        topic_exp = data["topic_expertise"]

        candidates = []
        for user, topics in topic_exp.items():
            if exclude_user and user == exclude_user:
                continue

            topic_score = topics.get(topic, 0)
            pr_score = pr.get(user, 0.0)
            total_helps = sum(topics.values())

            combined = pr_score * (1 + topic_score * 0.1)

            member = next((m for m in members if m.id == user), None)
            if not member:
                continue

            candidates.append(
                {
                    "user_id": user,
                    "name": member.name,
                    "display_name": member.display_name,
                    "pagerank_score": round(pr_score, 4),
                    "topic_helps": topic_score,
                    "total_helps": total_helps,
                    "combined_score": round(combined, 4),
                }
            )

        if not candidates:
            return None

        candidates.sort(key=lambda x: x["combined_score"], reverse=True)
        return candidates[0]
