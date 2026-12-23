import pytest
from registry import Registry, RegistryError, main

USERS = [f"user-{number}" for number in range(600)]


@pytest.fixture
def registry(tmp_path):
    return Registry(tmp_path)


def on(registry, version):
    return {user for user in USERS if registry.resolve("p", user).version == version}


def test_the_version_changes_with_any_change_to_text_or_settings(registry):
    ids = [
        registry.publish("p", "Hi $name", {"temperature": 0}),
        registry.publish("p", "Hi  $name", {"temperature": 0}),
        registry.publish("p", "Hi $name", {"temperature": 0.1}),
    ]
    assert [i.split("-")[0] for i in ids] == ["1", "2", "3"]
    assert len({i.split("-")[1] for i in ids}) == 3


def test_a_number_is_not_given_out_twice_after_a_file_is_removed(registry):
    first, second = registry.publish("p", "one"), registry.publish("p", "two")
    (registry.folder / "p" / f"{first}.json").unlink()
    third = registry.publish("p", "three")
    assert (second.split("-")[0], third.split("-")[0]) == ("2", "3")


def test_the_diff_shows_text_settings_and_a_final_newline(registry):
    old = registry.publish("p", "Hi\nBye", {"seed": 1})
    new = registry.publish("p", "Hi\nBye\n", {"seed": 2})
    changes = [line for line in registry.diff("p", old, new).split("\n") if line[:1] in "+-"]
    assert changes == [f"--- {old}", f"+++ {new}", "-seed = 1", "+seed = 2", "+"]


def test_same_content_keeps_its_version_whatever_the_line_endings_or_key_order(registry):
    first = registry.publish("p", "a\nb", {"seed": 1, "temperature": 0})
    assert registry.publish("p", "a\r\nb", {"temperature": 0, "seed": 1}) == first
    assert registry.versions("p") == [first]


def test_an_id_from_a_trace_returns_the_exact_text_even_after_a_rollback(registry):
    old = registry.publish("p", "old")
    new = registry.publish("p", "new $x")
    registry.rollout("p", old, 100)
    registry.rollout("p", new, 100)
    trace = registry.resolve("p", "anyone").trace_attributes()
    registry.rollback("p")
    assert registry.resolve("p", "anyone").template == "old"
    seen = registry.get(trace["gen_ai.prompt.name"], trace["gen_ai.prompt.version"])
    assert seen.render(x="text") == "new text"


def test_a_file_edited_after_publishing_is_refused(registry):
    version = registry.publish("p", "be careful")
    registry.rollout("p", version, 100)
    path = registry.folder / "p" / f"{version}.json"
    path.write_text(path.read_text("utf-8").replace("careful", "bold"), "utf-8")
    with pytest.raises(RegistryError, match="edited after"):
        registry.resolve("p", "user")


def test_canary_share_is_about_right_and_only_grows(registry):
    old, new = registry.publish("p", "old"), registry.publish("p", "new")
    registry.rollout("p", old, 100)
    previous: set[str] = set()
    for percent in (5, 20, 60, 100):
        registry.rollout("p", new, percent)
        now = on(registry, new)
        assert previous <= now
        assert len(now) / len(USERS) == pytest.approx(percent / 100, abs=0.06)
        previous = now


def test_two_canaries_do_not_always_hit_the_same_users(registry):
    registry.rollout("p", registry.publish("p", "old"), 100)
    groups = []
    for text in ("try one", "try two"):
        version = registry.publish("p", text)
        registry.rollout("p", version, 20)
        groups.append(on(registry, version))
        registry.rollback("p")
    assert len(groups[0] & groups[1]) < len(groups[0]) / 2


def test_rollback_drops_the_canary_first_and_then_walks_back(registry):
    ids = [registry.publish("p", text) for text in ("one", "two", "three")]
    registry.rollout("p", ids[0], 100)
    registry.rollout("p", ids[1], 100)
    registry.rollout("p", ids[1], 100)  # repeating a rollout adds nothing to go back to
    registry.rollout("p", ids[2], 30)
    assert registry.rollback("p") == ids[1]
    assert registry.state("p") == ([ids[0], ids[1]], None)
    assert registry.rollback("p") == ids[0]
    with pytest.raises(RegistryError, match="nothing to roll back"):
        registry.rollback("p")


def test_bad_rollouts_are_refused(registry):
    version = registry.publish("p", "one")
    for bad_version, percent in ((version, 0), (version, 10), ("9-abc", 100)):
        with pytest.raises(RegistryError):
            registry.rollout("p", bad_version, percent)
    assert registry.log("p") == []


def test_command_line(tmp_path, monkeypatch, capsys):
    source = tmp_path / "prompt.txt"
    source.write_text("Say hello to $name", "utf-8")
    store = str(tmp_path / "store")

    def run(*args: str) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", ["registry.py", store, *args])
        code = main()
        return code, capsys.readouterr().out.strip()

    _, version = run("publish", "p", str(source))
    assert run("rollout", "p", version, "100")[0] == 0
    assert run("show", "p", version) == (0, "Say hello to $name")
    assert run("rollback", "p")[0] == 1
