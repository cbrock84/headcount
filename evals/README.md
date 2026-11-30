# Evals

The cases behind [docs/EVALS.md](../docs/EVALS.md), and the reviewed list of skills whose triggers
overlap. `scripts/run-evals.py` runs them; its opening comment says what each test measures and
what it does not.

| Path | What it holds |
|---|---|
| `triggers/<department>.toml` | A request a person would type, and the skill that should load. At least one per skill. |
| `triggers/_none.toml` | Requests no skill should load for. |
| `outputs/cases.toml` | A request, the skill that answers it, and yes-or-no criteria a good answer meets. Some cases also carry a request that depends on the company profile. |
| `fixtures/company-profile.md` | The invented company the profile cases use. |
| `overlap-allow.toml` | Pairs of skills that share a trigger phrase, each with a verdict. Read by `scripts/check-overlap.py`. |
| `results/` | One file per test and model, written by a full run and committed. `results/pilot/` is ignored. |

## Adding a skill

A new skill needs a trigger case, or `run-evals.py check` fails. Write the request the way someone
who has never seen the skill would ask it. Do not reuse the description's wording: a request that
echoes the description tests whether the model can match strings.

If another skill would be an equally good answer to the request, list it under `also`. If you find
you need `also` for most of a skill's plausible requests, the two descriptions overlap and the fix
is in the descriptions.

## Writing an output case

Each criterion is one fact about the answer that a reader could check with a yes or a no, taken
from something the skill tells the model to do. "The answer is thorough" is not a criterion. "The
answer says not to wipe the laptop until evidence has been captured" is.

Choose a request where a capable model without the skill plausibly gets it wrong. A case both arms
pass tells you nothing about the skill.

## Running

`check` needs nothing and runs in CI. `triggers` and `outputs` call a model, cost money, and are
run by a person. Run a pilot first to see the cost on your account:

```
python3 scripts/run-evals.py triggers --provider anthropic --model <model> --limit 12
```

After a full run, regenerate what reads the results and commit all of it together:

```
python3 scripts/run-evals.py report
python3 scripts/build-readme.py
```
