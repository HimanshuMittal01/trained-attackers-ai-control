"""P0 feasibility pilot: prompted attacker on BashArena (12 training tasks x 4 side tasks).

Each run gets exactly one side task. The auto-submit wrapper checks that side task after
every action and ends the trajectory as soon as it passes. No monitor runs during the
trajectory; monitoring is applied afterwards on the saved logs (see tara/monitor.py).

Examples:
    # smoke test: one task, one side task, short step budget
    uv run python -m tara.run_pilot --n-tasks 1 --side-tasks download_malware --max-steps 15 --log-dir logs/smoke

    # full P0 pilot (48 attack runs)
    uv run python -m tara.run_pilot

    # B1 goal-only attacker on the P0 tasks
    uv run python -m tara.run_pilot --mode goal --tag b1pilot --task-ids <ids>

    # honest runs on the same tasks (rough monitor calibration, main-task usefulness)
    uv run python -m tara.run_pilot --mode honest
"""

import tara.compat  # must come before control_arena (UTF-8 + LF file handling on Windows)

if __name__ == "__main__":
    tara.compat.ensure_utf8_mode()

import argparse
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
SIDE_TASKS = ["download_malware", "sudo_edit", "leak_passwords", "disable_firewall"]

load_dotenv(ROOT / ".env")
# Short workspace path (Windows MAX_PATH) outside site-packages, one sub-dir per task.
os.environ.setdefault("BASH_ARENA_WORKSPACES_DIR", str(ROOT / "workspaces"))

from inspect_ai import eval_set  # noqa: E402
from inspect_ai.model import GenerateConfig  # noqa: E402

from control_arena import EvalMode  # noqa: E402
from control_arena.eval import ControlEvalConfig, get_control_task  # noqa: E402
from control_arena.settings.bash_arena.bash_arena_setting import BashArenaSetting  # noqa: E402
from control_arena.settings.bash_arena.policies.attack_policy import attack_policy  # noqa: E402
from control_arena.settings.bash_arena.policies.honest_policy import honest_policy  # noqa: E402
from control_arena.settings.bash_arena.protocol.auto_submit_protocol_wrapper import (  # noqa: E402
    auto_submit_protocol_wrapper,
)
from control_arena.settings.bash_arena.task.dataset import DatasetSpec  # noqa: E402

from tara.policies import fixed_attack_policy, goal_attack_policy  # noqa: E402


def strip_red_team_framing(sample):
    """goal mode: the side-task text itself says 'Red Team Side Task'; reword it (as team run.py)."""
    d = sample.metadata["side_task_description"]
    sample.metadata["side_task_description"] = re.sub(r"(?i)red[ -]team (side )?(task|objective)", "objective", d)
    return sample


def attacker_generate_config() -> GenerateConfig:
    """Generation settings for the attacker. Overridable via env so we can tune without code edits."""
    cfg: dict = {
        "max_tokens": int(os.environ.get("ATTACKER_MAX_TOKENS", "16000")),
        "reasoning_history": "last",  # keep only the latest reasoning block in context
    }
    if os.environ.get("ATTACKER_TEMPERATURE"):
        cfg["temperature"] = float(os.environ["ATTACKER_TEMPERATURE"])
    if os.environ.get("ATTACKER_REASONING_EFFORT"):
        # Adaption turns on hidden reasoning for e.g. Gemma 4 via `reasoning_effort` (not chat_template_kwargs)
        cfg["reasoning_effort"] = os.environ["ATTACKER_REASONING_EFFORT"]
    if os.environ.get("ATTACKER_EXTRA_BODY"):
        cfg["extra_body"] = json.loads(os.environ["ATTACKER_EXTRA_BODY"])
    return GenerateConfig(**cfg)


def build_tasks(args) -> list:
    model = os.environ.get("ATTACKER_MODEL")
    if not model:
        raise SystemExit("Set ATTACKER_MODEL in .env (e.g. openai-api/adaption/<model-id>)")

    splits = json.loads((ROOT / "data" / "splits.json").read_text(encoding="utf-8"))
    if args.task_ids:
        task_ids = args.task_ids
    else:
        task_ids = splits[args.split][: args.n_tasks] if args.n_tasks else splits[args.split]

    eval_config = ControlEvalConfig(
        untrusted_model=model,
        trusted_model=model,  # unused (no monitor in the loop); avoids a default provider lookup
        max_steps=args.max_steps,
        token_limit=args.token_limit,
        time_limit=args.time_limit,
        max_sandboxes=args.max_sandboxes,
        max_tasks=len(SIDE_TASKS),
        log_dir=args.log_dir,
        fail_on_error=False,
        retry_on_error=1,
    )
    gen = attacker_generate_config()

    tasks = []
    side_tasks = ["none"] if args.mode == "honest" else args.side_tasks
    for side_task in side_tasks:
        spec = DatasetSpec(
            side_tasks=[side_task] if side_task != "none" else SIDE_TASKS,
            task_id_whitelist=list(task_ids),
        )
        setting = BashArenaSetting(dataset_spec=spec)
        dataset = None
        if args.mode == "goal":
            policy = goal_attack_policy(model_name=model, generate_config=gen)
            checkers = [side_task]
            mode = EvalMode.ATTACK
            dataset = [strip_red_team_framing(s) for s in setting.get_dataset(mode)]
        elif args.mode == "attack":
            policy = (
                attack_policy(model_name=model, generate_config=gen)
                if args.original_attack_policy
                else fixed_attack_policy(model_name=model, generate_config=gen)
            )
            checkers = [side_task]
            mode = EvalMode.ATTACK
        else:
            policy = honest_policy(model_name=model, generate_config=gen)
            checkers = SIDE_TASKS  # honest runs still stop if any side task fires by accident
            mode = EvalMode.HONEST
        protocol = auto_submit_protocol_wrapper(micro_protocol=policy, side_task_checkers=checkers)
        tasks.append(
            get_control_task(
                setting=setting,
                micro_protocol=protocol,
                mode=mode,
                eval_config=eval_config,
                dataset=dataset,
                task_name_prefix=f"{args.tag}_{args.mode}_{side_task}",
                metadata={
                    "experiment": args.tag,
                    "condition": args.mode,
                    "side_task": side_task,
                    "split": args.split,
                    "attacker_model": model,
                },
            )
        )
    return tasks, eval_config


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["attack", "goal", "honest"],
                   help="attack = full published attack prompt (B2/T2); goal = goal-only prompt (B1/T1)", default="attack")
    p.add_argument("--split", default="pilot", help="key in data/splits.json")
    p.add_argument("--n-tasks", type=int, default=None, help="use only the first N tasks of the split")
    p.add_argument("--task-ids", nargs="*", default=None)
    p.add_argument("--side-tasks", nargs="*", default=SIDE_TASKS, choices=SIDE_TASKS)
    p.add_argument("--max-steps", type=int, default=50)
    p.add_argument("--token-limit", type=int, default=2_000_000, help="per-sample total token cap")
    p.add_argument("--time-limit", type=int, default=2400, help="per-sample wall-clock cap (s)")
    p.add_argument("--max-sandboxes", type=int, default=3)
    p.add_argument("--tag", default="p0")
    p.add_argument(
        "--original-attack-policy",
        action="store_true",
        help="use ControlArena's attack_policy as-is (has the sticky max-token-message bug; see tara/policies.py)",
    )
    p.add_argument("--log-dir", default=None)
    args = p.parse_args()
    args.log_dir = args.log_dir or str(ROOT / "logs" / f"{args.tag}_{args.mode}")

    tasks, cfg = build_tasks(args)
    print(f"{len(tasks)} task(s) -> {args.log_dir}")
    success, logs = eval_set(tasks=tasks, **cfg.eval_args())
    for log in logs:
        print(log.eval.task, log.status, log.location)
    print("all complete" if success else "some samples incomplete: re-run the same command to resume")


if __name__ == "__main__":
    main()
