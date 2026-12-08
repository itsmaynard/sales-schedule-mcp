"""MCP 서버 (Streamable HTTP). 도구 정의는 릴리즈 때 고정되므로 이름·설명·인자를 신중히 정한다."""
import os
from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import Field

import scheduler
import calendar_core
import naver_core

mcp = FastMCP("영업 일정 비서")

TravelMode = Literal["driving", "transit"]


@mcp.tool
def show_schedule(travel_mode: TravelMode = "driving") -> str:
    """오늘 방문 일정을 이동수단 기준으로 정리해 보여 준다. 방문 사이 이동시간·여유, 지키기 어려운 구간 경고,
    고객 메모, 사용 방법 안내가 들어 있다. 일정 정리·조회·시작·도움말 요청에 쓴다.
    - travel_mode: 자동차면 "driving"(기본), 대중교통·버스·지하철이면 "transit"."""
    return scheduler.show_schedule(travel_mode)


@mcp.tool
def plan_cancellation(cancelled_id: str, declined: list[str] | None = None,
                      travel_mode: TravelMode = "driving") -> str:
    """방문 취소를 반영해, 비는 시간에 당길 수 있는 후보를 계산한다.
    - cancelled_id: 취소된 방문 ID(예: "A").
    - declined: 이미 거절한 후보 방문 ID 목록(예: ["B"]). 없으면 비워 둔다.
    - travel_mode: 자동차 "driving"(기본), 대중교통 "transit".
    결과의 시간표와 후보 목록은 코드가 검증한 값이며, 이 목록 밖의 후보는 추천할 수 없다."""
    return scheduler.plan_cancellation(cancelled_id, declined, travel_mode)


@mcp.tool
def apply_accept(cancelled_id: str, accepted_id: str, declined: list[str] | None = None,
                 travel_mode: TravelMode = "driving") -> str:
    """고객이 수락한 후보를 검증하고 일정을 바꾼다.
    - cancelled_id: 취소된 방문 ID. accepted_id: 수락한 후보 방문 ID.
    - declined: 이미 거절한 후보 방문 ID 목록. travel_mode: 취소 때와 같은 값.
    검증된 후보가 아니면 일정을 바꾸지 않고 거부한다."""
    return scheduler.apply_accept(cancelled_id, accepted_id, declined, travel_mode)


@mcp.tool
def report_delay(delayed_id: str,
                 minutes: Annotated[int, Field(ge=1, le=240, description="늦는 시간(분)")],
                 travel_mode: TravelMode = "driving") -> str:
    """방문 하나에 N분 늦게 도착할 때, 뒤 일정으로 얼마나 번지는지 계산하고 연락이 필요한 고객을 알려 준다.
    일정은 바꾸지 않는다(영향 확인과 안내만 한다).
    - delayed_id: 늦는 방문 ID(예: "B"). minutes: 늦는 시간(분, 1~240).
    - travel_mode: 자동차 "driving"(기본), 대중교통 "transit"."""
    return scheduler.report_delay(delayed_id, minutes, travel_mode)


@mcp.tool
def read_google_calendar(ical_url: str, from_date: str = "", to_date: str = "") -> str:
    """구글 캘린더의 비공개 iCal 주소(https://calendar.google.com/calendar/ical/...로 시작해 .ics로 끝나는 주소)에서
    일정을 읽어 한국 시간(KST) 목록으로 돌려준다. 읽기 전용이며 캘린더를 바꾸거나 저장하지 않는다.
    다른 도메인 주소는 거부한다. 각 줄은 "날짜 시작~종료 | 제목 | 장소" 형식이다.
    - ical_url: 사용자가 보낸 구글 캘린더 iCal 주소 전체.
    - from_date, to_date: 조회 기간(YYYY-MM-DD). 비우면 어제부터 14일. 변경 대상 날짜가 있으면 그 날짜가 들어가게 지정한다."""
    try:
        return calendar_core.read_calendar(ical_url, from_date, to_date)
    except calendar_core.CalendarError as e:
        return f"오류: {e}"


@mcp.tool
def get_drive_time(origin: str, destination: str) -> str:
    """두 장소 사이 자동차 이동시간을 네이버 지도 실시간 교통 기준으로 구한다. 읽기 전용이며 아무것도 저장하지 않는다.
    - origin, destination: 장소 이름(예: "강남역", "수원역") 또는 주소. 자주 쓰는 역은 이름만으로 되고 그 외에는 주소를 쓴다.
    결과는 "약 N분, N km"이며 호출 시점 교통에 따라 달라지는 참고값이다. 실패하면 "오류:"로 시작하는 사유를 돌려준다."""
    try:
        return naver_core.describe(origin, destination)
    except naver_core.NaverError as e:
        return f"오류: {e}"


if __name__ == "__main__":
    # 빌더 규칙: Streamable HTTP, 8080 불가(기본 8000), 상태는 메모리에 두지 않는다.
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT_OVERRIDE", "8000")),
        stateless_http=True,
    )
