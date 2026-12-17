import csv
import random
import re
import json
from functools import lru_cache
from pathlib import Path
from agent.agent_dto import FormattedRecipe


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
MFDS_RECIPES_PATH = PROJECT_ROOT / "data" / "mfds_recipes.json"  
DICT_PATH = PROJECT_ROOT / "resources" / "ingredient_dictionary.csv"
_PREP_WORDS = re.compile(r"^(다진|채썬|썬|삶은|데친|볶은|손질한|냉동|불린)")
_STAPLES = ["물", "소금", "설탕", "후추", "후춧가루", "식용유", "참기름", "간장"]

@lru_cache(maxsize=1)
def load_canonical_names() -> dict[str, str]:
    """
    검증된 사전에 있는 재료 이름(name_ko, aliases_ko)을 key로 사용
    ex) "목살" -> "돼지고기목살", "돼지목살" -> "돼지고기목살"
    """
    names: dict[str, str] = {}
    with open(DICT_PATH, encoding ="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = "".join(row["name_ko"].split())
            names[key] = row["name_ko"]

            aliases = row["aliases_ko"].split("|")
            for alias in aliases:
                if alias:
                    names["".join(alias.split())] = row["name_ko"]
    return names
    
def _ingredient_key(name: str) -> str:
    """
    사용자가 입력한 재료 이름을 사전 조회용 키로 변환
    """

    #비교용 키: 공백·줄바꿈을 모두 지운다 (" 청양 고추 " → "청양고추")
    key = "".join(name.split())
    key = _PREP_WORDS.sub("", key)
    return load_canonical_names().get(key, key)  

@lru_cache(maxsize=1)
def load_mfds_recipes() -> list[FormattedRecipe]:
    """
    Local에 저장된 MFDS 레시피 JSON 파일을 로드
    """
    formatted_recipes: list[FormattedRecipe] = []
    with open(MFDS_RECIPES_PATH, encoding="utf-8") as f:
        data = json.load(f)
        for row in data:
            formatted_recipes.append(FormattedRecipe.model_validate(row))
    return formatted_recipes

def normalize_keys(pantries: list[str]) -> set[str]:
    """
    보유 재료 → 이름표 set (기본 양념 제외, 중복 제거)
    """
    staples = {_ingredient_key(item) for item in _STAPLES}
    return {_ingredient_key(item) for item in pantries} - staples - {""}


def search_recipes_mfds(pantries: list[str], expire_pantries: list[str], number: int = 10) -> list[FormattedRecipe]:
    """
    오프라인 normazlied 된 mfds_recipes.json을 사용하여 재료 기반 레시피 검색
    """

    # 로컬 저장된 mfds_recipes 스프링 빈과 같이 캐시에 등록
    mfds_recipes = load_mfds_recipes()

            

    # 사전에서 기본재료를 제외한 사용자가 입력한 재료 키 집합(내가 보유한 식재료 키)
    # set 적용
    staples = {_ingredient_key(item) for item in _STAPLES}
    my_keys = normalize_keys(pantries)
    expire_keys = normalize_keys(expire_pantries)   

    if not my_keys:
        picked = random.sample(mfds_recipes, 3)
        return picked

    scored = []
    for recipe in mfds_recipes:
        keys = {_ingredient_key(item.name) for item in recipe.ingredients}  
        # 기본재료를 제외한 레시피 재료 키 집합
        recipe_keys = keys - staples
        # 레시피에서 사용한 재료 && 유통기한 임박 재료 수 계산
        expire_used_count = len(recipe_keys.intersection(expire_keys))
        # 내가 보유한 재료 && 레시피 재료 
        matched = len(my_keys.intersection(recipe_keys))
        if matched == 0:
            continue
        missing = len(recipe_keys - my_keys)
        scored.append((matched, missing, expire_used_count, recipe))

    if not scored:
        print("매칭되는 재료가 없어 식약처 랜덤 레시피로 대체합니다")
        return random.sample(mfds_recipes, 3)

    scored.sort(key=lambda item: (-item[0], item[1]))  

    formatted_recipes = []
    for matched, missing, expire_used_count, recipe in scored[:number]:
        formatted_recipes.append(recipe.model_copy
                                 (update={"used_ingredients_count": matched, 
                                          "missed_ingredients_count": missing, 
                                          "expiring_used_count": expire_used_count})) 

    return formatted_recipes  


if __name__ == "__main__":
    # 테스트용
    pantries = []
    expire_pantries = []
    try: 
        formatted_recipes = search_recipes_mfds(pantries, expire_pantries, number=5)
    except Exception as e:
        print(f"Error: {e}")
    else:
        for recipe in formatted_recipes:
            print(recipe.title, len(recipe.ingredients))
            print(recipe.steps)
            print(f"Used ingredients: {recipe.used_ingredients_count}, Missed ingredients: {recipe.missed_ingredients_count}")


