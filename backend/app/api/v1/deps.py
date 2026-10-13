"""Request-scoped access to the application services wired in `app.main`."""

from fastapi import Request

from app.application.campaign_service import CampaignService
from app.persistence.repository import SettingsRepository


def campaigns(request: Request) -> CampaignService:
    service: CampaignService = request.app.state.campaigns
    return service


def profiles(request: Request) -> SettingsRepository:
    return campaigns(request).profiles
