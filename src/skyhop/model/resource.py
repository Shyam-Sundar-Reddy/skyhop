from pydantic import BaseModel


class Relation(BaseModel):
    type: str
    target: str


class Resource(BaseModel):
    id: str
    kind: str
    source_type: str
    attributes: dict = {}
    relations: list[Relation] = []


class ResourceGraph(BaseModel):
    resources: list[Resource] = []

    def by_id(self, resource_id: str) -> Resource | None:
        return next((r for r in self.resources if r.id == resource_id), None)
