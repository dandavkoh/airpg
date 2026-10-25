"""Pictures (FP-049, FP-130, FP-131, FP-133). Source: `server.js` `generate*Image`,
`NanoGPTImageClient.js`, `OpenAIImageClient.js`, `/api/images/upload`, `/api/jobs*`.

Only on request, never in the background: the AI writes the image prompt, the provider routed
as `image` paints it, the bytes are checked like an upload and stored under a new id, then the
entity points to it. Without an image provider every image route answers 503
`images_disabled`; the game itself does not need pictures.
"""

import asyncio
import logging
import secrets
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIGateway, ImageRequest, Message, TextRequest
from app.application.campaign_service import CampaignService, _not_found
from app.core.errors import AppError, ErrorCode
from app.domain.commands import SetImage
from app.domain.ids import Id
from app.domain.state import GameState
from app.domain.world.clock import date_of
from app.domain.world.location import WeatherExposure
from app.domain.world.profile import WorldProfile
from app.domain.world.weather import exposure
from app.persistence.images import ImageStore, refused, sniff

log = logging.getLogger(__name__)

Kind = Literal["actor", "location", "thing", "faction", "exit"]
KEEP_JOBS = 200
MAX_IMAGE_PROMPT = 2000


class ImageTarget(BaseModel):
    kind: Kind
    id: Id


class ImageJob(BaseModel):
    """FP-133: poll `GET …/images/jobs/{id}` until `done` or `failed`."""

    id: Id
    campaign_id: Id
    kind: Kind
    target_id: Id
    status: Literal["queued", "running", "done", "failed"] = "queued"
    image_id: Id | None = None
    error: str | None = None  # error code
    created_at: datetime


class ImageStatus(BaseModel):
    enabled: bool


class Uploaded(BaseModel):
    image_id: Id


def _season(state: GameState, target: ImageTarget) -> str:
    """B8-07: how the season shows at a place, outdoors or (no weather) indoors."""
    loc = state.locations.get(target.id) if target.kind == "location" else None
    if loc is None:
        return ""
    season = state.calendar.seasons[date_of(state.calendar, state.time).season]
    return season.interior if exposure(loc) is WeatherExposure.NONE else season.vegetation


def _entity(state: GameState, target: ImageTarget) -> tuple[str, str]:
    """Name and description for the prompt; 404 for an unknown or hidden entity."""
    match target.kind:
        case "actor":
            a = state.actors.get(target.id)
            found = (a.name, a.description) if a and not a.hidden_from_player else None
        case "location":
            loc = state.locations.get(target.id)
            found = (loc.name, loc.description or loc.short_description) if loc else None
        case "thing":
            t = state.things.get(target.id)
            found = (t.name, t.description) if t else None
        case "faction":
            f = state.factions.get(target.id)
            found = (f.name, f.description or f.short_description) if f else None
        case "exit":
            e = state.exits.get(target.id)
            found = (e.name, state.locations[e.to_location_id].description) if e else None
    if found is None:
        raise _not_found(f"{target.kind} {target.id!r}")
    return found


def image_prompt(world: WorldProfile, kind: Kind, text: str) -> str:
    """The written prompt behind the profile's prefix for its kind (legacy
    `imagePromptPrefix*`; an exit pictures the scenery it leads to, factions have none)."""
    prefix = {
        "actor": world.image_prefix_character,
        "thing": world.image_prefix_item,
        "location": world.image_prefix_location,
        "exit": world.image_prefix_scenery,
    }.get(kind, "").strip()
    combined = f"{prefix}\n\n{text.strip()}" if prefix else text.strip()
    return combined[:MAX_IMAGE_PROMPT]


class ImageService:
    def __init__(self, campaigns: CampaignService, store: ImageStore) -> None:
        self.campaigns, self.store = campaigns, store
        # B8-12: the list is kept in DATA_DIR; what ran when the process ended is interrupted
        self.jobs: dict[str, ImageJob] = {}
        for raw in store.load_jobs():
            job = ImageJob.model_validate(raw)
            if job.status in ("queued", "running"):
                job = job.model_copy(update={"status": "failed", "error": "interrupted"})
            self.jobs[job.id] = job
        self.tasks: set[asyncio.Task[None]] = set()

    def _gateway(self) -> AIGateway | None:
        return self.campaigns._gateway()

    def status(self) -> ImageStatus:
        gateway = self._gateway()
        return ImageStatus(enabled=gateway is not None and gateway.images_enabled)

    def _enabled(self) -> AIGateway:
        gateway = self._gateway()
        if gateway is None or not gateway.images_enabled:
            raise AppError(
                ErrorCode.IMAGES_DISABLED,
                503,
                "Images disabled",
                "no image provider configured (AI_ROUTES.image)",
            )
        return gateway

    async def request(self, campaign_id: str, target: ImageTarget) -> ImageJob:
        gateway = self._enabled()
        _entity(self.campaigns.state(campaign_id), target)  # 404 before a job exists
        job = ImageJob(
            id=f"job-{secrets.token_hex(8)}",
            campaign_id=campaign_id,
            kind=target.kind,
            target_id=target.id,
            created_at=self.campaigns.now(),
        )
        self.jobs[job.id] = job
        for old in [j for j in self.jobs.values() if j.status in ("done", "failed")][:-KEEP_JOBS]:
            del self.jobs[old.id]
        self._save()
        task = asyncio.create_task(self._run(gateway, job.id, target))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return job

    def _update(self, job_id: str, **changes: object) -> None:
        self.jobs[job_id] = self.jobs[job_id].model_copy(update=changes)
        self._save()

    def _save(self) -> None:
        self.store.save_jobs([j.model_dump(mode="json") for j in self.jobs.values()])

    async def _run(self, gateway: AIGateway, job_id: str, target: ImageTarget) -> None:
        campaign_id = self.jobs[job_id].campaign_id
        self._update(job_id, status="running")
        try:
            state = self.campaigns.state(campaign_id)
            name, description = _entity(state, target)
            prompt = await gateway.complete_text(
                TextRequest(
                    purpose="image_prompt",
                    system=system_prompt(state.world, state.language),
                    messages=[
                        Message(
                            "user",
                            user_prompt(
                                "image_prompt",
                                state,
                                kind=target.kind,
                                subject=name,
                                description=description,
                                season=_season(state, target),
                            ),
                        )
                    ],
                )
            )
            painted = image_prompt(state.world, target.kind, prompt.text)
            image = await gateway.generate_image(ImageRequest(prompt=painted))
            image_id = self.store.save(image.data)
            lock = self.campaigns.locks.setdefault(campaign_id, asyncio.Lock())
            async with lock:  # waits for a running turn instead of failing
                campaign, state = self.campaigns.repo.load(campaign_id)
                state = self.campaigns.apply(
                    state, [SetImage(kind=target.kind, id=target.id, image_id=image_id)]
                )
                self.campaigns.repo.save(campaign_id, state, campaign.version)
            self._update(job_id, status="done", image_id=image_id)
        except AppError as exc:
            log.info("image_job_failed", extra={"campaign_id": campaign_id, "code": exc.code})
            self._update(job_id, status="failed", error=exc.code)
        except Exception as exc:  # a broken job must not stay "running"
            log.error("image_job_crashed", exc_info=exc, extra={"campaign_id": campaign_id})
            self._update(job_id, status="failed", error=ErrorCode.INTERNAL_ERROR.value)

    def job(self, campaign_id: str, job_id: str) -> ImageJob:
        found = self.jobs.get(job_id)
        if found is None or found.campaign_id != campaign_id:
            raise _not_found(f"image job {job_id!r}")
        return found

    def list_jobs(self, campaign_id: str) -> list[ImageJob]:
        return [j for j in self.jobs.values() if j.campaign_id == campaign_id]

    async def upload(
        self, campaign_id: str, target: ImageTarget, data: bytes, declared: str | None
    ) -> Uploaded:
        """FP-131: the bytes decide the type; a different declared type is refused too."""
        if declared and declared.split(";")[0].strip().lower() != sniff(data):
            raise refused("the content type does not match the image")
        _entity(self.campaigns.state(campaign_id), target)
        image_id = self.store.save(data)
        command = SetImage(kind=target.kind, id=target.id, image_id=image_id)
        await self.campaigns._change(campaign_id, lambda _: [command])
        return Uploaded(image_id=image_id)

    def file(self, image_id: str) -> tuple[Path, str]:
        found = self.store.find(image_id)
        if found is None:
            raise _not_found(f"image {image_id!r}")
        return found
