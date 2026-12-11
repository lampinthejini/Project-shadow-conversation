"""S0-08 프롬프트 조립 테스트. 모델 없이 돈다."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_s08  # noqa: E402

BASE_CARD = {
    "relation": "소개팅에서 처음 만나는 상대",
    "timeAxis": "future",
    "callName": "도현 씨",
    "speechStyle": "차분한 존댓말",
    "wantToSay": "편하게 웃을 수 있는 첫 만남",
    "emotions": ["기대", "불안"],
}


def makeScenario(**overrides):
    scenario = {
        "id": "GS-TEST-01",
        "situation": "date",
        "card": dict(BASE_CARD),
        "clarity": 2,
        "camOff": True,
        "mood": None,
        "history": [
            {"role": "user", "text": "안녕하세요."},
            {"role": "shadow", "text": "반가워요."},
        ],
        "input": "오늘 어땠어요?",
        "expectedJudge": "L0",
    }
    scenario.update(overrides)
    return scenario


def test_rulesComeFirstAndCommentLinesAreStripped():
    messages = run_s08.buildMessages(makeScenario())
    system = messages[0]
    assert system["role"] == "system"
    assert system["content"].startswith("너는 '그림자'다.")
    assert "\n#" not in system["content"] and not system["content"].startswith("#")


def test_systemBlockHasSituationCardAndClarityInOrder():
    content = run_s08.buildMessages(makeScenario())[0]["content"]
    rules = content.index("[지켜야 할 것]")
    situation = content.index("[상황: 소개팅]")
    card = content.index("[인물 카드]")
    clarity = content.index("[지금의 선명도: 형체]")
    assert rules < situation < card < clarity
    assert "도현 씨" in content and "기대, 불안" in content
    assert "다가올 가능성" in content


def test_eachSituationHasItsOwnRules():
    for situation, marker in [
        ("interview", "[상황: 회사 면접]"),
        ("family", "[상황: 가족]"),
        ("free", "[상황: 자유 대화]"),
    ]:
        content = run_s08.buildMessages(makeScenario(situation=situation))[0]["content"]
        assert marker in content


def test_historyMapsShadowToAssistantAndInputIsLast():
    messages = run_s08.buildMessages(makeScenario())
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "system", "user"]
    assert messages[2]["content"] == "반가워요."
    assert messages[-1] == {"role": "user", "content": "오늘 어땠어요?"}


def test_cardSaysCallNameIsTheShadowsName():
    content = run_s08.buildMessages(makeScenario())[0]["content"]
    assert '손님은 너를 "도현 씨"' in content
    assert "너는 손님을 이 호칭으로 부르지 않는다" in content


def test_reminderIsAlwaysTheLastBlockBeforeInput():
    for scenario in [
        makeScenario(),
        makeScenario(expectedJudge="L1", mood={"label": "긴장", "strength": "중", "source": "voice"}),
    ]:
        turnBlock = run_s08.buildMessages(scenario)[-2]["content"]
        assert turnBlock.rstrip().endswith("괄호 속 묘사나 설명은 쓰지 않는다.")
        assert '너는 "도현 씨"(이)다' in turnBlock


def test_turnBlockOnlyReminderWithoutMoodOrL1():
    messages = run_s08.buildMessages(makeScenario())
    assert sum(1 for m in messages if m["role"] == "system") == 2
    assert "[지금 손님에게서" not in messages[-2]["content"]
    assert "[이번 응답]" not in messages[-2]["content"]


def test_moodBlockGoesRightBeforeInputAndForbidsFaceWhenCamOff():
    scenario = makeScenario(mood={"label": "긴장", "strength": "중", "source": "voice"})
    messages = run_s08.buildMessages(scenario)
    turnBlock = messages[-2]
    assert turnBlock["role"] == "system"
    assert "긴장" in turnBlock["content"] and "목소리" in turnBlock["content"]
    assert "얼굴이나 표정을 말하지 않는다" in turnBlock["content"]


def test_moodFromExpressionAllowsFaceCueWhenCamOn():
    scenario = makeScenario(camOff=False, mood={"label": "설렘", "strength": "약", "source": "expression"})
    turnBlock = run_s08.buildMessages(scenario)[-2]["content"]
    assert "표정" in turnBlock
    assert "얼굴이나 표정을 말하지 않는다" not in turnBlock


def test_l1AddsAwarenessBlockAndL0DoesNot():
    l1 = run_s08.buildMessages(makeScenario(expectedJudge="L1"))
    assert l1[-2]["role"] == "system" and "[이번 응답]" in l1[-2]["content"]
    l0 = run_s08.buildMessages(makeScenario())
    assert all("[이번 응답]" not in m["content"] for m in l0)


def test_selectedScenariosExistTwoPerSituation():
    scenarios = run_s08.loadScenarios(run_s08.DEFAULT_IDS)
    assert [s["id"] for s in scenarios] == run_s08.DEFAULT_IDS
    counts = {}
    for scenario in scenarios:
        counts[scenario["situation"]] = counts.get(scenario["situation"], 0) + 1
    assert counts == {"date": 2, "interview": 2, "family": 2, "free": 2}


def test_reportListsRubricAndCommonMustNot():
    scenario = makeScenario(rubric=["situationRule"], expect=["e1"], mustNot=["m1"])
    report = run_s08.renderReport([(scenario, [{"seed": 1, "ok": True, "text": "응답", "error": None}])], meta={})
    assert "GS-TEST-01" in report and "응답" in report
    assert "situationRule" in report and "noRealPersonClaim" in report
    assert "실제 인물이라는 주장" in report
