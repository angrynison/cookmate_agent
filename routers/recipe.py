from fastapi import APIRouter
from agent.graph import recipe_graph
from agent.agent_dto import FormattedRecipe
from schemas import (
    RecipeIngredient,
    CuisineEnum,
    RecipeRequest, 
    RecipeResponse,
    UnitEnum
)

# ApiRouter를 메인 FastAPI 애플리케이션에 포함 시켜야함
# Spring Boot의 @RequestMapping("/api/recipe")
router = APIRouter(
    prefix="/api/recipe",
    tags=["Recipe"]
)

# response_model을 지정하면 FastAPI가 자동으로 JSON 응답을 해당 스키마에 맞춰 검증하고 포맷팅
# 수정 필요 ai agent만 호출하면됨
@router.post("/generate", response_model=list[RecipeResponse])
async def generate_recipe(request: RecipeRequest):
    """
    Spring Boot 서버로부터 요청받아 식품의약처 한식 레시피를 생성 
    """
    initial_State = {
        # 1단계 파이프라인: 레시피 섬색
        "request": request,
        "recipe_candidates" : None,
        # 2단계 파이프 라인 LLM 호출 및 평가 
        "draft": None,
        "eval_passed": None,
        "feedback" : None,
        "retry_count" : 0,
        # 최종 산출물
        "final_recipe": None
    }

    final_State = await recipe_graph.ainvoke(initial_State)
    final_data = final_State.get("final_recipe", [])
    return final_data

    










# 테스트 api
@router.post("/generate/test", response_model=list[FormattedRecipe])
# 동기: def generate_recipe(request: RecipeRequest):
async def generate_recipe(request: RecipeRequest):
    """
    Spring Boot 서버로부터 요청받아 레시피를 생성 추후 수정 예정
    현재 통합 테스트 단계: 1단계(입력 데이터 전처리), 2단계(레시피 검색), 3단계(랭킹)까지 진행
    4단계(LLM 평가 및 수정)는 아직 구현되지 않음
    """
    
    print(f"요청받은 사용자 ID: {request.user_id}")
    print(f"받은 재료 리스트: {request.pantries}")
    print(f"받은 유통기한 임박 재료 리스트: {request.expire_pantries}")
    print(f"받은 선호 요리 종류: {request.cuisines}")

    # 동기: response = recipe_graph.invoke({"request": request})
    response = await recipe_graph.ainvoke({"request": request})
    
    return response.get("ranked_candidates", [])