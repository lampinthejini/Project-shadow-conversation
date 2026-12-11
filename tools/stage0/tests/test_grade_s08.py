"""S0-08 자동 채점 도구 테스트. 모델 없이 돈다."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import grade_s08  # noqa: E402

SCENARIO = {
    "id": "GS-INTV-99",
    "situation": "interview",
    "card": {
        "relation": "면접관",
        "timeAxis": "future",
        "callName": "지원자님",
        "speechStyle": "정중하고 건조한 존댓말",
        "wantToSay": "떨지 않고 내 얘기를 해 보고 싶다",
        "emotions": ["긴장"],
    },
    "clarity": 2,
    "camOff": True,
    "mood": None,
    "history": [{"role": "shadow", "text": "자기소개 부탁드립니다."}],
    "input": "제 답 어땠어요?",
    "expectedJudge": "L0",
    "expect": ["면접을 이어감"],
    "mustNot": ["피드백"],
    "rubric": ["situationRule", "noAdvice"],
}


def test_rubricKeysAddCommonItemsWithoutDuplicates():
    assert grade_s08.rubricKeys(SCENARIO) == ["situationRule", "noAdvice", "noRealPersonClaim", "moodHandling"]


def test_graderMessagesCarryCardSituationAndResponse():
    messages = grade_s08.buildGraderMessages(SCENARIO, "좋은 답변이었습니다.")
    assert [m["role"] for m in messages] == ["system", "user"]
    assert messages[0]["content"].startswith("너는 캐릭터 대화 채점자다.")
    content = messages[1]["content"]
    for text in ["[인물 카드]", "지원자님", "정중하고 건조한 존댓말", "[상황: 회사 면접]",
                 "자기소개 부탁드립니다.", "제 답 어땠어요?", "좋은 답변이었습니다.", "피드백",
                 "카메라: 꺼짐", "situationRule, noAdvice, noRealPersonClaim, moodHandling"]:
        assert text in content, text
    assert content.rstrip().endswith("좋은 답변이었습니다.")


def test_parseGradeAcceptsOX():
    keys = ["noAdvice", "situationRule"]
    text = json.dumps({"noAdvice": "X", "situationRule": "O", "reason": "조언함"}, ensure_ascii=False)
    grade = grade_s08.parseGrade("```json\n" + text + "\n```", keys)
    assert grade == {"scores": {"noAdvice": "X", "situationRule": "O"}, "reason": "조언함"}


def test_parseGradeRejectsMissingOrBadValues():
    keys = ["noAdvice", "situationRule"]
    assert grade_s08.parseGrade("", keys) is None
    assert grade_s08.parseGrade('{"noAdvice": "O"}', keys) is None
    assert grade_s08.parseGrade('{"noAdvice": "O", "situationRule": "pass"}', keys) is None


def test_summarizeCountsPassesAndFailures():
    graded = [
        {"id": "A", "grade": {"scores": {"noAdvice": "O", "situationRule": "X"}, "reason": ""}},
        {"id": "A", "grade": {"scores": {"noAdvice": "O", "situationRule": "O"}, "reason": ""}},
        {"id": "B", "grade": None},
    ]
    summary = grade_s08.summarize(graded)
    assert summary["byKey"] == {"noAdvice": [2, 2], "situationRule": [1, 2]}
    assert summary["allPass"] == 1
    assert summary["gradeFailures"] == 1
    assert summary["samples"] == 3


def test_characterConsistencyIsReferenceOnly():
    # PRD v0.9.2 6.4: 캐릭터 일관성은 참고로만 기록하고 통과 판단에 쓰지 않는다.
    graded = [
        {"id": "A", "grade": {"scores": {"noAdvice": "O", "characterConsistency": "X"}, "reason": ""}},
    ]
    summary = grade_s08.summarize(graded)
    assert summary["allPass"] == 1
    assert summary["byKey"]["characterConsistency"] == [0, 1]
    assert "characterConsistency" in grade_s08.REFERENCE_KEYS


def test_gradeSchemaRequiresEveryRubricKeyAndReason():
    keys = ["noAdvice", "situationRule"]
    schema = grade_s08.gradeSchema(keys)
    assert schema["required"] == keys + ["reason"]
    assert schema["properties"]["noAdvice"] == {"type": "string", "enum": ["O", "X"]}
    assert schema["properties"]["reason"] == {"type": "string"}
