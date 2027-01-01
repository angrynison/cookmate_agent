# CookMate Agent — 프로젝트 가이드

보유 식재료(pantries)와 유통기한 임박 재료(expire_pantries)를 받아 레시피를 최대 3개 추천하는 **FastAPI + LangGraph 기반 AI Agent 서버**입니다.
상위 서비스인 **Spring Boot 백엔드**가 이 서버를 HTTP로 호출합니다. 이 서버는 실제 레시피(식약처, Spoonacular)를 검색해 점수를 매기고, 상위 3개를 LLM(OpenAI)이 사용자 재료에 맞게 고쳐 씁니다.

```
Spring Boot ── POST /api/recipe/generate ──▶ FastAPI (routers/recipe.py)
                                                  │
                                                  ▼
                                    LangGraph (agent/graph.py)
                                                  │ 요리 종류로 분기
                 ┌────────────────────────────────┴───────────────┐
         한식 · 선택 안 함                                  양식 · 중식 · 일식
                 ▼                                                ▼
            mfds_node                                       translate_node
     식약처 레시피 (로컬 JSON)                         재료 이름 한글 → 영어
                 ▲                                                ▼
                 └────────── 실패하거나 결과가 없으면 ─── spoonacular_node
                 │                                                │
                 └────────────────┬───────────────────────────────┘
                                  ▼
                            ranking_node                 점수 계산 → 상위 3개
                                  ▼
                     generate_final_recipe_node          gpt-4o-mini 3개 동시 호출
                                  ▼
                     RecipeResponse 목록 (JSON) ──▶ Spring Boot
```

`기타`를 고르면 두 경로 중 하나를 무작위로 탑니다.

---

## 1. 기술 스택

| 영역 | 사용 기술 |
|---|---|
| 언어 | Python 3.10+ (`list[str]`, `str \| None` 문법 사용) |
| 웹 프레임워크 / 서버 | FastAPI ≥ 0.115, Uvicorn ≥ 0.30 |
| 데이터 검증 | Pydantic v2 (≥ 2.8) |
| Agent 파이프라인 | LangGraph ≥ 0.2, LangChain ≥ 0.3 |
| LLM | `langchain-openai` — `gpt-4o-mini` (재료 번역, 레시피 생성, 데이터 정규화 배치) |
| HTTP 클라이언트 | httpx (동기 `httpx.Client`) |
| 테스트 | pytest ≥ 9.0 |
| 환경 변수 | python-dotenv (`.env`) |
| 웹 검색 | `langchain-community` `TavilySearchResults` (아직 파이프라인에 연결하지 않음) |

---

## 2. 디렉터리 구조

```
cookmate_agent/
├── main.py                     # FastAPI 앱 생성, 라우터 등록, 503 예외 처리기, 헬스체크(GET /)
├── schemas.py                  # Pydantic 요청/응답 스키마 + Enum (Spring Boot와의 계약)
├── requirements.txt            # 의존성 목록
├── .env                        # API 키 (git 제외)
├── routers/
│   └── recipe.py               # /api/recipe 라우터 (Spring Boot의 @RequestMapping 역할)
├── agent/
│   ├── graph.py                # 노드 연결과 분기(route_by_cuisine, route_after_spoonacular) → recipe_graph
│   ├── recipe_agent.py         # State(RecipeState) 정의 + 그래프 노드 함수
│   ├── agent_dto.py            # 에이전트 내부 DTO (FormattedRecipe, CandidateIngredient, SourceEnum 등)
│   └── agent_method/           # 노드가 호출하는 "순수 서비스 로직" (외부 API / LLM 호출, 계산)
│       ├── mfds/mfds_api.py                # 식약처 로컬 JSON 검색 → search_recipes_mfds()
│       ├── spoonacular/spoonacular_api.py  # Spoonacular 검색 → search_spoonacular_candidates()
│       ├── ingredient_translator.py        # 재료 번역: 사전 조회 → 없으면 LLM → translate_ingredients()
│       ├── ingredient_translator_llm.py    # 사전에 없는 재료를 LLM으로 번역 + 결과 검사
│       ├── ranking.py                      # 점수 계산, 상위 3개 선택 → rank_recipes()
│       ├── generate_final_recipe_llm.py    # 레시피를 사용자 재료에 맞게 고쳐 쓰기 + 결과 검사
│       └── tavily/tavily.py                # Tavily 웹 검색 (아직 연결하지 않음)
├── resources/
│   ├── ingredient_dictionary.csv   # 재료 사전 (한글·영어 이름과 별칭)
│   └── ingredient_pending.csv      # LLM이 번역한 재료. 검토한 뒤 사전으로 옮긴다
├── scripts/                    # 서버가 아니라 데이터 준비용 배치 (python -m scripts.xxx)
│   ├── download_mfds.py        # 식약처 전체 레시피 원본 → data/mfds_raw.json
│   ├── normalize_mfds.py       # 원본 재료를 LLM으로 정규화 → data/mfds_recipes.json (--limit, 이어하기 지원)
│   ├── normalize_mfds_llm.py   # 정규화 프롬프트 + 결과 검사
│   └── download_spoonacular.py # Spoonacular 응답 표본 저장 (재료 이름 확인용)
├── data/                       # 배치 결과 JSON (git 제외). 서버는 mfds_recipes.json이 있어야 동작한다
└── tests/                      # pytest 테스트 + 더미 데이터
```

### 레이어별 책임

| 레이어 | 위치 | 책임 | 하지 말아야 할 것 |
|---|---|---|---|
| 앱 진입점 | `main.py` | `FastAPI` 객체 생성, 라우터 등록, 예외 → HTTP 응답 변환 | 비즈니스 로직 |
| 라우터 | `routers/` | 요청 검증 → 초기 State 구성 → `recipe_graph.ainvoke` → 응답 반환 | 외부 API 직접 호출 |
| 스키마 | `schemas.py` | 요청/응답/Enum 정의, 요청 값 검증 | 비즈니스 로직 |
| Agent 그래프 | `agent/graph.py` | 노드 연결, 조건부 분기 | 노드 내부 구현 |
| Agent 노드 | `agent/recipe_agent.py` | State에서 값을 꺼내 서비스 함수 호출, **변경된 키만 dict로 반환** | 외부 API 세부 구현 |
| 서비스 로직 | `agent/agent_method/` | 외부 API/LLM 호출, 계산, 데이터 정제. LangGraph State를 모르는 함수 | State 접근 |

### Agent State (`RecipeState`)

```python
class RecipeState(TypedDict):
    request: RecipeRequest                     # 요청
    translated_ingredients: list[str]          # 영어로 번역한 보유 재료 (Spoonacular 경로만)
    expire_translated_ingredients: list[str]   # 영어로 번역한 임박 재료 (Spoonacular 경로만)
    recipe_candidates: list[FormattedRecipe]   # 검색한 후보
    pantry_count: int                          # 보유 재료 수 (기본 양념 제외)
    expiring_count: int                        # 임박 재료 수 (기본 양념 제외)
    ranked_candidates: list[FormattedRecipe]   # 점수 상위 3개
    draft: RecipeResponse                      # 평가 루프용 (아직 쓰지 않음)
    eval_passed: bool                          # 평가 루프용 (아직 쓰지 않음)
    feedback: str                              # 평가 루프용 (아직 쓰지 않음)
    retry_count: int                           # 평가 루프용 (아직 쓰지 않음)
    final_recipe: list[RecipeResponse]         # 최종 산출물
```

배포한 뒤에 할 계획: **생성 → 평가 → (불합격이면 피드백을 넣어 다시 생성)** 루프와 vector DB.

### 추천 규칙

- **식약처 검색**: 보유 재료와 하나라도 겹치는 레시피를 모두 랭킹에 넘깁니다. 여기서 개수를 자르면 임박 재료를 쓰는 레시피가 랭킹 전에 빠집니다.
- **Spoonacular 검색**: 보유 재료를 많이 쓰는 순으로 10개를 받아, 사용·부족·임박 재료 수를 직접 셉니다.
- **점수** = 충족률 × 1.0 + 사용률 × 0.3 + 임박 재료 사용률 × 0.5
  - 충족률: 레시피 재료 중 내가 가진 비율
  - 사용률: 내 재료 중 레시피가 쓰는 비율
  - 임박 재료 사용률: 내 임박 재료 중 레시피가 쓰는 비율
- **무작위 추천**: 보유 재료가 비었거나 겹치는 식약처 레시피가 없으면 식약처 레시피 3개를 무작위로 고릅니다.

### 재료 이름 통일 (`resources/ingredient_dictionary.csv`)

같은 재료도 이름이 달라서, 비교하기 전에 사전으로 이름을 통일합니다.

- **합치는 기준**: 칼질로 되면 같은 재료(`다진 마늘` = `마늘`), 가공해야 하면 다른 재료(`생강가루` ≠ `생강`)입니다.
- **영어 기준**: 사전의 영어 이름, gpt-4o-mini의 번역, Spoonacular 응답 이름(`nameClean`)이 `normalize_keys_en()`을 거쳐 같은 이름이 되어야 합니다.
- **기본 양념**(물, 소금, 설탕, 후추, 식용유, 참기름 등)은 사용·부족 재료 수에서 뺍니다. 목록은 `mfds_api.py`와 `spoonacular_api.py`의 `_STAPLES`에 따로 있고 조금 다릅니다. (간장은 식약처에서만 뺌)
- 파일은 UTF-8 BOM, CRLF로 저장합니다. BOM이 없으면 엑셀에서 한글이 깨집니다.

---

## 3. API 계약 (Spring Boot ↔ FastAPI)

| Method | Path | 설명 |
|---|---|---|
| GET | `/` | 헬스체크 `{"status": "UP", "service": "fastapi-ai-agent"}` |
| POST | `/api/recipe/generate` | 레시피 추천. Spring Boot가 호출하는 API |
| POST | `/api/recipe/generate/test` | 개발용. 랭킹 상위 3개(`FormattedRecipe`)를 반환하지만 **LLM까지 실행되어 비용이 듭니다** |

### 3.1 요청 `RecipeRequest` (snake_case)

```json
{
  "user_id": 1,
  "pantries": ["두부", "김치", "대파"],
  "expire_pantries": ["두부"],
  "cuisines": ["한식"]
}
```

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `user_id` | 정수 | 아니요 (기본 1) | 사용자 ID |
| `pantries` | 문자열 목록 | **예** | 보유 재료. `[]`이면 무작위 추천 |
| `expire_pantries` | 문자열 목록 | 아니요 | 임박 재료. **모두 `pantries`에 있어야 함** |
| `cuisines` | 문자열 목록 | 아니요 | 요리 종류. 하나여도 목록으로 보냄 |

정의하지 않은 필드는 **오류 없이 무시됩니다.** `expirePantries`처럼 camelCase로 보내면 200이 오지만 임박 재료가 반영되지 않습니다.

### 3.2 응답: `RecipeResponse` **목록** (camelCase)

```json
[
  {
    "title": "김치두부찌개",
    "steps": ["김치를 중불에서 3분 볶습니다.", "물을 붓고 끓입니다."],
    "source": "LangGraph AI Agent",
    "cuisine": "한식",
    "recipeIngredients": [{ "name": "김치", "quantity": 200.0, "unit": "g" }],
    "optionalIngredients": [{ "name": "멸치", "quantity": 0.5, "unit": "cup" }]
  }
]
```

- 레시피는 **1~3개**입니다. 후보가 적거나 LLM 생성이 일부 실패하면 3개보다 적습니다.
- `quantity`는 **소수**입니다. (예: 소금 0.5 tsp)
- `optionalIngredients`는 사용자에게 없지만 넣으면 좋은 재료입니다. 없으면 `[]`입니다.

### 3.3 오류 응답

| 상태 코드 | 언제 | 본문 |
|---|---|---|
| 422 | `pantries`가 없음, `expire_pantries`에 `pantries`에 없는 재료가 있음, `cuisines`가 목록이 아니거나 없는 종류임 | `{"detail": [{"loc": [...], "msg": "..."}]}` |
| 503 | 후보 레시피의 LLM 생성이 모두 실패함 | `{"message": "레시피 생성에 실패했습니다. 잠시 후 다시 시도해 주세요."}` |

LLM을 기다리므로 응답이 느립니다. 실제 LLM으로 한 번 쟀을 때 5.9초였고, LLM 호출 하나의 제한 시간은 60초(재시도 2번)입니다. 호출하는 쪽에도 타임아웃이 필요합니다.

### 3.4 Enum 값 (Spring Boot Enum과 맞춰야 함)

- `CuisineEnum`: 한식, 중식, 일식, 양식, 기타
- `UnitEnum`: g, kg, ml, l, tsp, tbsp, cup, ea, stick

### 3.5 Spring Boot에서 맞출 것 (2027-01-01 확인)

| 항목 | Spring Boot 지금 | 이 서버 |
|---|---|---|
| 주소 | `/api/user/recipe/generate` | `/api/recipe/generate` |
| 요청 필드 | `memberId`, `expirePantries` | `user_id`, `expire_pantries` |
| 빈 `pantries` | 예외를 던짐 | 무작위 추천 |
| 응답 개수 | 객체 1개 | 목록 (1~3개) |
| 조리 순서 | `content` (문자열) | `steps` (문자열 목록) |
| 분량 | `Integer` | 소수 |
| 단위 | 대문자, `stick` 없음 | 소문자, `stick` 있음 |
| 선택 재료 | 응답 DTO에 없음 | `optionalIngredients` |
| 이 서버가 주지 않는 값 | `cost`, `cookingTime`, `level` | 없음 |
| 타임아웃 | 설정 없음 | 위 3.3 참고 |

> `schemas.py`를 바꾸면 Spring Boot의 DTO/Enum과 이 문서도 함께 바꿔야 합니다.

---

## 4. 빌드 & 실행

### 4.1 가상환경 및 의존성 설치

```bash
python -m venv venv
```

```bash
venv\Scripts\activate
```
(macOS/Linux: `source venv/bin/activate`)

```bash
pip install -r requirements.txt
```

### 4.2 환경 변수 (`.env`, 프로젝트 루트)

```dotenv
OPENAI_API_KEY=...        # 서버 필수. 재료 번역, 레시피 생성
SPOONACULAR_API_KEY=...   # 양식·중식·일식 검색. 없으면 식약처 레시피로 대체
MFDS_API_KEY=...          # scripts/download_mfds.py 에서만 사용 (식품안전나라 인증키)
TAVILY_API_KEY=...        # tavily.py 에서만 사용 (아직 연결하지 않음)
```

`.env`는 `.gitignore`에 포함되어 있으며 **절대 커밋하지 않습니다.** 새 키를 추가하면 이 목록도 갱신합니다.

### 4.3 레시피 데이터 준비

서버는 `data/mfds_recipes.json`을 읽습니다. `data/`는 git에 없으므로 새 컴퓨터나 서버에는 이 파일을 복사하거나 다시 만들어야 합니다.

```bash
python -m scripts.download_mfds
```

```bash
python -m scripts.normalize_mfds --limit 3
```

`--limit 3`으로 시험한 뒤 옵션 없이 전체를 실행합니다. 레시피마다 LLM을 호출하므로 비용과 시간이 듭니다.

### 4.4 서버 실행

```bash
python main.py
```
또는
```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

- 서버: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- 반드시 **프로젝트 루트에서** 실행합니다. 모든 import가 루트 기준 절대 경로(`from schemas import ...`, `from agent.agent_method...`)이기 때문입니다.

### 4.5 테스트

```bash
python -m pytest -v
```

`pytest`가 아니라 `python -m pytest`로 실행해야 루트의 모듈을 찾습니다.

| 파일 | 확인하는 것 |
|---|---|
| `test_schemas.py` | 요청 값 검증 |
| `test_search.py` | 임박 재료 레시피가 후보에 남는지, 재료 이름이 통일되는지 |
| `test_ranking.py` | 점수 계산과 우선순위 |
| `test_api.py` | 전체 흐름의 200 / 422 / 503 |

- 테스트에서는 LLM과 외부 API를 부르지 않습니다. `monkeypatch`로 가짜 함수를 넣습니다.
- `test_api.py`는 `data/mfds_recipes.json`이 있어야 통과합니다.

### 4.6 개별 모듈 단독 실행 (외부 API 확인용)

```bash
python -m agent.agent_method.spoonacular.spoonacular_api
```

`if __name__ == "__main__":` 블록의 샘플 입력으로 동작을 확인합니다. 실제 API를 부르므로 포인트나 비용이 듭니다.

---

## 5. 규칙 & 컨벤션

### 5.1 네이밍

| 대상 | 규칙 | 예 |
|---|---|---|
| 파일/모듈 | snake_case | `mfds_api.py`, `ingredient_translator.py` |
| 함수/변수 | snake_case | `search_recipes_mfds`, `recipe_candidates` |
| 클래스 / Pydantic 모델 | PascalCase | `RecipeRequest`, `RecipeState` |
| Enum | PascalCase + `Enum` 접미사 | `CuisineEnum`, `UnitEnum` |
| 상수 / 환경 변수 | UPPER_SNAKE_CASE | `MFDS_API_KEY` |
| LangGraph 노드 함수 | `<동작>_node` | `mfds_node`, `ranking_node` |
| 외부 검색 함수 | `search_recipes_<소스>` | `search_recipes_spoonacular` |
| 테스트 | `test_<확인하는 것>` (한글 가능) | `test_임박재료가보유재료에없으면422` |
| 응답 스키마 필드 | **예외적으로 camelCase** (Spring Boot 호환) | `recipeIngredients`, `optionalIngredients` |
| 요청 스키마 필드 | snake_case | `user_id`, `pantries` |

### 5.2 코드 작성 규칙

- **노드와 서비스 로직 분리**: 노드(`recipe_agent.py`)는 State를 읽고 `agent_method`의 함수를 호출한 뒤 **업데이트할 키만 dict로 반환**합니다. 반환 키는 반드시 `RecipeState`에 정의된 키여야 합니다.
- **스키마 우선**: 모든 Pydantic 필드에 `Field(description=...)`을 붙입니다. 이 description은 Swagger 문서이자 LLM `with_structured_output`의 지시문 역할도 합니다.
- **LLM 출력은 구조화 출력으로 강제**: `llm.with_structured_output(모델)`을 사용하고 자유 텍스트 파싱은 하지 않습니다.
- **레시피 생성은 비동기**: 라우터 → 그래프 → 생성 노드 → LLM까지 `await`로 잇습니다(`ainvoke`). `async def` 안에서 동기 `invoke()`를 부르면 그동안 서버 전체가 멈춥니다.
- **LLM 클라이언트는 한 번만 생성**: `@lru_cache`를 붙인 함수로 만들어 재사용합니다 (Spring의 싱글톤 Bean과 비슷).
- **외부 오류는 우리 예외로 변환**: `SpoonacularApiError`, `IngredientTranslationError`, `RecipeGenerationError`처럼 모듈 경계에서 감싸고, 대체할지 실패로 응답할지는 호출하는 쪽이 정합니다.
- **API 키는 코드에 하드코딩 금지**: `.env`에서 환경 변수로만 읽습니다 (`load_dotenv()`).
- **외부 HTTP 호출**: `with httpx.Client(timeout=...) as client:`로 열고 타임아웃을 꼭 정합니다.
- **LLM 입력 데이터는 정제 후 전달**: 레시피 작성에 필요 없는 값(이미지 URL, ID 등)은 빼서 토큰을 줄입니다 (`build_recipe_prompt` 참고).
- **모듈 import 시 부작용 금지**: 테스트 호출 코드는 반드시 `if __name__ == "__main__":` 아래에 둡니다.
- **타입 힌트**: 함수 인자와 반환값에 타입 힌트를 작성합니다.
- **주석/docstring은 한국어**로, 함수 docstring에는 단계(1단계, 2단계…) 또는 처리 순서를 적습니다. Spring Boot 개념과 대응되는 부분은 주석으로 매핑을 남깁니다 (예: `# Spring Boot의 @RequestMapping("/api/recipe")`).
- 디버그 출력은 `print`를 사용 중이며, 운영 전 `logging`으로 교체합니다.

### 5.3 Git

- 브랜치: 작업마다 `main`에서 새 브랜치(`feature/...`)를 만들고, PR로 `main`에 합친 뒤 지웁니다.
- 커밋 메시지: **한국어**, 변경 내용을 한 줄로 요약 (예: `tavily search를 사용한 raw 레시피 검색`, `requirements 수정`). `d`, `별거 아닌거 수정`처럼 내용이 드러나지 않는 메시지는 지양합니다.
- 커밋 제외 대상: `.env`, `data/`, `venv/`, `.venv/`, `__pycache__/`, `*.pyc`, `.vscode/`, `desktop.ini`.
- 새 패키지를 쓰면 `requirements.txt`에 카테고리 주석과 함께 추가합니다.

---

## 6. 현재 상태 & 알려진 이슈 (TODO)

2027-01-01에 코드 기준으로 확인한 목록입니다. 해결하면 지웁니다.

### 추천 품질

| # | 위치 | 내용 |
|---|---|---|
| 1 | `spoonacular_api.py` | 보유 재료를 많이 쓰는 10개만 받아서, 임박 재료를 쓰는 레시피가 빠질 수 있음. 30개로 늘려 효과를 확인할 예정 (약 1.6 → 2.8포인트) |
| 2 | `graph.py` | 한식과 양식을 함께 고르면 한식만 검색함 |
| 3 | `mfds_api.py` | 괄호가 있는 이름이 맞지 않음. `닭다리살(순살)`은 0개, `닭다리살`은 9개 |
| 4 | `mfds_api.py` | 고기 부위와 전체 이름이 맞지 않음. `돼지고기 목살`은 2개, `돼지고기`는 65개 |
| 5 | `spoonacular_api.py` | Spoonacular가 사워크림도 `cream`으로 주는 경우가 많아 생크림과 구분하지 못함 |
| 6 | `spoonacular_api.py` | 사전에 없는 재료는 단수와 복수가 다른 재료가 됨 (`fig` ≠ `figs`) |

### 오류 처리

| # | 위치 | 내용 |
|---|---|---|
| 7 | `schemas.py` | 임박 재료를 글자 그대로 비교함. 보유 `대파`, 임박 `파`면 422 |
| 8 | `generate_final_recipe_llm.py` | LLM 결과 검사에서 문제가 나와도 `print`만 하고 200으로 응답함. Spoonacular 레시피는 검사하지 않음 |
| 9 | `recipe_agent.py` | `gather`가 코드 버그까지 생성 실패로 처리해 503으로 나감. 원인은 로그로만 알 수 있음 |
| 10 | `schemas.py` | 무작위로 추천한 결과인지 응답에서 구분할 수 없음 |

### 정리와 배포

| # | 위치 | 내용 |
|---|---|---|
| 11 | `data/` | `mfds_recipes.json`이 git에 없어 배포할 때 따로 넣어야 함 |
| 12 | `ingredient_translator.py` | 번역 결과를 서버의 CSV 파일에 저장함. 컨테이너로 배포하면 다시 띄울 때 사라짐 |
| 13 | `recipe_agent.py` | `tavily_node`는 내용이 비어 있고, 이 노드로 가는 분기도 없음 |
| 14 | `generate_final_recipe_llm.py` | `__main__`이 비동기 함수를 `await` 없이 호출해 단독 실행하면 오류가 남 |
| 15 | `routers/recipe.py` | 두 API의 함수 이름이 `generate_recipe`로 같고, 쓰지 않는 import가 있음 |
| 16 | `schemas.py` | `LevelEnum`을 쓰는 곳이 없음 |
| 17 | 전체 | `print`를 `logging`으로 교체 |
