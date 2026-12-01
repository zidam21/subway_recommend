"""같은 파이썬 추천 로직을 브라우저 워커의 JSON 요청에 연결한다."""

import json

import subway_network


def dispatch_json(request):
    """노선 선택 목록, 환승 후보 또는 문별 추천을 JSON으로 반환한다."""
    try:
        payload = json.loads(request)
        action = payload.get("action")
        query = payload.get("query", {})
        if action == "catalogue":
            result = subway_network.catalogue()
        elif action == "options":
            result = subway_network.options(query)
        elif action == "recommend":
            result = subway_network.recommend(query)
        else:
            raise ValueError("알 수 없는 요청입니다.")
    except (KeyError, TypeError, ValueError) as error:
        result = {"error": str(error)}
    return json.dumps(result, ensure_ascii=False, allow_nan=False)
