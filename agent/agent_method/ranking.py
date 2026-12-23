
from agent.agent_dto import FormattedRecipe


def score_recipes(recipe: FormattedRecipe, pantry_count: int, expiring_count: int) -> float:
    """
    레시피 점수 계산
    점수 = 충족률 * 1.0 + 사용률 * 0.3 + 유통기한 임박 재료 사용률 * 0.5
    """

    # pantry_count는 내가 보유한 식재료 수
    # expiring_count는 내가 보유한 식재료 중 유통기한이 임박한 재료
    recipe_used = recipe.used_ingredients_count or 0     # 레시피가 사용한 내 재료 수
    recipe_missed = recipe.missed_ingredients_count or 0 # 레시피가 사용한 재료 중 내 재료가 아닌 수
    expiring_used = recipe.expiring_used_count or 0     # 레시피가 사용한 내 재료 중 유통기한 임박 재료 수

    # 충족률: 총 레시피 재료에서 내가 이 레시피 재료를 얼마나 가지고 있는지 -> 해당 음식을 만들기 위한 비용이 적어진다
    """
    레시피가 사용한 내 재료 / 레시피가 사용한 내 재료 + 레시피가 사용한 재료 중 내 재료가 아닌것
    """
    fill_rate = recipe_used / (recipe_used + recipe_missed) if (recipe_used + recipe_missed) > 0 else 0
    print(f"레시피가 재료 중 내 재료가 사용된 충족률 : {fill_rate}" )

    # 사용률: 레시피가 내가 보유한 식재료를 얼마나 다양하게 소비 시키는지 -> 식재료를 엄청나게 많이 가지고 있을때 식재료 소비량이 늘어나면 음식물 쓰레기가 줄어듦  
    # used(레시피 기준 내 재료 사용 수)가 보유 재료 수(내 재료 기준)를 넘을 수도 있다
    """
    레시피가 사용한 내 재료 / 내가 보유한 식재료
    """
    usage_rate = min(recipe_used, pantry_count) / pantry_count if pantry_count > 0 else 0
    print(f"내가 보유한 식재료 사용률 :  {usage_rate}")

    # 유통기한 임박 재료 사용률 -> 음식물 쓰레기 줄어들기
    """
    레시피에서 사용한 재료중 유통기한이 임박한 내 재료 / 내가 보유한 식재료 중 유통기한이 임박한 재료
    """
    expiring_usage_rate = expiring_used / expiring_count if expiring_count > 0 else 0
    print(f"유통기한 임박 재료 사용률 :  {expiring_usage_rate}")

    return fill_rate + usage_rate * 0.3 + expiring_usage_rate * 0.5

def rank_recipes(formatted_recipes: list[FormattedRecipe], pantry_count: int, expiring_count: int, number: int = 3) -> list[FormattedRecipe]:
    """
    레시피 점수 계산 후 정렬
    1. 레시피마다 점수를 계산해 score를 채운 "복사본"을 만든다 (원본은 건드리지 않음)
    2. 복사본을 점수 높은 순으로 정렬해 상위 number개만 돌려준다
    """
    scored_recipes = [
        recipe.model_copy(update={"score": score_recipes(recipe, pantry_count, expiring_count)})
        for recipe in formatted_recipes
    ]
    top_recipes = sorted(scored_recipes, key=lambda recipe: recipe.score, reverse=True)[:number]
    return top_recipes


