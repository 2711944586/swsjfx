# GitHub Pages

Publish every completed website change to the existing GitHub Pages site after local verification. Do not stop at a local preview unless the user explicitly pauses publishing.

- Build with `python -m src.research.edition --site-only` and run `python tests/verify_landing.py` and `python tests/verify_workbench.py`.
- For frontend-only changes, use `python -m src.research.pages_release --frontend-only --push`. For deliberate updates to the published research data or PDFs, follow the full release procedure in `docs/reproduce.md`.
- Use the release allowlist, never push the whole working tree or raw data, and confirm the live Pages checks before reporting a successful deployment. If verification is pending or fails, report that status separately from the remote commit.
