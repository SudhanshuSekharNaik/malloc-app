"""Company insights based only on the company's website or pasted text."""
import logging

from fastapi import APIRouter, HTTPException

from app.llm import LLMError
from app.schemas import CompanyInsightsOut, CompanyInsightsRequest
from app.services.company_insights import NoCompanyTextError, get_company_insights

logger = logging.getLogger("memora.routers.insights")
router = APIRouter(prefix="/insights", tags=["insights"])


@router.post("/analyze", response_model=CompanyInsightsOut)
@router.post("/company", response_model=CompanyInsightsOut)
def analyze_company(payload: CompanyInsightsRequest) -> CompanyInsightsOut:
    company = (payload.company or payload.company_name or "").strip()
    if not company:
        raise HTTPException(status_code=400, detail="Company name cannot be empty")
    try:
        return get_company_insights(
            company_name=company,
            company_url=payload.company_url or payload.url,
            about_text=payload.about_text,
            role_title=payload.role_title or payload.role_hint,
        )
    except NoCompanyTextError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (LLMError, ValueError) as exc:
        logger.warning("Company insights failed: %s", exc)
        raise HTTPException(status_code=502, detail="The AI could not read this company. Please try again.") from exc
