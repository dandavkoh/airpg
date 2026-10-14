"""Pictures: status, generation jobs, upload and files (FP-049, FP-130, FP-131, FP-133)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from fastapi.responses import FileResponse

from app.application.images import ImageJob, ImageService, ImageStatus, ImageTarget, Kind, Uploaded
from app.core.errors import AppError, ErrorCode, responses
from app.domain.ids import ID_PATTERN
from app.persistence.images import MAX_IMAGE_BYTES

router = APIRouter(tags=["images"])
CampaignId = Annotated[str, Path(pattern=ID_PATTERN)]
EntityId = Annotated[str, Path(pattern=ID_PATTERN)]


def images(request: Request) -> ImageService:
    service: ImageService = request.app.state.images
    return service


Images = Annotated[ImageService, Depends(images)]


def _too_large() -> AppError:
    return AppError(
        ErrorCode.UPLOAD_TOO_LARGE, 413, "Image too large", f"at most {MAX_IMAGE_BYTES} bytes"
    )


async def _body(request: Request) -> bytes:
    """The upload, read in chunks and cut off at the limit (never fully buffered beyond it)."""
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_IMAGE_BYTES:
        raise _too_large()
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_IMAGE_BYTES:
            raise _too_large()
    return bytes(body)


@router.get(
    "/images/status",
    summary="Are pictures available?",
    description="False without a provider routed as `image` in `AI_ROUTES`; image routes "
    "then answer 503 `images_disabled`. Never calls a provider.",
)
def image_status(service: Images) -> ImageStatus:
    return service.status()


@router.get(
    "/images/{image_id}",
    summary="An image file",
    response_class=FileResponse,
    responses={**responses(404, 422), 200: {"content": {"image/*": {}}}},
)
def image_file(service: Images, image_id: EntityId) -> FileResponse:
    path, media_type = service.file(image_id)
    return FileResponse(
        path,
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
            "Cache-Control": "private, max-age=31536000, immutable",
        },
    )


@router.post(
    "/campaigns/{campaign_id}/images/requests",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Generate a picture",
    description="FP-049/FP-130: portrait, location, exit, item or faction emblem. The AI "
    "writes the image prompt, the image provider paints it; poll the job (FP-133). Only on "
    "request, never in the background.",
    responses=responses(403, 404, 503),
)
async def request_image(service: Images, campaign_id: CampaignId, target: ImageTarget) -> ImageJob:
    return await service.request(campaign_id, target)


@router.get(
    "/campaigns/{campaign_id}/images/jobs",
    summary="Image jobs of the campaign",
    responses=responses(404),
)
def list_image_jobs(service: Images, campaign_id: CampaignId) -> list[ImageJob]:
    return service.list_jobs(campaign_id)


@router.get(
    "/campaigns/{campaign_id}/images/jobs/{job_id}",
    summary="An image job",
    responses=responses(404),
)
def get_image_job(service: Images, campaign_id: CampaignId, job_id: EntityId) -> ImageJob:
    return service.job(campaign_id, job_id)


@router.post(
    "/campaigns/{campaign_id}/images/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Upload a picture",
    description="FP-131: the raw image as the request body (`Content-Type: image/png`, "
    "`image/jpeg`, `image/webp` or `image/gif`), at most 10 MiB. The bytes decide the type; "
    "broken files, data after the image end and embedded markup are refused (415). Works "
    "without an image provider.",
    responses=responses(403, 404, 409, 413, 415, 422),
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                t: {"schema": {"type": "string", "format": "binary"}}
                for t in ("image/png", "image/jpeg", "image/webp", "image/gif")
            },
        }
    },
)
async def upload_image(
    service: Images,
    request: Request,
    campaign_id: CampaignId,
    kind: Annotated[Kind, Query()],
    id: Annotated[str, Query(pattern=ID_PATTERN)],
) -> Uploaded:
    data = await _body(request)
    target = ImageTarget(kind=kind, id=id)
    return await service.upload(campaign_id, target, data, request.headers.get("content-type"))
