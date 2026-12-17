"""HTTP for artifacts (artifacts/service.py).

A router of its own, like study/routes.py. Errors are `{"detail": message}` with
the message written for a person, which the front end's request helper shows.

    GET    /artifacts?q=&conversation_id=          list, newest first, no content
    GET    /conversations/{id}/artifacts           the same, for one chat
    GET    /artifacts/{id}                         current version + history
    GET    /artifacts/{id}/versions/{n}            one version
    POST   /artifacts/{id}/restore  {"version"}    copy a version forward
    POST   /artifacts/{id}/duplicate               a copy, as a new artifact
    PATCH  /artifacts/{id}          {"title"}      rename
    DELETE /artifacts/{id}
    POST   /conversations/{id}/artifacts {"title","kind","content"}  save something from a reply
    PUT    /artifacts/{id}/content  {"content"}    the person's own edit, as a new version
    GET    /artifacts/{id}/export?format=docx|pptx a document as Word or PowerPoint
    GET    /artifacts/{id}/data                    what the page saved (localStorage)
    PUT    /artifacts/{id}/data     {"data"}       replace it
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StrictInt, StrictBool, StrictStr

from . import service

router = APIRouter()


class RestoreBody(BaseModel):
    version: StrictInt


class NewArtifactBody(BaseModel):
    title: StrictStr = Field(max_length=service.TITLE_MAX * 4)
    kind: StrictStr
    content: StrictStr
    # A blank file the person starts, not something kept from a reply.
    started: StrictBool = False


class ContentBody(BaseModel):
    content: StrictStr
    # The version being typed in: then this is one sitting's work, saved as it goes.
    base: StrictInt | None = None


class DataBody(BaseModel):
    data: dict[StrictStr, StrictStr]


class PatchBody(BaseModel):
    title: StrictStr | None = Field(default=None, max_length=service.TITLE_MAX * 4)
    pinned: StrictBool | None = None


def _missing(exc: KeyError) -> HTTPException:
    # The service's KeyErrors name ids for the model ("no artifact art_1"); the
    # person reading this answer needs the sentence, not the id.
    said = str(exc.args[0]) if exc.args else ""
    if "has no version" in said:
        return HTTPException(status_code=404, detail="That version of the artifact doesn't exist.")
    return HTTPException(status_code=404, detail="That artifact no longer exists. It may have been deleted.")


@router.get("/artifacts")
def list_all(q: str | None = None, conversation_id: str | None = None, limit: int = 500,
             pinned: bool = False) -> dict:
    return {"artifacts": service.list_artifacts(conversation_id, q, limit, pinned)}


@router.get("/conversations/{conversation_id}/artifacts")
def list_for_conversation(conversation_id: str, q: str | None = None) -> dict:
    return {"artifacts": service.list_artifacts(conversation_id, q)}


@router.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, version: int | None = None) -> dict:
    try:
        art = service.get(artifact_id, version)
    except KeyError as exc:
        raise _missing(exc)
    if art is None:
        raise HTTPException(status_code=404, detail="That artifact no longer exists. It may have been deleted.")
    return art


@router.get("/artifacts/{artifact_id}/versions/{version}")
def get_version(artifact_id: str, version: int) -> dict:
    return get_artifact(artifact_id, version)


@router.post("/artifacts/{artifact_id}/restore")
def restore(artifact_id: str, body: RestoreBody) -> dict:
    try:
        return service.restore(artifact_id, body.version)
    except KeyError as exc:
        raise _missing(exc)


@router.post("/artifacts/{artifact_id}/duplicate")
def duplicate(artifact_id: str) -> dict:
    try:
        return service.duplicate(artifact_id)
    except KeyError as exc:
        raise _missing(exc)
    except service.ArtifactError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/artifacts/{artifact_id}")
def patch(artifact_id: str, body: PatchBody) -> dict:
    """A new name, a pin, or both."""
    if body.title is None and body.pinned is None:
        raise HTTPException(status_code=400, detail="Nothing to change. Send a new name, or whether to pin it.")
    try:
        row = service.rename(artifact_id, body.title) if body.title is not None else None
        return service.set_pinned(artifact_id, body.pinned) if body.pinned is not None else row
    except KeyError as exc:
        raise _missing(exc)
    except service.ArtifactError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/artifacts/{artifact_id}")
def delete(artifact_id: str) -> dict:
    try:
        return service.delete(artifact_id)
    except KeyError as exc:
        raise _missing(exc)


@router.get("/artifacts/{artifact_id}/data")
def get_data(artifact_id: str) -> dict:
    try:
        return {"data": service.get_data(artifact_id)}
    except KeyError as exc:
        raise _missing(exc)


@router.put("/artifacts/{artifact_id}/data")
def put_data(artifact_id: str, body: DataBody) -> dict:
    try:
        return service.set_data(artifact_id, body.data)
    except KeyError as exc:
        raise _missing(exc)
    except service.ArtifactError as exc:
        raise HTTPException(status_code=413, detail=str(exc))


@router.put("/artifacts/{artifact_id}/content")
def put_content(artifact_id: str, body: ContentBody) -> dict:
    """The person typed the change themselves (an editable document). A new
    version like any other, so it can be compared and undone the same way."""
    try:
        if body.base is not None:
            return service.save_live(artifact_id, body.content, body.base)
        return service.update(artifact_id, content=body.content, summary="edited by you")
    except KeyError as exc:
        raise _missing(exc)
    except service.Moved:
        raise HTTPException(status_code=409, detail="This was changed while you were typing.")
    except service.ArtifactError as exc:
        said = str(exc)
        if "empty" in said:
            said = "A document can't be empty. Type something, or delete the artifact instead."
        elif said[:1].islower():
            said = said[:1].upper() + said[1:]
        raise HTTPException(status_code=400, detail=said)


@router.get("/artifacts/{artifact_id}/export")
def export(artifact_id: str, format: str = "docx") -> Response:
    """The current version of a document artifact as a .docx or .pptx file."""
    import re
    from urllib.parse import quote

    from . import export as exporter

    try:
        art = service.get(artifact_id)
    except KeyError as exc:
        raise _missing(exc)
    if art is None:
        raise HTTPException(status_code=404, detail="That artifact no longer exists. It may have been deleted.")
    fmt = format.lower().lstrip(".")
    try:
        data = exporter.export(art["title"], art["kind"], art["content"], fmt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ImportError:
        raise HTTPException(status_code=503, detail="Word and PowerPoint export need python-docx and "
                                                    "python-pptx, which aren't installed.")
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", art["title"]).strip()[:80] or "document"
    name = f"{stem}.{fmt}"
    ascii_name = name.encode("ascii", "replace").decode().replace("?", "_").replace('"', "")
    return Response(data, media_type=exporter.FORMATS[fmt], headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}",
        "X-Content-Type-Options": "nosniff"})


@router.post("/conversations/{conversation_id}/artifacts")
def save_as_artifact(conversation_id: str, body: NewArtifactBody) -> dict:
    """The person saved something a reply drew (a diagram, a chart) as an
    artifact of this chat, to keep, edit and download like any other."""
    try:
        return service.create(conversation_id, body.title, body.kind, body.content, blank=body.started,
                              summary=service.BY_HAND[1] if body.started else None)
    except KeyError:
        # An incognito chat has no row: it keeps nothing, artifacts included.
        raise HTTPException(status_code=400, detail="Artifacts aren't saved in an incognito chat, "
                                                    "because an incognito chat keeps nothing.")
    except service.ArtifactError as exc:
        said = str(exc)
        raise HTTPException(status_code=400, detail=said[:1].upper() + said[1:])
