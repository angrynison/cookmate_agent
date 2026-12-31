import json
from pathlib import Path

from agent.agent_method.spoonacular.spoonacular_api import OUTPUT_PATH, search_recipes_spoonacular

SAMPLE_PANTRIES = ["pork", "egg", "green onion"]


def save_raw_response(pantries: list[str], path: Path) -> None:
    """
    Spoonacular 응답을 한 번 받아 JSON 파일로 저장한다
    """
    response = search_recipes_spoonacular(pantries, number=10)

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(response, f, ensure_ascii=False, indent=2)


def load_raw_rows(path: Path) -> list[dict]:
    """
    저장한 응답에서 레시피 목록만 읽는다
    """
    with open(path, encoding="utf-8") as f:
        return json.load(f)["results"]


def print_ingredient_names(rows: list[dict]) -> None:
    """
    레시피마다 API가 센 숫자와 재료 이름을 출력한다
    """
    for row in rows:
        used = [item["name"] for item in row["usedIngredients"]]
        names = [item["nameClean"] for item in row["extendedIngredients"]]

        print(f"\n{row['title']}")
        print(f"  API 사용 {row['usedIngredientCount']} / 부족 {row['missedIngredientCount']}")
        print(f"  usedIngredients: {used}")
        print(f"  전체 재료: {names}")


def main() -> None:
    if not OUTPUT_PATH.exists():
        save_raw_response(SAMPLE_PANTRIES, OUTPUT_PATH)

    print(f"보유 재료: {SAMPLE_PANTRIES}")
    print_ingredient_names(load_raw_rows(OUTPUT_PATH))


if __name__ == "__main__":
    main()
