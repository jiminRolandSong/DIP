// Build the public site. The offline walkthrough uses the same script and styles.
// Plain Node, so that it also runs in a Windows shell. Needs "npm ci --prefix web".
import {
  copyFileSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const at = (path) => new URL(path, import.meta.url);
const { buildSync } = createRequire(at("../web/"))("esbuild");

rmSync(at("public"), { recursive: true, force: true });
mkdirSync(at("public"));
buildSync({
  absWorkingDir: fileURLToPath(at("../web/")),
  entryPoints: ["demo.tsx"],
  outfile: fileURLToPath(at("public/demo.js")),
  bundle: true,
  minify: true,
  jsx: "automatic",
});
writeFileSync(
  at("public/demo.css"),
  ["demo.css", "site.css"]
    .map((file) => readFileSync(at("../web/demo/" + file), "utf8"))
    .join(""),
);
copyFileSync(at("../web/style.css"), at("public/style.css"));
for (const file of ["index.html", "_headers"])
  copyFileSync(at(file), at("public/" + file));
