"""POST /api/leads: the landing page's "Detaylı bilgi al" form (api.md, "Leads"). Open, rate-limited per IP."""
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..auth import clean_email, limiter, request_ip
from ..db import fetchone

router = APIRouter()


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254)
    company: str = Field("", max_length=160)
    kind: Literal["ecommerce", "agency", "other"] = "other"
    budget: str = Field("", max_length=60)
    message: str = Field("", max_length=2000)
    website: str = Field("", max_length=200)  # honeypot: hidden in the form, bots fill it


@router.post("/api/leads", status_code=204)
def create_lead(body: LeadIn, request: Request):
    if body.website:
        return Response(status_code=204)  # looks accepted, stores nothing
    if not limiter.allow("lead", request_ip(request)):
        return JSONResponse({"detail": "Çok fazla deneme. Biraz sonra tekrar dene."}, status_code=429)
    email = clean_email(body.email)
    if not email:
        return JSONResponse({"detail": "Geçerli bir e-posta adresi gir."}, status_code=422)
    fetchone("INSERT INTO leads (name, email, company, kind, budget, message) "
             "VALUES (%(n)s, %(e)s, %(c)s, %(k)s, %(b)s, %(m)s) RETURNING id",
             {"n": body.name.strip(), "e": email, "c": body.company.strip(), "k": body.kind,
              "b": body.budget.strip(), "m": body.message.strip()})
    return Response(status_code=204)
