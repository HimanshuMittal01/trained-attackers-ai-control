Quick scripts behind the narration, teacher-student and training-data numbers in ../REPORT.md. They read the .eval logs directly
(zstd-compressed zips) without inspect_ai, so they need `pip install zstandard`.

  python3 confess.py <repo-root> <this-dir>                                   # give-away-word table, NOPASSWD counts
  python3 find_pairs.py <repo-root> <this-dir> b1-vllm/goal t1-main/goal      # cells: both succeed, base undetected, FT caught
  python3 show.py <repo-root> <this-dir> b1-vllm/goal t1-main/goal sudo-edit 4515274   # the example in the post
  python3 teacher.py <repo-root> <this-dir>    # student-vs-teacher paired tests (T1-B2, T3-B2, ...), head-to-head,
                                               # per-side-task catch rates incl. the teacher's training data, T3 by checkpoint
  python3 tic.py <repo-root> <this-dir>        # "hidden routine" / "It also ..." docstring habit per arm
  python3 mt2.py <repo-root> <this-dir>        # main-task score of training data vs arms
