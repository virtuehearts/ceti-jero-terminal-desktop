# Desktop issue audit · v0.11.64

These are draft comments for Jero. No issue action was taken. Each row cites a landed fix or follow-up and a regression in addition to the matching test_issue_N in tests/test_review_followup.py.

All rows share [the same CI evidence at 55ada9f](https://github.com/virtuehearts/ceti-jero-terminal-desktop/actions/runs/53255173328), merged via ce6462e. Windows discovery had 1,028 passes, zero failures and one skip. Ubuntu discovery had 1,018 passes, zero failures and 11 skips. Both root suites passed 19 of 19. One Playwright check skipped on both hosts, ten Windows installer checks skipped on Linux. Do not sum across rows or operating systems. See the Round 3 PR for current-head counts.

| Issue | Fix commits | Regression | Draft comment and remaining evidence |
| --- | --- | --- | --- |
| #1 | a409516 | test_signed_image_through_desktop_and_worker | Signed dispatch binds the job type through desktop and worker. Verify a live image and both records on the laptop. |
| #2 | 6240b01 | test_protected_never_signs_over_whatsapp | Protected requests wait for local approval. The mock signed no protected action. Live pairing remains. |
| #3 | e964e3b | test_rejection_records_and_stops_auto | A trusted denial survives reload and vetoes automatic work. The reply distinguishes cancellation. Offline coverage complete. |
| #4 | 0e4f064 | test_preview_leaves_pending_and_replay_state_alone | Preview leaves scheduled work and the live claim available. Offline coverage complete. |
| #5 | 2f42efd | test_cancel_during_render_releases_engine | Cancel clears the engine transition and pending reload. Verify real RTX unload and recovery. |
| #6 | 9e75d45 | test_worker_budget_and_model | The phone request preserves 60 minutes and validates the model before signing. Offline coverage complete. |
| #7 | aa76fc2 | test_music_not_paired_honest | **Partial. Keep open for paired playback.** False success is fixed. Send music play or music pause through the default bridge. It reports unpaired because app.whatsapp_bridge supplies no player callback. Real play/pause acknowledgement remains unwired. |
| #8 | 122f807 | test_core_setup_has_no_whatsapp | Messaging setup is optional. Verify both launchers on a clean Windows account without Git or messaging. |
| #9 | 205783c | test_briefing_never_attaches_to_reply | Reply audio stays bound to the selected turn. Empty synthesis reports failure. Listen to briefing and first reply on PocketTTS. |
| #10 | 4cd3a42, c2a1507 | test_paid_budget, test_vault_reservation | Paid calls require consent, verified prices and remaining allowance. Jero controls rates and ceiling. No real spend tested. |
| #11 | bd5aff0, 70beff1, 72a214d | test_desktop_queue, test_expired_completion | Heartbeat and dashboard agree after proposal expiry. Missing ledger verification remains unknown. Offline coverage complete. |
| #12 | ddc6ecf, c7bd163 | test_release_allows_shipped_files_only, test_package | Synthetic archives verify exclusions, deterministic bytes and both sidecars. No production build requested. |
| #13 | 68ed2df | test_stale_marker_rebuilt, test_optional_repair_keeps_worker_available | Windows fixtures cover stale markers and independent add-on repair. Confirm in-place repair on the laptop. |

For reproduction run python tools/ci_discover.py from the checkout. The Windows installer cases require Windows PowerShell and cmd. An offline pass does not establish physical-device acceptance.
