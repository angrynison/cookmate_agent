from agent.agent_dto import CandidateIngredient

user1_pantries = [
    "두부",
    "돼지고기 목살",
    "김치",
    "마요네즈",
    "양파",
    "다진 대파",
    "닭다리살(순살)"
]

user1_expire_pantries = [
    "두부",
    "돼지고기 목살"
]

def make_ingredient(name, original, group=None):
    return CandidateIngredient(name=name, original=original, group=group)


STEW_INGREDIENTS = [
    make_ingredient("두부", "두부 320g(1모)"),
    make_ingredient("쌀뜨물", "쌀뜨물 300g(1½컵)"),
    make_ingredient("돼지고기", "돼지고기 100g"),
    make_ingredient("김치", "김치 140g"),
    make_ingredient("된장", "된장 20g(1½큰술)"),
    make_ingredient("청양고추", "청양고추 10g(1/2개)"),
    make_ingredient("홍고추", "홍고추 5g(1/4개)"),
    make_ingredient("대파", "대파 10g(2cm)"),
    make_ingredient("고춧가루", "고춧가루 5g(1작은술)"),
]

EGG_ROLL_INGREDIENTS = [
    make_ingredient("계란", "계란 150g(3개)"),
    make_ingredient("파", "파 10g(2cm)"),
    make_ingredient("당근", "당근 20g(1/8개)"),
    make_ingredient("소금", "소금 1g", group="양념"),
]

STAPLE_ONLY_INGREDIENTS = [
    make_ingredient("물", "물 200g(1컵)"),
    make_ingredient("소금", "소금 5g(1작은술)"),
    make_ingredient("간장", "간장 5g(1작은술)"),
]
