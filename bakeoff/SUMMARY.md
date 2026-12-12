# Summary (Dec 9, 2026, about 4:05 PM ET)

The kit is launch-ready. **It has not been launched and no money has been spent.**

- **Pods:** 5 run in parallel (split, mix, listen-a, listen-b, r11). Expected about $2.35 and about 1 h of wall time; worst case $5.54; cap $6.50. See PARALLEL_PODS.md.
- **Tools:** 23 tools, one sealed Python environment each where needed. Commits and model files are pinned. Each tool runs the 30 s smoke clip first, and counts as "ok" only when its outputs pass checks. Dropped: All-In-One, dasp-as-mixer, StemFX.
- **Tested:**
  - full fake end-to-end run of all 5 pods;
  - 13 tools for real on CPU;
  - listener prompt and audio-token path;
  - read-only preflight against the real accounts (GO without SAM).

  Not tested: GPU-only tools and the big listeners. See TEST_REPORT.md.
- **Waiting on Taurean:** go/no-go, the cap, price ceilings, the PRO 6000 fallback, SAM licence, and the songs. See LAUNCH_CHECKLIST.md.
