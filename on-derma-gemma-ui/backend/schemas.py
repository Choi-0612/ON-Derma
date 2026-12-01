from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from backend.skin_type import SkinTypeSubmission, assess

Category = Literal["cream", "serum", "toner", "lotion", "mist_oil", "set"]
PRODUCT_CATEGORIES = ("cream", "serum", "toner", "lotion", "mist_oil", "set")


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concerns: list[str] = Field(min_length=1)
    primary_concern: str = Field(min_length=1, max_length=100)
    makeup_discomfort: str = Field(min_length=1, max_length=1000)
    skin_type: str = Field(min_length=1, max_length=100)
    skin_type_assessment: SkinTypeSubmission | None = None
    makeup_purpose: str = Field(min_length=1, max_length=100)
    tools: list[Literal['퍼프', '브러시', '손']] = Field(min_length=1, max_length=3)
    product_category: Category | None = None
    budget: int | None = Field(default=None, ge=0, le=10000000)
    excluded_ingredients: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def primary_selected(self):
        if self.skin_type_assessment is not None:
            self.skin_type = assess(self.skin_type_assessment)["basic_skin_type"]
        if self.primary_concern not in self.concerns:
            raise ValueError("가장 중요한 고민은 선택한 고민에 포함되어야 합니다.")
        if any(not s.strip() or len(s) > 100 for s in self.concerns + self.tools + self.excluded_ingredients):
            raise ValueError("선택 항목은 1~100자의 이름이어야 합니다.")
        return self


class Step(BaseModel):
    title: str = Field(min_length=1)
    method: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class IngredientCandidate(BaseModel):
    name: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class Guide(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_summary: str = Field(min_length=1)
    makeup_steps: list[Step] = Field(min_length=1, max_length=10)
    care_goals: list[str] = Field(max_length=6)
    ingredient_candidates: list[IngredientCandidate] = Field(max_length=8)
    limitations: list[str] = Field(default_factory=list)


class ProductPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_category: Category
    budget: int | None = Field(ge=0, le=10000000)


class MessageInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
