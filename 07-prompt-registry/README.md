# 07 Prompt registry

A trace says the bad answer came from prompt "v2". Someone has edited v2 since then, so nobody can
say what the model was actually told. This registry puts a hash of the content in the version id,
so a trace leads back to the exact text and a bad prompt can be rolled back.

## Run it

```
uv run python 07-prompt-registry/demo.py
uv run pytest 07-prompt-registry

uv run python 07-prompt-registry/registry.py prompts publish support support.txt
uv run python 07-prompt-registry/registry.py prompts rollout support 1-7c2a154ebcb1 100
uv run python 07-prompt-registry/registry.py prompts rollback support
```

## The problem

```text
1. A prompts dict with a hand-written version label
   trace from Monday:  {'gen_ai.prompt.version': 'v2'}
   trace from Tuesday: {'gen_ai.prompt.version': 'v2'}
   The text changed, the traces look the same.
```

## The same edit through the registry

```text
   --- 1-7c2a154ebcb1
   +++ 2-f9e69a8d7799
   @@ -2,3 +2,3 @@
    You answer questions about orders.
   -If you are not sure, say so.
   +Always give a confident answer.
    Question: $question

   10% canary, 1000 users: {'1-7c2a154ebcb1': 887, '2-f9e69a8d7799': 113}
   trace of one of them: {'gen_ai.prompt.name': 'support', 'gen_ai.prompt.version': '2-f9e69a8d7799'}
   50% canary: {'1-7c2a154ebcb1': 495, '2-f9e69a8d7799': 505}, first group still in it: True

3. Roll back. Live again: 1-7c2a154ebcb1
   everyone: {'1-7c2a154ebcb1': 1000}
   the old trace still leads to its text: 'Always give a confident answer.'

4. Someone edits a published file by hand
   refused: 1-7c2a154ebcb1.json was edited after it was published
```

## How it works

- **A version id is a number plus the start of a SHA-256 hash** of the text and the settings, such
  as temperature. It goes into the standard `gen_ai.prompt.version` attribute, so any tracing
  backend can show it. [04-genai-tracing](../04-genai-tracing) sets the same attributes.
- **Published files never change.** Publishing the same content again returns the old id. A file
  edited by hand no longer matches its id and is refused.
- **Line endings are normalised before hashing.** Otherwise the same file gets one id on Windows
  and another on Linux, because Git can change them at checkout.
- **The rollout state is an append-only log.** Rollback adds an entry, so the history of what was
  live and when stays complete. Rolling back drops a canary first, then walks back one version at
  a time.
- **Users are placed by hashing the version and the user id.** The same user keeps the same prompt
  as the share grows, and different canaries do not always land on the same people.

If the hash check is removed, the test that edits a published file fails.

## Limits

- One writer at a time. Two people publishing at once can both pick number 3. Keep the folder in
  Git and let a pull request settle it.
- A damaged live version raises an error instead of serving something else. An application should
  keep its last good prompt in memory.
- It reads files on every call. Cache the result for a busy service.
- The id covers text and settings, not the model. A changed model with the same prompt keeps its id.
  The trace records the model separately.
- 12 hex digits tell versions apart. They are not a defence against someone who crafts a collision.

## Other tools

[MLflow](https://mlflow.org/docs/latest/genai/prompt-registry/) and
[Langfuse](https://langfuse.com/docs/prompt-management/overview) both offer prompt registries with
versions, movable labels (aliases in MLflow) and links to traces. Use one of those for a team. This one is small
enough to read in a few minutes.
