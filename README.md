# RattleStack Contract Diff

See which [Rattle](https://github.com/anthropics/rattle) contracts a pull request changes. The Action writes a line-numbered diff to the GitHub Actions job summary. It runs locally with Git, Bash and Python 3.11+.

```diff
--- packet.rt
+++ packet.rt
@@ reserve modified (requires) @@
-    3  requires room { used + extra ≤ 16 }
+    3  requires room { used + extra ≤ 15 }
```

Here, a caller with 15 slots in use can no longer reserve one more. The implementation can stay exactly the same.

## Add it to a pull request

Save this workflow as `.github/workflows/contracts.yml` in the repository you want to review.

```yaml
name: Review Rattle contracts
on: pull_request

permissions:
  contents: read

jobs:
  contracts:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: rattle-stack/contract-diff@v1.0.0
```

Open the workflow run’s **Summary** tab to see **Rattle contract changes**. Checkout needs read access. The review step needs no token, secrets, write permissions, compiler or package installation. It reads Git objects and runs the reader bundled with the Action.

## Choose when the check fails

The default reports changes for review. To make a contract change or an unreadable `.rt` file fail the step, add `with` to the last step.

```yaml
      - uses: rattle-stack/contract-diff@v1.0.0
        with:
          fail-on-change: 'true'
```

| Input | Default | Meaning |
| --- | --- | --- |
| `base` | Pull request base SHA | Commit or Git ref used to find the common ancestor |
| `head` | Pull request head SHA | Commit or Git ref to review |
| `fail-on-change` | `'false'` | Set to `'true'` to require a clean, fully readable diff |

The comparison starts at the merge base and ends at `head`, so later changes on the base branch stay out of the report. Keep `fetch-depth: 0` so the checkout includes the history. Missing commits, unrelated histories and invalid settings fail the step in either mode.

For a workflow triggered by `push`, supply both commits explicitly. This example skips branch creation and deletion, where one endpoint is absent.

```yaml
      - uses: rattle-stack/contract-diff@v1.0.0
        if: ${{ !github.event.created && !github.event.deleted }}
        with:
          base: ${{ github.event.before }}
          head: ${{ github.sha }}
```

## What the report covers

The reader compares changed `.rt` files, including signatures, contract clauses, totality attributes, types, traits, imports and macros. It follows Git renames, ignores implementation-only edits and lists files it could not parse. Long declarations show an excerpt near the first changed line.

This is a syntactic review. A clean summary cannot establish compatibility or proof success. Contracts inside function bodies, including closures and nested functions, are outside the comparison. Run your Rattle build separately to check proofs.

## Test locally

From this checkout, run `python3 -B -m unittest discover -s tests -v`. The suite creates a small Git history in the system temporary directory and leaves your checkout untouched.

[Apache License 2.0](LICENSE) · [Source attribution](NOTICE)
