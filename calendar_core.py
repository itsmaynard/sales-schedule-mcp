"""구글 캘린더 iCal 주소에서 일정을 읽어 한국 시간 목록으로 돌려주는 순수 함수 모음.

보안 원칙: 요청 목적지는 https://calendar.google.com/calendar/ical/ 로 시작하고 .ics 로 끝나는 주소만 허용한다.
리다이렉트는 따라가지 않고, 응답 크기와 대기 시간을 제한한다. 읽기 전용이며 아무것도 저장하지 않는다.
"""
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
ALLOWED_HOST = "calendar.google.com"
ALLOWED_PREFIX = "/calendar/ical/"
MAX_BYTES = 2_000_000
TIMEOUT_SEC = 10
MAX_EVENTS = 200


class CalendarError(Exception):
    pass


def validate_url(url: str) -> str:
    """허용 주소 형식이 아니면 CalendarError. 통과하면 정리한 주소를 돌려준다."""
    url = (url or "").strip()
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname != ALLOWED_HOST:
        raise CalendarError("구글 캘린더 iCal 주소(https://calendar.google.com/calendar/ical/...)만 사용할 수 있어요.")
    if p.port not in (None, 443) or p.username or p.password:
        raise CalendarError("허용되지 않는 주소 형식이에요.")
    if not p.path.startswith(ALLOWED_PREFIX) or not p.path.endswith(".ics"):
        raise CalendarError("구글 캘린더 iCal 주소(.ics로 끝나는 비공개 주소)가 아니에요.")
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # 리다이렉트 금지
        return None


def fetch_ics(url: str) -> str:
    url = validate_url(url)
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "calendar-reader/1.0", "Accept": "text/calendar"})
    try:
        with opener.open(req, timeout=TIMEOUT_SEC) as r:
            data = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise CalendarError(f"캘린더를 가져오지 못했어요(HTTP {e.code}). 주소가 맞는지, 비공개 주소가 재설정되지 않았는지 확인해 주세요.")
    except Exception:
        raise CalendarError("캘린더를 가져오지 못했어요. 잠시 뒤 다시 시도해 주세요.")
    if len(data) > MAX_BYTES:
        raise CalendarError("캘린더가 너무 커서 읽을 수 없어요.")
    return data.decode("utf-8", errors="replace")


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _unescape(v: str) -> str:
    return (v.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",")
             .replace("\\;", ";").replace("\\\\", "\\")).strip()


def _parse_dt(params: str, value: str):
    """(datetime KST 또는 date, 종일 여부)"""
    value = value.strip()
    if re.search(r"VALUE=DATE(?!-)", params.upper()) or re.fullmatch(r"\d{8}", value):
        return datetime.strptime(value[:8], "%Y%m%d").date(), True
    m = re.fullmatch(r"(\d{8}T\d{6})(Z?)", value)
    if not m:
        return None, False
    dt = datetime.strptime(m.group(1), "%Y%m%dT%H%M%S")
    if m.group(2) == "Z":
        return dt.replace(tzinfo=timezone.utc).astimezone(KST), False
    tz = re.search(r"TZID=([^;:]+)", params, re.I)
    if tz:
        try:
            return dt.replace(tzinfo=ZoneInfo(tz.group(1))).astimezone(KST), False
        except Exception:
            pass
    return dt.replace(tzinfo=KST), False


def parse_events(ics_text: str) -> list[dict]:
    if "BEGIN:VCALENDAR" not in ics_text:
        raise CalendarError("캘린더 형식(iCal)이 아니에요. 주소를 다시 확인해 주세요.")
    events, cur, alarm = [], None, False
    for line in _unfold(ics_text):
        if line == "BEGIN:VALARM":
            alarm = True
        elif line == "END:VALARM":
            alarm = False
        elif alarm:
            continue
        elif line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT":
            if cur is not None:
                events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            name = name.upper()
            if name in ("DTSTART", "DTEND"):
                cur[name] = _parse_dt(params, value)
            elif name in ("SUMMARY", "LOCATION"):
                cur[name] = _unescape(value)
            elif name == "RRULE":
                cur["RRULE"] = True
            elif name == "STATUS":
                cur["STATUS"] = value.strip().upper()
    out = []
    for e in events:
        if "DTSTART" not in e or e["DTSTART"][0] is None or e.get("STATUS") == "CANCELLED":
            continue
        out.append(e)
    return out


def _key(e):
    s = e["DTSTART"][0]
    return datetime.combine(s, datetime.min.time(), tzinfo=KST) if isinstance(s, date) and not isinstance(s, datetime) else s


def format_events(events: list[dict], from_date: date, to_date: date) -> str:
    rows = []
    for e in sorted(events, key=_key):
        s, allday = e["DTSTART"]
        sd = s if allday else s.date()
        if sd < from_date or sd > to_date:
            continue
        title = e.get("SUMMARY") or "(제목 없음)"
        loc = e.get("LOCATION") or "(장소 없음)"
        flags = []
        if e.get("RRULE"):
            flags.append("반복 일정(이 목록은 첫 발생 기준)")
        if allday:
            rows.append(f"{sd.isoformat()} 종일 | {title} | {loc}" + (f" | {', '.join(flags)}" if flags else ""))
            continue
        en = e.get("DTEND", (None, False))[0]
        if isinstance(en, datetime):
            end = en.strftime("%H:%M") if en.date() == s.date() else en.strftime("%m-%d %H:%M")
        else:
            end = "?"
        rows.append(f"{s.strftime('%Y-%m-%d %H:%M')}~{end} | {title} | {loc}" + (f" | {', '.join(flags)}" if flags else ""))
    if not rows:
        return f"{from_date.isoformat()}~{to_date.isoformat()} 사이에 일정이 없어요."
    truncated = len(rows) > MAX_EVENTS
    rows = rows[:MAX_EVENTS]
    head = f"일정 {len(rows)}건 (한국 시간 KST, {from_date.isoformat()}~{to_date.isoformat()})" + (" · 200건까지만 표시" if truncated else "")
    return head + "\n" + "\n".join(rows)


def read_calendar(url: str, from_date: str = "", to_date: str = "") -> str:
    today = datetime.now(KST).date()
    try:
        fd = date.fromisoformat(from_date) if from_date else today - timedelta(days=1)
        td = date.fromisoformat(to_date) if to_date else fd + timedelta(days=14)
    except ValueError:
        raise CalendarError("날짜는 YYYY-MM-DD 형식으로 입력해 주세요.")
    if td < fd or (td - fd).days > 62:
        raise CalendarError("조회 기간은 최대 62일까지, 시작일 이후로 지정해 주세요.")
    return format_events(parse_events(fetch_ics(url)), fd, td)
