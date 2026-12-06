"""기획서·영상에 쓸 '기대 도구 결과'를 코드로 생성한다. 실행: python3 gen_samples.py > ../builder-kit/sample-outputs.md"""
import scheduler as s

CASES = [
    ("S0-1 오늘 일정 정리해줘", "show_schedule(travel_mode=driving)", lambda: s.show_schedule("driving")),
    ("S0-2 오늘은 대중교통 이용할 거야. 오늘 일정 정리해줘.", "show_schedule(travel_mode=transit)", lambda: s.show_schedule("transit")),
    ("S1-1 취소 A", "plan_cancellation(A, [], driving)", lambda: s.plan_cancellation("A", [], "driving")),
    ("S1-2 취소 A, B 수락", "apply_accept(A, B, [], driving)", lambda: s.apply_accept("A", "B", [], "driving")),
    ("S2-1 취소 A 대중교통", "plan_cancellation(A, [], transit)", lambda: s.plan_cancellation("A", [], "transit")),
    ("S2-2 취소 A, C 수락 대중교통", "apply_accept(A, C, [], transit)", lambda: s.apply_accept("A", "C", [], "transit")),
    ("S2-3 취소 A, B 수락 대중교통", "apply_accept(A, B, [], transit)", lambda: s.apply_accept("A", "B", [], "transit")),
    ("S3-1 취소 A, B 거절", "plan_cancellation(A, [B], driving)", lambda: s.plan_cancellation("A", ["B"], "driving")),
    ("S3-2 취소 A, B 거절, C 수락", "apply_accept(A, C, [B], driving)", lambda: s.apply_accept("A", "C", ["B"], "driving")),
    ("S6-1 지연 B 40분", "report_delay(B, 40, driving)", lambda: s.report_delay("B", 40, "driving")),
    ("S6-2 지연 B 40분 대중교통", "report_delay(B, 40, transit)", lambda: s.report_delay("B", 40, "transit")),
    ("S6-3 지연 A 15분", "report_delay(A, 15, driving)", lambda: s.report_delay("A", 15, "driving")),
    ("S4-1 취소 D", "plan_cancellation(D, [], driving)", lambda: s.plan_cancellation("D", [], "driving")),
    ("S4-2 취소 A, B 거절, C 거절", "plan_cancellation(A, [B, C], driving)", lambda: s.plan_cancellation("A", ["B", "C"], "driving")),
    ("S5-2 취소 Z", "plan_cancellation(Z, [], driving)", lambda: s.plan_cancellation("Z", [], "driving")),
    ("S5-3 취소 A, D 수락", "apply_accept(A, D, [], driving)", lambda: s.apply_accept("A", "D", [], "driving")),
]

print("# 기대 도구 결과 (코드가 생성, 자동 검증됨)\n")
print("모델이 올바른 도구를 올바른 인자로 불렀을 때 나오는 결과다. 기획서의 시나리오 표와 시연 영상은 이 결과와 일치해야 한다.\n")
for title, call, fn in CASES:
    print(f"## {title}\n호출: `{call}`\n\n```\n{fn()}\n```\n")
