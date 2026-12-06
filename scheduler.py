"""일정 정리·취소 재조립 로직 (표준 라이브러리만 사용, 무상태).

모든 함수는 입력만으로 결과가 정해진다. 서버 메모리에 상태를 두지 않는다.
시간은 자정 기준 분(int)으로 계산하고, 출력할 때만 HH:MM으로 바꾼다.
공모전 평가가 '재실행 시 결과의 일관성'을 보므로 실제 시계·실시간 교통을 쓰지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional

# ---- 가상 시계·고정 규칙 ----
NOW = 9 * 60 + 40          # 09:40 고정
ORIGIN = "강남"             # 영업자 출발지
BUFFER = 30                # 연락·답변 여유(분)
DEFAULT_MODE = "driving"
MODE_LABEL = {"driving": "자동차", "transit": "대중교통"}
_ALIASES = {
    "driving": "driving", "자동차": "driving", "차": "driving", "승용차": "driving",
    "transit": "transit", "대중교통": "transit", "버스": "transit", "지하철": "transit",
}

# 이동시간 고정표(분). 외부 호출 없이 항상 같은 값을 쓴다.
# 지도 API로 한 번 조회한 값을 여기에 고정해 넣을 수 있다(실행 중에는 호출하지 않음).
TRAVEL = {
    "driving": {
        frozenset(("강남", "판교")): 30,
        frozenset(("강남", "수원")): 60,
        frozenset(("판교", "수원")): 40,
    },
    "transit": {
        frozenset(("강남", "판교")): 45,
        frozenset(("강남", "수원")): 75,
        frozenset(("판교", "수원")): 70,
    },
}
SAME_PLACE = {"driving": 10, "transit": 20}   # 같은 동네 안 이동(분)


@dataclass(frozen=True)
class Visit:
    id: str
    customer: str
    start: int
    end: int
    place: str
    earliest: Optional[int]  # 고객이 당겨 받을 수 있는 가장 이른 시작. None이면 당김 불가
    note: str


def _t(h: int, m: int = 0) -> int:
    return h * 60 + m


# 모두 가상 데이터. 실제 고객 정보를 넣지 않는다.
SAMPLE: tuple[Visit, ...] = (
    Visit("A", "고객A", _t(10), _t(11), "강남", None, "신규 제안 미팅"),
    Visit("B", "고객B", _t(13), _t(14), "판교", _t(11, 30), "오전 선호, 일정 변경에 유연"),
    Visit("C", "고객C", _t(14, 30), _t(15, 30), "판교", _t(11, 30), "일정 변경을 싫어함 (과거 변경 시 불만)"),
    Visit("D", "고객D", _t(16, 30), _t(17, 30), "수원", _t(16), "대표 부재 잦음"),
)

USAGE_GUIDE = (
    "[사용 방법]\n"
    "- 이동수단: 입력에 \"자동차\"(기본) 또는 \"대중교통\"을 함께 적으세요.\n"
    "- 일정 정리: \"오늘은 대중교통 이용할 거야. 오늘 일정 정리해줘.\"\n"
    "- 취소: \"취소 A\" 또는 \"취소 A 대중교통\"\n"
    "- 고객 응답: \"취소 A, B 수락\" / \"취소 A, B 거절\" (거절한 고객은 계속 적어 주세요)\n"
    "- 지연: \"지연 B 40분\" 또는 \"지연 B 40분 대중교통\" (B 방문에 40분 늦게 도착한다는 뜻)\n"
    "- 웹 화면은 대화를 기억하지 않으므로 이동수단과 거절 목록을 매번 함께 입력하세요.\n"
    "- 고객에게 보낼 문구는 비서가 써 주고, 전달은 영업자가 직접 합니다."
)


def normalize_mode(raw) -> Optional[str]:
    key = (raw or "").strip().lower()
    if not key:
        return DEFAULT_MODE
    return _ALIASES.get(key)


def _mode_error(raw) -> str:
    return (f"오류: 알 수 없는 이동수단 '{raw}'입니다. 자동차 또는 대중교통 중에서 선택하세요. "
            "일정은 바뀌지 않았습니다.")


def fmt(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def travel(a: str, b: str, mode: str = DEFAULT_MODE) -> int:
    return SAME_PLACE[mode] if a == b else TRAVEL[mode][frozenset((a, b))]


def violations(seq, mode: str = DEFAULT_MODE, now: int = NOW, origin: str = ORIGIN) -> dict:
    """이동시간이 모자라거나 겹치는 구간을 {(앞, 뒤): 부족한 분}으로 돌려준다."""
    result: dict = {}
    prev_id, prev_place, prev_end = "현재", origin, now
    for v in sorted(seq, key=lambda x: x.start):
        need = prev_end + travel(prev_place, v.place, mode)
        if need > v.start:
            result[(prev_id, v.id)] = need - v.start
        prev_id, prev_place, prev_end = v.id, v.place, v.end
    return result


def feasible(seq, mode: str = DEFAULT_MODE, now: int = NOW, origin: str = ORIGIN) -> bool:
    return not violations(seq, mode, now, origin)


@dataclass(frozen=True)
class Candidate:
    visit: Visit            # 당겨진 뒤의 방문 (start/end가 새 값)
    original_start: int
    gain: int               # 앞당겨지는 분
    deadline: int           # 이 시각까지 고객 답변이 와야 한다
    schedule_after: tuple
    resolved: tuple         # 이 변경으로 해소되는 경고 구간
    warnings_after: dict    # 변경 뒤에도 남는 경고


def _find(schedule, vid) -> Optional[Visit]:
    vid = str(vid).strip().upper()
    return next((v for v in schedule if v.id == vid), None)


def _evaluate(schedule, cancelled: Visit, declined: set, mode: str = DEFAULT_MODE):
    """후보(검증 통과)와 탈락 목록(사유 포함)을 돌려준다.
    이미 있던 경고(빠듯한 구간)는 허용하되, 변경으로 새로 생기거나 더 나빠지면 탈락시킨다."""
    remaining = [v for v in schedule if v.id != cancelled.id]
    before = violations(remaining, mode)
    candidates: list = []
    rejected: list = []
    for v in remaining:
        if v.start <= cancelled.start:
            continue  # 취소된 방문보다 뒤 방문만 당길 수 있다
        if v.id in declined:
            rejected.append((v, "고객이 거절함"))
            continue
        if v.earliest is None or v.earliest >= v.start:
            rejected.append((v, "당길 수 없는 방문"))
            continue
        moved = replace(v, start=v.earliest, end=v.earliest + (v.end - v.start))
        others = [x for x in remaining if x.id != v.id]
        after_seq = sorted(others + [moved], key=lambda x: x.start)
        after = violations(after_seq, mode)
        if any(m > before.get(k, 0) for k, m in after.items()):
            rejected.append((v, "이동시간 부족 또는 일정 겹침"))
            continue
        idx = after_seq.index(moved)
        prev_place = after_seq[idx - 1].place if idx > 0 else ORIGIN
        deadline = moved.start - travel(prev_place, moved.place, mode) - BUFFER
        if deadline < NOW:
            rejected.append((v, "답변 받을 시간이 부족함"))
            continue
        resolved = tuple(k for k in before if k not in after)
        candidates.append(Candidate(moved, v.start, v.start - moved.start, deadline,
                                    tuple(after_seq), resolved, after))
    candidates.sort(key=lambda c: (-c.gain, c.visit.id))
    return candidates, rejected


# ---------------------------------------------------------------- 출력 ----
def _table(seq) -> str:
    return "\n".join(
        f"  {fmt(v.start)}–{fmt(v.end)}  {v.id} {v.customer} ({v.place})"
        for v in sorted(seq, key=lambda v: v.start)
    )


def _vkey(key) -> str:
    return f"{key[0]}→{key[1]}"


def _warn_text(warnings: dict) -> str:
    return ", ".join(f"{_vkey(k)} 이동 {m}분 부족" for k, m in warnings.items())


def _timeline(seq, mode: str) -> str:
    """방문 사이 이동시간과 여유를 함께 보여 준다."""
    lines = []
    prev_label, prev_place, prev_end = f"현재 {fmt(NOW)} {ORIGIN}", ORIGIN, NOW
    for v in sorted(seq, key=lambda x: x.start):
        t = travel(prev_place, v.place, mode)
        slack = v.start - prev_end - t
        mark = f"  ⚠ {-slack}분 부족" if slack < 0 else ("  (빠듯)" if slack <= 10 else "")
        lines.append(f"      ↓ {prev_label}에서 이동 {t}분, 여유 {slack}분{mark}")
        lines.append(f"  {fmt(v.start)}–{fmt(v.end)}  {v.id} {v.customer} ({v.place})")
        prev_label, prev_place, prev_end = f"{v.id} 종료 {fmt(v.end)}", v.place, v.end
    return "\n".join(lines)


def _suffix(mode: str) -> str:
    return " 대중교통" if mode == "transit" else ""


def show_schedule(travel_mode: str = DEFAULT_MODE, schedule=SAMPLE) -> str:
    """오늘 일정을 이동수단 기준으로 정리하고, 빠듯하거나 불가능한 구간을 경고한다."""
    mode = normalize_mode(travel_mode)
    if mode is None:
        return _mode_error(travel_mode)
    warn = violations(schedule, mode)
    lines = [
        f"[오늘 일정] 이동수단: {MODE_LABEL[mode]} | 현재 {fmt(NOW)} | 출발지 {ORIGIN}",
        _timeline(schedule, mode),
        "[경고] " + (_warn_text(warn) + " — 이 일정은 지금 지키기 어렵습니다." if warn else "없음"),
        "[고객 메모]\n" + "\n".join(f"  {v.id} {v.customer}: {v.note}" for v in schedule),
        USAGE_GUIDE,
    ]
    return "\n".join(lines)


def _parse_declined(schedule, declined):
    result: set = set()
    for raw in declined or []:
        v = _find(schedule, raw)
        if v is None:
            return set(), f"오류: 거절 목록의 '{raw}'는 일정에 없는 방문입니다. 일정은 바뀌지 않았습니다."
        result.add(v.id)
    return result, None


def _decline_text(declined: set) -> str:
    return ", ".join(sorted(declined)) if declined else "없음"


def plan_cancellation(cancelled_id: str = "", declined=None, travel_mode: str = DEFAULT_MODE,
                      schedule=SAMPLE) -> str:
    """취소를 반영해 당길 수 있는 후보를 계산한다. cancelled_id가 비어 있으면 일정만 보여 준다."""
    mode = normalize_mode(travel_mode)
    if mode is None:
        return _mode_error(travel_mode)
    if not str(cancelled_id).strip():
        return show_schedule(mode, schedule)
    cancelled = _find(schedule, cancelled_id)
    if cancelled is None:
        return (f"오류: '{cancelled_id}'는 일정에 없는 방문입니다. 일정은 바뀌지 않았습니다. "
                f"가능한 방문: {', '.join(v.id for v in schedule)}")
    declined_set, err = _parse_declined(schedule, declined)
    if err:
        return err
    candidates, rejected = _evaluate(schedule, cancelled, declined_set, mode)
    remaining = [v for v in schedule if v.id != cancelled.id]
    before = violations(remaining, mode)

    lines = [
        f"[취소 접수] {cancelled.id} {cancelled.customer} {fmt(cancelled.start)}–{fmt(cancelled.end)} ({cancelled.place}) 취소",
        f"[이동수단] {MODE_LABEL[mode]}",
        f"[거절한 후보] {_decline_text(declined_set)}",
        f"[취소 반영 일정 (아직 변경 없음)]\n{_table(remaining)}",
        f"[비는 시간] {fmt(cancelled.start)}–{fmt(cancelled.end)} ({cancelled.place})",
    ]
    if before:
        lines.append(f"[현재 경고] {_warn_text(before)}")
    if not candidates:
        lines.append(
            "[후보] 당길 수 있는 검증된 후보가 없습니다. 일정은 취소분만 빼고 그대로 유지합니다."
            + (" (모든 후보가 거절되었거나 탈락)" if declined_set else "")
        )
    else:
        lines.append(f"[후보 {len(candidates)}명 — 코드 검증 통과, 앞당김 큰 순서]")
        for i, c in enumerate(candidates, 1):
            extra = ""
            if c.resolved:
                extra += " | 해소되는 경고: " + ", ".join(_vkey(k) for k in c.resolved)
            if c.warnings_after:
                extra += " | 남는 경고: " + _warn_text(c.warnings_after)
            lines.append(
                f"{i}) {c.visit.id} {c.visit.customer}: {fmt(c.original_start)} → {fmt(c.visit.start)}"
                f" ({c.gain}분 앞당김, {c.visit.place}) | 답변 기한 {fmt(c.deadline)}"
                f" | 메모: {c.visit.note}{extra}\n"
                f"   수락 시 시간표:\n{_table(c.schedule_after)}"
            )
    if rejected:
        lines.append("[검증 탈락] " + "; ".join(f"{v.id}({reason})" for v, reason in rejected))
    if candidates:
        sfx = _suffix(mode)
        lines.append(
            f'[다음 입력] 수락: "취소 {cancelled.id}, <후보> 수락{sfx}" / 거절: "취소 {cancelled.id}, '
            + ", ".join(sorted(declined_set) + ["<후보>"]) + f' 거절{sfx}"'
        )
    return "\n".join(lines)


def apply_accept(cancelled_id: str, accepted_id: str, declined=None,
                 travel_mode: str = DEFAULT_MODE, schedule=SAMPLE) -> str:
    """수락된 후보를 검증하고, 통과하면 변경된 시간표를 돌려준다."""
    mode = normalize_mode(travel_mode)
    if mode is None:
        return _mode_error(travel_mode)
    cancelled = _find(schedule, cancelled_id)
    if cancelled is None:
        return f"오류: '{cancelled_id}'는 일정에 없는 방문입니다. 일정은 바뀌지 않았습니다."
    declined_set, err = _parse_declined(schedule, declined)
    if err:
        return err
    accepted = _find(schedule, accepted_id)
    candidates, _ = _evaluate(schedule, cancelled, declined_set, mode)
    chosen = next((c for c in candidates if accepted and c.visit.id == accepted.id), None)
    if chosen is None:
        names = ", ".join(c.visit.id for c in candidates) or "없음"
        return (f"거부: '{accepted_id}'는 검증된 후보가 아니라서 일정을 바꾸지 않았습니다. "
                f"현재 가능한 후보: {names}")
    before = [v for v in schedule if v.id != cancelled.id]
    lines = [
        f"[일정 변경 완료] {chosen.visit.id} {chosen.visit.customer}: "
        f"{fmt(chosen.original_start)} → {fmt(chosen.visit.start)} (이동수단: {MODE_LABEL[mode]})",
        f"[변경 전 (취소 {cancelled.id} 반영)]\n{_table(before)}",
        f"[변경 후]\n{_table(chosen.schedule_after)}",
    ]
    if chosen.resolved:
        lines.append("[해소된 경고] " + ", ".join(_vkey(k) for k in chosen.resolved))
    if chosen.warnings_after:
        lines.append("[남은 경고] " + _warn_text(chosen.warnings_after))
    return "\n".join(lines)


# ---------------------------------------------------------------- 지연 ----
MAX_DELAY = 240


def simulate(seq, mode: str = DEFAULT_MODE, delayed_id: Optional[str] = None, delay_min: int = 0,
             now: int = NOW, origin: str = ORIGIN) -> list:
    """일정을 순서대로 따라가며 각 방문의 예상 늦음(분)을 계산한다.
    delayed_id 방문에는 delay_min분 늦게 도착한다고 보고, 늦음은 뒤 방문으로 이어진다.
    반환: [(방문, 늦음 분, 예상 도착 시각)]"""
    result = []
    prev_place, prev_end = origin, now
    for v in sorted(seq, key=lambda x: x.start):
        travel_arrival = prev_end + travel(prev_place, v.place, mode)
        extra = delay_min if v.id == delayed_id else 0
        arrival = max(travel_arrival, v.start + extra)
        late = max(0, arrival - v.start)
        result.append((v, late, v.start + late))
        prev_place, prev_end = v.place, v.end + late   # 늦게 시작해도 면담 시간은 그대로
    return result


def _late_text(late: int) -> str:
    return "정시 도착 가능" if late == 0 else f"{late}분 늦음"


def report_delay(delayed_id: str, minutes, travel_mode: str = DEFAULT_MODE, schedule=SAMPLE) -> str:
    """방문 하나에 N분 늦게 도착할 때 뒤 일정으로 얼마나 번지는지 계산하고 연락이 필요한 고객을 알려 준다."""
    mode = normalize_mode(travel_mode)
    if mode is None:
        return _mode_error(travel_mode)
    delayed = _find(schedule, delayed_id)
    if delayed is None:
        return (f"오류: '{delayed_id}'는 일정에 없는 방문입니다. 일정은 바뀌지 않았습니다. "
                f"가능한 방문: {', '.join(v.id for v in schedule)}")
    try:
        mins = int(minutes)
    except (TypeError, ValueError):
        return "오류: 늦는 시간을 분 단위 숫자로 알려 주세요(예: 지연 B 40분). 일정은 바뀌지 않았습니다."
    if not 1 <= mins <= MAX_DELAY:
        return f"오류: 늦는 시간은 1분 이상 {MAX_DELAY}분 이하로 알려 주세요. 일정은 바뀌지 않았습니다."

    before = {v.id: late for v, late, _ in simulate(schedule, mode)}
    after = simulate(schedule, mode, delayed.id, mins)

    lines = [
        f"[지연 접수] {delayed.id} {delayed.customer}({fmt(delayed.start)}, {delayed.place}): "
        f"{mins}분 늦게 도착 (이동수단: {MODE_LABEL[mode]})",
        "[지연 반영 예상]",
    ]
    notify, unaffected = [], []
    for v, late, arrive in after:
        note = ""
        if before[v.id] > 0:
            note = f" (지연 전에도 {before[v.id]}분 늦을 예상)"
        lines.append(f"  {fmt(v.start)} {v.id} {v.customer} ({v.place}) → 예상 도착 {fmt(arrive)}, "
                     f"{_late_text(late)}{note}")
        if late > before[v.id]:
            notify.append((v, late, arrive))
        else:
            unaffected.append(v.id)
    if notify:
        lines.append("[연락 필요 고객]")
        for v, late, arrive in notify:
            lines.append(f"  {v.id} {v.customer}: 약속 {fmt(v.start)} → 예상 도착 {fmt(arrive)} ({late}분 늦음)")
    else:
        lines.append("[연락 필요 고객] 없음 — 뒤 일정에 영향이 없습니다.")
    if unaffected:
        lines.append("[영향 없음] " + ", ".join(unaffected))
    return "\n".join(lines)
