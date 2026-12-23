"""F021 — bus dei messaggi: FIFO, routing, correlazione, limiti, dead-letter, concorrenza."""

import asyncio
import logging

import pytest

from monthasdevmind.agents.messaging import AgentMessage, InMemoryMessageBus


def msg(recipient="a", payload=None, type="request", sender="orchestrator", **kw):
    return AgentMessage(
        type, sender, recipient, payload or {}, kw.pop("cid", "c1"), **kw
    )


def test_messaging_fifo_and_routing():
    bus = InMemoryMessageBus()
    bus.register("a")
    bus.register("b")
    for i in range(3):
        assert bus.publish(msg("a", {"n": i})).delivered
    assert bus.publish(msg("b", {"n": 99})).delivered
    got = [bus.receive_nowait("a").payload["n"] for _ in range(3)]
    assert got == [0, 1, 2]
    assert bus.receive_nowait("a") is None
    assert bus.receive_nowait("b").payload["n"] == 99


def test_messaging_correlation_chain():
    bus = InMemoryMessageBus()
    bus.register("orchestrator")
    request = msg("a")
    result = request.derive("result", {"ok": True}, sender="a")
    assert result.correlation_id == request.correlation_id
    assert result.causation_id == request.id
    assert result.recipient == "orchestrator"
    assert bus.publish(result).delivered
    orphan = msg("orchestrator", type="result", sender="a")
    receipt = bus.publish(orphan)
    assert (receipt.status, receipt.reason) == ("rejected", "missing_causation_id")
    receipt = bus.publish(msg("orchestrator", cid=""))
    assert receipt.reason == "missing_correlation_id"


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        ({"x": float("nan")}, "invalid_payload"),
        ({1: "chiave"}, "invalid_payload"),
        ({"x": object()}, "invalid_payload"),
        ({"x": "a" * 200}, "too_large_payload"),
    ],
)
def test_messaging_invalid_payload_rejected(payload, reason):
    bus = InMemoryMessageBus(max_payload_bytes=100)
    bus.register("a")
    receipt = bus.publish(msg("a", payload))
    assert (receipt.status, receipt.reason) == ("rejected", reason)
    assert bus.pending("a") == 0


def test_messaging_payload_is_copied_at_publish():
    bus = InMemoryMessageBus()
    bus.register("a")
    payload = {"files": ["x.py"]}
    bus.publish(msg("a", payload))
    payload["files"].append("y.py")
    assert bus.receive_nowait("a").payload["files"] == ["x.py"]


def test_messaging_unsupported_schema_and_type():
    bus = InMemoryMessageBus()
    bus.register("a")
    assert (
        bus.publish(msg("a", schema_version=2)).reason == "unsupported_schema_version"
    )
    assert bus.publish(msg("a", type="gossip")).status == "rejected"


def test_messaging_queue_full_is_explicit_backpressure():
    bus = InMemoryMessageBus(max_queue=2)
    bus.register("a")
    assert bus.publish(msg("a")).delivered and bus.publish(msg("a")).delivered
    receipt = bus.publish(msg("a"))
    assert (receipt.status, receipt.reason) == ("rejected", "queue_full")
    assert bus.counters == {
        "delivered": 2,
        "rejected": 1,
        "dead_lettered": 0,
        "dropped": 0,
    }


def test_messaging_unknown_recipient_dead_letter_with_cap():
    bus = InMemoryMessageBus(max_dead_letters=1)
    first = bus.publish(msg("nessuno"))
    second = bus.publish(msg("nessuno"))
    assert (first.status, first.reason) == ("dead_lettered", "unknown_recipient")
    assert (second.status, second.reason) == ("dropped", "dead_letter_full")
    assert len(bus.dead_letters) == 1 and bus.counters["dropped"] == 1


def test_messaging_reserved_recipient_needs_privileged_sender():
    bus = InMemoryMessageBus()
    bus.register("system.control")
    assert bus.publish(msg("system.control", sender="agent-x")).reason == (
        "reserved_recipient"
    )
    assert bus.publish(msg("system.control", sender="orchestrator")).delivered


def test_messaging_controlled_concurrency_keeps_per_producer_order():
    async def scenario():
        bus = InMemoryMessageBus(max_queue=1000)
        bus.register("sink")

        async def producer(name):
            for i in range(50):
                bus.publish(msg("sink", {"p": name, "i": i}, sender=name))
                await asyncio.sleep(0)

        async def consumer():
            seen = []
            while len(seen) < 150:
                item = await bus.receive("sink", timeout=1)
                assert item is not None
                seen.append((item.payload["p"], item.payload["i"]))
            return seen

        task = asyncio.ensure_future(consumer())
        await asyncio.gather(*(producer(p) for p in ("p1", "p2", "p3")))
        return await task, bus

    seen, bus = asyncio.run(scenario())
    for name in ("p1", "p2", "p3"):
        assert [i for p, i in seen if p == name] == list(range(50))
    assert bus.counters["delivered"] == 150


def test_messaging_receive_times_out_with_none():
    async def scenario():
        bus = InMemoryMessageBus()
        bus.register("a")
        return await bus.receive("a", timeout=0.01)

    assert asyncio.run(scenario()) is None
    with pytest.raises(LookupError):
        InMemoryMessageBus().receive_nowait("mai-registrato")


def test_messaging_log_never_contains_payload(caplog):
    logger = logging.getLogger("monthasdevmind")
    logger.propagate = True
    caplog.set_level(logging.INFO, logger="monthasdevmind")
    bus = InMemoryMessageBus()
    bus.register("a")
    bus.publish(msg("a", {"secret_body": "VALORE-RISERVATO-42"}))
    text = " ".join(str(r.__dict__) for r in caplog.records)
    assert "message_delivered" in text
    assert "VALORE-RISERVATO-42" not in text
