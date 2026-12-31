from fastapi import FastAPI
from fastapi.testclient import TestClient
from main import app
from schemas import RecipeRequest,CuisineEnum
from agent.graph import recipe_graph
from schemas import RecipeResponse
from agent.agent_method.generate_final_recipe_llm import RecipeGenerationError

client = TestClient(app)

app = FastAPI()

async def fake_generate(recipe, pantries, expire_pantries):
    return RecipeResponse(
        title=recipe.title,
        steps=["테스트"],
        source="테스트",
        cuisine="한식",
        recipeIngredients=[],
        optionalIngredients=[],
    )

def test_임박재료보유재료있으면200(monkeypatch):
    body = {        
            "user_id" : 1,
            "pantries" : ["두부", "돼지고기", "양파", "대파", "생강"],
            "expire_pantries" : ["두부", "돼지고기"],
            "cuisines" : ["한식"]
        }

    monkeypatch.setattr("agent.recipe_agent.generate_final_recipe_with_llm", fake_generate)

    response = client.post("/api/recipe/generate", json=body)
    assert response.status_code == 200
    assert len(response.json()) == 3



def test_임박재료가보유재료에없으면422():
    body = {        
            "user_id" : 2,
            "pantries" : ["두부", "돼지고기", "양파", "대파", "생강"],
            "expire_pantries" : ["두부", "돼지고기","춘장"],
            "cuisines" : ["한식"]
        }

    response = client.post("/api/recipe/generate", json=body)

    assert response.status_code == 422


async def fake_fail(recipe, pantries, expire_pantries):
    raise RecipeGenerationError("테스트용 실패")

def test_LLM이모두실패하면503(monkeypatch):
    body = {
            "user_id" : 3,
            "pantries" : ["두부", "돼지고기", "양파", "대파", "생강"],
            "expire_pantries" : ["두부", "돼지고기"],
            "cuisines" : ["한식"]
        }

    monkeypatch.setattr("agent.recipe_agent.generate_final_recipe_with_llm", fake_fail)

    response = client.post("/api/recipe/generate", json=body)

    assert response.status_code == 503
