from pydantic import BaseModel, Field, model_validator
from typing import List, Optional
from enum import Enum

# Spring Boot의 Cuisine Enum과 일치시킴
class CuisineEnum(str, Enum):
    한식 = "한식"
    중식 = "중식"
    일식 = "일식"
    양식 = "양식"
    기타 = "기타"

class LevelEnum(str, Enum):
    Level0 = "Level0"
    Level1 = "Level1"
    Level2 = "Level2"
    Level3 = "Level3"
    Level4 = "Level4"
    Level5 = "Level5"

class UnitEnum(str, Enum):
    g = "g"
    kg = "kg"
    ml = "ml"
    l = "l"
    tsp = "tsp"
    tbsp = "tbsp"
    cup = "cup"
    ea = "ea"
    stick = "stick"
    
# RecipeIngredient Entity 대응 스키마
class RecipeIngredient(BaseModel):
    name: str = Field(description="재료명 (예: 돼지고기 목살)")
    quantity: float = Field(description="분량")
    unit: UnitEnum = Field(description="단위")

# AI 요청 스키마 (Spring Boot -> FastAPI)
# exipre_pantries는 레시피 rank 계산용 필드임
class RecipeRequest(BaseModel):
    user_id: int = Field(description="사용자 ID", default=1)
    pantries: List[str] = Field(description="보유 중인 재료 리스트")
    expire_pantries: Optional[List[str]] = Field(description="유통기한 임박 재료 리스트", default=None)
    cuisines: Optional[List[CuisineEnum]] = Field(description="선호하는 요리 종류 (한식, 중식, 일식, 양식, 기타)", default=None)

    #field_validator는 필드 하나만 검사, 두 필드를 검사할 수 있는 model_validator로 변경
    @model_validator(mode="after")
    def validate_fields(self):
        """
        set 중복제거 및 strip() 공백제거를 통한 정규화
        """
        pantries_set = set(self.pantries) if self.pantries else set()
        expire_pantries_set = set(self.expire_pantries) if self.expire_pantries else set()

        pantries_check = {item.strip() for item in pantries_set}
        expire_pantries_check = {item.strip() for item in expire_pantries_set}

        difference = expire_pantries_check.difference(pantries_check)
        if difference:
            raise ValueError(f"잘못된 입력입니다, expire_pantries에 pantries에 없는 재료 {difference}가 포함되어 있습니다.")

        return self

# AI 응답 스키마 (FastAPI -> Spring Boot)
class RecipeResponse(BaseModel):
    title: str = Field(description="레시피 제목")
    steps: List[str] = Field(description="조리 순서 및 상세 설명 (Spring Boot의 content 필드)")
    source: str = Field(description="출처 (예: LangGraph AI Agent / Tavily Search)")

    cuisine: CuisineEnum = Field(description="요리 종류 (예: 한식, 중식)")
    recipeIngredients: List[RecipeIngredient] = Field(description="레시피에 사용된 재료 목록")
    optionalIngredients: list[RecipeIngredient] = Field(description="최종 LLM이 추가하는 있으면 좋은 재료")





        
            

