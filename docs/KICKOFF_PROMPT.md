# Paste this into Claude Code

Open Claude Code in the repo folder, then paste:

---

Read CLAUDE.md and docs/SITE_SPEC.md first. My library catalogue is in
data/library.xlsx (sheets "Catalogue" and "Wishlist").

1. Inspect the xlsx and tell me in a few lines what you found:
   - row counts;
   - any headers that differ from CLAUDE.md;
   - any data that would break the build.
2. Ask me the "Decisions to confirm" in SITE_SPEC.md, all in one go.
3. Then build it:
   - the data script with tests;
   - the static site;
   - the GitHub Actions workflow that deploys to GitHub Pages;
   - a short README.
4. Run the build locally and serve the site so I can check it. Show me how many
   books end up in books.json, and confirm that no Notes and no Unconfirmed rows
   leaked into it.
5. When I approve, commit and push, and tell me the exact GitHub Pages settings
   to switch on.
