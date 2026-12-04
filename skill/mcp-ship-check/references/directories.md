# Where to list an MCP server (order that worked)

1. **PyPI**: `python -m build && twine upload dist/*`. Wait for the JSON page to return 200, then do a clean `pip install` test.
2. **Git tag + GitHub release** (`v<version>`). Glama and others look for a release.
3. **Glama** (glama.ai): the server is usually auto-listed. Sign in, open the listing's Admin tab, **Connect GitHub** (this claims it), then set the Dockerfile build spec, **Build**, **Build & Release**. Add the Glama badge to the README (some lists require it).
4. **mcpservers.org**: free submission form. Approval can take a day or two.
5. **punkpeye/awesome-mcp-servers**: PR adding one line in the right category, alphabetical, with the emoji tags. The bot asks for the Glama listing and a quality score, so do Glama first.
6. **M8ven** (m8ven.ai): auto-indexes public GitHub MCP servers and grades them. Optional: claim, badge in the README. Treat "Connect Live" (installs a GitHub App) as a deliberate choice.
7. Official MCP registry and others: check their current docs; the process changes.

Do not post to Reddit/HN/LinkedIn until at least steps 1-3 are done and the README has a real demo.
