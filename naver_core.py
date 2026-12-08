"""네이버 지도 길찾기(자동차)로 두 장소 사이 이동시간을 구하는 함수 모음.

보안 원칙: 요청 목적지는 https://maps.apigw.ntruss.com 하나로 고정한다. 키는 환경변수(NAVER_KEY_ID, NAVER_KEY)에서만 읽고
응답이나 오류 문구에 절대 넣지 않는다. 리다이렉트는 따라가지 않는다. 읽기 전용이며 아무것도 저장하지 않는다.
"""
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request

HOST = "https://maps.apigw.ntruss.com"
TIMEOUT_SEC = 10
MAX_BYTES = 500_000

# 자주 쓰는 역 좌표(경도, 위도). 주소 검색(지오코딩)이 역 이름을 못 찾을 때를 대비한 목록이다.
STATIONS = {
    "강남역": (127.0276, 37.4979), "수원역": (127.0010, 37.2660), "부평역": (126.7245, 37.4898),
    "대화역": (126.7473, 37.6759), "의정부역": (127.0460, 37.7381), "판교역": (127.1112, 37.3948),
    "기흥역": (127.1160, 37.2755), "평택역": (127.0850, 36.9910),
}


class NaverError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get_json(path: str, params: dict) -> dict:
    key_id, key = os.environ.get("NAVER_KEY_ID", ""), os.environ.get("NAVER_KEY", "")
    if not key_id or not key:
        raise NaverError("네이버 키가 서버에 설정돼 있지 않아요.")
    url = HOST + path + "?" + urllib.parse.urlencode(params, safe=",")
    req = urllib.request.Request(url, headers={
        "x-ncp-apigw-api-key-id": key_id, "x-ncp-apigw-api-key": key, "Accept": "application/json",
        "User-Agent": "drive-time/1.0"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=TIMEOUT_SEC) as r:
            data = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise NaverError(f"네이버 요청이 실패했어요(HTTP {e.code}).")
    except Exception:
        raise NaverError("네이버에 연결하지 못했어요.")
    if len(data) > MAX_BYTES:
        raise NaverError("네이버 응답이 너무 커요.")
    try:
        return json.loads(data.decode("utf-8"))
    except Exception:
        raise NaverError("네이버 응답을 읽지 못했어요.")


def resolve(place: str) -> tuple[float, float, str]:
    """(경도, 위도, 출처). 목록에 있는 역이면 그 좌표, 아니면 네이버 주소 검색."""
    place = (place or "").strip()
    if not place:
        raise NaverError("장소가 비어 있어요.")
    if place in STATIONS:
        x, y = STATIONS[place]
        return x, y, "역 좌표표"
    j = _get_json("/map-geocode/v2/geocode", {"query": place})
    addrs = j.get("addresses") or []
    if not addrs:
        raise NaverError(f"'{place[:30]}' 위치를 찾지 못했어요. 주소로 다시 알려 주세요.")
    return float(addrs[0]["x"]), float(addrs[0]["y"]), "네이버 주소 검색"


def drive_minutes(origin: str, destination: str) -> dict:
    ox, oy, osrc = resolve(origin)
    dx, dy, dsrc = resolve(destination)
    if (ox, oy) == (dx, dy):
        return {"minutes": 0, "km": 0.0, "origin_source": osrc, "destination_source": dsrc}
    j = _get_json("/map-direction/v1/driving", {"start": f"{ox},{oy}", "goal": f"{dx},{dy}"})
    if j.get("code") != 0:
        raise NaverError("길을 찾지 못했어요.")
    s = j["route"]["traoptimal"][0]["summary"]
    return {"minutes": math.ceil(s["duration"] / 60000), "km": round(s["distance"] / 1000, 1),
            "origin_source": osrc, "destination_source": dsrc}


def describe(origin: str, destination: str) -> str:
    r = drive_minutes(origin, destination)
    return (f"{origin} → {destination}: 자동차 약 {r['minutes']}분, {r['km']}km "
            f"(네이버 실시간 교통 기준, 호출 시점 값이라 달라질 수 있어요. 출발지 {r['origin_source']}, 도착지 {r['destination_source']})")
