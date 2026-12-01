"""Four selected BSTI items per axis, with item provenance and legacy replay.

Korean wording and selection are adaptations, not a validated short-form BSTI.
The screening cutoff remains an explicit local rule; see docs/skin-type-test.md.
"""
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator


LEGACY_VERSION = "on-derma-skin-16-v1"
VERSION = "baumann-selected-16-v2"
LEGACY_NOTICE = "바우만의 4축 분류를 참고해 자체 제작한 간이 설문입니다. 공식 BSTI나 의학적 진단이 아니며, 원검사와의 일치도는 검증하지 않았어요."
NOTICE = "바우만 원문 설문에서 축마다 4문항을 선정해 한국어로 옮겼어요. 문항 선정·번역·축약 판정 기준은 원검사와 별도로 검증하지 않았어요. 공식 BSTI나 의학적 진단은 아닙니다."
SOURCE_URL = "https://doi.org/10.1371/journal.pone.0343028.s001"
AXES = [
    {"id": "OD", "name": "유분·건조", "low": "D", "high": "O", "labels": ["건조 경향", "유분 경향"]},
    {"id": "SR", "name": "피부 반응", "low": "R", "high": "S", "labels": ["자극 반응이 적은 경향", "민감 반응 경향"]},
    {"id": "PN", "name": "색소침착", "low": "N", "high": "P", "labels": ["색소 자국이 적은 경향", "색소침착 경향"]},
    {"id": "WT", "name": "주름·광노화", "low": "T", "high": "W", "labels": ["주름·노화 요인이 적은 경향", "주름·노화 요인이 있는 경향"]},
]

# Preserve v1 answers under their original wording and meaning. They must never
# be replayed against the v2 items just because their question IDs are the same.
_ITEMS = [
    ("od1", "OD", "평소 세안 직후, 제품을 바르기 전 얼굴은 어떤 느낌인가요?",
     ["많이 당기고 거칠게 느껴져요", "조금 당기거나 건조해요", "대체로 편안하고 약간 촉촉해요", "당김이 거의 없고 유분이 느껴져요"]),
    ("od2", "OD", "평소 낮 시간 얼굴의 번들거림은 어느 정도인가요?",
     ["거의 없고 건조한 편이에요", "코 주변에만 조금 생겨요", "이마·코에 뚜렷하게 생겨요", "볼을 포함한 얼굴 여러 부위에 생겨요"]),
    ("od3", "OD", "기초 제품을 평소처럼 사용했을 때, 오후의 볼 피부는 어떤가요?",
     ["자주 당기고 각질이 보여요", "가끔 건조하고 당겨요", "대체로 편안하고 건조하지 않아요", "건조함보다 번들거림이 신경 쓰여요"]),
    ("od4", "OD", "평소 사진이나 거울에서 얼굴의 유분광은 얼마나 보이나요?",
     ["거의 없고 푸석하게 보여요", "코 주변에서만 드물게 보여요", "이마·코에서 자주 보여요", "볼까지 넓게 자주 보여요"]),
    ("sr1", "SR", "평소 쓰는 기본 보습제를 발랐을 때 따갑거나 화끈거리는 일이 있나요?",
     ["거의 없어요", "아주 가끔 잠깐 있어요", "종종 느끼고 불편해요", "자주 느껴 사용을 멈추기도 해요"]),
    ("sr2", "SR", "더위·추위나 온도 변화 뒤 얼굴의 붉어짐은 어떤가요?",
     ["변화가 거의 없어요", "약간 붉어져도 금방 가라앉아요", "쉽게 붉어지고 한동안 남아요", "자주 붉어지고 화끈거림도 오래가요"]),
    ("sr3", "SR", "새로운 기초 제품을 사용했을 때 불편한 반응은 얼마나 있었나요?",
     ["대부분 별다른 반응이 없었어요", "일부 제품에서 드물게 있었어요", "여러 제품에서 가려움·따가움 등이 있었어요", "반응이 잦아 제품 선택이 어려워요"]),
    ("sr4", "SR", "최근 3개월 동안 붉고 불편한 뾰루지나 피부 자극은 얼마나 반복됐나요?",
     ["거의 없었어요", "한두 번 있었고 금방 편해졌어요", "반복돼 신경 쓰였어요", "자주 반복되거나 오래 지속됐어요"]),
    ("pn1", "PN", "뾰루지가 가라앉은 자리에 갈색·회색빛 자국이 얼마나 남나요?",
     ["거의 남지 않아요", "옅게 남지만 비교적 빨리 사라져요", "자주 남고 몇 주 이상 보여요", "진하게 남아 몇 달 이상 보여요"]),
    ("pn2", "PN", "햇빛을 많이 받은 뒤 얼굴에 새로운 갈색 반점이나 얼룩이 생긴 적이 있나요?",
     ["거의 없어요", "드물게 옅게 생겼어요", "여러 번 생기거나 기존 반점이 진해졌어요", "쉽게 생기고 오래 남는 편이에요"]),
    ("pn3", "PN", "긁힘이나 자극이 가라앉은 뒤 주변보다 어두운 자국이 남는 편인가요?",
     ["거의 남지 않아요", "가끔 옅게 남아요", "자주 남고 오래 보여요", "작은 자극에도 짙고 오래 남아요"]),
    ("pn4", "PN", "현재 얼굴에 원래 피부색과 다른 갈색 반점·얼룩이 어느 정도 있나요?",
     ["거의 없어요", "작고 옅은 자국이 조금 있어요", "여러 부위에 눈에 띄어요", "넓거나 짙은 자국이 지속돼요"]),
    ("wt1", "WT", "표정을 짓지 않고 편안히 있을 때 눈가·이마의 선은 어떤가요?",
     ["거의 보이지 않아요", "가까이서 보면 옅은 선이 보여요", "평소 거리에서도 잔선이 보여요", "뚜렷한 선이나 주름이 보여요"]),
    ("wt2", "WT", "웃거나 찡그린 뒤 표정을 풀면 피부의 선은 어떻게 되나요?",
     ["바로 거의 보이지 않아요", "옅은 선이 잠깐 남아요", "한동안 선이 눈에 띄어요", "표정을 풀어도 선이 계속 보여요"]),
    ("wt3", "WT", "지난 수년간 얼굴이 햇빛에 노출된 생활은 어느 쪽에 가까운가요?",
     ["야외 활동이 적거나 차단제·모자 등으로 꾸준히 보호했어요", "노출은 있지만 대부분 보호했어요", "보호 없이 야외에서 지낸 시간이 종종 있었어요", "보호 없이 오랜 시간 야외에서 지낸 날이 많았어요"]),
    ("wt4", "WT", "지금까지 흡연한 기간은 어느 쪽에 가까운가요?",
     ["흡연한 적이 없어요", "흡연 기간이 총 1년 미만이에요", "과거 또는 현재 흡연 기간이 총 1년 이상 5년 미만이에요", "과거 또는 현재 흡연 기간이 총 5년 이상이에요"]),
]
LEGACY_QUESTIONS = [{"id": key, "axis": axis, "text": text, "options": options, "scores": [1, 2, 3, 4]} for key, axis, text, options in _ITEMS]

# Source: Batubara et al. 2026, S1 Table, ORIGINAL column (2006 BSTI).
# W/T deliberately uses lived experiences instead of wrinkle inspection.
_SELECTED_ITEMS = [
    ("od1", "OD", 1, 4, "건조한 공기 속에서 보습제를 바르지 않았을 때 얼굴은 어떤가요?",
     ["아주 건조하거나 피부가 갈라져요", "당기는 느낌이 들어요", "특별히 불편하지 않아요", "번들거리거나 보습제가 필요 없다고 느껴요"],
     "에어컨·난방으로 건조했던 때의 경험을 떠올려주세요. 지금 일부러 보습이나 자외선 차단을 중단할 필요는 없어요."),
    ("od2", "OD", 1, 7, "거품이 많이 나는 비누·세안제로 씻으면 얼굴은 어떤가요?",
     ["많이 건조하거나 갈라져요", "조금 건조하지만 갈라지지는 않아요", "특별한 변화가 없어요", "유분이 느껴져요"],
     "사용한 경험이 없으면 모름을 선택하세요. 건조해져서 피하는 경우라면 첫 번째 답이 가까워요."),
    ("od3", "OD", 1, 8, "보습제를 바르지 않았을 때 얼굴이 당기는 일은 얼마나 있나요?",
     ["항상 그래요", "가끔 그래요", "드물어요", "전혀 없어요"],
     "평소 씻고 난 뒤 느낀 당김을 떠올리면 돼요. 어떤 피부타입인지 먼저 알고 있을 필요는 없어요."),
    ("od4", "OD", 1, 10, "이마·코 부위에 유분이 느껴지는 빈도는 어떤가요?",
     ["전혀 없어요", "가끔 있어요", "자주 있어요", "항상 있어요"],
     "손에 기름기가 묻거나 번들거림이 있었던 일상 경험을 떠올려주세요."),
    ("sr1", "SR", 2, 1, "얼굴에 붉은 뾰루지가 생기는 빈도는 어떤가요?",
     ["전혀 없어요", "드물게 생겨요", "한 달에 한 번 이상 생겨요", "일주일에 한 번 이상 생겨요"],
     "여드름 진단명을 알 필요는 없어요. 얼굴에 붉게 올라온 뾰루지의 빈도를 물어요."),
    ("sr2", "SR", 2, 2, "세안제·보습제·화장품을 쓰고 가렵거나 따갑고 발진이 생긴 적이 있나요?",
     ["전혀 없어요", "드물게 있어요", "자주 있어요", "매번 그래요"],
     "얼굴에 이런 제품을 써본 적이 없다면 모름을 선택하세요. 일부러 새 제품을 시험할 필요는 없어요."),
    ("sr3", "SR", 2, 12, "운동하거나 스트레스를 받았을 때 얼굴·목이 붉어지는 빈도는 어떤가요?",
     ["전혀 없어요", "가끔 그래요", "자주 그래요", "항상 그래요"],
     "운동 뒤나 긴장·화가 났을 때의 경험을 떠올려주세요."),
    ("sr4", "SR", 2, 14, "매운 음식이나 뜨거운 음식·음료를 먹으면 얼굴이 붉어지나요?",
     ["전혀 그렇지 않아요", "가끔 그래요", "자주 그래요", "항상 그래요"],
     "붉어짐 때문에 피하는 경우에는 마지막 답이 가까워요. 먹어본 경험이 없다면 모름을 선택하세요."),
    ("pn1", "PN", 3, 1, "뾰루지나 인그로운 헤어가 가라앉고 나서 짙은 갈색 자국이 남나요?",
     ["전혀 남지 않아요", "가끔 남아요", "자주 남아요", "항상 남아요"],
     "인그로운 헤어는 털이 피부 안으로 자란 경우예요. 붉은 자국 대신 갈색·거무스름한 자국을 떠올려주세요. 경험이 없으면 모름을 선택해도 돼요."),
    ("pn2", "PN", 3, 2, "상처가 아문 뒤 갈색 자국이 남는다면, 얼마나 오래 보이나요?",
     ["갈색 자국이 남지 않아요", "일주일 정도예요", "몇 주 정도예요", "몇 달 정도예요"],
     "분홍색이나 붉은 상처 자국과 구분해주세요. 기억나는 경험이 없으면 모름을 선택하세요."),
    ("pn3", "PN", 3, 7, "얼굴·가슴·등·팔에 작은 갈색 점이 있거나 있었나요?",
     ["없어요", "조금 있어요 · 1~5개", "여러 개 있어요 · 6~15개", "많이 있어요 · 16개 이상"],
     "주근깨나 햇빛으로 생긴 작은 갈색 반점을 묻는 문항이에요. 새로 생긴 점의 질환 여부를 판단하는 질문은 아니에요."),
    ("pn4", "PN", 3, 4, "윗입술 주변이나 볼에 갈색 얼룩이 있거나, 없애본 적이 있나요?",
     ["없어요", "잘 모르겠어요 / 확인해본 적 없어요", "조금 눈에 띄거나 띄었어요", "뚜렷하게 눈에 띄거나 띄었어요"],
     "원래 피부색이 밝거나 어두운지를 묻는 게 아니에요. 두 번째 답은 점수로 추측하지 않고 모름으로 처리해요."),
    ("wt1", "WT", 4, 12, "지난 5년 동안 야외 활동으로 피부가 탄 빈도는 어떤가요?",
     ["전혀 없어요", "한 달에 한 번 정도예요", "일주일에 한 번 정도예요", "거의 매일이에요"],
     "의도적인 태닝뿐 아니라 운동·등산·낚시·야외 일 등으로 살이 탔던 경험도 포함해요. 주름을 살펴볼 필요는 없어요."),
    ("wt2", "WT", 4, 13, "지금까지 태닝 기계·태닝 베드를 이용한 적이 얼마나 있나요?",
     ["한 번도 없어요", "1~5회예요", "6~10회예요", "10회를 넘어요"],
     "햇빛을 받는 야외 활동이 아닌 기계 태닝을 묻는 별도 문항이에요. 원문의 겹치는 5회 경계는 첫 구간에 포함했어요."),
    ("wt3", "WT", 4, 14, "지금까지 흡연하거나 담배 연기에 노출된 경험은 어느 쪽인가요?",
     ["흡연·지속적인 간접흡연 경험이 없어요", "평생 합해서 몇 갑 정도 피웠어요", "그보다 더 많이 피웠어요", "현재 매일 피워요", "피우지는 않지만 가족·동료 등의 연기에 자주 노출됐어요"],
     "간접흡연은 마지막 선택지예요. 원문 점수 2.5점을 유지하며, 모름과는 구분해요."),
    ("wt4", "WT", 4, 17, "요즘 과일·채소를 먹는 빈도는 어떤가요?",
     ["매 끼니 먹어요", "하루 한 번 먹어요", "가끔 먹어요", "거의 먹지 않아요"],
     "평소 식사 습관으로 답하면 돼요. 이 축은 현재 주름의 유무가 아니라 관련 생활 이력에 근거한 경향을 보여줘요."),
]
QUESTIONS = [{"id": key, "axis": axis, "text": text, "options": options, "help": help_text,
              "scores": ([1, None, 3, 4] if key == "pn4" else [1, 2, 3, 4, 2.5] if key == "wt3" else [1, 2, 3, 4]),
              "source": {"part": part, "item": item, "url": SOURCE_URL}}
             for key, axis, part, item, text, options, help_text in _SELECTED_ITEMS]
Answer = Annotated[StrictInt, Field(ge=1, le=5)] | None

CHARACTERS = {
    "DRNT": ("cozy_soft_dog.png", "보송포근 가나디", "#F4E6D4", "#9B7B52"),
    "DRNW": ("moisture_otter.png", "보습차곡 수달", "#F4E6D4", "#9B7B52"),
    "DSNT": ("calm_down_cat.png", "진정포근 냥이", "#E8F4D8", "#7FA35A"),
    "DSNW": ("gentle_koala.png", "토닥보호 코알라", "#E8F4D8", "#7FA35A"),
    "DRPT": ("ingredient_explorer_squirrel.png", "맑음도토리 다람쥐", "#E1D0AC", "#8B6B3C"),
    "DRPW": ("sun_guard_hedgehog.png", "빛지킴 고슴도치", "#E1D0AC", "#8B6B3C"),
    "DSPT": ("barrier_guard_bear.png", "포근방패 곰", "#BFE5DC", "#2E8D7A"),
    "DSPW": ("barrier_panda.png", "든든보호 판다", "#BFE5DC", "#2E8D7A"),
    "ORNT": ("dewy_serum_bunny.png", "산뜻촉촉 토끼", "#FFF0B8", "#B08A1B"),
    "ORNW": ("fresh_penguin.png", "차곡산뜻 펭귄", "#FFF0B8", "#B08A1B"),
    "OSNT": ("passionate_hamster.png", "토닥토닥 햄찌", "#FFA6C9", "#D94F8A"),
    "OSNW": ("comfort_lamb.png", "편안보호 양", "#FFA6C9", "#D94F8A"),
    "ORPT": ("routine_swan.png", "맑은빛 백조", "#F2DDE4", "#AF6F86"),
    "ORPW": ("sunny_deer.png", "빛지킴 사슴", "#F2DDE4", "#AF6F86"),
    "OSPT": ("quick_fix_fox.png", "살금진정 여우", "#FFD4AD", "#C46F2B"),
    "OSPW": ("careful_raccoon.png", "조심조심 라쿤", "#FFD4AD", "#C46F2B"),
}


class SkinTypeSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["on-derma-skin-16-v1", "baumann-selected-16-v2"] = VERSION
    answers: dict[str, Answer]

    @model_validator(mode="after")
    def complete_questions(self):
        questions = LEGACY_QUESTIONS if self.version == LEGACY_VERSION else QUESTIONS
        if set(self.answers) != {q["id"] for q in questions}:
            raise ValueError("16개 문항에 모두 답해주세요. 모르는 문항은 null로 보내주세요.")
        for question in questions:
            answer = self.answers[question["id"]]
            if answer is not None and answer > len(question["scores"]):
                raise ValueError(f"{question['id']}의 선택지 범위를 확인해주세요.")
        return self


def assess(submission: SkinTypeSubmission) -> dict:
    legacy = submission.version == LEGACY_VERSION
    questions = LEGACY_QUESTIONS if legacy else QUESTIONS
    results = []
    for axis in AXES:
        values = [q["scores"][submission.answers[q["id"]] - 1] if submission.answers[q["id"]] is not None else None
                  for q in questions if q["axis"] == axis["id"]]
        known = [value for value in values if value is not None]
        mean = sum(known) / len(known) if known else None
        letter = None
        if len(known) < 3:
            status, explanation = "insufficient", "참고할 수 있는 답변이 3개 미만이라 판정을 보류했어요."
        elif mean == 2.5:
            status, explanation = "tied", "양쪽 응답이 동점이라 한쪽으로 정하지 않았어요."
        else:
            letter = axis["high"] if mean > 2.5 else axis["low"]
            status = "borderline" if abs(mean - 2.5) <= 0.5 else "directional"
            explanation = "두 방향의 경계에 가까워 재확인이 필요해요." if status == "borderline" else "이번 응답에서 한쪽 방향이 더 뚜렷했어요."
        label = axis["labels"][int(letter == axis["high"])] if letter else "판정 보류"
        results.append(axis | {"letter": letter, "label": label, "answered": len(known), "mean": round(mean, 2) if mean is not None else None, "status": status, "explanation": explanation})
    code = "".join(item["letter"] or "?" for item in results)
    resolved = all(item["letter"] for item in results)
    character = None
    if resolved:
        image, name, background, accent = CHARACTERS[code]
        character = {"image": image, "name": name,
                     "background": background, "accent": accent}
    return {"version": submission.version, "legacy": legacy, "code": code if resolved else None, "display_code": code,
            "summary": " · ".join(item["label"] for item in results), "axes": results,
            "basic_skin_type": {"O": "지성", "D": "건성"}.get(results[0]["letter"], "모름"),
            "character": character, "notice": LEGACY_NOTICE if legacy else NOTICE}


def assessment_context(submission: SkinTypeSubmission | None) -> str:
    if submission is None:
        return ""
    result = assess(submission)
    uncertain = [axis["name"] for axis in result["axes"] if axis["status"] != "directional"]
    return (f" 피부유형 {'자체 간이 설문' if result['legacy'] else '바우만 원문 문항선정형'} 참고: {result['display_code']} ({result['summary']})."
            + (f" 재확인이 필요한 축: {', '.join(uncertain)}." if uncertain else "")
            + (" W/T는 선택한 생활 이력 기반 추정이며 현재 주름이 있다고 해석하지 마세요." if not result['legacy'] else "")
            + " 검증되지 않은 자기보고 추정이며 확정 진단·측정값으로 설명하지 마세요.")


router = APIRouter(prefix="/api/skin-type", tags=["skin-type"])


@router.get("/questions")
def questions():
    return {"version": VERSION, "notice": NOTICE, "source_url": SOURCE_URL, "axes": AXES, "questions": QUESTIONS}


@router.post("/assess")
def calculate(submission: SkinTypeSubmission):
    return assess(submission)
