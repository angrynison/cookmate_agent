import pytest
from agent.agent_dto import FormattedRecipe, SourceEnum
from schemas import CuisineEnum
from agent.agent_method.ranking import score_recipes
from tests.dummy_data import STEW_INGREDIENTS,EGG_ROLL_INGREDIENTS,STAPLE_ONLY_INGREDIENTS,user1_pantries,user1_expire_pantries


def make_recipe(ingredients,used,missed,expiring):
    return FormattedRecipe(
        title = "테스트용",
        ingredients=ingredients,
        steps=[],
        source=SourceEnum.MFDS,
        cuisine=CuisineEnum.한식,
        used_ingredients_count = used,
        missed_ingredients_count=missed,
        expiring_used_count=expiring,
    )

def test_정상적으로입력했을때():
    recipe = make_recipe(
        # count 9개
        STEW_INGREDIENTS,
        used = 3,
        missed = len(STEW_INGREDIENTS) - 3,
        expiring = 2
    )
    score = score_recipes(recipe,5,3)
    print(f"총 점수: {score}")
    assert score == pytest.approx(3/9 + 0.3 * 3/5 + 0.5 * 2/3)

def test_레시피재료가하나도없으면0점():
    recipe = make_recipe([],used=0, missed=0, expiring=0)
    score = score_recipes(recipe,0,0)
    print(f"총 점수 : {score}")
    assert score == 0 

# zeroDivsionError 처리를 하는지
def test_임박사용및보유0개():
    recipe = make_recipe(
        STEW_INGREDIENTS,
        used = 4,
        missed = len(STEW_INGREDIENTS) - 4,
        expiring = 0
    )
    score = score_recipes(recipe, 6, 0)
    print(f"총 점수: {score}")
    assert score == pytest.approx(4/9 + 0.3*4/6)
    # ranking.py에서 zero division error 처리를 해놨음
    # expiring_usage_rate = expiring_used / expiring_count if expiring_count > 0 else 0


# 같은 조건일때 유통기한이 임박한 재료를 사용한 레시피가 더 우선순위를 갖는다
def test_임박사용0개및1개우선수위():
    recipe1 = make_recipe(
        STEW_INGREDIENTS,
        used = 2,
        missed = len(STEW_INGREDIENTS) - 2,
        expiring = 0
    )
    score1 = score_recipes(recipe1, 12, 4)
    print(f"임박 사용 0개 점수: {score1}")

    recipe2 = make_recipe(
        STEW_INGREDIENTS,
        used = 2,
        missed = len(STEW_INGREDIENTS) - 2,
        expiring = 1
    )
    score2 = score_recipes(recipe2, 12, 4)
    print(f"임박 사용 수 1개 점수: {score2}")

    result = max(score1,score2)
    print(f"더 큰 점수 : {result}")
    assert score2 > score1


"""
Spoonacular는 레시피 재료 쪽에서 세기 때문에 사용 수가 보유 수보다 클 수 있다. (API 자체에서 셈 그래서 정규화 방식이 내 방식과 다름)
그래도 사용률은 100%를 넘지 않아야 한다.
사용률 100%를 넘기는 경우 신뢰도가 없으므로 0처리
"""
def test_보유3개하지만사용한재료는4개():
    used = 4
    pantries_count = 3
    recipe = make_recipe(
        EGG_ROLL_INGREDIENTS,
        used = used,
        missed = len(EGG_ROLL_INGREDIENTS) - 4,
        expiring = 0
    )
    score = score_recipes(recipe,pantries_count,0)
    print(f"점수:{score}")
    assert score == pytest.approx(4/4 + 0.3 * 1.0)



