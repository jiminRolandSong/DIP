# Render documentation diagrams

GitHub clients can display a Mermaid block as source code. The guides embed
double-resolution PNG files with explicit links to the editable Mermaid
sources. Edit a `.mmd` file, then regenerate and review its matching image.

From the repository root with Node 24 and npm, run the following. Use
`CHROMIUM_PATH` to select an installed Chromium instead of downloading one.

```sh
npm ci --prefix web
(cd web && npx playwright install chromium)
tools=$(mktemp -d)
npm install --prefix "$tools" --ignore-scripts mermaid@11.17.2
NODE_PATH="$tools/node_modules" node web/diagrams.cjs
```

Review labels, arrows, contrast and zoom at phone width before committing
both files. The renderer blocks external browser requests.
