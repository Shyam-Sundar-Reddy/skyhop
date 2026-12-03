from skyhop.model import Relation, Resource, ResourceGraph


def test_resource_round_trips_through_json():
    resource = Resource(
        id="gcp:my-proj:compute:instance:web-1",
        kind="compute.instance",
        source_type="google_compute_instance",
        attributes={"machine_type": "e2-medium"},
        relations=[Relation(type="attached_to", target="gcp:my-proj:network:subnet:app")],
    )

    restored = Resource.model_validate_json(resource.model_dump_json())

    assert restored == resource


def test_resource_graph_round_trips_and_looks_up_by_id():
    resource = Resource(
        id="gcp:my-proj:compute:instance:web-1",
        kind="compute.instance",
        source_type="google_compute_instance",
    )
    graph = ResourceGraph(resources=[resource])

    restored = ResourceGraph.model_validate_json(graph.model_dump_json())

    assert restored == graph
    assert restored.by_id(resource.id) == resource
    assert restored.by_id("missing") is None
