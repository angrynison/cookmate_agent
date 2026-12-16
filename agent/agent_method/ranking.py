
from agent.agent_dto import FormattedRecipe


def score_recipes(recipe: FormattedRecipe, pantry_count: int, expiring_count: int) -> float:
    """
    레시피 점수 계산
    점수 = 충족률 + 사용률 * 0.7 + 유통기한 임박 재료 사용률 * 0.3
    """

    # pantry_count는 레시피 가 사용한 재료 수
    recipe_used = recipe.used_ingredients_count or 0     # 레시피가 사용한 내 재료 수
    recipe_missed = recipe.missed_ingredients_count or 0 # 레시피가 사용한 재료 중 내 재료가 아닌 수
    expiring_used = recipe.expiring_used_count or 0     # 레시피가 사용한 내 재료 중 유통기한 임박 재료 수

    # 충족률: 이 레시피 재료를 내가 얼마나 가지고 있는지 
    fill_rate = recipe_used / (recipe_used + recipe_missed) if (recipe_used + recipe_missed) > 0 else 0

    # 사용률: 내 재료를 이 레시피가 얼마나 사용하는지 
    # used(레시피 기준 사용 재료 수)가 보유 재료 수(내 재료 기준)를 넘을 수도 있다
    usage_rate = min(recipe_used, pantry_count) / pantry_count if pantry_count > 0 else 0

    # 유통기한 임박 재료 사용률
    expiring_usage_rate = expiring_used / expiring_count if expiring_count > 0 else 0

    return fill_rate + usage_rate * 0.7 + expiring_usage_rate * 0.3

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


