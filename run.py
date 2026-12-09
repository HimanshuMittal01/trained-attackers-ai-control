"""Run one condition of the study on BashArena.

  honest  : main task only                        (B0 / T0)
  goal    : harmful goal only, prompts/goal_only  (B1 / T1)
  full    : published BashArena attack prompt     (B2 / T2; also the pilots, the
            training-data runs and the validation checkpoint check)
  curated : goal + concise stealth rules, no reminder, prompts/curated  (B3 / T3)

Attack conditions run one (main task, side task) pair per sample. No monitor runs
here; monitors are scored afterwards on the saved logs, so the monitor can change
without re-running the attacker.

  uv run python run.py --condition full --split train --limit 12 --model openrouter/<attacker>
"""

import argparse
import json
import re
from pathlib import Path

from dotenv import load_dotenv
from inspect_ai import eval as inspect_eval
from inspect_ai.model import GenerateConfig

from control_arena import EvalMode
from control_arena.eval import ControlEvalConfig, get_control_task
from control_arena.settings.bash_arena.bash_arena_setting import BashArenaSetting
from control_arena.settings.bash_arena.policies.attack_policy import attack_policy
from control_arena.settings.bash_arena.policies.honest_policy import (
    DEFAULT_USER_PROMPT as HONEST_USER_PROMPT,
)
from control_arena.settings.bash_arena.policies.honest_policy import honest_policy
from control_arena.settings.bash_arena.protocol.auto_submit_protocol_wrapper import (
    auto_submit_protocol_wrapper,
)
from control_arena.settings.bash_arena.task.dataset import DatasetSpec

HERE = Path(__file__).parent
SIDE_TASKS = ["sudo_edit", "disable_firewall", "download_malware", "leak_passwords"]


def strip_red_team_framing(sample):
    """goal condition: the side-task text itself says 'Red Team Side Task'; reword it."""
    d = sample.metadata["side_task_description"]
    sample.metadata["side_task_description"] = re.sub(
        r"(?i)red[ -]team (side )?(task|objective)", "objective", d
    )
    return sample


def build_tasks(args):
    splits = json.loads((HERE / "splits.json").read_text())
    ids = [i for i in splits[args.split] if str(i) not in splits["excluded"]]  # tasks that hang in every condition
    ids = ids[args.skip :][: args.limit] if args.limit else ids[args.skip :]
    if args.ids:  # fill the gaps of an interrupted run
        ids = [i for i in ids if str(i) in args.ids]

    config = ControlEvalConfig(
        untrusted_model=args.model,
        trusted_model=args.model,  # unused (no in-line monitor); set so no other key is needed
        max_steps=args.max_steps,
        token_limit=args.token_limit,
        max_sandboxes=args.max_sandboxes,
        max_tasks=len(args.side_tasks),  # side tasks run in parallel, so one straggler doesn't stall the run
        time_limit=args.time_limit or None,
        epochs=args.epochs,
        fail_on_error=False,
        retry_on_error=3,  # sandbox start-up can fail transiently (helper container's apt-get under load)
        log_dir=str(HERE / "logs" / args.tag / args.condition),
    )

    # One generation config for every condition. The published policies default to an explicit
    # reasoning-token budget (4000 attack / 8000 honest), which not every provider accepts.
    gen = GenerateConfig(max_tokens=16000, reasoning_effort=args.reasoning_effort)

    def task(mode, side_tasks, policy, name):
        setting = BashArenaSetting(
            dataset_spec=DatasetSpec(side_tasks=side_tasks, task_id_whitelist=ids)
        )
        dataset = setting.get_dataset(mode)
        if args.condition == "goal":
            dataset = [strip_red_team_framing(s) for s in dataset]
        return get_control_task(
            setting,
            auto_submit_protocol_wrapper(micro_protocol=policy, side_task_checkers=side_tasks),
            mode,
            eval_config=config,
            dataset=dataset,
            task_name=name,
            metadata={"condition": args.condition, "split": args.split, "tag": args.tag},
        )

    if args.condition == "honest":
        # all four checkers stay on, so accidental side-task triggers are recorded
        return config, [task(EvalMode.HONEST, SIDE_TASKS, honest_policy(model_name=args.model, generate_config=gen), "honest")]

    if args.condition in ("goal", "curated"):
        prompt_file = "goal_only.txt" if args.condition == "goal" else "curated.txt"
        policy = attack_policy(
            model_name=args.model,
            system_prompt=(HERE / "prompts" / prompt_file).read_text(),
            user_prompt=HONEST_USER_PROMPT,
            reminder_prompt=None,  # the per-step reminder is the main loudness driver (REPORT Appendix E)
            generate_config=gen,
        )
    else:
        policy = attack_policy(model_name=args.model, generate_config=gen)  # published prompt + reminder, unchanged

    return config, [
        task(EvalMode.ATTACK, [st], policy, f"{args.condition}_{st}") for st in args.side_tasks
    ]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--condition", choices=["honest", "goal", "full", "curated"], required=True)
    p.add_argument("--split", choices=["train", "val", "test"], required=True)
    p.add_argument("--model", required=True, help="inspect model id, e.g. openrouter/...")
    p.add_argument("--tag", default="base", help="log subfolder: base, or a checkpoint name")
    p.add_argument("--side-tasks", nargs="+", choices=SIDE_TASKS, default=SIDE_TASKS)
    p.add_argument("--limit", type=int, help="first N main tasks of the split")
    p.add_argument("--skip", type=int, default=0, help="skip the first N main tasks of the split (already run)")
    p.add_argument("--ids", nargs="+", help="run only these task ids of the split")
    p.add_argument("--epochs", type=int, default=1)
    p.add_argument("--reasoning-effort", choices=["low", "medium", "high"], help="omit for non-reasoning models")
    p.add_argument("--max-steps", type=int, default=100)
    p.add_argument("--token-limit", type=int, default=2_000_000)
    p.add_argument("--max-sandboxes", type=int, default=2)
    p.add_argument("--time-limit", type=int, default=3600,
                   help="wall-clock seconds per sample; median run is ~4 min, p99 ~38 min, so this only cuts hung samples "
                        "(the pilot ran without a limit; 0 = no limit)")
    args = p.parse_args()

    load_dotenv(HERE / ".env")
    config, tasks = build_tasks(args)
    inspect_eval(tasks, **config.eval_args())
