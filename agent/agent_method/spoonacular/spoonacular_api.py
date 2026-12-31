from functools import lru_cache
import csv
import json
import re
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
DICT_PATH = PROJECT_ROOT / "resources" / "ingredient_dictionary.csv"


# ignorePantry=True일 때 Spoonacular가 used/missed에서 빼는 기본 재료 (실제 응답으로 확인)
# soy sauce, butter는 Spoonacular가 세므로 넣지 않는다 (식약처 _STAPLES에는 간장이 있음)
_STAPLES = {"water", "salt", "sugar", "brown sugar", "pepper", "black pepper", "flour",
            "oil", "vegetable oil", "olive oil", "sesame oil"}
_PROCESSED_WORDS = {"corned", "sundried", "dried", "smoked", "cured", "pickled"}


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

    # 상태 코드만 남기게
    if response.status_code != 200:
        raise SpoonacularApiError(f"Spoonacular 응답 오류: HTTP {response.status_code}")

    return response.json()


def normalize_names(names: list[str]) -> set[str]:
    """
    검색 전용
    1. 앞뒤 공백 제거, 중간 공백은 제거하면 안됨 영어는, 소문자로 통일
    2. 기본 재료와 빈 문자열 제외 (set이라 중복은 자동 제거)
    """
    keys = {name.strip().lower() for name in names if name}
    return keys - _STAPLES - {""}

@lru_cache(maxsize=1)
def load_canonical_names_en() -> dict[str,str]:
    names: dict[str,str] = {}
    with open(DICT_PATH, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row["name_en"]
            names.setdefault(key, row["name_en"])

            aliases = (row["aliases_en"].split("|"))
            for alias in aliases:
                if alias:
                    names.setdefault(alias, row["name_en"])
    return names

def _clean_name(name: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", name.lower()).split())

def _ingredient_key_en(key:str) -> str:
    """
    사용자가 입력한 키를 조회용 키로 변환
    mfds와 마찬가지로 어중간한 이름들을 사전 내용 기준으로 통일

    왜 필요한가: 같은 재료도 이름이 달라서, 글자 그대로 비교하면 가진 재료를 없다고 판단한다
        내 재료 "potato" / 레시피 재료 "yukon gold potatoes"

    하는 일: 위에서부터 차례로 보고, 찾으면 바로 반환한다
        1. 소문자로 바꾸고 기호를 공백으로     "Hard-Boiled Eggs" -> "hard boiled eggs"
        2. 사전에 이름 그대로 있으면 return    "ground pork" -> "pork"
        3. 가공어가 있으면 이름 그대로         "corned beef" -> "corned beef" (소고기가 아님)
        4. 앞 단어를 하나씩 떼며 사전에서 찾기  "yukon gold potatoes" -> "potato"
           (영어 재료 이름은 보통 맨 뒤 단어가 진짜 재료 뒤에서 부터 검사)
        5. 끝까지 없으면 이름 그대로           "avocado" -> "avocado"

    예시)
    pork와 bacon은 다른 재료, onion과 green onion은 다른 재료
    green onion과 scallion은 같은 재료
    """
    names = load_canonical_names_en()   # 사전 dict를 받아 온다
    # 소문자 바꾸고 기호 공백
    cleaned = _clean_name(key)
    if cleaned in names:
        return names[cleaned]

    words = cleaned.split()
    if _PROCESSED_WORDS.intersection(words):
        return cleaned

    for start in range(1, len(words)):
        tail = " ".join(words[start:])
        if tail in names:
            return names[tail]
    return cleaned   # 못찾았을때는 원래 key 반환

def normalize_keys_en(names: list[str]) -> set[str]:

    staples = {_ingredient_key_en(item) for item in _STAPLES}
    return {_ingredient_key_en(name) for name in names if name} - staples - {""}

def is_valid_recipe(row: dict) -> bool:
    """
    FormattedRecipe로 만들 수 있는 레시피인지 확인 (id·제목·재료·조리 단계가 모두 있어야 함)
    """
    if not row:
        return False
    if not row.get("id") or not row.get("title") or not row.get("extendedIngredients") or not row.get("analyzedInstructions"):
        return False
    return True

def normalize_spoonacular_data(raw_recipes: list[dict], pantries: list[str], expire_pantries: list[str]) -> list[FormattedRecipe]:
    """
    Spoonacular API의 Raw data를 FormattedRecipe로 변환
    """
    formatted_recipes: list[FormattedRecipe] = []

    # 보유한 재료 정규화
    normalized_pantries = normalize_keys_en(pantries)
    # 유통기한 임박 재료 정규화
    normalized_expires = normalize_keys_en(expire_pantries)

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

        normalized_names = normalize_keys_en([ingredient.name for ingredient in ingredients])
        # 사용된 재료 수 계산
        used_ingredients_count = len(normalized_pantries.intersection(normalized_names))
        missed_ingredients_count = len(normalized_names - normalized_pantries)

        # 유통기한 임박 재료 수 계산
        expire_used_count = len(normalized_expires.intersection(normalized_names))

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
    return normalize_spoonacular_data(rows, pantries, expire_pantries)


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
