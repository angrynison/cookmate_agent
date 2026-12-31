import pytest
from agent.agent_dto import FormattedRecipe, SourceEnum
from schemas import CuisineEnum,RecipeRequest
from agent.agent_method.ranking import score_recipes
from tests.dummy_data import STEW_INGREDIENTS,EGG_ROLL_INGREDIENTS,user1_pantries,user1_expire_pantries
from pydantic import ValidationError

def make_recipeRequest(id,pantries,expire_pantries,cuisines):
    return RecipeRequest(
        user_id = id,
        pantries = pantries,
        expire_pantries = expire_pantries,
        cuisines=cuisines
    )

def test_정상적인레시피요청만들기():
    request1 = make_recipeRequest(
        1,
        [
        "두부",
        "돼지고기 목살",
        "김치",
        "마요네즈",
        "양파",
        "다진 대파",
        "닭다리살(순살)"
        ],
        [
        "두부",
        "돼지고기 목살"
        ],
        None
    )




def test_보유재료가없는데보유임박재료가있는경우오류를잡아내는지():

    with pytest.raises(ValidationError):
        make_recipeRequest(
            2,
            [
            "생강",
            "소고기",
            "미역",
            "마요네즈",
            "양파",
            "다진 대파",
            "닭다리살(순살)"
            ],
            [
            "두부",
            "돼지고기 목살"
            ],
            None
        )