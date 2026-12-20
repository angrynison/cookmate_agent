# 웹 프레임 워크 FastApi, 서버 구동엔진 uvicorn -> spring boot, tomcat
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn
from routers import recipe
from agent.agent_method.generate_final_recipe_llm import RecipeGenerationError

# 애플리케이션 객체 생성
app = FastAPI(
    title="Recipe AI Agent API",
    description="개인 식재료 기반으로 레시피를 추천하는 Langraph AI Agent 입니다",
    version="1.0.0"
)

app.include_router(recipe.router)


@app.exception_handler(RecipeGenerationError)
async def recipe_generation_error_handler(request: Request, exc: RecipeGenerationError):
    print(f"레시피 생성 실패: {exc} (원인: {exc.__cause__!r})")
    return JSONResponse(
        status_code=503,
        content={"message": "레시피 생성에 실패했습니다. 잠시 후 다시 시도해 주세요."},
    )


# 헬스 체크(Health Check) 엔드포인트
# asyncio
@app.get("/")
async def health_check():
    return {
        "status": "UP",
        "service": "fastapi-ai-agent"
    }

# 서버 실행 
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)



