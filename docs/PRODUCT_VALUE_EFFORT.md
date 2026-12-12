# Paired product-value effort metrics

Extend the existing `python -m evals.product_value` three-arm comparison:
control (no OWG), raw OWG evidence and goal-oriented OWG evidence. No new
benchmark runner or model calls are introduced. Success, consequential
wrong-action rates and paired uncertainty remain the primary outcomes.

Before collecting an episode, agree on the task, acceptance criteria, frozen
source state, model/configuration, tool access, budget, and independent blinded
review process. Run each arm in a fresh session with no cross-arm information.
Record actual transport traces and outcomes outside the scorer. Define an
agent step as a trace-backed external tool invocation attempt (including failed
calls and retries, not hidden reasoning). Define a correction as an explicit
human intervention redirecting a material mistake; ordinary approvals are not
corrections. Fix these definitions before running the cohort.

Each independently reviewed record may now contain:

    "execution_effort": {"steps": 12, "corrections": 2}

inside `independent_review`. If collected, both fields must be present in every
arm and episode. Missing counts cannot be imputed as zero. Existing reviewed
records without effort data continue to work and report `not_collected`.

The report includes medians, median paired differences and lower/equal/higher
pair counts for each comparison. It also reports these values separately for
pairs where both arms succeeded without a consequential wrong action. That
subset is selected after outcomes are observed and is descriptive only.
An unsuccessful agent taking fewer steps is not a product improvement.

Do not advertise a numerical improvement based on synthetic fixtures, record
shape, or scorer output alone. A headline needs real reviewed observations,
independently retained evidence, an adequate paired cohort, uncertainty,
explicit safety results and transparent exclusions. Existing product-value
gate behavior is unchanged by the optional effort metrics.
