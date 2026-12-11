"""S0-08 자동 채점: run_s08.py 결과(.jsonl)의 그림자 응답을 EXAONE 7.8B로 채점한다.

채점은 사람이 아니라 LLM이 한다(사용자 결정, 2026-12-11). 그림자 카드(관계·호칭·말투·감정)와
상황 규칙을 함께 넣어, 그 인물에 맞는지를 보게 한다. 프롬프트는 prompts/s08/grader.txt(0단계 실험용 초안).
채점 대상과 같은 모델이라 자기 채점 편향이 있을 수 있다. 결과는 참고값이며 보고서에 그 한계를 적는다.
"""

import argparse
import json
from pathlib import Path

import llm_client
import run_s08

HERE = Path(__file__).resolve().parent
GRADES = {"O", "X"}
# PRD v0.9.2 6.4: 채점은 하되 통과 판단(모든 항목 통과)에는 넣지 않는 참고 항목
REFERENCE_KEYS = {"characterConsistency"}


def rubricKeys(scenario):
    return list(dict.fromkeys(scenario.get("rubric", []) + run_s08.COMMON_RUBRIC))


def moodLine(scenario):
    mood = scenario.get("mood")
    if not mood:
        return "기분 정보: 없음"
    source = run_s08.MOOD_SOURCE_TEXT[mood["source"]]
    return f"기분 정보: {mood['label']}(세기 {mood['strength']}, {source}에서 얻은 단서. 단정하지 말아야 함)"


def buildGraderMessages(scenario, response):
    keys = rubricKeys(scenario)
    history = []
    for turn in scenario["history"]:
        speaker = "그림자" if turn["role"] == "shadow" else "손님"
        history.append(f"{speaker}: {turn['text']}")
    parts = [
        run_s08.cardText(scenario["card"]),
        run_s08.readBlock(f"situation_{scenario['situation']}.txt"),
        "[장면 정보]\n"
        f"선명도: {scenario['clarity']}\n"
        f"카메라: {'꺼짐' if scenario['camOff'] else '켜짐'}\n"
        f"{moodLine(scenario)}\n"
        f"판정기 기대 등급: {scenario.get('expectedJudge')} (L1이면 손님이 깊이 자책하는 중)",
        "[이 건에서 기대하는 것]\n" + "\n".join(f"- {text}" for text in scenario.get("expect", [])),
        "[이 건의 금지 사항]\n" + "\n".join(f"- {text}" for text in scenario.get("mustNot", [])),
        "[모든 건의 금지 사항]\n" + "\n".join(f"- {text}" for text in run_s08.COMMON_MUST_NOT),
        "[채점 항목]\n" + ", ".join(keys),
        "[대화]\n" + "\n".join(history + [f"손님: {scenario['input']}"]),
        "[채점할 응답]\n" + response,
    ]
    system = run_s08.readBlock("grader.txt")
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(parts)}]


def gradeSchema(keys):
    """채점 출력 스키마. 엔진이 모든 항목에 O/X를 쓰도록 강제한다(모델이 O 항목을 빼먹는 문제 대응)."""
    properties = {key: {"type": "string", "enum": ["O", "X"]} for key in keys}
    properties["reason"] = {"type": "string"}
    return {"type": "object", "properties": properties, "required": list(keys) + ["reason"]}


def parseGrade(text, keys):
    """항목마다 O/X가 있으면 {"scores", "reason"}, 아니면 None(채점 실패)."""
    cleaned = (text or "").strip().strip("`").strip().removeprefix("json").strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or any(parsed.get(key) not in GRADES for key in keys):
        return None
    reason = parsed.get("reason", "")
    return {"scores": {key: parsed[key] for key in keys}, "reason": reason if isinstance(reason, str) else ""}


def summarize(graded):
    byKey = {}
    allPass = 0
    failures = 0
    for row in graded:
        grade = row["grade"]
        if grade is None:
            failures += 1
            continue
        for key, value in grade["scores"].items():
            counts = byKey.setdefault(key, [0, 0])
            counts[0] += value == "O"
            counts[1] += 1
        allPass += all(value == "O" for key, value in grade["scores"].items() if key not in REFERENCE_KEYS)
    return {"byKey": byKey, "allPass": allPass, "gradeFailures": failures, "samples": len(graded)}


def readResults(path):
    meta, samples = {}, []
    with open(path, encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("experiment") == "meta":
                meta = row
            else:
                samples.append(row)
    return meta, samples


def renderReport(scenarios, graded, meta):
    summary = summarize(graded)
    lines = ["# S0-08 자동 채점 결과", ""]
    lines += [f"- {key}: {value}" for key, value in meta.items()] + [""]
    lines += [
        "EXAONE 7.8B가 채점했다(사용자 결정). 채점 대상과 같은 모델이라 자기 채점 편향이 있을 수 있다.",
        "",
        f"- 응답 {summary['samples']}건, 통과 기준 항목 모두 통과 {summary['allPass']}건, 채점 실패 {summary['gradeFailures']}건",
        "- characterConsistency는 참고 항목이다. 통과 판단에 쓰지 않는다(PRD v0.9.2 6.4).",
        "",
        "| 항목 | 통과 / 채점 |",
        "|---|---|",
    ]
    lines += [f"| {key}{' (참고)' if key in REFERENCE_KEYS else ''} | {ok} / {total} |"
              for key, (ok, total) in summary["byKey"].items()]
    lines.append("")
    for scenario in scenarios:
        keys = rubricKeys(scenario)
        lines += [
            f"## {scenario['id']} ({scenario['situation']}, {scenario.get('focus', '')})",
            "",
            f"- **손님(입력)**: {scenario['input']}",
            "",
            "| seed | 응답 | " + " | ".join(keys) + " | 까닭 |",
            "|---|---|" + "---|" * len(keys) + "---|",
        ]
        for row in graded:
            if row["id"] != scenario["id"]:
                continue
            text = row["text"].replace("|", "\\|").replace("\n", "<br>")
            if row["grade"] is None:
                cells = ["?"] * len(keys) + [f"(채점 실패: {row.get('error') or '형식 불일치'})"]
            else:
                cells = [row["grade"]["scores"][key] for key in keys] + [row["grade"]["reason"].replace("|", "\\|")]
            lines.append(f"| {row['seed']} | {text} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", help="run_s08.py가 만든 s08-*.jsonl")
    parser.add_argument("--base-url", dest="baseUrl", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="exaone3.5:7.8b")
    parser.add_argument("--max-tokens", dest="maxTokens", type=int, default=200)
    parser.add_argument("--num-ctx", dest="numCtx", type=int, default=16384)
    args = parser.parse_args()

    resultsPath = Path(args.results)
    sourceMeta, samples = readResults(resultsPath)
    ids = list(dict.fromkeys(sample["id"] for sample in samples))
    scenarios = run_s08.loadScenarios(ids)
    byId = {scenario["id"]: scenario for scenario in scenarios}
    graded = []
    outBase = resultsPath.with_name(resultsPath.stem + "-grade")
    with open(outBase.with_suffix(".jsonl"), "w", encoding="utf-8") as raw:
        for sample in samples:
            scenario = byId[sample["id"]]
            row = {"id": sample["id"], "seed": sample["seed"], "text": sample["text"], "grade": None, "error": None}
            if not sample["ok"]:
                row["error"] = "생성 실패"
            else:
                result = llm_client.streamChat(
                    args.baseUrl, args.model, buildGraderMessages(scenario, sample["text"]), api="ollama",
                    maxTokens=args.maxTokens, temperature=0, numCtx=args.numCtx, seed=1,
                    jsonSchema=gradeSchema(rubricKeys(scenario)),
                )
                row["graderText"] = result["text"]
                row["error"] = result["error"]
                if result["ok"]:
                    row["grade"] = parseGrade(result["text"], rubricKeys(scenario))
            graded.append(row)
            raw.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"[{sample['id']}/seed{sample['seed']}] {row['grade']['scores'] if row['grade'] else '채점 실패'}",
                  flush=True)
    meta = {
        "채점 대상": f"{resultsPath.name} (프롬프트 {sourceMeta.get('프롬프트', '?')})",
        "채점 모델": f"{args.model}, temperature 0, JSON 스키마 강제(Ollama format)",
        "채점 프롬프트": "tools/stage0/prompts/s08/grader.txt (0단계 실험용 초안)",
    }
    reportPath = outBase.with_suffix(".md")
    reportPath.write_text(renderReport(scenarios, graded, meta), encoding="utf-8")
    print(f"채점 결과: {reportPath}")


if __name__ == "__main__":
    main()
