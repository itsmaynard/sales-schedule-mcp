"""MCP 서버 (Streamable HTTP). 도구 정의는 릴리즈 때 고정되므로 이름·설명·인자를 신중히 정한다."""
import os

from fastmcp import FastMCP

import calendar_core
import naver_core

mcp = FastMCP("영업 일정 비서")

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
    except Exception:
        return "오류: 캘린더를 처리하지 못했어요. 주소와 날짜 형식을 확인해 주세요."


@mcp.tool
def get_drive_time(origin: str, destination: str) -> str:
    """두 장소 사이 자동차 이동시간을 네이버 지도 실시간 교통 기준으로 구한다. 읽기 전용이며 아무것도 저장하지 않는다.
    - origin, destination: 장소 이름(예: "강남역", "수원역") 또는 주소. 자주 쓰는 역은 이름만으로 되고 그 외에는 주소를 쓴다.
    결과는 "약 N분, N km"이며 호출 시점 교통에 따라 달라지는 참고값이다. 실패하면 "오류:"로 시작하는 사유를 돌려준다."""
    try:
        return naver_core.describe(origin, destination)
    except naver_core.NaverError as e:
        return f"오류: {e}"
    except Exception:
        return "오류: 이동시간을 계산하지 못했어요."


if __name__ == "__main__":
    # 빌더 규칙: Streamable HTTP, 8080 불가(기본 8000), 상태는 메모리에 두지 않는다.
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT_OVERRIDE", "8000")),
        stateless_http=True,
    )
