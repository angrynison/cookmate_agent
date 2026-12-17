import json
from pathlib import Path
import os
import httpx
from dotenv import load_dotenv

from agent.agent_dto import FormattedRecipe, SourceEnum, CandidateIngredient

# 환경 변수 로드
load_dotenv()
SPOONACULAR_API_KEY = os.getenv("SPOONACULAR_API_KEY")

# 테스트용 저장json
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
OUTPUT_PATH = PROJECT_ROOT / "data" / "spoonacular_raw.json"

# ignorePantry=True일 때 Spoonacular가 used/missed에서 빼는 기본 재료 (실제 응답으로 확인)
# soy sauce, butter는 Spoonacular가 세므로 넣지 않는다 (식약처 _STAPLES에는 간장이 있음)
_STAPLES = {"water", "salt", "sugar", "brown sugar", "pepper", "black pepper", "flour",
            "oil", "vegetable oil", "olive oil", "sesame oil"}


class SpoonacularApiError(RuntimeError):
    """Spoonacular 호출 실패 (키 없음, 연결 실패, 4xx/5xx)"""

def search_recipes_spoonacular(pantries: list[str], number: int = 10) -> dict:
    """
    Spoonacular API를 사용하여 재료 기반 레시피 검색
    성공하면 응답 전체(dict: results, offset, number, totalResults), 실패하면 SpoonacularApiError
    """
    # 키가 없으면 요청을 보내지 않는다 (보내 봐야 401만 돌아옴)
    if not SPOONACULAR_API_KEY:
        raise SpoonacularApiError("SPOONACULAR_API_KEY가 .env에 없습니다")

    url = "https://api.spoonacular.com/recipes/complexSearch"
    normalized_pantries = normalize_names(pantries)
    sort = "max-used-ingredients" if normalized_pantries else "random"

    ingredients_str = ",".join(normalized_pantries)

    """
    sort -> "max-used-ingredients" 사용된 재료가 많은 순으로 정렬, "min-missed-ingredients"로 설정하면 부족한 재료가 적은 순으로 정렬
    ignorePantry -> True로 설정하면 기본재료(소금, 후추 등)는 있다고 생각
    instructionsRequired -> True로 설정하면 조리법이 있는 레시피만 검색
    """
    
    params = {
        "includeIngredients": ingredients_str,
        "fillIngredients": True,
        "sort": sort,
        "ignorePantry": True,
        "number": number,
        "instructionsRequired": True,
        "addRecipeInformation": True,
        "RequireInstructions": True,
        "apiKey": SPOONACULAR_API_KEY
    }

    try:
        # timeout: 응답이 멈춰도 요청(노드)이 무한정 기다리지 않게
        with httpx.Client(timeout=10.0) as client:
            response = client.get(url, params=params)
    except httpx.RequestError as e:   # 타임아웃·연결 실패
        raise SpoonacularApiError(f"Spoonacular 연결 실패: {type(e).__name__}") from e

    # raise_for_status()는 오류 메시지에 요청 URL(apiKey 포함)을 넣으므로, 키가 로그에 남지 않게 상태 코드만 남긴다
    if response.status_code != 200:
        raise SpoonacularApiError(f"Spoonacular 응답 오류: HTTP {response.status_code}")

    return response.json()


def is_valid_recipe(row: dict) -> bool:
    """
    FormattedRecipe로 만들 수 있는 레시피인지 확인 (id·제목·재료·조리 단계가 모두 있어야 함)
    """
    if not row:
        return False
    if not row.get("id") or not row.get("title") or not row.get("extendedIngredients") or not row.get("analyzedInstructions"):
        return False
    return True


def normalize_names(names: list[str]) -> set[str]:
    """
    1. 앞뒤 공백 제거, 소문자로 통일
    2. 기본 재료와 빈 문자열 제외 (set이라 중복은 자동 제거)
    """
    keys = {name.strip().lower() for name in names if name}
    return keys - _STAPLES - {""}


def normalize_spoonacular_data(raw_recipes: list[dict], expire_pantries: list[str]) -> list[FormattedRecipe]:
    """
    Spoonacular API의 Raw data를 FormattedRecipe로 변환
    """
    formatted_recipes: list[FormattedRecipe] = []

    # 유통기한 임박 재료 이름표 set
    expire_set = normalize_names(expire_pantries)

    for row in raw_recipes:

        if not is_valid_recipe(row):
            print(f"Invalid data: {row.get('title', 'Unknown Title')}")
            continue

        title = row.get("title")

        # 레시피 추출
        steps = []
        for instructions in row.get("analyzedInstructions", []):
            for step in instructions.get("steps", []):
                steps.append(step.get("step", ""))

        # 재료 추출
        ingredients: list[CandidateIngredient] = []
        for extended_ingredients in row.get("extendedIngredients", []):
            name = extended_ingredients.get("nameClean")
            original = extended_ingredients.get("original")
            
            if name and original:
                ingredients.append(CandidateIngredient(name=name, original=original))

        # 사용된 재료 수 계산
        used_ingredients_count = row.get("usedIngredientCount")
        missed_ingredients_count = row.get("missedIngredientCount")

        # 유통기한 임박 재료 수 계산
        recipe_names = normalize_names([ingredient.name for ingredient in ingredients])
        expire_used_count = len(expire_set & recipe_names)

        # FormattedRecipe 생성
        formatted_recipes.append(FormattedRecipe(
            title=title,
            ingredients=ingredients,
            used_ingredients_count=used_ingredients_count,  
            missed_ingredients_count=missed_ingredients_count,  
            expiring_used_count=expire_used_count,
            steps=steps,
            raw_text=None,
            tip=None,
            url=row.get("sourceUrl"),
            source=SourceEnum.SPOONACULAR,
            source_id=str(row["id"]),   # Spoonacular id는 숫자 → 식약처 RCP_SEQ와 맞춰 str로 저장
        ))


    return formatted_recipes


def search_spoonacular_candidates(pantries: list[str], expire_pantries: list[str], number: int = 10) -> list[FormattedRecipe]:
    """
    최종 호출 메소드
    """
    response = search_recipes_spoonacular(pantries, number)
    rows = response.get("results", [])
    return normalize_spoonacular_data(rows, expire_pantries)


if __name__ == "__main__":
    #테스트용
    test_ingredients = []
    expire_pantries = []
    try:
        candidates=search_spoonacular_candidates(test_ingredients, expire_pantries=expire_pantries, number=10)
        for recipe in candidates:
            print(recipe.title, len(recipe.ingredients))
            print(recipe.expiring_used_count)
            print(recipe.ingredients)

    except SpoonacularApiError as e:
        print(f"Error: {e}")
