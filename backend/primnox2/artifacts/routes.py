"""HTTP for the Library's Artifacts tab: the list, folders, and links to memories.

A router of its own, like study/routes.py. Errors are `{"detail": message}`
with the message written for a person, which the front end's request helper
already shows. A missing folder, artifact or memory is a 404; anything else
the person can fix (a duplicate name, a folder inside itself) is a 400.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import service

router = APIRouter()


def _run(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except service.NotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except service.ArtifactError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


class FolderBody(BaseModel):
    name: str = Field(max_length=service.NAME_MAX * 2)
    parent_id: str | None = None


class FolderPatch(BaseModel):
    name: str | None = Field(default=None, max_length=service.NAME_MAX * 2)
    parent_id: str | None = None


class FileBody(BaseModel):
    folder_id: str | None = None


class LinkBody(BaseModel):
    memory_id: str = Field(max_length=200)


@router.get("/artifacts")
def list_artifacts(folder: str | None = None, kind: str | None = None, q: str | None = None,
                   limit: int = 500) -> dict:
    return {"artifacts": _run(service.list_artifacts, folder=folder, kind=kind, q=q, limit=limit),
            "folders": service.list_folders()}


@router.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str) -> dict:
    return _run(service.get_artifact, artifact_id)


@router.post("/artifacts/{artifact_id}/folder")
def file_artifact(artifact_id: str, body: FileBody) -> dict:
    return _run(service.file_artifact, artifact_id, body.folder_id)


@router.get("/artifacts/{artifact_id}/memories")
def artifact_memories(artifact_id: str) -> dict:
    _run(service._require, artifact_id)
    return {"memories": service.memories_of(artifact_id)}


@router.post("/artifacts/{artifact_id}/memories")
def link_memory(artifact_id: str, body: LinkBody) -> dict:
    return _run(service.link_memory, artifact_id, body.memory_id)


@router.delete("/artifacts/{artifact_id}/memories/{memory_id}")
def unlink_memory(artifact_id: str, memory_id: str) -> dict:
    return _run(service.unlink_memory, artifact_id, memory_id)


@router.get("/memories/{memory_id}/artifacts")
def memory_artifacts(memory_id: str) -> dict:
    return {"artifacts": _run(service.artifacts_of, memory_id)}


@router.get("/artifact-folders")
def list_folders() -> dict:
    return {"folders": service.list_folders()}


@router.post("/artifact-folders")
def create_folder(body: FolderBody) -> dict:
    return _run(service.create_folder, body.name, body.parent_id)


@router.patch("/artifact-folders/{folder_id}")
def update_folder(folder_id: str, body: FolderPatch) -> dict:
    changes: dict = {}
    if "name" in body.model_fields_set and body.name is not None:
        changes["name"] = body.name
    if "parent_id" in body.model_fields_set:
        changes["parent_id"] = body.parent_id
    return _run(service.update_folder, folder_id, **changes)


@router.delete("/artifact-folders/{folder_id}")
def delete_folder(folder_id: str) -> dict:
    return _run(service.delete_folder, folder_id)
