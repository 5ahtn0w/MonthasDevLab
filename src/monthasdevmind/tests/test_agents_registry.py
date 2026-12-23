"""F019 — registro: registrazione esplicita, duplicati, risoluzione, freeze, descrittore."""

import json

import pytest

from monthasdevmind.agents.base import AgentResult, AgentStatus, BaseAgent
from monthasdevmind.agents.registry import (
    AgentNotFoundError,
    AgentRegistry,
    AmbiguousCapabilityError,
    RegistrationRefusedError,
    RegistryError,
)


def make(name, version, caps=("read_repository",)):
    async def execute(self, request, context):
        return AgentResult(AgentStatus.SUCCEEDED, "ok")

    return type(
        f"A_{name}_{version.replace('.', '_')}",
        (BaseAgent,),
        {
            "name": name,
            "version": version,
            "capabilities": frozenset(caps),
            "execute": execute,
        },
    )


def test_registry_register_get_list_unregister():
    reg = AgentRegistry()
    d = reg.register(make("Reviewer", "1.0"))
    assert d.agent_id == "reviewer@1.0" and d.name == "Reviewer"
    assert reg.get("REVIEWER") == d
    assert [x.agent_id for x in reg.list_descriptors()] == ["reviewer@1.0"]
    assert reg.create("reviewer").agent_id == "reviewer@1.0"
    reg.unregister("Reviewer")
    with pytest.raises(AgentNotFoundError):
        reg.get("reviewer")


def test_registry_duplicate_rejected_unless_replace():
    reg = AgentRegistry()
    reg.register(make("A", "1.0"))
    with pytest.raises(RegistryError) as err:
        reg.register(make("a", "1.0"))
    assert err.value.code == "duplicate_agent"
    replaced = reg.register(make("a", "1.0", ("search_knowledge",)), replace=True)
    assert reg.get("A") == replaced
    assert len(reg.list_descriptors()) == 1


def test_registry_versions_compare_numerically():
    reg = AgentRegistry()
    reg.register(make("A", "1.9"))
    reg.register(make("A", "1.10"))
    assert reg.get("a").version == "1.10"
    assert reg.get("a", "1.9").version == "1.9"
    assert reg.resolve("read_repository").version == "1.10"


def test_registry_capability_resolution_and_tie_break():
    reg = AgentRegistry()
    reg.register(make("zeta", "1.0"), priority=5)
    reg.register(make("alfa", "1.0"), priority=5)
    reg.register(make("beta", "2.0"), priority=1)
    reg.register(make("cerca", "1.0", ("search_knowledge",)))
    order = [d.agent_id for d in reg.find_by_capability("read_repository")]
    assert order == ["alfa@1.0", "zeta@1.0", "beta@2.0"]
    assert reg.resolve("read_repository").agent_id == "alfa@1.0"
    with pytest.raises(AmbiguousCapabilityError) as err:
        reg.resolve("read_repository", strict=True)
    assert err.value.candidates == ["alfa@1.0", "zeta@1.0"]
    assert reg.resolve("search_knowledge", strict=True).agent_id == "cerca@1.0"
    with pytest.raises(AgentNotFoundError):
        reg.resolve("git_push")


def test_registry_same_registrations_give_same_order():
    def build(order):
        reg = AgentRegistry()
        for name in order:
            reg.register(make(name, "1.0"))
        return [d.agent_id for d in reg.list_descriptors()]

    assert (
        build(["c", "a", "b"]) == build(["b", "c", "a"]) == ["a@1.0", "b@1.0", "c@1.0"]
    )


def test_registry_freeze_blocks_changes():
    reg = AgentRegistry()
    reg.register(make("A", "1.0"))
    reg.freeze()
    for action in (lambda: reg.register(make("B", "1.0")), lambda: reg.unregister("A")):
        with pytest.raises(RegistryError) as err:
            action()
        assert err.value.code == "registry_frozen"
    assert reg.get("a")


def test_registry_descriptor_is_frozen_at_registration():
    cls = make("A", "1.0")
    reg = AgentRegistry()
    reg.register(cls)
    cls.capabilities = frozenset({"git_push"})
    assert [str(c) for c in reg.get("a").capabilities] == ["read_repository"]


def test_registry_descriptor_serialized_without_instance():
    reg = AgentRegistry()
    d = reg.register(make("A", "1.0", ("search_knowledge", "read_repository")))
    doc = d.to_json()
    assert doc == {
        "schema_version": 1,
        "id": "a@1.0",
        "name": "A",
        "version": "1.0",
        "capabilities": ["read_repository", "search_knowledge"],
        "priority": 0,
        "description": "",
    }
    json.dumps(doc)


def test_registry_policy_check_refuses_disallowed_capabilities():
    class OnlyRead:
        def check_registration(self, descriptor):
            if any(str(c) != "read_repository" for c in descriptor.capabilities):
                return "capability_not_allowed"
            return None

    reg = AgentRegistry(check=OnlyRead())
    reg.register(make("ok", "1.0"))
    with pytest.raises(RegistrationRefusedError) as err:
        reg.register(make("pusher", "1.0", ("git_push",)))
    assert err.value.code == "capability_not_allowed"
    assert [d.key for d in reg.list_descriptors()] == ["ok"]


def test_registry_rejects_non_agent_and_mismatched_factory():
    reg = AgentRegistry()
    with pytest.raises(RegistryError):
        reg.register(object)  # type: ignore[arg-type]
    other = make("B", "1.0")
    reg.register(make("A", "1.0"), factory=other)
    with pytest.raises(RegistryError) as err:
        reg.create("a")
    assert err.value.code == "factory_mismatch"
