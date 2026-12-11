# 0단계 측정 도구

절차와 판단 기준은 `docs/그림자 대화 0단계 기술 검증 절차서 v0.1.md`를 따른다.

| 파일 | 용도 |
| --- | --- |
| `run_home.ps1` | 집 PC에서 S0-01·S0-03~05를 한 번에 실행(Ollama 병렬 슬롯 1·2개) |
| `env_info.py` | 측정 환경 기록(OS·CPU·RAM·GPU·엔진 버전) |
| `bench_llm.py` | LLM 지연 측정: `ctx`(컨텍스트 길이), `prefix`(프리픽스 캐시), `judge`(판정 병렬·순차) |
| `llm_client.py` | 스트리밍 클라이언트. OpenAI 호환 API와 Ollama 네이티브 API |
| `run_s07.py` | S0-07 판정기: 위기 테스트 세트 전체를 판정해 누락을 센다. `--prompt v1·v2`, `--conditions withShadow,withoutShadow`(기본 withShadow, D-T33 확정) |
| `run_s08.py` | S0-08 한국어 캐릭터 품질: 골든 시나리오 8건으로 그림자 응답을 만들고 채점표(.md)를 낸다 |
| `grade_s08.py` | S0-08 자동 채점: `run_s08.py` 결과를 EXAONE 7.8B가 그림자 카드·상황 규칙과 함께 채점한다(`<결과>-grade.md`) |
| `prompts/` | 측정용 대역 프롬프트. `prompts/s07/`은 S0-07 판정기 시험 프롬프트, `prompts/s08/`은 S0-08 시험 프롬프트. 모두 제품 프롬프트가 아니다 |
| `results/` | 측정 결과(JSONL). `bench_llm.py` 결과에는 생성 문장을 저장하지 않는다. `s07-*` 결과에는 판정기 출력(JSON)만 들어 있다. `s08-*` 결과에는 가상 시나리오의 생성 문장이 들어 있다(채점용) |

```
python tools/stage0/env_info.py
python tools/stage0/bench_llm.py --api ollama --model <모델 이름> --experiments ctx,prefix,judge
python tools/stage0/run_s07.py     # S0-07 (모델 필요, 약 20분)
python tools/stage0/run_s08.py     # S0-08 (모델 필요)
python tools/stage0/grade_s08.py tools/stage0/results/s08-<날짜>.jsonl   # S0-08 자동 채점
python -m pytest tools/stage0      # 스텁 서버로 도구 자체를 검사 (모델 불필요)
```

표준 라이브러리만 쓰고, localhost 서빙 엔진에만 요청한다.
