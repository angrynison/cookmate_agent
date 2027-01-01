from agent.agent_dto import FormattedRecipe, SourceEnum
from agent.agent_method.ingredient_translator import lookup_ingredients
from agent.agent_method.mfds.mfds_api import search_recipes_mfds
from agent.agent_method.spoonacular.spoonacular_api import normalize_keys_en
import pytest
from tests.dummy_data import make_ingredient


def make_mfds_recipe(title, names):
    return FormattedRecipe(
        title=title,
        ingredients=[make_ingredient(name, name) for name in names],
        steps=[],
        source=SourceEnum.MFDS,
    )


def test_mfds맞는재료가적어도임박재료를쓰면후보에남는지(monkeypatch):
    """
    만약에 사용자 재료를 입력했는데 match 되는 레시피가 적다고 해도
    임박 재료를 쓰면 점수가 높아 레시피가 사용될 수도 있는 경우를 보는것
    예전에는 상위 10개의 레시피만 slicing해서 return
    """
    # 준비
    recipes = [make_mfds_recipe(f"두부김치{i}", ["두부", "김치", "양파"]) for i in range(10)]
    recipes.append(make_mfds_recipe("오징어구이", ["오징어"]))
    # 테스트용 recipes 등록
    monkeypatch.setattr("agent.agent_method.mfds.mfds_api.load_mfds_recipes", lambda: recipes)

    # 실행
    result = search_recipes_mfds(["두부", "김치", "양파", "오징어"], ["오징어"])

    # 확인
    titles = [recipe.title for recipe in result]
    assert "오징어구이" in titles


@pytest.mark.parametrize("name, expected", [
    ("eggs", "egg"),
    ("scallions", "green onion"),
    ("corned beef", "corned beef"),
    ("cream cheese", "cream cheese"),
    ("coconut milk", "coconut milk"),
])
def test_spoonacular영어재료이름통일테스트(name, expected):
    """
    spoonacular 응답의 재료 이름을 csv 사전을 이용해서 하나로 통일하는지 테스트하기
    예: eggs, scallions은 egg, green onion으로 합치고
        corned beef, cream cheese, coconut milk는 beef, cheese, milk와 다른 재료라서 그대로 둔다
    """
    assert normalize_keys_en([name]) == {expected}


@pytest.mark.parametrize("name_ko, spoonacular_name", [
    ("계란", "eggs"),
    ("쪽파", "scallions"),
    ("콩나물", "bean sprouts"),
    ("피망", "bell pepper"),
    ("적양파", "onion"),
    ("호두", "walnuts"),
    ("파마산치즈", "parmesan"),
])
def test_한글재료가spoonacular이름과같은재료로맞춰지는지(name_ko, spoonacular_name):
    """
    사용자 한글 입력 -> 사전의 영어 이름 -> spoonacular 응답 이름
    """
    found, missing = lookup_ingredients([name_ko])

    assert missing == []
    assert normalize_keys_en(list(found.values())) == normalize_keys_en([spoonacular_name])


@pytest.mark.parametrize("gpt_name, spoonacular_name", [
    ("walnut", "walnuts"),
    ("pine nut", "pine nuts"),
    ("spring onion", "scallions"),
    ("chili", "chillies"),
    ("starch", "cornstarch"),
])
def test_gpt번역이spoonacular이름과같은재료로맞춰지는지(gpt_name, spoonacular_name):
    """
    사전에 없는 한글 입력 -> gpt-4o-mini 번역 이름 -> spoonacular 응답 이름
    """
    assert normalize_keys_en([gpt_name]) == normalize_keys_en([spoonacular_name])
