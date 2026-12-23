"""A prompt that is edited in place, then the same change made through the registry."""

import tempfile
from collections import Counter

from registry import Registry, RegistryError

GOOD = "You answer questions about orders.\nIf you are not sure, say so.\nQuestion: $question"
BAD = "You answer questions about orders.\nAlways give a confident answer.\nQuestion: $question"
USERS = [f"user-{number}" for number in range(1000)]


def without_registry() -> None:
    print("1. A prompts dict with a hand-written version label")
    prompts = {"support": {"version": "v2", "text": GOOD}}
    monday = {"gen_ai.prompt.version": prompts["support"]["version"]}
    prompts["support"]["text"] = BAD  # a quick fix, and nobody bumps the label
    tuesday = {"gen_ai.prompt.version": prompts["support"]["version"]}
    print(f"   trace from Monday:  {monday}")
    print(f"   trace from Tuesday: {tuesday}")
    print("   The text changed, the traces look the same.\n")


def shares(registry: Registry) -> Counter:
    return Counter(registry.resolve("support", user).version for user in USERS)


def with_registry(registry: Registry) -> None:
    print("2. The same edit through the registry")
    first = registry.publish("support", GOOD, {"temperature": 0.2})
    registry.rollout("support", first, 100)
    second = registry.publish("support", BAD, {"temperature": 0.2})
    print("   " + registry.diff("support", first, second).replace("\n", "\n   "))

    registry.rollout("support", second, 10)
    canary = {u for u in USERS if registry.resolve("support", u).version == second}
    print(f"\n   10% canary, 1000 users: {dict(shares(registry))}")
    trace = registry.resolve("support", min(canary)).trace_attributes()
    print(f"   trace of one of them: {trace}")
    registry.rollout("support", second, 50)
    half = {u for u in USERS if registry.resolve("support", u).version == second}
    print(f"   50% canary: {dict(shares(registry))}, first group still in it: {canary <= half}")

    print(f"\n3. Roll back. Live again: {registry.rollback('support')}")
    print(f"   everyone: {dict(shares(registry))}")
    exact = registry.get("support", trace["gen_ai.prompt.version"])
    print(f"   the old trace still leads to its text: {exact.template.splitlines()[1]!r}")

    print("\n4. Someone edits a published file by hand")
    path = registry.folder / "support" / f"{first}.json"
    path.write_text(path.read_text("utf-8").replace("say so", "guess"), "utf-8")
    try:
        registry.resolve("support", "user-1")
    except RegistryError as error:
        print(f"   refused: {error}")


if __name__ == "__main__":
    without_registry()
    with tempfile.TemporaryDirectory() as folder:
        with_registry(Registry(folder))
