# The eight agents

Five are LangGraph workflow agents. Three are deterministic intelligence agents. All eight are
registered in the same registry and visible through the same configuration, runs, and execution
history.

## Workflow agents (LangGraph, seven-node graph)

Each workflow agent run is a seven-node state graph: load_context, analyze, decide,
approval_gate, execute, verify, finalize. Runs are persistent and traceable, with an in-memory
checkpointer and a database resume fallback.

1. **Product Research.** Discovers and evaluates opportunities from stored listings, orders,
   reviews, mappings, and profit calculations. Trend, demand, competition, supplier matching,
   profitability, and risk, with explainable ranking and research history.
2. **Competitor Intelligence.** Tracks competitor listings from permitted public data only:
   prices, availability, listing comparison, change detection, alerts, historical reports.
   Review monitoring is recorded as unavailable because no provider returns review data.
3. **Listing Optimization.** Analyzes listing quality, suggests titles, descriptions, keywords,
   and attributes, scores completeness, prepares drafts, and publishes only after approval.
   No adapter supports publishing yet, so approved attempts are recorded as not supported.
4. **Customer Support.** Classifies stored customer messages, retrieves customer and order
   context, drafts replies from templates, and escalates sensitive cases. Sending needs human
   approval, and no adapter supports sending yet.
5. **Order Operations.** Monitors orders for payment issues, fulfilment problems, tracking
   failures, late shipments, supplier stock issues, and cancellation requests. It classifies
   exceptions, recommends resolutions, and executes only approved actions, then verifies them.

## Deterministic agents (Phase 3 intelligence modules)

6. **Inventory Intelligence.** Levels, velocity from the last 30 days of orders, days of
   inventory, stockout and overstock alerts, reorder recommendations.
7. **Profit Intelligence.** Deterministic profit formula only. Gross profit, net contribution,
   margin and ROI in basis points, break-even price. Inputs, assumptions, and formula version
   are stored on every calculation. A language model never produces a profit figure.
8. **Supplier Intelligence.** Price and availability history, change alerts, reliability scoring
   over 90 days with a 5 record minimum, alternative supplier matching by GTIN, SKU, or title.

## Model

Until an LLM key is configured, workflow agents run on a deterministic stub provider through
LiteLLM model routing. Token counts from stub runs are labelled as stub counts. No live model
call has been made.
