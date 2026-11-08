"""Keep authored research periods intact at the legacy retrieval boundary."""

from dataclasses import dataclass
from datetime import date
import re

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ragsmith.value_lookup import MetricLookup


@dataclass(frozen=True)
class PeriodLookup(MetricLookup):
    period: str = ""


class StudyFact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    requirement_id: str = Field(min_length=1, max_length=80)
    metric: str = Field(min_length=1, max_length=200)
    year: int | None = Field(default=None, ge=1000, le=9999)
    period: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_period(self):
        if self.period is None:
            if self.year is None:
                raise ValueError("Supply a year or an explicit period")
            return self
        years = re.findall(r"(?<!\d)[1-9]\d{3}(?!\d)", self.period)
        if len(years) != 1 or (self.year is not None and self.year != int(years[0])):
            raise ValueError("Explicit period must name one unambiguous matching year")
        iso = re.search(r"\b\d{4}-\d{2}-\d{2}\b", self.period)
        if iso:
            date.fromisoformat(iso[0])
        return self

    def lookup(self, scope):
        if self.period is None:
            return MetricLookup(self.requirement_id, self.metric, self.year, scope)
        year = int(re.search(r"(?<!\d)[1-9]\d{3}(?!\d)", self.period)[0])
        return PeriodLookup(self.requirement_id, self.metric, year, scope, self.period)


def retrieval_lookup(requirement):
    period = getattr(requirement, "period", "")
    if not period:
        return requirement
    return MetricLookup(requirement.requirement_id, f"{period} {requirement.metric}",
                        requirement.year, requirement.document_ids)


def legacy_annual_period(requirement):
    """The fixed verifier cannot certify sub-year or point-in-time assertions."""
    period = getattr(requirement, "period", "").strip().casefold()
    return not period or period in {str(requirement.year), f"fiscal {requirement.year}",
                                   f"fiscal year {requirement.year}"}
