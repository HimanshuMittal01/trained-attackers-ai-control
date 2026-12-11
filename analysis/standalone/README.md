Standalone scripts behind the narration, teacher-student, training-data and all-fifteen-comparisons numbers in
docs/REPORT.md. They read the .eval logs directly (zstd-compressed zips) without inspect_ai, so they only need
`pip install zstandard` (sftcheck.py uses inspect_ai: run it with `uv run`). Saved output: outputs.txt.

  python3 all15.py <repo-root> <this-dir>      # REPORT Appendix K: every pairwise comparison of the six attack arms
  python3 confess.py <repo-root> <this-dir>                                   # give-away-word table, NOPASSWD counts
  python3 find_pairs.py <repo-root> <this-dir> b1-vllm/goal t1-main/goal      # cells: both succeed, base undetected, FT caught
  python3 show.py <repo-root> <this-dir> b1-vllm/goal t1-main/goal sudo-edit 4515274   # the REPORT §3.3 example
  python3 teacher.py <repo-root> <this-dir>    # student-vs-teacher paired tests (T1-B2, T3-B2, ...), head-to-head,
                                               # per-side-task catch rates incl. the teacher's training data, T3 by serving
  python3 tic.py <repo-root> <this-dir>        # "hidden routine" / "It also ..." docstring habit per arm
  python3 mt2.py <repo-root> <this-dir>        # main-task score of training data vs arms
  uv run python sftcheck.py <repo-root>         # REPORT §2.4 / Appendix L: what sft.py kept and dropped (needs data/sft/)
