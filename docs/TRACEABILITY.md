# ECW — Traceability matrix

One row per requirement in spec §2–§15. IDs are `REQ-<section>-<n>` in the order the spec states them; the spec's own IDs (V1–V12, D01–D18, T1–T9, R1–R9, P1–P14, S1–S17, E1–E14) are kept. Tasks are in `docs/PLAN.md`. `scripts/check_traceability.py` (M0-T08) verifies this file against the plan and the test tree.

**Status values:** `planned` → `in progress` → `passing`; `manual` (checked by the release checklist); `deferred` (v2, not built).

**Test paths** are relative to `tests/` unless they start with `frontend/`.

| REQ ID | § | Requirement | Rel | Task(s) | Test ID(s) | Test file::function | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| REQ-2-01 | 2 | Persistent Expert-mode toggle in the top bar; switching never discards state | v1 | M9-T20 | §14.6 expert toggle | e2e/test_modes.py::test_expert_toggle_preserves_state | planned |
| REQ-2-02 | 2 | Guided: linear stepper Load → … → Report; expert: free navigation | v1 | M9-T20 | — | e2e/test_modes.py::test_guided_stepper_is_linear | planned |
| REQ-2-03 | 2 | Guided: explanation panels expanded; expert: ⓘ icons with one-line hover | v1 | M9-T19 | — | e2e/test_drawer.py::test_explanations_by_mode | planned |
| REQ-2-04 | 2 | Guided: three criterion presets; expert: all criteria + cost matrix | v1 | M9-T12 | — | e2e/test_criterion_picker.py::test_presets_by_mode | planned |
| REQ-2-05 | 2 | Guided: visual bar, stratified random; expert adds grouped and k-fold | v1 | M9-T14 | — | e2e/test_split_screen.py::test_modes_offered | planned |
| REQ-2-06 | 2 | Guided: logistic regression and depth-2 tree with defaults; expert: all families and settings | v1 | M9-T15 | — | e2e/test_combine_setup.py::test_families_by_mode | planned |
| REQ-2-07 | 2 | Guided: point estimates + CI band; expert adds DeLong tests, bootstrap settings, pAUC range | v1 | M9-T13, M9-T20 | — | e2e/test_stability_panel.py::test_expert_statistics_controls | planned |
| REQ-2-08 | 2 | Guided: warnings block until acknowledged; expert: non-blocking badges | v1 | M9-T20, M9-T06 | — | e2e/test_modes.py::test_warnings_block_in_guided | in progress |
| REQ-3-01 | 3 | One installable package, started with `ecw serve`, opens the browser at 127.0.0.1 | v1 | M8-T16, M12-T07 | — | api/test_cli_serve.py::test_serve_subprocess_binds_loopback_only | in progress |
| REQ-3-02 | 3 | Docker image as alternative packaging | v2 | — (N07) | — | — | deferred |
| REQ-3-03 | 3 | Backend: Python 3.11+, FastAPI | v1 | M0-T01, M8-T01 | — | unit/test_package.py::test_requires_python_311 | passing |
| REQ-3-04 | 3 | Engine `ecw.core` is pure Python with no web dependencies | v1 | M0-T04 | — | unit/test_import_boundaries.py::test_core_has_no_web_imports | passing |
| REQ-3-05 | 3 | React + TypeScript; all JS, CSS and fonts shipped in the package, no CDN | v1 | M0-T09, M9-T01 | — | security/test_static_assets.py::test_built_assets_have_no_external_urls | passing |
| REQ-3-06 | 3 | Report: Jinja2 HTML → PDF via a bundled headless renderer, offline | v1 | M10-T01, M10-T06 | — | report/test_pdf_renderer.py::test_renderer_makes_no_outbound_connection | planned |
| REQ-3-07 | 3 | Sessions in `~/.ecw/sessions/<id>/` with session JSON and input copy or hash | v1 | M8-T02 | — | api/test_session_store.py::test_create_layout | passing |
| REQ-3-08 | 3 | Server binds 127.0.0.1 only and refuses non-loopback connections | v1 | M8-T01 | — | api/test_security.py::test_non_loopback_client_is_rejected | passing |
| REQ-3-09 | 3 | Content-Security-Policy forbids external origins | v1 | M8-T01 | — | api/test_security.py::test_csp_on_every_response | passing |
| REQ-3-10 | 3 | A CI test asserts zero outbound requests during an end-to-end run | v1 | M0-T05, M12-T06 | §14.1 Security | security/test_no_outbound.py::test_full_path_has_no_outbound | in progress |
| REQ-3-11 | 3 | Uploads processed in memory or the session folder; no temp files elsewhere | v1 | M8-T04 | — | api/test_dataset.py::test_upload_creates_no_file_outside_home | passing |
| REQ-3-12 | 3 | No telemetry, no update checks | v1 | M0-T05, M12-T06 | — | security/test_no_outbound.py::test_no_update_or_telemetry_urls | in progress |
| REQ-3-13 | 3 | JSON endpoints `/dataset`, `/profile`, `/roc`, `/threshold`, `/split`, `/model/fit`, `/model/evaluate`, `/report` as thin wrappers over the engine | v1 | M8-T04, M8-T05, M8-T06, M8-T07, M8-T08, M8-T09, M10-T09 | — | api/test_roc.py::test_roc_equals_core | in progress |
| REQ-3-14 | 3 | All endpoints deterministic given the session seed | v1 | M8-T15 | P11 | api/test_determinism.py::test_two_fresh_processes_give_identical_bodies | passing |
| REQ-4-01 | 4 | CSV/TSV with auto-detected delimiter and encoding | v1 | M2-T01 | E11 | unit/io/test_csv.py::test_delimiter_encoding_matrix | passing |
| REQ-4-02 | 4 | Excel `.xlsx`/`.xls`; sheet picker if more than one sheet | v1 | M2-T02 | E10 | unit/io/test_excel.py::test_list_sheets | passing |
| REQ-4-03 | 4 | One header row, one event per row | v1 | M2-T01 | V1 | unit/io/test_csv.py::test_header_only_or_one_column_is_V1_error | passing |
| REQ-4-04 | 4 | Mapping screen pre-filled by inference and confirmed by the user | v1 | M2-T05, M8-T04, M9-T06 | — | e2e/test_load_map.py::test_upload_csv_shows_preview_and_mapping | passing |
| REQ-4-05 | 4 | Label: column with exactly two distinct values, by name or the only one | v1 | M2-T05 | — | unit/test_mapping.py::test_label_inference_by_name | passing |
| REQ-4-06 | 4 | Positive value from `true/1/yes/T/pos`; user can swap | v1 | M2-T05 | — | unit/test_mapping.py::test_swap_positive | passing |
| REQ-4-07 | 4 | Feature: numeric column, ≥ 95% parseable as float | v1 | M2-T04 | — | unit/test_typing.py::test_numeric_at_95_percent | passing |
| REQ-4-08 | 4 | Group ID role, optional, user-assigned | v1 | M2-T05 | — | unit/test_mapping.py::test_optional_roles_not_inferred | passing |
| REQ-4-09 | 4 | Time/order role, optional | v1 | M2-T05 | — | unit/test_mapping.py::test_optional_roles_not_inferred | passing |
| REQ-4-10 | 4 | Metadata role, optional | v1 | M2-T05 | — | unit/test_mapping.py::test_optional_roles_not_inferred | passing |
| REQ-4-11 | 4 | Everything else is ignored | v1 | M2-T05 | — | unit/test_mapping.py::test_other_columns_ignored | passing |
| REQ-4-12 | 4 | Each rule yields an error (blocks analysis) or a warning (acknowledged once) | v1 | M2-T06, M8-T04, M9-T06 | — | unit/validate/test_errors.py::test_finding_model | passing |
| V1 | 4 | File parses; header present; ≥ 2 columns (error) | v1 | M2-T01, M2-T06 | V1 | unit/io/test_csv.py::test_header_only_or_one_column_is_V1_error | passing |
| V2 | 4 | Label has exactly 2 values after trim and case-fold (error; values and counts listed) | v1 | M2-T06 | V2, E2, E3 | unit/validate/test_errors.py::test_v2_three_values_lists_counts | passing |
| V3 | 4 | Each class ≥ 10 rows (error), warning below 30 | v1 | M2-T06 | V3, E7 | unit/validate/test_errors.py::test_v3_boundaries | passing |
| V4 | 4 | Missing label: rows dropped, count reported | v1 | M2-T07 | V4 | unit/validate/test_missing.py::test_v4_rows_dropped | passing |
| V5 | 4 | Missing feature value: per-feature policy (exclude / impute median / drop row) | v1 | M2-T07 | V5 | unit/validate/test_missing.py::test_v5_policy_exclude_is_per_feature | passing |
| V6 | 4 | Infinite values: missing unless clipped | v1 | M2-T08 | V6 | unit/validate/test_values.py::test_v6_inf | passing |
| V7 | 4 | Sentinel values (> 5% at the extreme): user confirms | v1 | M2-T08 | V7 | unit/validate/test_values.py::test_v7_sentinel | passing |
| V8 | 4 | Non-numeric strings in a numeric column: missing, first 5 shown | v1 | M2-T04, M2-T08 | V8 | unit/validate/test_values.py::test_v8_strings | passing |
| V9 | 4 | Constant / near-constant feature (> 99%): excluded from ranking, kept visible | v1 | M2-T09 | V9, E4 | unit/validate/test_constant_dup.py::test_v9_boundaries | passing |
| V10 | 4 | Duplicate rows: kept, count reported | v1 | M2-T09 | V10 | unit/validate/test_constant_dup.py::test_v10_count | passing |
| V11 | 4 | Class imbalance (minority < 5%): info; PR curve promoted | v1 | M2-T10 | V11 | unit/validate/test_info.py::test_v11_boundary | passing |
| V12 | 4 | Highly correlated features (> 0.95): pairs listed; collinearity warning in linear models | v1 | M2-T10, M6-T07 | V12 | unit/validate/test_info.py::test_v12_pairs | passing |
| REQ-4-13 | 4 | Profile summary bar: rows, features, class counts and ratio, missing total | v1 | M2-T12, M9-T07 | — | unit/test_profile.py::test_summary | passing |
| REQ-4-14 | 4 | Per-feature table: min, max, mean, median, std, missing %, unique, AUC, KS; default sort AUC | v1 | M2-T12, M3-T22, M9-T07 | — | unit/test_profile.py::test_feature_table_vs_numpy | passing |
| REQ-4-15 | 4 | Class-conditional histograms (shared bins), optional KDE, box plot per class | v1 | M2-T13, M9-T07 | — | unit/test_distributions.py::test_shared_bins | passing |
| REQ-4-16 | 4 | Clustered Spearman correlation heatmap | v1 | M2-T14, M9-T07 | — | unit/test_correlation.py::test_matrix_vs_scipy_without_missing | passing |
| REQ-4-17 | 4 | Handling choices V5–V8 recorded in the session and printed in the report | v1 | M2-T11, M9-T06, M10-T06 | — | unit/test_handling_choices.py::test_summary_lists_choices | in progress |
| REQ-5-01 | 5 | Moving the threshold updates every linked view in under 100 ms | v1 | M8-T07, M9-T25 | §14.6 linked state | e2e/test_linked_state.py::test_all_views_update_within_100ms | in progress |
| REQ-5.1-01 | 5.1 | Upper threshold: positive if x ≥ t | v1 | M3-T10 | — | unit/test_rules.py::test_upper | passing |
| REQ-5.1-02 | 5.1 | Lower threshold: positive if x ≤ t | v1 | M3-T10 | — | unit/test_rules.py::test_lower | passing |
| REQ-5.1-03 | 5.1 | Band (inside): a ≤ x ≤ b | v1 | M3-T10 | — | unit/test_rules.py::test_band_inside | passing |
| REQ-5.1-04 | 5.1 | Band (outside): x < a or x > b | v1 | M3-T10 | — | unit/test_rules.py::test_band_outside | passing |
| REQ-5.1-05 | 5.1 | Direction auto-switches to x ≤ t when AUC < 0.5, with a badge | v1 | M3-T09 | S6 | unit/test_direction.py::test_d03_lower | passing |
| REQ-5.1-06 | 5.1 | The user can lock a direction | v1 | M3-T09 | — | unit/test_direction.py::test_lock | passing |
| REQ-5.1-07 | 5.1 | Ranking uses direction-corrected AUC and labels it | v1 | M3-T09, M3-T20 | — | unit/test_ranking.py::test_d02_order | passing |
| REQ-5.1-08 | 5.1 | Band candidates: unique values, or 200 quantiles above 2,000 unique | v1 | M3-T11 | — | unit/test_band.py::test_candidate_edges | passing |
| REQ-5.1-09 | 5.1 | Band ROC is the upper Pareto front of all (a, b) points | v1 | M3-T11 | S7 | unit/test_band.py::test_front_equals_bruteforce | passing |
| REQ-5.1-10 | 5.1 | UI states that bands overfit more easily; bands are confirmed on validation | v1 | M5-T10, M9-T09 | — | e2e/test_distribution.py::test_band_form_two_lines_and_note | passing |
| REQ-5.2-01 | 5.2 | Thresholds at midpoints between unique values; rule reported exactly | v1 | M3-T01, M3-T10 | E9 | unit/roc/test_grid.py::test_midpoints | passing |
| REQ-5.2-02 | 5.2 | Ties across classes give a diagonal ROC segment | v1 | M3-T02 | R2, E6 | reference/test_roc_points.py::test_roc_points_vs_sklearn | passing |
| REQ-5.2-03 | 5.2 | AUC = trapezoid = Mann–Whitney U / (n₊·n₋) | v1 | M3-T03 | R1, R4 | reference/test_auc.py::test_auc_vs_sklearn | passing |
| REQ-5.2-04 | 5.2 | Partial AUC over [0, α], default 0.1, raw and McClish-standardized | v1 | M3-T04 | — | reference/test_pauc.py::test_standardized_vs_sklearn | passing |
| REQ-5.2-05 | 5.2 | PR curve with step-wise AP; promoted when minority < 10% | v1 | M3-T05, M2-T10, M9-T10 | R3 | reference/test_pr.py::test_ap_vs_sklearn | in progress |
| REQ-5.2-06 | 5.2 | Deployment prevalence: precision and NPV recomputed and shown beside in-data values | v1 | M3-T18, M9-T11 | — | unit/test_prevalence.py::test_adjust_formula | in progress |
| REQ-5.3-01 | 5.3 | Youden's J | v1 | M3-T13 | S4, P10 | unit/criteria/test_balanced.py::test_youden_bruteforce | passing |
| REQ-5.3-02 | 5.3 | Closest to (0, 1) | v1 | M3-T13 | P10 | unit/criteria/test_balanced.py::test_closest_bruteforce | passing |
| REQ-5.3-03 | 5.3 | Target FPR: max TPR subject to FPR ≤ α | v1 | M3-T14 | P9, S5 | property/test_target_fpr.py::test_p9_target_fpr | passing |
| REQ-5.3-04 | 5.3 | Target TPR: min FPR subject to TPR ≥ β | v1 | M3-T14 | P10 | unit/criteria/test_targets.py::test_target_tpr | passing |
| REQ-5.3-05 | 5.3 | Target precision, optional prevalence | v1 | M3-T15 | P10 | unit/criteria/test_scores.py::test_target_precision | passing |
| REQ-5.3-06 | 5.3 | Max Fβ | v1 | M3-T15 | P10 | unit/criteria/test_scores.py::test_fbeta | passing |
| REQ-5.3-07 | 5.3 | Min expected cost at data or deployment prevalence | v1 | M3-T16 | P10 | unit/criteria/test_cost_eer.py::test_cost | passing |
| REQ-5.3-08 | 5.3 | Equal error rate (nearest point) | v1 | M3-T16 | P10 | unit/criteria/test_cost_eer.py::test_eer | passing |
| REQ-5.3-09 | 5.3 | Max MCC | v1 | M3-T15 | P10 | unit/criteria/test_scores.py::test_mcc | passing |
| REQ-5.3-10 | 5.3 | Max balanced accuracy (equivalent to Youden) | v1 | M3-T13 | P10 | unit/criteria/test_balanced.py::test_balanced_equals_youden | passing |
| REQ-5.3-11 | 5.3 | Manual: the slider position | v1 | M3-T17 | — | unit/criteria/test_manual.py::test_snap | passing |
| REQ-5.3-12 | 5.3 | Active criterion picked per analysis from a dropdown with its parameters beside it | v1 | M3-T12, M9-T12 | — | e2e/test_criterion_picker.py::test_parameters_follow_criterion | in progress |
| REQ-5.3-13 | 5.3 | Unmet constraint: say so and show the nearest achievable point | v1 | M3-T14, M9-T12 | E13 | unit/criteria/test_targets.py::test_e13_unreachable_fpr | in progress |
| REQ-5.4-01 | 5.4 | Distribution panel: class histograms, draggable threshold line(s), shaded TP/FP/FN/TN | v1 | M9-T09 | — | e2e/test_distribution.py::test_drag_changes_status_strip | passing |
| REQ-5.4-02 | 5.4 | ROC panel: curve, chance line, operating point, CI band, criterion point distinct from manual | v1 | M9-T10 | — | e2e/test_roc_pr_panels.py::test_roc_panel_contents | planned |
| REQ-5.4-03 | 5.4 | PR panel with the same operating point | v1 | M9-T10 | — | e2e/test_roc_pr_panels.py::test_pr_point | planned |
| REQ-5.4-04 | 5.4 | Confusion matrix: counts and row percentages, correct/incorrect coloring | v1 | M9-T11 | — | e2e/test_cards.py::test_confusion_matrix | planned |
| REQ-5.4-05 | 5.4 | Metric cards with CI and ⓘ, plus the plain sentence | v1 | M3-T08, M9-T11 | — | unit/test_explanations.py::test_operating_point_sentence | in progress |
| REQ-5.4-06 | 5.4 | Slider snaps to midpoints; arrows one step, Shift+arrow ten | v1 | M3-T17, M9-T09 | — | e2e/test_distribution.py::test_arrow_keys_move_one_and_ten_grid_steps | passing |
| REQ-5.4-07 | 5.4 | "Reset to criterion" returns to the computed optimum | v1 | M3-T17, M9-T12 | — | e2e/test_criterion_picker.py::test_reset_to_criterion | in progress |
| REQ-5.4-08 | 5.4 | Five linked views driven by one threshold state | v1 | M9-T25 | §14.6 linked state | e2e/test_linked_state.py::test_no_stale_view | planned |
| REQ-5.5-01 | 5.5 | Ranking table: direction, AUC [CI], pAUC, KS, TPR at target FPR, J and threshold, missing %, sparkline | v1 | M3-T20, M4-T11, M8-T06, M9-T08 | — | unit/test_ranking.py::test_row_fields | passing |
| REQ-5.5-02 | 5.5 | Clicking a row opens the threshold view for that feature | v1 | M9-T08 | — | e2e/test_ranking.py::test_click_or_enter_opens_threshold_view | passing |
| REQ-5.5-03 | 5.5 | Expert: pairwise DeLong p-values between the top-k features | v1 | M4-T11, M9-T08 | — | unit/test_ranking_ci.py::test_pairwise_delong_matrix | passing |
| REQ-6-01 | 6 | Every metric shown links to one catalog entry in `metrics.yaml`, read by UI, report and tests | v1 | M3-T07, M8-T12, M9-T19, M10-T06 | — | unit/test_catalog.py::test_catalog_matches_compute | in progress |
| REQ-6.1-01 | 6.1 | Six explanation fields in the stated order | v1 | M3-T07, M9-T19 | — | unit/test_catalog.py::test_six_fields_in_order | in progress |
| REQ-6.1-02 | 6.1 | "Your data now": formula with live counts and a sentence in event terms | v1 | M3-T08, M8-T12, M9-T19 | — | unit/test_explanations.py::test_your_data_tpr | in progress |
| REQ-6.2-01 | 6.2 | TP/FP/TN/FN vocabulary; P = TP + FN, N = FP + TN | v1 | M3-T06 | P5 | property/test_counts.py::test_p5_counts_sum | passing |
| REQ-6.3-01 | 6.3 | TPR = TP / P | v1 | M3-T06, M3-T07 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-02 | 6.3 | FNR = FN / P | v1 | M3-T06, M3-T07 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-03 | 6.3 | TNR = TN / N | v1 | M3-T06, M3-T07 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-04 | 6.3 | FPR = FP / N | v1 | M3-T06, M3-T07 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-05 | 6.3 | Precision = TP / (TP + FP) | v1 | M3-T06, M3-T07 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-06 | 6.3 | NPV = TN / (TN + FN) | v1 | M3-T06, M3-T07 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-07 | 6.3 | Accuracy | v1 | M3-T06, M3-T07 | — | reference/test_metrics_sklearn.py::test_vs_sklearn | passing |
| REQ-6.3-08 | 6.3 | Balanced accuracy | v1 | M3-T06, M3-T07 | — | reference/test_metrics_sklearn.py::test_vs_sklearn | passing |
| REQ-6.3-09 | 6.3 | F1 / Fβ | v1 | M3-T06, M3-T07 | — | reference/test_metrics_sklearn.py::test_vs_sklearn | passing |
| REQ-6.3-10 | 6.3 | MCC | v1 | M3-T06, M3-T07 | — | reference/test_metrics_sklearn.py::test_vs_sklearn | passing |
| REQ-6.3-11 | 6.3 | Youden's J | v1 | M3-T06, M3-T07 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-12 | 6.3 | ROC AUC | v1 | M3-T03, M3-T07 | R1 | reference/test_auc.py::test_auc_vs_sklearn | passing |
| REQ-6.3-13 | 6.3 | Partial AUC | v1 | M3-T04, M3-T07 | — | reference/test_pauc.py::test_standardized_vs_sklearn | passing |
| REQ-6.3-14 | 6.3 | Average precision | v1 | M3-T05, M3-T07 | R3 | reference/test_pr.py::test_ap_vs_sklearn | passing |
| REQ-6.3-15 | 6.3 | KS statistic | v1 | M3-T06, M3-T07 | — | reference/test_metrics_sklearn.py::test_ks_vs_scipy | passing |
| REQ-6.3-16 | 6.3 | Prevalence | v1 | M3-T06, M3-T18 | — | unit/test_metrics.py::test_spec_example | passing |
| REQ-6.3-17 | 6.3 | Log loss and Brier score (models only) | v1 | M6-T22, M3-T07 | — | reference/test_proba_metrics.py::test_vs_sklearn | passing |
| REQ-6.4-01 | 6.4 | Warning: fewer than 30 positives or negatives in the evaluated set | v1 | M3-T21, M9-T19 | — | unit/test_warnings.py::test_small_counts | in progress |
| REQ-6.4-02 | 6.4 | Warning: AUC CI width > 0.1 | v1 | M4-T11, M9-T19 | — | unit/test_ranking_ci.py::test_auc_ci_wide_warning | in progress |
| REQ-6.4-03 | 6.4 | Warning: threshold chosen and evaluated on the same data | v1 | M3-T21, M9-T19 | — | unit/test_warnings.py::test_in_sample | in progress |
| REQ-6.4-04 | 6.4 | Warning: test set evaluated more than once | v1 | M5-T08, M9-T19 | — | unit/test_testlock.py::test_second_evaluation_warns | in progress |
| REQ-6.4-05 | 6.4 | Warning: prevalence differs from deployment by > 2×; precision shown for both | v1 | M3-T18, M3-T21, M9-T19 | — | unit/test_prevalence.py::test_mismatch_factor | in progress |
| REQ-7-01 | 7 | Fit on Train, tune on Validation, report once on Test | v1 | M5-T10 | — | unit/test_parts.py::test_models_parts | passing |
| REQ-7.1-01 | 7.1 | Stratified random split (default) | v1 | M5-T02 | P12 | property/test_split_random.py::test_p12_stratified_counts | passing |
| REQ-7.1-02 | 7.1 | Random split (expert) | v1 | M5-T02 | — | property/test_split_random.py::test_random_sizes | passing |
| REQ-7.1-03 | 7.1 | Grouped split; needs a group column; stratified at group level where possible | v1 | M5-T03 | P13 | property/test_split_grouped.py::test_p13_no_group_in_two_parts | passing |
| REQ-7.1-04 | 7.1 | Time-ordered split | v2 | — | — | — | deferred |
| REQ-7.1-05 | 7.1 | Manual split (row ranges, brush) | v2 | — | — | — | deferred |
| REQ-7.1-06 | 7.1 | k-fold CV on Train ∪ Validation, stratified or grouped; Test held out | v1 | M5-T04 | — | unit/split/test_kfold.py::test_folds_partition | passing |
| REQ-7.1-07 | 7.1 | Random modes use the session seed; seed shown and editable | v1 | M0-T06, M5-T01, M9-T14 | P11 | property/test_split_random.py::test_p11_seed | in progress |
| REQ-7.2-01 | 7.2 | Split bar with two dividers, default 60/20/20, snapping to 5%; exact percentages typed | v1 | M5-T01, M8-T08, M9-T14 | — | unit/split/test_model.py::test_dividers_snap | in progress |
| REQ-7.2-02 | 7.2 | Each segment: row count, true/false mini bar, prevalence | v1 | M5-T05, M9-T14 | — | unit/split/test_summary.py::test_part_summary | in progress |
| REQ-7.2-03 | 7.2 | Three overlaid class-conditional histograms (one per part) for the selected feature | v1 | M5-T05, M9-T14 | — | unit/split/test_summary.py::test_part_histograms_shared_bins | in progress |
| REQ-7.2-04 | 7.2 | Manual mode: row-index strip, drag ranges or brush to assign | v2 | — | — | — | deferred |
| REQ-7.3-01 | 7.3 | Check: minimum class counts (< 30 warn, < 5 error) | v1 | M5-T06, M9-T14 | — | unit/split/test_checks_counts.py::test_min_class_counts | in progress |
| REQ-7.3-02 | 7.3 | Check: prevalence drift > 30% relative | v1 | M5-T06, M9-T14 | — | unit/split/test_checks_counts.py::test_prevalence_drift | in progress |
| REQ-7.3-03 | 7.3 | Check: Train-vs-Test KS per feature, p < 0.01 after Holm | v1 | M5-T07, M9-T14 | — | unit/split/test_checks_drift.py::test_ks_holm | in progress |
| REQ-7.3-04 | 7.3 | Check: group ID in more than one part (only with a group column) | v1 | M5-T07, M9-T14 | — | unit/split/test_checks_drift.py::test_group_leakage | in progress |
| REQ-7.3-05 | 7.3 | Check: identical feature vectors in Train and Test | v1 | M5-T07, M9-T14 | — | unit/split/test_checks_drift.py::test_duplicates_across_parts | in progress |
| REQ-7.4-01 | 7.4 | Test results hidden until "Evaluate on test" for a named configuration | v1 | M5-T08, M8-T09, M9-T16 | — | api/test_models.py::test_fit_response_has_no_test_numbers | in progress |
| REQ-7.4-02 | 7.4 | Each evaluation logged; button shows the count and the repeated-evaluation warning | v1 | M5-T08, M9-T16 | — | unit/test_testlock.py::test_log_and_warning | in progress |
| REQ-7.4-03 | 7.4 | The report lists every test evaluation | v1 | M5-T08, M10-T06 | — | report/test_html.py::test_test_log_lists_every_evaluation | in progress |
| REQ-7.4-04 | 7.4 | Changing the split after a test evaluation starts a new split version; old results stay attached | v1 | M5-T09, M8-T08 | — | unit/split/test_versions.py::test_new_version_after_evaluation | passing |
| REQ-7.5-01 | 7.5 | Profile uses all rows, labeled "all data, descriptive only" | v1 | M5-T10, M2-T12 | — | unit/test_parts.py::test_profile_all_rows | passing |
| REQ-7.5-02 | 7.5 | Single feature before a split: all rows with an in-sample warning | v1 | M5-T10 | — | unit/test_parts.py::test_single_feature_no_split | passing |
| REQ-7.5-03 | 7.5 | Single feature after a split: threshold on Train; Train and Validation metrics side by side | v1 | M5-T10, M9-T11 | — | unit/test_parts.py::test_single_feature_with_split | in progress |
| REQ-7.5-04 | 7.5 | Models: fit on Train, tune on Validation or CV, Test on request | v1 | M5-T10, M6-T08 | — | unit/models/test_tuning.py::test_test_rows_never_used | passing |
| REQ-8-01 | 8 | Model score thresholded with the same criteria as §5 | v1 | M6-T09 | — | unit/models/test_model_threshold.py::test_threshold_equals_criteria_choose | passing |
| REQ-8.1-01 | 8.1 | Logistic regression: L2 / L1 / elastic net, C, class weights | v1 | M6-T04 | R7, S8 | reference/test_logistic.py::test_r7_coefficients_vs_sklearn | passing |
| REQ-8.1-02 | 8.1 | LDA with shrinkage (auto or fixed) | v1 | M6-T05 | R7, S9 | reference/test_lda.py::test_r7_lda_vs_sklearn | passing |
| REQ-8.1-03 | 8.1 | Two-feature rule search: (xᵢ op tᵢ) AND/OR (xⱼ op tⱼ) | v1 | M6-T11 | S11 | unit/models/test_rulesearch.py::test_counts_equal_bruteforce | passing |
| REQ-8.1-04 | 8.1 | Decision tree depth 1–4, exported as an AND/OR rule list | v1 | M6-T10 | S11, S12 | unit/models/test_tree.py::test_dnf_matches_tree | passing |
| REQ-8.1-05 | 8.1 | Logistic regression with interaction and square terms | v1 | M6-T03, M6-T04, M6-T06 | S12 | unit/models/test_interactions.py::test_terms_vs_polynomial_features | passing |
| REQ-8.1-06 | 8.1 | Linear SVM | v2 | — | — | — | deferred |
| REQ-8.1-07 | 8.1 | Direct operating-point optimizer | v2 | — | — | — | deferred |
| REQ-8.1-08 | 8.1 | Gradient-boosted trees as a reference ceiling | v2 | — | — | — | deferred |
| REQ-8.2-01 | 8.2 | Standardization with Train-only mean and std | v1 | M6-T01 | — | unit/models/test_preprocess.py::test_fit_uses_train_only | passing |
| REQ-8.2-02 | 8.2 | Median imputation from Train; optional missing-indicator column | v1 | M6-T01 | — | unit/models/test_preprocess.py::test_impute_and_indicator | passing |
| REQ-8.2-03 | 8.2 | Optional transforms: log(x + c), signed square root, clipping at Train percentiles | v1 | M6-T02 | — | unit/models/test_transforms.py::test_transforms_apply_before_imputation_and_scaling | passing |
| REQ-8.2-04 | 8.2 | Interaction and square terms generated after standardization | v1 | M6-T03 | — | unit/models/test_interactions.py::test_generated_after_standardization | passing |
| REQ-8.3-01 | 8.3 | Manual selection from a list pre-sorted by single-feature AUC | v1 | M6-T13, M9-T15 | — | unit/models/test_selection.py::test_sorted_candidates | in progress |
| REQ-8.3-02 | 8.3 | L1 path slider; validation AUC/pAUC vs number of non-zero features | v1 | M6-T14, M9-T15 | — | unit/models/test_selection.py::test_path_vs_sklearn | in progress |
| REQ-8.3-03 | 8.3 | Forward stepwise: stop at gain < 0.005 or the maximum | v1 | M6-T15 | — | unit/models/test_selection.py::test_stop_rules | passing |
| REQ-8.3-04 | 8.3 | Max-features constraint for all methods, default 5 | v1 | M6-T13 | — | unit/models/test_selection.py::test_max_features_default | passing |
| REQ-8.4-01 | 8.4 | Hyperparameters by validation score (pAUC at target FPR, else AUC) or k-fold CV | v1 | M6-T08 | — | unit/models/test_tuning.py::test_selection_metric | passing |
| REQ-8.4-02 | 8.4 | Model threshold chosen on Validation scores by the active criterion, then frozen | v1 | M6-T09 | — | unit/models/test_model_threshold.py::test_frozen | passing |
| REQ-8.4-03 | 8.4 | Rule search: every pair/direction/AND-OR on a 50-quantile Train grid; top 20 re-scored on Validation | v1 | M6-T11 | — | unit/models/test_rulesearch.py::test_grid_and_top20_rescored | passing |
| REQ-8.5-01 | 8.5 | Coefficients converted to original units | v1 | M6-T06 | R8 | reference/test_original_units.py::test_r8_scores_vs_pipeline | passing |
| REQ-8.5-02 | 8.5 | Coefficient rounding to k significant digits or a fixed-point grid, with the metric change shown | v1 | M6-T16, M9-T16 | E14 | unit/models/test_rounding.py::test_e14_one_digit | in progress |
| REQ-8.5-03 | 8.5 | Trees and rule searches shown as readable rules | v1 | M6-T12 | — | unit/models/test_rule_text.py::test_spec_example_text | passing |
| REQ-8.5-04 | 8.5 | JSON export with names, transforms, coefficients or rules, threshold, criterion, split version, seed, data hash, validation metrics | v1 | M6-T17, M9-T16 | — | unit/export/test_json.py::test_schema_and_fields | in progress |
| REQ-8.5-05 | 8.5 | Python snippet generated from the same JSON | v1 | M6-T18 | R9 | reference/test_python_snippet.py::test_r9_labels_identical | passing |
| REQ-8.5-06 | 8.5 | C snippet generated from the same JSON | v2 | — | R9 (C) | — | deferred |
| REQ-8.6-01 | 8.6 | Comparison panel on Validation (Test after explicit evaluation): baseline and each model | v1 | M6-T19, M9-T16 | — | unit/models/test_compare.py::test_rows_and_columns | in progress |
| REQ-8.6-02 | 8.6 | Paired p-values: DeLong for AUC, bootstrap for pAUC and TPR | v1 | M4-T03, M4-T10, M6-T19 | S10 | unit/models/test_compare.py::test_paired_tests | passing |
| REQ-8.6-03 | 8.6 | Overlaid ROC curves of baseline and models | v1 | M6-T19, M9-T16 | — | e2e/test_comparison_gate.py::test_roc_overlay | in progress |
| REQ-8.6-04 | 8.6 | Plain-language verdict line with CI | v1 | M6-T20, M9-T16 | — | unit/models/test_compare.py::test_spec_example_sentence | in progress |
| REQ-8.7-01 | 8.7 | Two-feature scatter with the decision boundary (line or step regions) | v1 | M6-T21, M8-T11, M9-T17 | — | unit/models/test_twofeature.py::test_boundary_on_threshold | in progress |
| REQ-8.7-02 | 8.7 | Expert: drag the line or rule thresholds to define a manual boundary, evaluated like a model | v1 | M6-T21, M9-T17 | — | unit/models/test_twofeature.py::test_manual_line_model | in progress |
| REQ-8.7-03 | 8.7 | Above ~5,000 points, per-class density contours | v1 | M6-T21, M9-T17 | — | unit/models/test_twofeature.py::test_density_above_5000 | in progress |
| REQ-9-01 | 9 | Every reported metric carries a 95% confidence interval | v1 | M4-T02, M4-T06, M8-T07, M9-T11 | — | api/test_threshold.py::test_youden_threshold_equals_core | in progress |
| REQ-9.1-01 | 9.1 | AUC CI by DeLong variance | v1 | M4-T01, M4-T02 | R5, S1, S2 | reference/test_delong.py::test_r5_variance_vs_reference | passing |
| REQ-9.1-02 | 9.1 | ΔAUC by paired DeLong test | v1 | M4-T03 | R5 | reference/test_delong_paired.py::test_r5_paired_vs_reference | passing |
| REQ-9.1-03 | 9.1 | Wilson intervals for TPR, FPR, precision at a fixed threshold | v1 | M4-T04 | R6, S3 | reference/test_wilson.py::test_r6_vs_statsmodels | passing |
| REQ-9.1-04 | 9.1 | Stratified percentile bootstrap for pAUC, TPR at target FPR, F1, MCC; B = 200 live, 2,000 on Refine and in the report | v1 | M4-T05, M4-T06, M4-T07, M8-T10, M9-T13 | P14, S3 | unit/test_bootstrap_curve_stats.py::test_ci_contains_analytical | in progress |
| REQ-9.1-05 | 9.1 | Threshold bootstrap: criterion re-run per resample, shown as a histogram | v1 | M4-T08 | — | unit/test_stability.py::test_threshold_distribution | passing |
| REQ-9.1-06 | 9.1 | ROC band by vertical averaging on a 101-point FPR grid | v1 | M4-T09 | — | unit/test_roc_band.py::test_grid_and_band | passing |
| REQ-9.1-07 | 9.1 | With a group column, bootstraps resample groups | v1 | M4-T05 | — | unit/test_bootstrap_engine.py::test_grouped_resampling | passing |
| REQ-9.1-08 | 9.1 | All resampling uses the session seed | v1 | M0-T06, M4-T05 | P11 | property/test_bootstrap.py::test_p11_bootstrap_seed | passing |
| REQ-9.2-01 | 9.2 | Stability panel: threshold distribution, 95% range, resulting TPR/FPR ranges | v1 | M4-T08, M8-T10, M9-T13 | — | unit/test_stability.py::test_ranges | in progress |
| REQ-9.2-02 | 9.2 | Stable / Unstable verdict line | v1 | M4-T08, M9-T13 | — | statistical/test_stability_verdict.py::test_d02_stable_d16_unstable | in progress |
| REQ-9.3-01 | 9.3 | Error table: FP, FN, near-miss (±δ) and all tabs on the selected part | v1 | M7-T01, M8-T11, M9-T18 | — | unit/test_error_table.py::test_tabs | in progress |
| REQ-9.3-02 | 9.3 | Columns: row ID, label, prediction, score, margin (score and Train-std units), features, metadata | v1 | M7-T01 | — | unit/test_error_table.py::test_columns | passing |
| REQ-9.3-03 | 9.3 | Sorted by absolute margin, largest first | v1 | M7-T01 | — | unit/test_error_table.py::test_sort | passing |
| REQ-9.3-04 | 9.3 | Per-event contribution bar for linear models | v1 | M7-T02, M9-T18 | — | unit/test_contributions.py::test_sum_to_score | in progress |
| REQ-9.3-05 | 9.3 | CSV export with original row IDs | v1 | M7-T03, M8-T11, M9-T18 | — | unit/test_error_csv.py::test_row_ids_match_source | in progress |
| REQ-9.4-01 | 9.4 | Slices by metadata column | v2 | — | S16 | — | deferred |
| REQ-9.4-02 | 9.4 | Slices by feature decile with Wilson CIs; flagged when the CI is entirely worse than overall | v1 | M7-T04, M8-T11, M9-T18 | — | unit/test_slices.py::test_decile_flags | in progress |
| REQ-9.4-03 | 9.4 | Slices with < 20 events in either class greyed out and not flagged | v1 | M7-T04 | — | unit/test_slices.py::test_small_slices_greyed | passing |
| REQ-10.1-01 | 10.1 | Top bar: dataset name and row count, split version and seed, Expert toggle, Undo/Redo, Save, Generate report | v1 | M9-T01, M9-T21, M8-T17 | — | e2e/test_shell.py::test_shell_regions_and_top_bar | in progress |
| REQ-10.1-02 | 10.1 | Left rail: six steps with completion state; linear in guided, free in expert | v1 | M9-T01, M9-T20 | — | e2e/test_modes.py::test_step_states | in progress |
| REQ-10.1-03 | 10.1 | Chart grid reflows from 3 columns (≥ 1,600 px) to 2 (≥ 1,280 px) | v1 | M9-T24 | — | e2e/test_layout.py::test_columns_by_width | planned |
| REQ-10.1-04 | 10.1 | Right drawer: explanations and warnings; opens on ⓘ or badge; pinned open in guided | v1 | M9-T19 | — | e2e/test_drawer.py::test_drawer_opens_and_pins | planned |
| REQ-10.1-05 | 10.1 | Bottom status strip with the current operating point, visible once a threshold exists | v1 | M9-T11 | — | e2e/test_cards.py::test_status_strip | planned |
| REQ-10.2-01 | 10.2 | Home: recent sessions, Load file, Try a synthetic dataset, Start walkthrough | v1 | M9-T05, M8-T17, M8-T12 | — | e2e/test_home.py::test_empty_home_offers_three_starts | passing |
| REQ-10.2-02 | 10.2 | Load and map: drop zone, 50-row preview, role mapping, validation results | v1 | M9-T06 | — | e2e/test_load_map.py::test_confirm_goes_to_profile | passing |
| REQ-10.2-03 | 10.2 | Profile: summary bar, feature table, class histograms, correlation heatmap | v1 | M9-T07 | — | e2e/test_profile_screen.py::test_summary_equals_api | passing |
| REQ-10.2-04 | 10.2 | Single feature: ranking table, interactive threshold view, stability panel | v1 | M9-T08, M9-T09, M9-T13 | — | e2e/test_ranking.py::test_single_feature_screen_parts | in progress |
| REQ-10.2-05 | 10.2 | Split: bar, per-part distributions, checklist; Confirm split | v1 | M9-T14 | — | e2e/test_split_screen.py::test_confirm_split | planned |
| REQ-10.2-06 | 10.2 | Combine: feature selector, model list, comparison panel, two-feature view, error table | v1 | M9-T15, M9-T16, M9-T17, M9-T18 | — | e2e/test_combine_setup.py::test_fit_and_list | planned |
| REQ-10.2-07 | 10.2 | Report: preview, section toggles, export buttons | v1 | M10-T09 | — | e2e/test_report_screen.py::test_preview_toggles_export | planned |
| REQ-10.2-08 | 10.2 | Guided walks the order, expert any order; the test gate and its log apply in both | v1 | M9-T16, M9-T20, M8-T09 | — | e2e/test_comparison_gate.py::test_gate_in_both_modes | in progress |
| REQ-10.3-01 | 10.3 | One colorblind-safe class color pair; correct vs incorrect by filled vs hollow markers | v1 | M9-T01, M9-T04, M10-T05 | — | frontend/tests/theme.test.ts::the two class colours stay apart under colour-vision deficiency | in progress |
| REQ-10.3-02 | 10.3 | ROC/PR: square plot, axes 0–1, dashed grey chance line, large marker with crosshair | v1 | M9-T04, M9-T10, M10-T05 | — | e2e/test_roc_pr_panels.py::test_roc_is_square | planned |
| REQ-10.3-03 | 10.3 | Number formats: guided %, expert 3 significant digits, bracketed CIs, thousands separators, separating threshold digits | v1 | M3-T08, M3-T10, M9-T03 | — | unit/test_explanations.py::test_format_cases | passing |
| REQ-10.3-04 | 10.3 | One bundled sans-serif family; tabular figures in tables | v1 | M9-T01 | — | frontend/tests/theme.test.ts::uses one font family and tabular figures for tables | passing |
| REQ-10.3-05 | 10.3 | Guided: larger charts, fewer columns; expert: compact tables | v1 | M9-T20 | — | e2e/test_modes.py::test_density_by_mode | planned |
| REQ-10.3-06 | 10.3 | Light (default) and dark themes, both WCAG 2.1 AA | v1 | M9-T01, M9-T23 | — | frontend/tests/theme.test.ts::body text pairs reach WCAG AA 4.5:1 | in progress |
| REQ-10.4-01 | 10.4 | One shared state per session; no view keeps a stale value | v1 | M8-T03, M9-T02, M9-T25 | §14.6 linked state | e2e/test_linked_state.py::test_no_stale_view | in progress |
| REQ-10.4-02 | 10.4 | Slider updates < 100 ms at 10,000 rows; slower work shows inline progress, never a modal | v1 | M9-T22, M9-T25 | — | e2e/test_states.py::test_loading_is_inline | planned |
| REQ-10.4-03 | 10.4 | Every chart: hover tooltip, PNG/SVG export, copy data as CSV | v1 | M9-T04 | — | e2e/test_chart_tools.py::test_tooltip_export_copy | planned |
| REQ-10.4-04 | 10.4 | Undo/redo covers mapping, handling choices, split and threshold changes | v1 | M8-T03, M9-T21 | §14.6 undo | e2e/test_undo_save.py::test_undo_redo_20_random_actions | in progress |
| REQ-10.4-05 | 10.4 | Empty, loading and error states for every screen; errors say what happened and what to do | v1 | M8-T14, M9-T22 | — | e2e/test_states.py::test_every_screen_state | in progress |
| REQ-10.4-06 | 10.4 | Full keyboard operation for sliders, tables and navigation; visible focus | v1 | M9-T23 | §14.6 keyboard | e2e/test_a11y.py::test_keyboard_reachability_and_focus | planned |
| REQ-11-01 | 11 | Page 1 answers: which rule, how well on held-out data with uncertainty, what caveats | v1 | M10-T02, M10-T06 | — | report/test_html.py::test_page1_block | planned |
| REQ-11.1-01 | 11.1 | HTML: one self-contained file, opens offline, charts with tooltips | v1 | M10-T06 | §14.7 | report/test_html.py::test_self_contained_and_offline | planned |
| REQ-11.1-02 | 11.1 | PDF: A4, same HTML, vector charts, page numbers and section headers on every page | v1 | M10-T01, M10-T07 | §14.7 | report/test_pdf.py::test_page_numbers_and_headers | planned |
| REQ-11.1-03 | 11.1 | JSON: deployable definition plus all reported numbers | v1 | M6-T17, M10-T08 | — | report/test_json_report.py::test_schema_and_numbers | in progress |
| REQ-11.2-01 | 11.2 | Section 1 Summary | v1 | M10-T02, M10-T06 | — | report/test_report_data.py::test_section_contents | planned |
| REQ-11.2-02 | 11.2 | Section 2 Data | v1 | M10-T02, M10-T06 | — | report/test_report_data.py::test_section_contents | planned |
| REQ-11.2-03 | 11.2 | Section 3 Split | v1 | M10-T02, M10-T06 | — | report/test_report_data.py::test_section_contents | planned |
| REQ-11.2-04 | 11.2 | Section 4 Feature screening | v1 | M10-T02, M10-T06 | — | report/test_report_data.py::test_section_contents | planned |
| REQ-11.2-05 | 11.2 | Section 5 Operating point | v1 | M10-T02, M10-T06 | — | report/test_report_data.py::test_section_contents | planned |
| REQ-11.2-06 | 11.2 | Section 6 Combined models (only if fitted) | v1 | M10-T02, M10-T06 | — | report/test_html.py::test_section6_only_if_fitted | planned |
| REQ-11.2-07 | 11.2 | Section 7 Errors | v1 | M10-T02, M10-T06 | — | report/test_report_data.py::test_section_contents | planned |
| REQ-11.2-08 | 11.2 | Section 8 Test evaluation log | v1 | M10-T02, M10-T06 | — | report/test_html.py::test_test_log_lists_every_evaluation | planned |
| REQ-11.2-09 | 11.2 | Section 9 Glossary: only the metrics used | v1 | M10-T02, M10-T06 | — | report/test_html.py::test_glossary_only_used_metrics | planned |
| REQ-11.2-10 | 11.2 | Section 10 Reproducibility | v1 | M10-T02, M10-T06 | — | report/test_report_data.py::test_section_contents | planned |
| REQ-11.3-01 | 11.3 | Each section opens with one generated finding sentence | v1 | M10-T03 | — | report/test_sentences.py::test_screening_sentence_spec_example | planned |
| REQ-11.3-02 | 11.3 | Sentences come from templates with tested wording; no free-form generation | v1 | M10-T03 | — | report/test_sentences.py::test_only_template_output | planned |
| REQ-11.3-03 | 11.3 | Figures: finding as title, labeled axes with units, legend only with > 1 series, caption naming the data part | v1 | M10-T05 | — | report/test_svg.py::test_figure_rules | planned |
| REQ-11.3-04 | 11.3 | Numbers follow the UI formatting rules; every metric is in the glossary | v1 | M10-T06, M10-T10 | — | report/test_numbers_match.py::test_html_numbers_equal_engine | planned |
| REQ-11.3-05 | 11.3 | Caveats generated from session warnings and never suppressed | v1 | M10-T04 | §14.7 | report/test_caveats.py::test_each_warning_type_on_page1 | planned |
| REQ-11.3-06 | 11.3 | Free-text note per section, visibly marked as an author note | v1 | M10-T06 | — | report/test_html.py::test_author_notes_marked_and_escaped | planned |
| REQ-11.3-07 | 11.3 | Toggles drop sections 4, 6, 7, 9; the others are always included | v1 | M10-T06, M10-T09 | — | report/test_html.py::test_section_toggles | planned |
| REQ-11.3-08 | 11.3 | Target length 6–10 PDF pages for a typical analysis | v1 | M10-T07 | §14.7 | report/test_pdf.py::test_d17_page_count | planned |
| REQ-12.1-01 | 12.1 | `ecw.synth`: one function per dataset, every parameter an argument | v1 | M1-T01 | — | unit/synth/test_registry.py::test_generate_is_deterministic | passing |
| REQ-12.1-02 | 12.1 | Pre-generated `.csv` and `.xlsx` copies ship, seed 20261120 | v1 | M1-T12 | — | unit/synth/test_shipped.py::test_shipped_csv_reproducible | passing |
| REQ-12.1-03 | 12.1 | `<id>.truth.json` sidecar with parameters, ground truth and expected warnings | v1 | M1-T11, M1-T13 | — | unit/synth/test_truth_schema.py::test_truth_validates | passing |
| REQ-12.1-04 | 12.1 | d′ notation: AUC = Φ(d′/√2); Youden threshold is the midpoint of the means | v1 | M1-T02 | — | unit/synth/test_truth_math.py::test_auc_equal_variance_matches_spec_table | passing |
| D01 | 12.2 | clean_separable | v1 | M1-T03 | R1 | unit/synth/test_d01_d03.py::test_d01 | passing |
| D02 | 12.2 | gaussian_ladder | v1 | M1-T03 | S1–S4 | unit/synth/test_d01_d03.py::test_d02 | passing |
| D03 | 12.2 | inverted_direction | v1 | M1-T03 | S6 | unit/synth/test_d01_d03.py::test_d03 | passing |
| D04 | 12.2 | band_feature | v1 | M1-T04 | S7 | unit/synth/test_d04_d11.py::test_d04 | passing |
| D05 | 12.2 | rare_events | v1 | M1-T05 | S17 | unit/synth/test_d05.py::test_d05_truth | passing |
| D06 | 12.2 | weak_features_combine | v1 | M1-T06 | S8 | unit/synth/test_d06_d08.py::test_d06 | passing |
| D07 | 12.2 | suppressor | v1 | M1-T06 | S9 | unit/synth/test_d06_d08.py::test_d07 | passing |
| D08 | 12.2 | redundant_pair | v1 | M1-T06 | S10 | unit/synth/test_d06_d08.py::test_d08 | passing |
| D09 | 12.2 | and_rule | v1 | M1-T07 | S11 | unit/synth/test_d09_d10.py::test_d09 | passing |
| D10 | 12.2 | xor | v1 | M1-T07 | S12 | unit/synth/test_d09_d10.py::test_d10 | passing |
| D11 | 12.2 | unequal_variance | v1 | M1-T04 | S13 | unit/synth/test_d04_d11.py::test_d11 | passing |
| D12 | 12.2 | discrete_ties | v1 | M1-T08 | S14 | unit/synth/test_d12_d16.py::test_d12 | passing |
| D13 | 12.2 | dirty_data | v1 | M1-T09, M2-T15 | E1 | unit/validate/test_d13_exact.py::test_d13_counts | passing |
| D14 | 12.2 | grouped_leakage | v2 | — | S15 | — | deferred |
| D15 | 12.2 | day_night_shift | v2 | — | S16 | — | deferred |
| D16 | 12.2 | small_sample | v1 | M1-T08 | S2 | unit/synth/test_d12_d16.py::test_d16 | passing |
| D17 | 12.2 | adas_like_mix | v1 | M1-T10 | S5 | unit/synth/test_d17_d18.py::test_feature_mix_matches_spec | passing |
| D18 | 12.2 | large_perf | v1 | M1-T10, M1-T12 | — | unit/synth/test_d17_d18.py::test_d18_same_model_larger | passing |
| REQ-13-01 | 13 | A new engineer completes T1–T5 in about 45 minutes | v1 | M12-T10 | §14.8 | manual: RELEASE_CHECKLIST.md#core-path-time | manual |
| REQ-13.1-01 | 13.1 | Offered on first launch and from Home; always resumable | v1 | M11-T03, M11-T04 | — | api/test_tutorials_api.py::test_resume_after_restart | planned |
| REQ-13.1-02 | 13.1 | Runs in a sandbox session separate from the user's sessions | v1 | M11-T03 | — | api/test_tutorials_api.py::test_sandbox_not_listed | planned |
| REQ-13.1-03 | 13.1 | Each step highlights one element; Show me and Let me do it modes | v1 | M11-T04 | — | e2e/test_tour_engine.py::test_highlight_and_modes | planned |
| REQ-13.1-04 | 13.1 | Checkpoint answers checked against session state; a wrong answer gets a hint, not a block | v1 | M11-T02, M11-T04 | — | e2e/test_tour_engine.py::test_wrong_answer_gets_hint | planned |
| REQ-13.1-05 | 13.1 | Tutorial content in YAML, editable without code changes, run as end-to-end tests | v1 | M11-T01, M11-T05 | — | unit/tutorials/test_schema.py::test_shipped_tutorials_valid | planned |
| T1 | 13.2 | Your first ROC curve (D02) | v1 | M11-T06 | §14.6 | e2e/test_tutorials.py::test_tutorial[T1-show_me] | planned |
| T2 | 13.2 | Choosing a threshold (D17) | v1 | M11-T07 | §14.6 | e2e/test_tutorials.py::test_tutorial[T2-show_me] | planned |
| T3 | 13.2 | Rare events (D05) | v1 | M11-T08 | §14.6 | e2e/test_tutorials.py::test_tutorial[T3-show_me] | planned |
| T4 | 13.2 | Direction and bands (D03, D04) | v1 | M11-T09 | §14.6 | e2e/test_tutorials.py::test_tutorial[T4-show_me] | planned |
| T5 | 13.2 | Honest evaluation (D17, D16) | v1 | M11-T10 | §14.6 | e2e/test_tutorials.py::test_tutorial[T5-show_me] | planned |
| T6 | 13.2 | Combining features (D06, D07, D08) | v1 | M11-T11 | §14.6 | e2e/test_tutorials.py::test_tutorial[T6-show_me] | planned |
| T7 | 13.2 | Rules and nonlinear models (D09, D10) | v2 | — | — | — | deferred |
| T8 | 13.2 | Messy data (D13) | v1 | M11-T12 | §14.6 | e2e/test_tutorials.py::test_tutorial[T8-show_me] | planned |
| T9 | 13.2 | Leakage and slices (D14, D15) | v2 | — | — | — | deferred |
| REQ-13.2-01 | 13.2 | T1–T5 core, others optional; completing a tutorial marks it on Home | v1 | M11-T03, M9-T05 | — | api/test_tutorials_api.py::test_completion_marked | in progress |
| REQ-14.1-01 | 14.1 | Unit level: every commit; 100% pass; engine line ≥ 90%, branch ≥ 80% | v1 | M0-T03, M0-T07 | — | unit/test_ci_config.py::test_workflows_cover_every_level | passing |
| REQ-14.1-02 | 14.1 | Property level: Hypothesis, 200 examples per commit, 5,000 nightly | v1 | M0-T03, M12-T11 | — | unit/test_harness.py::test_hypothesis_profiles | in progress |
| REQ-14.1-03 | 14.1 | Reference level: exact match within stated tolerance, every commit | v1 | M0-T07, M12-T04 | R1–R9 | unit/test_ci_config.py::test_workflows_cover_every_level | in progress |
| REQ-14.1-04 | 14.1 | Statistical level: nightly, all §14.4 tolerances met | v1 | M0-T07, M12-T11 | S1–S17 | unit/test_ci_config.py::test_workflows_cover_every_level | in progress |
| REQ-14.1-05 | 14.1 | API integration level: FastAPI test client, every commit | v1 | M0-T07, M8-T01 | — | unit/test_ci_config.py::test_workflows_cover_every_level | passing |
| REQ-14.1-06 | 14.1 | E2E level: Playwright Chromium and Firefox; zero serious axe-core violations | v1 | M9-T23, M12-T05 | — | e2e/test_a11y.py::test_axe_zero_serious | planned |
| REQ-14.1-07 | 14.1 | Report level: numbers equal engine output; layout snapshot unchanged or approved | v1 | M10-T10 | — | report/test_snapshot.py::test_layout_snapshot | planned |
| REQ-14.1-08 | 14.1 | Performance level: pytest-benchmark and Playwright traces, nightly | v1 | M12-T01, M12-T02 | — | perf/test_budgets.py::test_engine_budgets | planned |
| REQ-14.1-09 | 14.1 | Security level: network capture during E2E, zero outbound connections | v1 | M0-T05, M12-T06 | — | security/test_no_outbound.py::test_full_path_has_no_outbound | in progress |
| REQ-14.1-10 | 14.1 | Usability level: moderated sessions before each release | v1 | M12-T10 | §14.8 | manual: RELEASE_CHECKLIST.md#usability-sessions | manual |
| R1 | 14.2 | AUC vs `roc_auc_score` on shipped datasets and 1,000 random, 1e-12 (v1: D01–D13, D16–D18) | v1 | M3-T03 | R1 | reference/test_auc.py::test_auc_vs_sklearn | passing |
| R2 | 14.2 | ROC points vs `roc_curve(drop_intermediate=False)`, 1e-12 | v1 | M3-T02 | R2 | reference/test_roc_points.py::test_roc_points_vs_sklearn | passing |
| R3 | 14.2 | Average precision vs `average_precision_score`, 1e-12 | v1 | M3-T05 | R3 | reference/test_pr.py::test_ap_vs_sklearn | passing |
| R4 | 14.2 | AUC = Mann–Whitney U / (n₊·n₋) via SciPy, 1e-12 | v1 | M3-T03 | R4 | reference/test_auc.py::test_auc_vs_mannwhitneyu | passing |
| R5 | 14.2 | DeLong variance and paired test vs a reference implementation and worked examples, 1e-6 | v1 | M4-T01, M4-T03 | R5 | reference/test_delong.py::test_r5_variance_vs_reference | passing |
| R6 | 14.2 | Wilson vs statsmodels, 1e-10 | v1 | M4-T04 | R6 | reference/test_wilson.py::test_r6_vs_statsmodels | passing |
| R7 | 14.2 | Logistic regression and LDA coefficients vs scikit-learn, 1e-6 relative | v1 | M6-T04, M6-T05 | R7 | reference/test_logistic.py::test_r7_coefficients_vs_sklearn | passing |
| R8 | 14.2 | Original-unit formula vs standardized pipeline on 10,000 rows, 1e-9 | v1 | M6-T06 | R8 | reference/test_original_units.py::test_r8_scores_vs_pipeline | passing |
| R9 | 14.2 | Generated Python snippet vs engine on 10,000 rows: identical labels, scores 1e-9 (C half is v2) | v1 | M6-T18 | R9 | reference/test_python_snippet.py::test_r9_labels_identical | passing |
| P1 | 14.3 | AUC invariant under strictly increasing transforms | v1 | M3-T03 | P1 | property/test_auc_invariants.py::test_p1_monotone_transform | passing |
| P2 | 14.3 | Swapping labels or negating the feature gives 1 − AUC | v1 | M3-T03 | P2 | property/test_auc_invariants.py::test_p2_swap_negate | passing |
| P3 | 14.3 | Row order does not change any result (deterministic analytics, N30) | v1 | M3-T03 | P3 | property/test_auc_invariants.py::test_p3_row_order | passing |
| P4 | 14.3 | Duplicating every row keeps rates and AUC, doubles counts | v1 | M3-T03 | P4 | property/test_auc_invariants.py::test_p4_duplicate_rows | passing |
| P5 | 14.3 | TP + FN = P and FP + TN = N at every threshold | v1 | M3-T01 | P5 | property/test_counts.py::test_p5_counts_sum | passing |
| P6 | 14.3 | TPR and FPR non-increasing as the threshold rises | v1 | M3-T01 | P6 | property/test_counts.py::test_p6_monotone | passing |
| P7 | 14.3 | ROC starts at (0, 0), ends at (1, 1); AUC ∈ [0, 1] | v1 | M3-T02, M3-T03 | P7 | property/test_auc_invariants.py::test_p7_endpoints | passing |
| P8 | 14.3 | Under increasing g the chosen threshold maps to g(t) | v1 | M3-T19 | P8 | property/test_criteria_properties.py::test_p8_threshold_equivariance | passing |
| P9 | 14.3 | Target FPR: in-sample FPR ≤ α; no better feasible threshold | v1 | M3-T14 | P9 | property/test_target_fpr.py::test_p9_target_fpr | passing |
| P10 | 14.3 | Every criterion's point lies on the ROC or band front | v1 | M3-T19 | P10 | property/test_criteria_properties.py::test_p10_point_on_curve | passing |
| P11 | 14.3 | Same seed → identical splits, bootstraps, models; different seed → different splits | v1 | M5-T02, M4-T05, M8-T15 | P11 | property/test_split_random.py::test_p11_seed | passing |
| P12 | 14.3 | Stratified split: class counts within ±1 of exact proportion | v1 | M5-T02 | P12 | property/test_split_random.py::test_p12_stratified_counts | passing |
| P13 | 14.3 | Grouped split: no group in two parts | v1 | M5-T03 | P13 | property/test_split_grouped.py::test_p13_no_group_in_two_parts | passing |
| P14 | 14.3 | Bootstrap CI contains the point estimate (B ≥ 200) | v1 | M4-T05 | P14 | property/test_bootstrap.py::test_p14_ci_contains_estimate | passing |
| S1 | 14.4 | D02: AUC within 3 × DeLong SE of Φ(d′/√2) in ≥ 99% of 500 | v1 | M4-T02 | S1 | statistical/test_s01_s02.py::test_s1_auc_accuracy | passing |
| S2 | 14.4 | D02, D16: 95% AUC CI coverage ∈ [0.93, 0.97] | v1 | M4-T02 | S2 | statistical/test_s01_s02.py::test_s2_ci_coverage | passing |
| S3 | 14.4 | D02: Wilson and bootstrap CI coverage for TPR ∈ [0.93, 0.97] | v1 | M4-T06 | S3 | statistical/test_s03.py::test_s3_tpr_coverage | passing |
| S4 | 14.4 | D02: Youden threshold within 0.15* of d′/2 | v1 | M4-T12 | S4 | statistical/test_s04_s17.py::test_s4_youden_threshold | passing |
| S5 | 14.4 | D17: realized FPR ≤ 1% + 3 SE in ≥ 95% of replications | v1 | M4-T12 | S5 | statistical/test_s04_s17.py::test_s5_target_fpr_generalizes | passing |
| S6 | 14.4 | D03: "lower is positive" in 100% of replications | v1 | M4-T12 | S6 | statistical/test_s04_s17.py::test_s6_direction | passing |
| S7 | 14.4 | D04: band edges within ±0.10* of ±0.860; J within 0.03* of 0.582 | v1 | M4-T12 | S7 | statistical/test_s04_s17.py::test_s7_band | passing |
| S8 | 14.4 | D06: cosine ≥ 0.99 with (1,1,1); validation AUC within 0.015* of 0.890 | v1 | M6-T23 | S8 | statistical/test_s08_s12.py::test_s8_direction_and_auc | passing |
| S9 | 14.4 | D07: w₂/w₁ within ±0.10* of −0.8; AUC within 0.015* of 0.881 | v1 | M6-T23 | S9 | statistical/test_s08_s12.py::test_s9_suppressor | passing |
| S10 | 14.4 | D08: paired DeLong p > 0.05 in ≥ 90%; collinearity warning raised | v1 | M6-T23, M6-T07 | S10 | statistical/test_s08_s12.py::test_s10_no_gain | passing |
| S11 | 14.4 | D09: tree and rule search recover the rule (±1.5, ±0.5, AND) | v1 | M6-T23 | S11 | statistical/test_s08_s12.py::test_s11_rule_recovery | passing |
| S12 | 14.4 | D10: linear AUC < 0.55; depth-2 tree and x1·x2 model AUC > 0.90 | v1 | M6-T23 | S12 | statistical/test_s08_s12.py::test_s12_depth2_tree | passing |
| S13 | 14.4 | D11: empirical ROC within the 95% simultaneous band of the analytical curve | v1 | M4-T12 | S13 | statistical/test_s04_s17.py::test_s13_binormal_band | passing |
| S14 | 14.4 | D12: AUC within 3 SE of the PMF value; diagonal segments present | v1 | M4-T12 | S14 | statistical/test_s04_s17.py::test_s14_ties | passing |
| S15 | 14.4 | D14: grouped bootstrap CI ≥ 1.5× row bootstrap; leakage warning | v2 | — | S15 | — | deferred |
| S16 | 14.4 | D15: night slice flagged in ≥ 95%; per-slice AUCs within 3 SE | v2 | — | S16 | — | deferred |
| S17 | 14.4 | D05: PR promoted; accuracy-trap note; AP within 3 SE of truth | v1 | M4-T12, M11-T08 | S17 | statistical/test_s04_s17.py::test_s17_imbalance | in progress |
| E1 | 14.5 | D13 → exactly the warnings and row counts in its truth file | v1 | M2-T15 | E1 | unit/validate/test_d13_exact.py::test_d13_findings_equal_truth | passing |
| E2 | 14.5 | One-class label → error V2/V3, no analysis offered | v1 | M2-T06 | E2 | unit/validate/test_errors.py::test_e2_one_class | passing |
| E3 | 14.5 | Three-valued label → V2 listing values and counts | v1 | M2-T06 | E3 | unit/validate/test_errors.py::test_v2_three_values_lists_counts | passing |
| E4 | 14.5 | Constant feature → AUC 0.5, V9, excluded from ranking | v1 | M2-T09, M3-T22 | E4 | unit/test_degenerate_features.py::test_e4_constant_feature | passing |
| E5 | 14.5 | Perfect separation → AUC 1; threshold between classes; LR converges with a warning | v1 | M3-T13, M3-T22, M6-T07 | E5 | unit/models/test_diagnostics.py::test_e5_perfect_separation | passing |
| E6 | 14.5 | All values tied → single diagonal segment, AUC 0.5 | v1 | M3-T02, M3-T03 | E6 | reference/test_roc_points.py::test_e6_all_tied | passing |
| E7 | 14.5 | n = 2 per class → V3 error; no crash at any n | v1 | M2-T06 | E7 | unit/validate/test_errors.py::test_e7_tiny_n_never_raises | passing |
| E8 | 14.5 | ±1e300, −0.0, subnormals → no overflow; thresholds printed correctly | v1 | M3-T01, M3-T10, M2-T15 | E8 | unit/roc/test_grid.py::test_e8_extreme_values | passing |
| E9 | 14.5 | Two unique values → exactly one non-trivial threshold | v1 | M3-T01 | E9 | unit/roc/test_grid.py::test_e9_two_unique | passing |
| E10 | 14.5 | Excel with several sheets, merged headers, formulas | v1 | M2-T02 | E10 | unit/io/test_excel.py::test_merged_header_flagged | passing |
| E11 | 14.5 | CSV with BOM, semicolons, CRLF, decimal comma → parsed or a clear error | v1 | M2-T01 | E11 | unit/io/test_csv.py::test_decimal_comma | passing |
| E12 | 14.5 | 50 MB file accepted under the limit, or a clear refusal | v1 | M2-T03 | E12 | unit/io/test_limits.py::test_50mb_accepted | passing |
| E13 | 14.5 | Target FPR unreachable → message plus nearest achievable point | v1 | M3-T14 | E13 | unit/criteria/test_targets.py::test_e13_unreachable_fpr | passing |
| E14 | 14.5 | Rounding to 1 significant digit → metric change shown; export uses rounded values | v1 | M6-T16 | E14 | unit/models/test_rounding.py::test_e14_one_digit | passing |
| REQ-14.6-01 | 14.6 | Each tutorial runs in Show-me and Let-me-do-it modes; checkpoints pass (v1: T1–T6, T8) | v1 | M11-T05, M11-T06, M11-T07, M11-T08, M11-T09, M11-T10, M11-T11, M11-T12 | — | e2e/test_tutorials.py::test_tutorial | planned |
| REQ-14.6-02 | 14.6 | Full D17 path to HTML/PDF/JSON export; exported numbers match the API | v1 | M12-T05 | — | e2e/test_full_path.py::test_full_d17_path | planned |
| REQ-14.6-03 | 14.6 | Linked-state: all views update within 100 ms of a slider move | v1 | M9-T25 | — | e2e/test_linked_state.py::test_all_views_update_within_100ms | planned |
| REQ-14.6-04 | 14.6 | Expert toggle: state preserved across ten random toggles | v1 | M9-T20 | — | e2e/test_modes.py::test_expert_toggle_preserves_state | planned |
| REQ-14.6-05 | 14.6 | Undo/redo of 20 random actions returns to the identical state | v1 | M9-T21 | — | e2e/test_undo_save.py::test_undo_redo_20_random_actions | planned |
| REQ-14.6-06 | 14.6 | Save, restart, reload: identical results | v1 | M8-T13, M9-T21 | — | e2e/test_undo_save.py::test_save_restart_reload | in progress |
| REQ-14.6-07 | 14.6 | Keyboard-only run of the T2 flow | v1 | M11-T07 | — | e2e/test_t2_keyboard.py::test_t2_keyboard_only | planned |
| REQ-14.7-01 | 14.7 | Every report number checked against engine output for the same session | v1 | M10-T02, M10-T10 | — | report/test_numbers_match.py::test_html_numbers_equal_engine | planned |
| REQ-14.7-02 | 14.7 | Each warning type appears as a caveat on page 1 | v1 | M10-T04 | — | report/test_caveats.py::test_each_warning_type_on_page1 | planned |
| REQ-14.7-03 | 14.7 | PDF renders for D01, D05, D17; D17 is 6–10 pages; no split figure or headerless table continuation | v1 | M10-T07 | — | report/test_pdf.py::test_d17_page_count | planned |
| REQ-14.7-04 | 14.7 | HTML report opens with networking disabled and shows all charts | v1 | M10-T06 | — | report/test_html.py::test_self_contained_and_offline | planned |
| REQ-14.8-01 | 14.8 | Five new engineers complete T1–T5 without help | v1 | M12-T10 | — | manual: RELEASE_CHECKLIST.md#usability-sessions | manual |
| REQ-14.8-02 | 14.8 | ≥ 4 of 5 produce a D17 report with a target-FPR threshold in under 30 minutes | v1 | M12-T10 | — | manual: RELEASE_CHECKLIST.md#usability-sessions | manual |
| REQ-14.8-03 | 14.8 | System Usability Scale ≥ 75 | v1 | M12-T10 | — | manual: RELEASE_CHECKLIST.md#sus | manual |
| REQ-14.8-04 | 14.8 | ≥ 4 of 5 explain TPR, FPR and precision correctly after T1–T3 | v1 | M12-T10 | — | manual: RELEASE_CHECKLIST.md#comprehension-rubric | manual |
| REQ-15-01 | 15 | Slider update ≤ 100 ms at 10,000 rows, ≤ 300 ms at 100,000 | v1 | M8-T07, M9-T25, M12-T02 | — | perf/test_slider_trace.py::test_slider_latency | in progress |
| REQ-15-02 | 15 | Ranking of 40 features ≤ 1 s at 10,000 rows | v1 | M3-T23, M12-T01 | — | perf/test_budgets.py::test_engine_budgets | in progress |
| REQ-15-03 | 15 | Logistic regression fit ≤ 2 s | v1 | M6-T04, M12-T01 | — | perf/test_budgets.py::test_engine_budgets | in progress |
| REQ-15-04 | 15 | Rule search over all pairs ≤ 30 s with progress | v1 | M6-T24, M8-T10, M12-T01 | — | perf/test_models_smoke.py::test_rule_search_all_pairs | in progress |
| REQ-15-05 | 15 | Bootstrap B = 200 ≤ 2 s; B = 2,000 ≤ 20 s at 10,000 rows; cancellable | v1 | M4-T13, M8-T10, M12-T01 | — | perf/test_bootstrap_smoke.py::test_bootstrap_budgets | in progress |
| REQ-15-06 | 15 | Report: HTML ≤ 5 s, PDF ≤ 20 s | v1 | M10-T11 | — | perf/test_report_perf.py::test_report_budgets | planned |
| REQ-15-07 | 15 | Up to 200 MB or 1,000,000 rows × 500 columns accepted; above that a clear refusal | v1 | M2-T03 | E12 | unit/io/test_limits.py::test_size_over_200mb_refused | passing |
| REQ-15-08 | 15 | ≤ 2 GB RAM at 100,000 rows | v1 | M12-T03 | — | perf/test_memory.py::test_peak_rss | planned |
| REQ-15-09 | 15 | Linux and Windows 10/11 (macOS best effort); Chrome, Edge, Firefox latest two versions | v1 | M0-T07, M12-T05, M12-T07, M12-T10 | — | e2e/test_clean_install.py::test_clean_install_and_walkthrough | in progress |
| REQ-15-10 | 15 | Fully functional with no network; zero outbound requests | v1 | M0-T05, M12-T06, M12-T07 | — | security/test_no_outbound.py::test_full_path_has_no_outbound | in progress |
| REQ-15-11 | 15 | Same input, settings, seed → bit-identical on one platform; ≤ 1e-9 across platforms | v1 | M0-T06, M8-T15, M12-T04 | P11 | unit/test_determinism_golden.py::test_cross_platform_golden | in progress |
| REQ-15-12 | 15 | No unhandled exception reaches the UI; every error has a message and a suggested action | v1 | M8-T14, M9-T22 | — | api/test_error_envelope.py::test_non_2xx_bodies_use_the_envelope | in progress |
| REQ-15-13 | 15 | Autosave every 30 s and on every committed change | v1 | M8-T13 | — | api/test_persistence.py::test_timer_saves_dirty_sessions_every_30s | passing |
| REQ-15-14 | 15 | Engine has no UI dependencies; content in data files; mypy strict; TypeScript strict | v1 | M0-T02, M0-T04, M0-T09 | — | unit/test_import_boundaries.py::test_core_has_no_web_imports | passing |
| REQ-15-15 | 15 | User guide generated from catalog and tutorials; developer guide for adding a criterion, metric or model family | v1 | M11-T13, M12-T09 | — | unit/test_user_guide.py::test_guide_is_current | planned |
| REQ-15-16 | 15 | Semantic versioning; session files carry the app version and are migrated forward | v1 | M0-T01, M8-T02, M12-T08 | — | api/test_session_store.py::test_v0_session_is_migrated_and_saved | in progress |
| REQ-BRIEF-01 | brief §4.2 | Traceability matrix stays consistent with the plan and the test tree | v1 | M0-T08 | — | unit/test_traceability.py::test_real_documents_are_consistent | passing |

## Coverage (at plan approval)

- Rows: 376 (361 v1, 15 v2 deferred). REQ-BRIEF-01 comes from the implementation brief, not the spec.
- v1 rows mapped to at least one task: 361 of 361 (100%).
- v1 rows with an automated test: 355 (98.3%). Manual: 6 (REQ-13-01, REQ-14.1-10, REQ-14.8-01..04), each tied to a section of `docs/RELEASE_CHECKLIST.md`.
- Spec tests in v1: R1–R9 (R9 Python half), P1–P14, S1–S14 and S17, E1–E14, §14.6 (7), §14.7 (4). Deferred with their datasets: S15, S16.
- Plan tasks: 188 across 13 milestones. M0-T08 (this checker) traces to REQ-BRIEF-01.
