"""시나리오 검증. 실행: python3 -m unittest -v   (server 폴더에서)"""
import unittest

import scheduler as s


def cands(cancelled, declined=None, mode="driving"):
    c = s._find(s.SAMPLE, cancelled)
    return s._evaluate(s.SAMPLE, c, set(declined or []), mode)


class Scenario0Schedule(unittest.TestCase):
    def test_driving_has_no_warning_and_has_guide(self):
        out = s.show_schedule("driving")
        self.assertIn("이동수단: 자동차", out)
        self.assertIn("[경고] 없음", out)
        self.assertIn("[사용 방법]", out)

    def test_transit_warns_C_to_D(self):
        out = s.show_schedule("transit")
        self.assertIn("이동수단: 대중교통", out)
        self.assertIn("C→D 이동 10분 부족", out)
        self.assertIn("⚠ 10분 부족", out)

    def test_korean_mode_alias_and_unknown(self):
        self.assertEqual(s.show_schedule("대중교통"), s.show_schedule("transit"))
        self.assertIn("알 수 없는 이동수단", s.show_schedule("비행기"))


class Scenario1Driving(unittest.TestCase):
    def test_candidates_are_C_then_B_and_D_rejected(self):
        got, rej = cands("A")
        self.assertEqual([c.visit.id for c in got], ["C", "B"])
        self.assertEqual([c.gain for c in got], [180, 90])
        self.assertEqual([v.id for v, _ in rej], ["D"])
        self.assertEqual(s.fmt(got[1].deadline), "10:30")

    def test_accept_B(self):
        out = s.apply_accept("A", "B")
        self.assertIn("일정 변경 완료", out)
        self.assertIn("11:30–12:30  B", out)
        self.assertIn("14:30–15:30  C", out)
        self.assertIn("16:30–17:30  D", out)
        self.assertNotIn("경고", out)


class Scenario2Transit(unittest.TestCase):
    def test_same_candidates_but_C_resolves_warning(self):
        got, rej = cands("A", mode="transit")
        self.assertEqual([c.visit.id for c in got], ["C", "B"])
        c, b = got
        self.assertEqual(c.resolved, (("C", "D"),))      # C를 당기면 D 경고가 사라진다
        self.assertEqual(b.resolved, ())
        self.assertEqual(b.warnings_after, {("C", "D"): 10})  # B를 당겨도 C→D 경고는 남는다
        self.assertEqual(s.fmt(c.deadline), "10:15")
        self.assertEqual([v.id for v, _ in rej], ["D"])

    def test_plan_text_mentions_resolved_and_suffix(self):
        out = s.plan_cancellation("A", None, "transit")
        self.assertIn("해소되는 경고: C→D", out)
        self.assertIn("남는 경고: C→D 이동 10분 부족", out)
        self.assertIn("수락{}".format(" 대중교통"), out.replace('<후보> 수락 대중교통"', "수락 대중교통"))

    def test_accept_C_resolves_in_transit(self):
        out = s.apply_accept("A", "C", None, "transit")
        self.assertIn("[해소된 경고] C→D", out)
        self.assertNotIn("[남은 경고]", out)

    def test_accept_B_keeps_warning_in_transit(self):
        out = s.apply_accept("A", "B", None, "transit")
        self.assertIn("[남은 경고] C→D 이동 10분 부족", out)

    def test_D_still_rejected_when_it_makes_things_worse(self):
        got, rej = cands("A", mode="transit")
        self.assertEqual(dict((v.id, r) for v, r in rej)["D"], "이동시간 부족 또는 일정 겹침")


class Scenario3Declined(unittest.TestCase):
    def test_after_B_declined_only_C(self):
        got, _ = cands("A", ["B"])
        self.assertEqual([c.visit.id for c in got], ["C"])

    def test_accept_C_keeps_B_original(self):
        out = s.apply_accept("A", "C", ["B"])
        after = out.split("[변경 후]")[1]
        self.assertIn("11:30–12:30  C", after)
        self.assertIn("13:00–14:00  B", after)
        self.assertIn("16:30–17:30  D", after)


class Scenario4NoCandidate(unittest.TestCase):
    def test_cancel_D_no_candidates(self):
        for mode in ("driving", "transit"):
            got, _ = cands("D", mode=mode)
            self.assertEqual(got, [])
        out = s.plan_cancellation("D")
        self.assertIn("후보가 없습니다", out)
        self.assertIn("그대로 유지", out)

    def test_all_declined_keeps_schedule(self):
        got, _ = cands("A", ["B", "C"])
        self.assertEqual(got, [])
        out = s.plan_cancellation("A", ["B", "C"])
        self.assertIn("후보가 없습니다", out)
        self.assertIn("13:00–14:00  B", out)


class Scenario5Safety(unittest.TestCase):
    def test_unknown_target(self):
        out = s.plan_cancellation("Z")
        self.assertIn("일정에 없는 방문", out)
        self.assertIn("바뀌지 않았습니다", out)

    def test_accept_non_candidate_rejected(self):
        out = s.apply_accept("A", "D")
        self.assertIn("거부", out)
        self.assertNotIn("일정 변경 완료", out)

    def test_unknown_mode_never_changes_schedule(self):
        for fn, args in ((s.plan_cancellation, ("A", None, "헬기")), (s.apply_accept, ("A", "B", None, "헬기"))):
            self.assertIn("알 수 없는 이동수단", fn(*args))

    def test_order_independent(self):                      # 무상태 확인
        self.assertEqual(s.apply_accept("A", "B"), s.apply_accept("a", "b", [], "driving"))

    def test_repeat_is_identical(self):                    # 같은 입력 → 같은 출력
        for mode in ("driving", "transit"):
            self.assertEqual(s.plan_cancellation("A", None, mode), s.plan_cancellation("A", None, mode))

    def test_unknown_declined(self):
        self.assertIn("일정에 없는 방문", s.plan_cancellation("A", ["Q"]))

    def test_empty_cancel_shows_schedule(self):
        self.assertIn("[오늘 일정]", s.plan_cancellation(""))


class Scenario6Delay(unittest.TestCase):
    def test_small_delay_affects_only_that_visit(self):
        out = s.report_delay("A", 15)
        self.assertIn("A 고객A: 약속 10:00 → 예상 도착 10:15 (15분 늦음)", out)
        self.assertIn("[영향 없음] B, C, D", out)

    def test_driving_delay_B_spreads_to_C_not_D(self):
        late = {v.id: l for v, l, _ in s.simulate(s.SAMPLE, "driving", "B", 40)}
        self.assertEqual(late, {"A": 0, "B": 40, "C": 20, "D": 0})
        out = s.report_delay("B", 40, "driving")
        self.assertIn("C 고객C: 약속 14:30 → 예상 도착 14:50 (20분 늦음)", out)
        self.assertIn("[영향 없음] A, D", out)

    def test_transit_delay_B_reaches_D_and_worsens_existing_warning(self):
        late = {v.id: l for v, l, _ in s.simulate(s.SAMPLE, "transit", "B", 40)}
        self.assertEqual(late, {"A": 0, "B": 40, "C": 30, "D": 40})
        out = s.report_delay("B", 40, "transit")
        self.assertIn("D 고객D: 약속 16:30 → 예상 도착 17:10 (40분 늦음)", out)
        self.assertIn("지연 전에도 10분 늦을 예상", out)

    def test_existing_transit_warning_is_not_blamed_on_delay(self):
        out = s.report_delay("A", 15, "transit")
        self.assertIn("[영향 없음] B, C, D", out)       # D의 기존 10분 늦음은 연락 대상이 아님

    def test_delay_never_changes_schedule_and_is_stateless(self):
        before = s.show_schedule("driving")
        self.assertEqual(s.report_delay("B", 40), s.report_delay("b", "40"))
        self.assertEqual(before, s.show_schedule("driving"))

    def test_delay_bad_inputs(self):
        self.assertIn("일정에 없는 방문", s.report_delay("Z", 10))
        self.assertIn("분 단위 숫자", s.report_delay("B", "많이"))
        self.assertIn("1분 이상 240분 이하", s.report_delay("B", 0))
        self.assertIn("1분 이상 240분 이하", s.report_delay("B", 999))
        self.assertIn("알 수 없는 이동수단", s.report_delay("B", 30, "헬기"))


class Basics(unittest.TestCase):
    def test_original_feasible_by_mode(self):
        self.assertTrue(s.feasible(list(s.SAMPLE), "driving"))
        self.assertFalse(s.feasible(list(s.SAMPLE), "transit"))   # 대중교통은 C→D가 빠듯하다


if __name__ == "__main__":
    unittest.main()
