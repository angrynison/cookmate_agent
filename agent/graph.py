# 아래 node(메서드)들을 순서대로 연결하여 파이프라인으로 조립
from langgraph.graph import END, START, StateGraph

from agent.recipe_agent import RecipeState, generate_final_recipe_node, translate_node, mfds_node, spoonacular_node, tavily_node, ranking_node
from schemas import CuisineEnum
import random

# 분기 판단 함수 (요리 종류 → 검색 소스 선택)
#    지금은 검색 노드가 식약처 하나뿐이라 그래프에 연결하지 않음
#    Spoonacular / Tavily 검색 노드를 추가할 때
#    builder.add_conditional_edges(START, route_by_cuisine) 로 연결할 예정
def route_by_cuisine(state: RecipeState) -> str:
    cuisines = state["request"].cuisines or []

    if not cuisines or CuisineEnum.한식 in cuisines:
        return "mfds_node"   

    if not cuisines or CuisineEnum.양식 in cuisines:
        return "translate_node"

    if not cuisines or CuisineEnum.기타 in cuisines:
        random_choice = random.choice(["translate_node", "mfds_node"])
        return random_choice

    return "translate_node"

def route_after_spoonacular(state: RecipeState) -> str:
    candidates = state.get("recipe_candidates")

    if candidates:
        return "ranking_node"

    else:
        return "mfds_node"

# 그래프 정의 
builder = StateGraph(RecipeState)

# 노드 추가
builder.add_node("mfds_node", mfds_node)
builder.add_node("translate_node", translate_node)
builder.add_node("spoonacular_node", spoonacular_node)
builder.add_node("tavily_node", tavily_node)
builder.add_node("ranking_node", ranking_node)
builder.add_node("generate_final_recipe_node", generate_final_recipe_node)

"""
이후 
llm generate_recipe 노드 추가
레시피 적절한지 평가하는 노드 추가 (vector DB 검색)
END 노드 추가
"""


# 분기 판단 함수 연결
builder.add_conditional_edges(START, route_by_cuisine) 

# 식약처 검색 노드 연결
builder.add_edge("mfds_node", "ranking_node")

# 영어 변역이 필요한 노드 연결
# Spoonacular 검색 노드 연결
builder.add_edge("translate_node", "spoonacular_node")
builder.add_conditional_edges("spoonacular_node", route_after_spoonacular)

# tavily 검색 노드 추가 후 연결
builder.add_edge("tavily_node", "ranking_node")

# 랭킹 노드 연결
builder.add_edge("ranking_node", "generate_final_recipe_node")

# 최종 레시피 노드 연결
builder.add_edge("generate_final_recipe_node", END)

recipe_graph = builder.compile()


# 단독 실행 테스트
if __name__ == "__main__":
    import asyncio
    from schemas import RecipeRequest

    # 재료는 1개로 테스트
    initial_state = {"request": RecipeRequest(
        user_id = 1,
        pantries=["김치", "두부", "소금"], 
        expire_pantries=["두부"], 
        cuisines=[CuisineEnum.한식]
        )}
    # 동기: final_state = recipe_graph.invoke(initial_state)
    final_state = asyncio.run(recipe_graph.ainvoke(initial_state))

    candidates = final_state.get("ranked_candidates") or []
    print(f"후보 {len(candidates)}개")
    for recipe in candidates:
        names = [ingredient.name for ingredient in recipe.ingredients]
        print(f"  레시피 제목: {recipe.title}")
        print(f"  단계 {len(recipe.steps)}개")
        print(f"  사용된 재료 수: {recipe.used_ingredients_count}, 부족한 재료 수: {recipe.missed_ingredients_count}")
        print(f" 레시피 최종 점수: {recipe.score}")

