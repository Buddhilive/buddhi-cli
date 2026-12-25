---
name: auto-research
description: Run fast, progressive experiments to map tunable parameters and their effects. Use when optimizing code, prompts, configs, or artifacts, or when research needs a hypothesis queue and trials.
---

# Auto Research

Optimize **learning per unit of time**. Start with one fast, revealing task, plan competing hypotheses, test them separately, combine winners, then expand coverage. The durable result is a **parameter-effect map** plus the best artifact. An experiment is a checkpoint, not a stop point.

## Workflow

1. **Recover research state.** Read the objective, user feedback, project instructions, and research records. Reconcile the handoff with actual artifacts and running jobs, and collect any pending attempt before starting another. Identify the incumbent artifact, active task, regression set, hypothesis queue, and remaining budget.

2. **Clarify success before experimenting.** Recover agreed criteria instead of asking the user to repeat them. If the evaluator, metric, baseline, or target improvement is unclear, ask focused questions and wait for answers. Inspect existing artifacts and propose concrete options. Continue until answers define a checkable criterion with evaluation scope, aggregation, and non-regression gates.

   Separate correctness gates from the optimization target. Specify whether the target is an absolute score, an absolute change, or a relative gain over a named baseline. `"Improve accuracy by 5%"` is ambiguous: from 60%, five percentage points means 65%, while 5% relative means 63%. Clarify units and direction, and record the formula when needed. Accept open-ended optimization only when the user asks for it.

   **Define the smallest useful loop.** Record mutable parameters, the fixed evaluator, and **one cheap task that exposes the target behavior**. Measure turnaround and strip unneeded setup, models, cases, and code from the inner loop. Use an architectural spike when uncertainty is architectural. Select benchmark tasks that support the intended claim instead of running every task upfront.

   Record the evaluation command, timeout, fix allowance, resource limits, promotion rule, and confirmation plan. Separate research spend from the runtime or cost under optimization. Stop clarifying only when the success criterion is clear and the next trial runs cheaply.

3. **Establish the active task baseline.** Run the unchanged artifact once, or reuse a compatible recorded result and traces. Check that the evaluator measures the intended outcome, using a failing control if detection is unproven. Keep the baseline fixed for this task, model, and harness. For noisy measurements, plan only the repeats needed to separate an effect, and save exact inputs and raw output.

4. **Plan a small hypothesis batch.** Before editing, list distinct explanations of the bottleneck and parameters or strategies to test them. Inspect failure traces and baseline behavior instead of guessing from aggregate scores. For each hypothesis, record:
   - Parameter or change and mechanism: why it might change the outcome.
   - Predicted observation, falsifying result, and cheapest discriminating test.
   - Fixed comparison parent, expected trial cost, and likely interactions.

   Rank by information gained per unit of time. Test alternatives one by one against the same parent so effects stay clear. Avoid exhaustive parameter grids. Keep the queue short and revise it after results.

5. **Test one hypothesis on the active task.** Keep the incumbent intact and isolate the candidate from unrelated work. Change one conceptual factor per trial, or attribute the result to the coupled bundle. Record candidate identity and prediction before running. Run cheap checks first, then the focused task, and save unique raw output. Missing results are unknown, not zero.

   Compare observation against prediction, including regressions and null results. Record `keep`, `discard`, `inconclusive`, or `invalid`, and update the map. Restore the parent between alternatives, and keep reproducible snapshots outside rollback scope. When a partial win looks promising, diagnose it and plan a targeted follow-up.

6. **Combine and promote.** Test compatible winners together against the strongest single candidate. Check interactions instead of assuming gains add, and drop one change at a time when attribution is unclear. A combination that loses to a simpler candidate cannot become the incumbent.

   Treat a focused win as provisional. Before promotion, test the candidate against solved tasks in the regression set using saved baselines and declared tolerances. Reject or fix regressions instead of hiding them in an average. Check noisy wins with all planned repeats, promote the incumbent, and update the parameter-effect map.

7. **Expand only after progress.** Once the active task meets its criterion and prior tasks stay green, add one task or a small batch probing a new failure mode. Establish missing baselines only for those tasks. If a new task fails, make it the active task and keep old tasks as regression checks. Avoid rerunning the full expanded suite while debugging that one failure.

   Reserve broad evaluation for expansion checkpoints and final confirmation. A single-task win cannot complete a broader objective.

8. **Replan from what you learned.** After a batch, a new failure, or several non-improving trials, update the map and pick the next informative batch. Change the mechanism or experiment design when evidence contradicts it. Revisit a rejected idea only with a new premise. Continue without asking after each experiment.

## Durable research record

Use the project format, and keep these views compact and linked to evidence:

- **Contract:** objective, evaluation rules, budgets, active task, regression set, and final validation scope. Version protocol changes without mixing incompatible scores.
- **Hypothesis queue:** planned batch, priorities, dependencies, predictions, and status (`tested`, `rejected`, `next`). Retire stale entries.
- **Parameter-effect map:** one row per parameter or strategy with tested range, quality/cost/runtime effect, task types, tradeoffs, interactions, confidence, evidence links, and uncertainty. Include harmful and null effects.
- **Attempt ledger:** hypothesis, parent/candidate identity, protocol version, task, command/config, metrics, gate results, resource use, verdict, and evidence paths.
- **Handoff:** incumbent, active task, pending job location, remaining budget, and the next concrete test with its reason. Update after each verdict.

## Evidence discipline

- Optimize the actual outcome. A smaller output or faster microbenchmark is diagnostic until end-to-end quality and cost gates pass. Never hardcode a task answer.
- Keep comparisons matched. Freeze candidates within a cohort, avoid resource contention, and never cherry-pick a baseline after seeing scores.
- Keep development and confirmation separate. Use untouched cases for generalization claims, and keep hidden evaluator inputs out of candidate work.
- Include failed trials and retries in research spend. Reconcile incomplete bills before claiming savings. Infrastructure failures count as neither wins nor candidate regressions.
- Report material findings immediately, because workflow order never delays disclosure.

## Stopping

Continue within session limits until the target passes validation, the user stops work, budget runs out, or an external blocker stops progress. A plateau calls for replanning, not an invented claim of optimality. Preserve research state across continuations.

At a stopping boundary, leave the incumbent recoverable and list pending jobs. Deliver the parameter-effect map, baseline versus best results, coverage and limitations, budget used, stop reason, and next experiment if unfinished.
