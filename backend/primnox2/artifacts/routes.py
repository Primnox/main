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
    PUT    /artifacts/{id}/content  {"content"}    the person's own edit, as a new version
    GET    /artifacts/{id}/data                    what the page saved (localStorage)
    PUT    /artifacts/{id}/data     {"data"}       replace it
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictInt, StrictStr

from . import service

router = APIRouter()


class RestoreBody(BaseModel):
    version: StrictInt


class ContentBody(BaseModel):
    content: StrictStr


class DataBody(BaseModel):
    data: dict[StrictStr, StrictStr]


class RenameBody(BaseModel):
    title: StrictStr = Field(max_length=service.TITLE_MAX * 4)


def _missing(exc: KeyError) -> HTTPException:
    # The service's KeyErrors name ids for the model ("no artifact art_1"); the
    # person reading this answer needs the sentence, not the id.
    said = str(exc.args[0]) if exc.args else ""
    if "has no version" in said:
        return HTTPException(status_code=404, detail="That version of the artifact doesn't exist.")
    return HTTPException(status_code=404, detail="That artifact no longer exists. It may have been deleted.")


@router.get("/artifacts")
def list_all(q: str | None = None, conversation_id: str | None = None, limit: int = 500) -> dict:
    return {"artifacts": service.list_artifacts(conversation_id, q, limit)}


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
def rename(artifact_id: str, body: RenameBody) -> dict:
    try:
        return service.rename(artifact_id, body.title)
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
        return service.update(artifact_id, content=body.content, summary="edited by you")
    except KeyError as exc:
        raise _missing(exc)
    except service.ArtifactError as exc:
        said = str(exc)
        if "empty" in said:
            said = "A document can't be empty. Type something, or delete the artifact instead."
        elif said[:1].islower():
            said = said[:1].upper() + said[1:]
        raise HTTPException(status_code=400, detail=said)
