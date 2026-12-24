# 실제 동작을 수행하는 개별 메서드들 노드로 정의 (Tavily 웹 검색 메서드, LLM에게 프롬프트 던지는 메서드)

from pprint import pprint
from typing import List, TypedDict

from agent.agent_method.ingredient_translator import translate_ingredients
from agent.agent_method.generate_final_recipe_llm import RecipeGenerationError, generate_final_recipe_with_llm
from agent.agent_method.mfds.mfds_api import search_recipes_mfds, normalize_keys
from agent.agent_method.spoonacular.spoonacular_api import SpoonacularApiError, search_spoonacular_candidates, normalize_keys_en
from agent.agent_method.ranking import rank_recipes
from agent.agent_dto import FormattedRecipe
from schemas import RecipeRequest, RecipeResponse
import asyncio

# State 정의 (미리 정의해둔 State)
class RecipeState(TypedDict):
    # 1단계 파이프라인: 요청형태 전처리
    request: RecipeRequest
    translated_ingredients: list[str]
    expire_translated_ingredients: list[str]

    # 2단계 파이프라인: 레시피 후보 검색 및 레시피 정규화
    recipe_candidates: list[FormattedRecipe]
    pantry_count: int
    expiring_count: int

    # 3단계 파이프라인: 레시피 후보 랭킹
    ranked_candidates: list[FormattedRecipe]

    # 4단계 파이프라인: eval -> 합격여부, feedback -> 불합격시 수정 지시사항, retry_count -> 무한루프 방지
    draft: RecipeResponse
    eval_passed: bool
    feedback: str
    retry_count: int

    # 최종 산출물
    final_recipe: list[RecipeResponse]

def translate_node(state: RecipeState):
    """
    한국어 -> 영어로 번역하는 node
    """
    recipe_request = state.get("request")
    pantries = recipe_request.pantries or []
    expire_pantries = recipe_request.expire_pantries or []
    translated = translate_ingredients(pantries) or []
    expire_translated = translate_ingredients(expire_pantries) or []

    return {
        "translated_ingredients" : translated,
        "expire_translated_ingredients" : expire_translated
    }

# 식약처 검색 노드
def mfds_node(state: RecipeState):
    """
    1. State에서 재료(pantries) 리스트를 꺼낸다.
    2. 식약처 검색 로직을 실행한다. (오프라인으로 recipes.json에서 검색)
    3. State 업데이트
    """
    recipe_request = state.get("request")
    pantries = recipe_request.pantries or []
    expire_pantries = recipe_request.expire_pantries or []


    # Ministry of Food and Drug Safety (MFDS) 식약처 api Raw data 검색
    # 반환 형태: FormattedRecipe 리스트
    mfds_results = search_recipes_mfds(pantries,expire_pantries)
    pantry_count = len(normalize_keys(pantries))
    expiring_count = len(normalize_keys(expire_pantries))

    for result in mfds_results:
        print(f"mfds 랭킹 후보 : {result.title}")

    print(f"보유 재료 수 : {pantry_count}, 유통기한 임박 재료 수 : {expiring_count}")

    # State 업데이트
    return {
        "recipe_candidates": mfds_results,
        "pantry_count": pantry_count,
        "expiring_count": expiring_count
    }

def spoonacular_node(state: RecipeState):
    """
    1. State에서 재료(pantries) 리스트를 꺼낸다.
    2. Spoonacular 검색 로직을 실행한다.
    3. State 업데이트
    """

    pantries = state.get("translated_ingredients")
    expire_pantries = state.get("expire_translated_ingredients")


    # Spoonacular API Raw data 검색
    try:
        spoonacular_results = search_spoonacular_candidates(pantries, expire_pantries)
    except SpoonacularApiError as e:
        print(f"Spoonacular 실패, 식약처로 대체: {e}")
        return {"recipe_candidates": None}

    pantry_count = len(normalize_keys_en(pantries))
    expiring_count = len(normalize_keys_en(expire_pantries))

    for result in spoonacular_results:
        print(f"spoonacular 랭킹 후보 : {result.title}")

    print(f"보유 재료 수 : {pantry_count}, 유통기한 임박 재료 수 : {expiring_count}")
    # State 업데이트
    return {
        "recipe_candidates": spoonacular_results,
        "pantry_count": pantry_count,
        "expiring_count": expiring_count
    }





def tavily_node(state: RecipeState):
    """
    1. State에서 재료(pantries) 리스트를 꺼낸다.
    2. 외부에 정의된 Tavily 검색 로직을 실행한다.
    3. 검색 결과를 전처리한다
    4. State 업데이트
    """

def ranking_node(state: RecipeState):
    """
    1. State에서 recipe_candidates를 꺼낸다.
    2. ranking 로직을 실행한다.
    3. State 업데이트
    """
    candidates = state.get("recipe_candidates")
    pantry_count = state.get("pantry_count")
    expiring_count = state.get("expiring_count")

    ranked_recipes = rank_recipes(candidates, pantry_count, expiring_count)

    for result in ranked_recipes:
        print(f"최종 레시피 후보: {result.title}")
        print(f"레시피 점수 : {result.score}")
    
    return {
        "ranked_candidates": ranked_recipes
    }


async def generate_final_recipe_node(state: RecipeState) -> list[RecipeResponse]:

    recipe_request = state.get("request")
    pantries = recipe_request.pantries or []
    expire_pantries = recipe_request.expire_pantries or []
    candidates = state.get("ranked_candidates") or []

    jobs = [generate_final_recipe_with_llm(candidate,pantries,expire_pantries) for candidate in candidates]
    # generate llm을 동시에 3개 돌린 후 gather를 통해 합침
    # asyncio
    results = await asyncio.gather(*jobs, return_exceptions=True)

    final_recipes: list[RecipeResponse] = []

    for candidate, result in zip(candidates,results):
        if isinstance(result, RecipeResponse):
            final_recipes.append(result)
        else:
            print(f"레시피 생성 실패: {candidate.title} ({result!r})")

    if not final_recipes:
        raise RecipeGenerationError("모든 후보 레시피 생성에 실패했습니다")

    print(f"LLM 레시피 생성 결과: {final_recipes}")
    # State 업데이트
    return {"final_recipe": final_recipes}


# 동기 버전 (쓰려면 generate_final_recipe_llm.py, routers/recipe.py, graph.py의 "# 동기:" 줄도 함께 바꾸기)
# def generate_final_recipe_node(state: RecipeState) -> list[RecipeResponse]:
#
#     recipe_request = state.get("request")
#     pantries = recipe_request.pantries or []
#     expire_pantries = recipe_request.expire_pantries or []
#     candidates = state.get("ranked_candidates") or []
#
#     final_recipes: list[RecipeResponse] = []
#     for candidate in candidates:
#         try:
#             final_recipes.append(generate_final_recipe_with_llm(candidate,pantries,expire_pantries))
#         except RecipeGenerationError as e:
#             if not final_recipes:
#                 raise
#             print(f"레시피 생성 실패로 중단: {candidate.title} ({e})")
#             break
#
#     print(f"LLM 레시피 생성 결과: {final_recipes}")
#     return {"final_recipe": final_recipes}
