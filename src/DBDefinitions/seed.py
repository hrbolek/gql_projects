from __future__ import annotations

import dataclasses
import json
import os

import sqlalchemy
from uoishelpers.dataloaders import readJsonFile
from uoishelpers.feeders import ImportModels

from src.DBDefinitions import (
    FinanceDBModel,
    FinanceTransferDBModel,
    FinanceTypeDBModel,
    ProjectDBModel,
    ProjectDependencyDBModel,
    ProjectTypeDBModel,
)


def get_demodata(filename: str = "./systemdata.json"):
    return readJsonFile(jsonFileName=filename)


def _type_models():
    return [
        ProjectTypeDBModel,
        FinanceTypeDBModel,
    ]


def _demo_models():
    return [
        ProjectTypeDBModel,
        FinanceTypeDBModel,
        FinanceDBModel,
        ProjectDBModel,
        ProjectDependencyDBModel,
        FinanceTransferDBModel,
    ]


async def initDB(asyncSessionMaker, filename="./systemdata.json"):
    """Seed the database with type data and, in DEMODATA mode, demo entities."""
    isDemo = os.environ.get("DEMODATA", None) in ["True", "true"]
    dbModels = _demo_models() if isDemo else _type_models()

    jsonData = readJsonFile(filename)
    await ImportModels(asyncSessionMaker, dbModels, jsonData)


async def init_database_data(asyncSessionMaker) -> None:
    """Idempotent seed hook called from DatabaseRuntime.start()."""
    await initDB(asyncSessionMaker)


async def backupDB(asyncSessionMaker, filename="./systemdata.backup.json"):
    dbModels = [
        ProjectTypeDBModel,
        FinanceTypeDBModel,
        ProjectDBModel,
        FinanceDBModel,
        ProjectDependencyDBModel,
        FinanceTransferDBModel,
    ]
    data = []
    async with asyncSessionMaker() as session:
        for model in dbModels:
            sqlquery = sqlalchemy.select(model)
            rows = await session.execute(sqlquery)
            rowsdict = {}
            for row in rows:
                asdict = dataclasses.asdict(row[0])
                id = asdict.get("id", None)
                if id is None:
                    continue
                rowsdict[id] = asdict
            ids = set(rowsdict.keys())
            todo = set()
            done = set()
            chunk_id = 0
            while len(done) < len(ids):
                for row in rowsdict.values():
                    id = row.get("id", None)
                    if id in done:
                        continue
                    skip_this_id = False
                    for key, value in row.items():
                        if key == "id":
                            continue
                        if value is None:
                            continue
                        if value not in ids:
                            continue
                        if value not in done:
                            skip_this_id = True
                            break
                    if skip_this_id:
                        continue
                    row["_chunk"] = chunk_id
                    todo.add(id)
                print(f"{model.__tablename__} chunk {chunk_id} todo/done/all {len(todo)}/{len(done)}/{len(ids)}")
                if len(todo) == 0:
                    break
                done = done.union(todo)
                todo = set()
                chunk_id += 1
            data.append({
                model.__tablename__: list(rowsdict.values())
            })
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False, default=str)

    print("backup done", flush=True)
